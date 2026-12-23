# XiaomiThermoStat: reads BLE thermometers in the background and speaks the latest values.

import os
import threading
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import addonHandler
import api
import config
import globalPluginHandler
import globalVars
import queueHandler
import scriptHandler
import tones
import ui
from logHandler import log

from . import alerts, alertsounds, decoder, devices, diagnostics, formatter, importer
from .decoder import Reading
from .devices import MODE_OFF, Device, Limits
from .scanner import Scanner
from .store import ReadingStore, Record, monthKey

addonHandler.initTranslation()

_SECTION = "XiaomiThermoStat"
config.conf.spec[_SECTION] = {
	# Only used once: a sensor chosen by an earlier version is moved into the list of sensors.
	"deviceAddress": "string(default='')",
	"autoStart": "boolean(default=True)",
	# Seconds between two stored readings of a sensor that has no interval of its own. No upper limit.
	"storeIntervalSeconds": "integer(default=600, min=10)",
	# Only read once: earlier versions counted minutes (0: not set).
	"storeIntervalMinutes": "integer(default=0, min=0)",
	# Compress the readings of the months that are over (the files of a month that is being written stay plain).
	"compressOldData": "boolean(default=True)",
	# How the computer scans: "active" (the default of Bluetooth) or "passive" (it only listens, which uses less of
	# the radio that other Bluetooth devices share).
	"scanMode": "option('active', 'passive', default='active')",
	"temperatureUnit": "option('celsius', 'fahrenheit', default='celsius')",
	"temperatureDecimals": "integer(default=1, min=0, max=2)",
	"humidityDecimals": "integer(default=0, min=0, max=2)",
	# Message template, one line; a new line is written as \n. Empty: the default template.
	"template": "string(default='')",
	# The statistics window: the period (24h, 7d, 30d, month, year, all), what the second list shows (readings,
	# day, hour, month), the order of the readings, the columns (comma separated ids; empty: the default
	# ones) and the options of the export menu.
	"statsPeriod": "string(default='7d')",
	"statsView": "string(default='readings')",
	"statsNewestFirst": "boolean(default=True)",
	"statsSummaryColumns": "string(default='')",
	"statsReadingColumns": "string(default='')",
	"statsExportDetailed": "boolean(default=True)",
	"statsExportNotes": "boolean(default=True)",
	# The alerts: see alerts.py.
	**alerts.CONFIG_SPEC,
}

_MAX_SEEN_SENSORS = 50
# A battery voltage heard in a packet of its own is added to the readings of the next hour at most.
_BATTERY_MAX_AGE = 3600.0
# How often the sensors that have fallen silent are looked for.
_TICK_SECONDS = 30.0
# A sensor heard again after this long (or twice its storage interval) has a gap: its memory is imported, at most once
# in the cooldown.
_RESUME_SECONDS = 600.0
_IMPORT_COOLDOWN = 1800.0


def _describeAge(seconds: float) -> str:
	seconds = max(0, int(seconds))
	if seconds < 60:
		# Translators: Spoken as the age of a reading that is less than a minute old.
		return _("just now")
	minutes = seconds // 60
	if minutes < 60:
		# Translators: Age of a reading in minutes. {count} is a number.
		return ngettext("{count} minute ago", "{count} minutes ago", minutes).format(count=minutes)
	hours = minutes // 60
	if hours < 48:
		# Translators: Age of a reading in hours. {count} is a number.
		return ngettext("{count} hour ago", "{count} hours ago", hours).format(count=hours)
	days = hours // 24
	# Translators: Age of a reading in days. {count} is a number.
	return ngettext("{count} day ago", "{count} days ago", days).format(count=days)


def defaultTemplate() -> str:
	# Translators: Default template of the spoken reading of one sensor. Keep the words that start with a
	# dollar sign ($temp, $unit, $hum, $when) as they are and translate the rest. \n starts a new line.
	return _("temperature: $temp degrees $unit\nhumidity $hum%\n$when")


def defaultDeviceLine() -> str:
	# Translators: Default template of the spoken reading of each sensor when there are several sensors.
	# Keep the words that start with a dollar sign ($device, $temp, $unit, $hum, $when) as they are.
	return _("$device: temperature $temp degrees $unit, humidity $hum%, $when")


def defaultTemplateText(count: int) -> str:
	"""The template used when the user has not written one, for the given number of sensors."""
	if count <= 1:
		return defaultTemplate()
	return "\n".join(formatter.suffixVariables(defaultDeviceLine(), number) for number in range(1, count + 1))


def deviceLabel(device: Device, index: int) -> str:
	"""What is spoken for a sensor: its nickname, or a default name made from its position."""
	# Translators: Default name of a sensor that has no nickname. {number} is its position in the list.
	return device.name or _("Sensor {number}").format(number=index + 1)


def _ageOf(record: Record) -> float:
	return (datetime.now().astimezone() - record.when).total_seconds()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	# Translators: Category of the add-on's commands in the Input Gestures dialog.
	scriptCategory = _("XiaomiThermoStat")

	def __init__(self):
		super().__init__()
		section = config.conf[_SECTION]
		if section["storeIntervalMinutes"]:
			section["storeIntervalSeconds"] = max(10, section["storeIntervalMinutes"] * 60)
			section["storeIntervalMinutes"] = 0
		self._storeInterval: float = float(section["storeIntervalSeconds"])
		folder = os.path.join(globalVars.appArgs.configPath, "XiaomiThermoStat")
		self._soundsFolder = os.path.join(folder, "sounds")
		# The alerts: the settings (replaced as a whole, so the scanner thread can read them safely), the rules,
		# the sound player, whether the user paused the alerts, and the thread that looks for silent sensors.
		self._alertSettings = alerts.loadSettings(section)
		self._alertEngine = alerts.AlertEngine()
		self._player = alertsounds.AlertPlayer()
		self._alertsPaused = False
		self._ticker: Optional[threading.Thread] = None
		self._tickerStop: Optional[threading.Event] = None
		self._store = ReadingStore(folder)
		# TEMP diagnostic: lines about the reception of the sensors, in a file of the data folder
		self._diag = diagnostics.DiagnosticLog(os.path.join(folder, diagnostics.FILE_NAME))
		self._compressOld: bool = bool(section["compressOldData"])
		self._archivedMonth: Optional[str] = None  # the month for which the old months were compressed
		self._devicesPath = os.path.join(folder, "devices.json")
		self._failureLogged = False
		# The latest battery voltage of each sensor, heard in a packet of its own: address -> (mV, time heard).
		self._battery: Dict[str, Tuple[int, float]] = {}
		# The followed sensors; the tuple is replaced as a whole, so the scanner thread can read it safely.
		self._devices: Tuple[Device, ...] = tuple(self._loadDevices(section["deviceAddress"]))
		# Newest record of each followed sensor (address -> record) and when it was last stored.
		self._latest: Dict[str, Record] = {}
		self._lastBucket: Dict[str, tuple] = {}
		self._tempStats: Dict[str, dict] = {}  # TEMP diagnostic: how often each sensor is heard
		# Every recognised sensor heard since NVDA started (address -> (record, rssi, advertised name)).
		self._seen: Dict[str, Tuple[Record, Optional[int], str]] = {}
		for device in self._devices:
			self._loadStoredLatest(device.address)
		self._scanner = Scanner(self._onAdvertisement, self._onScannerFailure)
		self._scanner.mode = section["scanMode"]
		self._registerSettings()
		self._diag.write("event loaded scanMode=%s storeInterval=%d" % (section["scanMode"], self._storeInterval))
		self._importThread: Optional[threading.Thread] = None
		self._importLock = threading.Lock()
		self._importPending: Dict[str, Tuple[Device, bool]] = {}
		self._importRunning = False
		self._heardAt: Dict[str, float] = {}
		self._importedAt: Dict[str, float] = {}
		self._importCancel = threading.Event()
		if section["autoStart"]:
			self._startScanning()
			wanted = [device for device in self._devices if device.importMemory]
			if wanted:
				self.importMemory(wanted)

	def terminate(self):
		try:
			self._unregisterSettings()
			self._importCancel.set()
			self._stopTicker()
			self._scanner.stop()
			self._player.close()
		finally:
			super().terminate()

	# Scanner thread -------------------------------------------------------------------

	def _onAdvertisement(
		self, address: str, serviceData: Dict[str, bytes], rssi: Optional[int], name: Optional[str] = None
	) -> None:
		try:
			if not serviceData:
				return
			address = address.upper()
			self._tempRx(address, serviceData, name)
			reading = decoder.decodeServiceData(serviceData)
			if reading is None:
				# A sensor in BTHome mode sends the battery voltage in a packet of its own: keep it for the
				# readings that come next.
				millivolts = decoder.decodeBatteryVoltage(serviceData)
				if millivolts is not None and (address in self._battery or len(self._battery) < _MAX_SEEN_SENSORS):
					self._battery[address] = (millivolts, time.monotonic())
				return
			known = self._battery.get(address)
			if reading.batteryMv is None and known is not None and time.monotonic() - known[1] <= _BATTERY_MAX_AGE:
				reading = reading._replace(batteryMv=known[0])
			record = Record(self._now(), address, reading)
			if address in self._seen or len(self._seen) < _MAX_SEEN_SENSORS:
				self._seen[address] = (record, rssi, name or "")
			followed = self._devices
			if not followed:
				if os.path.exists(self._devicesPath):
					return  # the list was saved: the user removed every sensor on purpose
				# Nothing is followed yet: the first sensor heard becomes the first one of the list.
				self._devices = (Device(address, name or "", name or ""),)
				queueHandler.queueFunction(queueHandler.eventQueue, self._firstDeviceAdded)
			elif all(device.address != address for device in followed):
				return
			self._latest[address] = record
			device = next((d for d in self._devices if d.address == address), None)
			interval = (device.interval if device is not None else 0) or self._storeInterval
			now = time.monotonic()
			# A reading is stored for the first value heard in each interval of the clock (a minute, ten minutes, ...),
			# so the rows of all sensors come at the same times and none of them drifts later and later.
			bucket = (interval, int(record.when.timestamp() // interval))
			if self._lastBucket.get(address) != bucket:
				self._lastBucket[address] = bucket
				self._store.append(record)
				self._maybeArchive(record.when)
			if device is not None:
				self._checkAlerts(device, reading, now)
				if device.importMemory:
					self._checkResume(device, interval)
		except Exception:
			if not self._failureLogged:
				self._failureLogged = True
				log.error("XiaomiThermoStat: error while handling an advertisement", exc_info=True)

	@staticmethod
	def _now() -> datetime:
		return datetime.now().astimezone()

	def _tempRx(self, address: str, serviceData: Dict[str, bytes], name: Optional[str]) -> None:
		"""TEMP diagnostic: every 5 minutes one line in reception-log.txt for each followed sensor: how many
		advertisements were heard, how many of them were different, and the gaps between them."""
		position = next((i for i, device in enumerate(self._devices) if device.address == address), -1)
		if position < 0:
			return
		now = time.monotonic()
		entry = self._tempStats.get(address)
		if entry is None:
			entry = self._tempStats[address] = {"start": now, "last": None, "count": 0, "gaps": [0] * 5, "max": 0.0, "payloads": set()}
		if entry["last"] is not None:
			gap = now - entry["last"]
			entry["max"] = max(entry["max"], gap)
			entry["gaps"][sum(gap >= limit for limit in (3.0, 6.0, 12.0, 30.0))] += 1
		entry["last"] = now
		entry["count"] += 1
		entry["payloads"].add(b"".join(bytes(data) for data in serviceData.values()))
		if now - entry["start"] >= 300.0:
			self._diag.write(
				"rx sensor=%s address=%s bleName=%s mode=%s heard=%d different=%d gaps(<3/<6/<12/<30/more s)=%s longest=%.1fs" % (
					deviceLabel(self._devices[position], position), address, name, self._scanner.mode, entry["count"],
					len(entry["payloads"]), "/".join(str(n) for n in entry["gaps"]), entry["max"]))
			del self._tempStats[address]

	def _maybeArchive(self, when: datetime) -> None:
		"""Once for each month (and at the first reading after a start): compress the months that are over."""
		month = monthKey(when)
		if not self._compressOld or month == self._archivedMonth:
			return
		self._archivedMonth = month
		threading.Thread(target=self._archive, name="XiaomiThermoStatArchive", daemon=True).start()

	def _archive(self) -> None:
		try:
			self._store.archive()
		except Exception:
			log.error("XiaomiThermoStat: could not compress the old readings", exc_info=True)

	def _onScannerFailure(self, error: BaseException) -> None:
		self._diag.write("event scanner failed: %r" % (error,))
		log.error("XiaomiThermoStat: the scanner stopped because of an error", exc_info=error)
		queueHandler.queueFunction(
			queueHandler.eventQueue,
			ui.message,
			# Translators: Spoken when scanning for the thermometer stops because of an error.
			_("Thermometer scanning stopped because of an error. See the NVDA log for details."),
		)

	# Main thread ----------------------------------------------------------------------

	def _loadDevices(self, oldAddress: str) -> List[Device]:
		if os.path.exists(self._devicesPath):
			return devices.load(self._devicesPath)
		if oldAddress:
			# A sensor chosen by an earlier version.
			found = [Device(oldAddress.upper())]
			self._saveDevices(found)
			return found
		return []

	def _saveDevices(self, items: List[Device]) -> None:
		try:
			devices.save(self._devicesPath, items)
		except OSError:
			log.error("XiaomiThermoStat: could not save the list of sensors", exc_info=True)

	def _loadStoredLatest(self, address: str) -> None:
		try:
			record = self._store.last(address)
		except Exception:
			log.error("XiaomiThermoStat: could not read the stored readings", exc_info=True)
			return
		if record is not None:
			self._latest[address] = record

	def _firstDeviceAdded(self) -> None:
		self._saveDevices(list(self._devices))
		# Translators: Spoken when the add-on has selected a thermometer to follow.
		ui.message(_("Thermometer sensor selected"))

	def _reportEntries(self) -> List[Tuple[Device, int, Optional[Record]]]:
		"""Each followed sensor with the record to report: the value heard last, or after a start of NVDA the
		last stored row until the sensor is heard."""
		return [(device, index, self._latest.get(device.address)) for index, device in enumerate(self._devices)]

	def _renderReport(
		self,
		entries: List[Tuple[Device, int, Optional[Record]]],
		template: str,
		fahrenheit: bool,
		temperatureDecimals: int,
		humidityDecimals: int,
	) -> str:
		perDevice = []
		for device, index, record in entries:
			if record is None:
				# Translators: Spoken in place of the age of a reading when a sensor has no reading yet.
				ageText = _("no reading yet")
			else:
				ageText = _describeAge(_ageOf(record))
			perDevice.append(
				formatter.buildValues(
					record, deviceLabel(device, index), ageText, fahrenheit, temperatureDecimals, humidityDecimals
				)
			)
		text = template.strip() or defaultTemplateText(len(entries))
		return formatter.render(text, formatter.mergeValues(perDevice))

	def _formatReport(self) -> Optional[str]:
		entries = self._reportEntries()
		if not any(entry[2] is not None for entry in entries):
			return None
		section = config.conf[_SECTION]
		return self._renderReport(
			entries,
			formatter.decodeTemplate(section["template"]),
			section["temperatureUnit"] == "fahrenheit",
			section["temperatureDecimals"],
			section["humidityDecimals"],
		)

	def _openSettings(self) -> None:
		try:
			from . import settings
			settings.openSettings()
		except Exception:
			log.error("XiaomiThermoStat: could not open the settings", exc_info=True)

	def _registerSettings(self) -> None:
		try:
			from . import settings
			settings.register(self)
		except Exception:
			log.error("XiaomiThermoStat: could not add the settings panel", exc_info=True)

	def _unregisterSettings(self) -> None:
		try:
			from . import settings
			settings.unregister()
		except Exception:
			log.error("XiaomiThermoStat: could not remove the settings panel", exc_info=True)

	# Used by the settings panel ---------------------------------------------------------

	@property
	def devices(self) -> List[Device]:
		return list(self._devices)

	@property
	def isScanning(self) -> bool:
		return self._scanner.running

	@property
	def store(self) -> ReadingStore:
		return self._store

	def detectedSensors(self) -> List[Tuple[str, Record, Optional[int], str]]:
		"""The recognised sensors heard since NVDA started, strongest signal first."""
		items = [
			(address, record, rssi, name) for address, (record, rssi, name) in list(self._seen.items())
		]
		items.sort(key=lambda item: -999 if item[2] is None else item[2], reverse=True)
		return items

	def setDevices(self, items: List[Device]) -> None:
		items = [item._replace(address=item.address.upper()) for item in items]
		before = {device.address: device for device in self._devices}
		self._devices = tuple(items)
		keep = {item.address for item in items}
		self._alertEngine.keep(keep)
		for item in items:
			old = before.get(item.address)
			if old is not None and (old.alertMode, old.limits) != (item.alertMode, item.limits):
				self._alertEngine.forget(item.address)  # the alerts of the sensor start again with the new limits
		for address in list(self._latest):
			if address not in keep:
				self._latest.pop(address, None)
		for address in list(self._lastBucket):
			if address not in keep:
				self._lastBucket.pop(address, None)
		for item in items:
			if item.address in self._latest:
				continue
			seen = self._seen.get(item.address)
			if seen is not None:
				self._latest[item.address] = seen[0]
			else:
				self._loadStoredLatest(item.address)
		self._saveDevices(items)

	def _checkResume(self, device: Device, interval: float) -> None:
		"""Scanner thread: a sensor heard again after a long silence (the computer slept, or it was out of range) has a
		gap that its memory can fill."""
		now = time.time()
		before = self._heardAt.get(device.address)
		self._heardAt[device.address] = now
		if before is None or now - before < max(_RESUME_SECONDS, 2 * interval):
			return
		if now - self._importedAt.get(device.address, 0.0) < _IMPORT_COOLDOWN:
			return
		self._importedAt[device.address] = now
		queueHandler.queueFunction(queueHandler.eventQueue, self.importMemory, [device])

	def importMemory(self, items: List[Device], manual: bool = False) -> None:
		"""Fills gaps of these sensors from their memory, one after the other in a thread. manual: the user asked for
		it now, so every outcome is spoken and a beep sounds meanwhile; otherwise only what is worth knowing."""
		with self._importLock:
			for device in items:
				before = self._importPending.get(device.address)
				self._importPending[device.address] = (device, manual or (before is not None and before[1]))
			if self._importRunning:
				return  # the thread takes them when it is done with the one it has
			self._importRunning = True
		self._importThread = threading.Thread(target=self._importLoop, name="XiaomiThermoStatImport", daemon=True)
		self._importThread.start()

	def _importLoop(self) -> None:
		while True:
			with self._importLock:
				if not self._importPending or self._importCancel.is_set():
					self._importPending.clear()
					self._importRunning = False
					return
				address = next(iter(self._importPending))
				device, manual = self._importPending.pop(address)

			def report(device, status, count, manual=manual):
				queueHandler.queueFunction(queueHandler.eventQueue, self._reportImport, device, status, count, manual)

			self._import([(device, device.interval or self._storeInterval)], report, manual)

	def _import(self, sensors, report, manual: bool = False) -> None:
		finished = threading.Event()
		if manual:  # the user is waiting: a beep every second and a half, as when a sensor is read
			threading.Thread(
				target=self._beepUntil, args=(finished,), name="XiaomiThermoStatProgress", daemon=True
			).start()
		try:
			importer.run(
				self._store, sensors, self.bleDevice, report, self._importCancel,
				lambda text: log.info("XiaomiThermoStat: TEMP import: %s" % text),
			)
		except Exception:
			log.error("XiaomiThermoStat: could not import from the memory of a sensor", exc_info=True)
		finally:
			finished.set()

	def _beepUntil(self, finished: threading.Event) -> None:
		while not finished.wait(1.5):
			if self._importCancel.is_set():
				return
			tones.beep(660, 40)

	def _reportImport(self, device: Device, status: str, count: int, manual: bool) -> None:
		position = next((i for i, d in enumerate(self._devices) if d.address == device.address), 0)
		name = deviceLabel(device, position)
		if status == importer.ADDED:
			if not count and not manual:
				return
			# Translators: Spoken after an import. {name} is the sensor, {count} the number of readings.
			text = ngettext(
				"{name}: {count} reading added from its memory", "{name}: {count} readings added from its memory", count
			).format(name=name, count=count)
		elif status == importer.NO_CLOCK:
			# Translators: Spoken when nothing can be imported. {name} is the sensor.
			text = _("{name}: its clock is not set, nothing was imported").format(name=name)
		elif not manual:
			return
		elif status == importer.OFF:
			# Translators: Spoken when nothing can be imported. {name} is the sensor.
			text = _("{name}: memory recording is off").format(name=name)
		else:
			# Translators: Spoken when the memory of a sensor could not be read. {name} is the sensor.
			text = _("{name}: the memory could not be read").format(name=name)
		ui.message(text)

	def bleDevice(self, address: str):
		"""The BLEDevice that the scanner heard last for a sensor, or None."""
		return self._scanner.deviceFor(address)

	def diagnostic(self, text: str) -> None:
		"""A line of text in reception-log.txt (an event), for the windows that connect to a sensor."""
		self._diag.write("event " + text)
	def hasReadings(self, address: str) -> bool:
		"""Whether the stored readings hold a reading of the sensor."""
		try:
			return self._store.last(address) is not None
		except Exception:
			log.error("XiaomiThermoStat: could not read the stored readings", exc_info=True)
			return False

	def deleteReadings(self, address: str) -> int:
		"""Deletes the stored readings of a sensor that is not followed any more. Returns the number of rows."""
		address = address.upper()
		if any(device.address == address for device in self._devices):
			return 0
		try:
			return self._store.deleteDevice(address)
		except Exception:
			log.error("XiaomiThermoStat: could not delete the stored readings", exc_info=True)
			return 0

	def reloadSettings(self) -> None:
		section = config.conf[_SECTION]
		self._storeInterval = float(section["storeIntervalSeconds"])
		if bool(section["compressOldData"]) and not self._compressOld:
			self._archivedMonth = None  # compress the old months with the next reading
		self._compressOld = bool(section["compressOldData"])
		self._diag.write("event settings scanMode=%s storeInterval=%d" % (section["scanMode"], self._storeInterval))
		if section["scanMode"] != self._scanner.mode:
			running = self._scanner.running
			self._scanner.stop()
			self._scanner.mode = section["scanMode"]
			if running:
				self._startScanning()  # the new mode takes effect now
		self._alertSettings = alerts.loadSettings(section)
		self._alertEngine.reset(time.monotonic())

	@property
	def alertSettings(self) -> alerts.AlertSettings:
		return self._alertSettings

	@property
	def soundsFolder(self) -> str:
		return self._soundsFolder

	def limitsOf(self, device: Device) -> Limits:
		"""The limits of the alerts that count for a sensor."""
		return alerts.limitsOf(device, self._alertSettings)

	def playAlertSound(self, path: Optional[str] = None) -> None:
		"""Plays a sound file of the alerts, or the double beep without a file. For the dialogs of the alerts."""
		self._player.play(path)

	def installAlertSounds(self, settings: alerts.AlertSettings) -> alerts.AlertSettings:
		"""Copies the sound files that were chosen into the data folder, deletes those that are not used any more,
		and returns the settings with the names of the files."""
		old = set(dict(self._alertSettings.soundFiles).values())
		installed = alertsounds.installAll(dict(settings.soundFiles), self._soundsFolder)
		alertsounds.removeUnused(self._soundsFolder, old - set(installed.values()))
		return settings._replace(
			soundFiles=tuple((event, installed[event]) for event in alerts.SOUND_EVENTS if event in installed)
		)

	def previewReport(
		self, template: str, fahrenheit: bool, temperatureDecimals: int, humidityDecimals: int, names=()
	) -> str:
		"""How the report would sound with the given options. It always uses invented values, one sensor for each
		of the names (or one sensor), so the preview shows at once also before any reading was heard."""
		entries = []
		for index, name in enumerate(names or [""]):
			address = "00:00:00:00:00:%02X" % index
			reading = Reading(22.5 + 1.5 * index, max(10.0, 55.0 - 5.0 * index), 95, 3083)
			entries.append((Device(address, name), index, Record(datetime.now().astimezone(), address, reading)))
		return self._renderReport(entries, template, fahrenheit, temperatureDecimals, humidityDecimals)

	# Alerts -----------------------------------------------------------------------------

	def _checkAlerts(self, device: Device, reading: Reading, now: float) -> None:
		"""A value of a followed sensor was heard (scanner thread): is an alert due?"""
		settings = self._alertSettings
		if not settings.enabled or self._alertsPaused or device.alertMode == MODE_OFF:
			return
		limits = alerts.limitsOf(device, settings)
		self._queueAlerts(
			self._alertEngine.evaluate(device.address, now, reading.temperature, reading.humidity, limits, settings)
		)

	def _queueAlerts(self, events: List[alerts.Event]) -> None:
		for event in events:
			queueHandler.queueFunction(queueHandler.eventQueue, self._deliverAlert, event)

	def _deliverAlert(self, event: alerts.Event) -> None:
		"""Speaks and sounds an alert (NVDA's main thread). The speech waits for what NVDA is saying."""
		settings = self._alertSettings
		if not settings.enabled or self._alertsPaused:
			return
		position = next((i for i, device in enumerate(self._devices) if device.address == event.address), -1)
		if position < 0:
			return
		section = config.conf[_SECTION]
		text = alerts.alertMessage(
			event,
			deviceLabel(self._devices[position], position),
			section["temperatureUnit"] == "fahrenheit",
			section["temperatureDecimals"],
			section["humidityDecimals"],
		)
		if settings.speak:
			ui.message(text)
		if settings.beep or settings.sounds:
			name = settings.soundFile(event.soundKey) if settings.sounds else ""
			self._player.play(alertsounds.soundPath(self._soundsFolder, name) if name else None)

	def _tickSilent(self) -> None:
		"""Looks for sensors that have not been heard for the silent time (timer thread)."""
		settings = self._alertSettings
		if not settings.enabled or not settings.silentOn or self._alertsPaused or not self._scanner.running:
			return
		addresses = [device.address for device in self._devices if device.alertMode != MODE_OFF]
		self._queueAlerts(self._alertEngine.checkSilent(time.monotonic(), addresses, settings))

	def _tickerLoop(self, stop: threading.Event) -> None:
		failed = False
		while not stop.wait(_TICK_SECONDS):
			try:
				self._tickSilent()
			except Exception:
				if not failed:
					failed = True
					log.error("XiaomiThermoStat: error while looking for silent sensors", exc_info=True)

	def _startTicker(self) -> None:
		if self._ticker is not None and self._ticker.is_alive() and not self._tickerStop.is_set():
			return
		stop = self._tickerStop = threading.Event()
		self._ticker = threading.Thread(target=self._tickerLoop, args=(stop,), name="XiaomiThermoStatAlerts", daemon=True)
		self._ticker.start()

	def _stopTicker(self) -> None:
		if self._tickerStop is not None:
			self._tickerStop.set()

	# Scripts ----------------------------------------------------------------------------

	def _startScanning(self) -> None:
		self._failureLogged = False
		self._alertEngine.reset(time.monotonic())
		self._diag.write("event scan started scanMode=%s" % self._scanner.mode)
		self._scanner.start()
		self._startTicker()

	@scriptHandler.script(
		# Translators: Description of a command in the Input Gestures dialog.
		description=_("Starts or stops scanning for the thermometer"),
	)
	def script_toggleScanning(self, gesture):
		if self._scanner.running:
			self._diag.write("event scan stopped")
			self._stopTicker()
			self._scanner.stop()
			# Translators: Spoken when scanning for the thermometer is stopped.
			ui.message(_("Scanning stopped"))
		else:
			self._startScanning()
			# Translators: Spoken when scanning for the thermometer is started.
			ui.message(_("Scanning started"))

	@scriptHandler.script(
		# Translators: Description of a command in the Input Gestures dialog.
		description=_(
			"Speaks the latest temperature and humidity. "
			"Press twice to copy it to the clipboard and three times to open the settings"
		),
	)
	def script_speakLatest(self, gesture):
		count = scriptHandler.getLastScriptRepeatCount()
		if count >= 2:
			self._openSettings()
			return
		text = self._formatReport()
		if text is None:
			# Translators: Spoken when there is no stored thermometer reading yet.
			ui.message(_("No reading available"))
			return
		if count == 1:
			if not api.copyToClip(text, notify=True):
				# Translators: Spoken when the reading could not be copied to the clipboard.
				ui.message(_("Could not copy to the clipboard"))
			return
		ui.message(text)

	@scriptHandler.script(
		# Translators: Description of a command in the Input Gestures dialog.
		description=_("Pauses or resumes all the alerts until NVDA is restarted"),
	)
	def script_toggleAlerts(self, gesture):
		if not self._alertSettings.enabled:
			# Translators: Spoken when the command that pauses the alerts is used while the alerts are switched off.
			ui.message(_("The alerts are switched off in the settings"))
		elif self._alertsPaused:
			self._alertsPaused = False
			self._alertEngine.reset(time.monotonic())
			# Translators: Spoken when the alerts are resumed.
			ui.message(_("Alerts resumed"))
		else:
			self._alertsPaused = True
			# Translators: Spoken when the alerts are paused.
			ui.message(_("Alerts paused"))

	@scriptHandler.script(
		# Translators: Description of a command in the Input Gestures dialog.
		description=_("Opens the statistics window with the stored readings"),
	)
	def script_openStatistics(self, gesture):
		try:
			from . import statswindow
			statswindow.openStatistics(self)
		except Exception:
			log.error("XiaomiThermoStat: could not open the statistics window", exc_info=True)
