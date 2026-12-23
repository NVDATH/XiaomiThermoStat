## File: advanced.py
`py
"""The settings of a sensor as a person edits them, and what changing them would send to the sensor.

From the answers of a sensor (devicecfg) this makes a Snapshot: the values in the form that the advanced window shows.
From a Snapshot and the edited values it builds the commands that would be written. NOTHING IS SENT FROM HERE: the
commands are only shown in a preview, to be compared with the web page of the firmware.

The device configuration is written as the command 0x55 followed by the eleven bytes after the version byte (the
bytes of the answer without its first byte and without its last one), as the web page does (its log shows for
example 5507B00A065105A931C80AB4). The sensor settings (command 0x25) are written as the command followed by the
twelve bytes of the coefficients: the two slopes (four bytes each) and the two zero offsets (two bytes each); the rest
of the answer (the identifier, the address and the type of the chip) is not written. Both are as the firmware reads
them (cmd_parser.c: the request is copied into the configuration, at most as many bytes as it has).

Pure Python apart from the translation hook: no NVDA, no wx and no BLE modules.
"""

import os
from datetime import datetime
from typing import Dict, List, NamedTuple, Optional, Tuple

import addonHandler

from . import devicecfg

addonHandler.initTranslation()

# The sensor chip that the sensors of the author have converts with these numbers (hundredths): temperature = -45 +
# 175 * x and humidity = 100 * x. With them the "usual" zero offsets are known and an offset is shown as the change
# from them; for another chip the zero offsets as they were read count as no change.
USUAL_SLOPES = (17500, 10000)
USUAL_ZEROS = (-4500, 0)
ADVERTISING_STEP = 62.5
MIN_ADVERTISING_MS, MAX_ADVERTISING_MS = 125.0, 10000.0  # what the window offers (the byte can hold more)
MIN_FACTOR, MAX_FACTOR = 2, 25
MAX_NAME = 11
_BIT_SCREEN_OFF, _BIT_BT5 = 7, 5  # in the second flags byte


class Snapshot(NamedTuple):
	config: devicecfg.Config
	sensor: Optional[devicecfg.SensorConfig]
	name: str
	baseTemp: int  # hundredths: the zero offset of the temperature that counts as "no change"
	baseHum: int
	clock: Optional[int]  # the clock of the sensor, if it was set
	clockSetAt: Optional[int] = None  # when the clock was last set, by the clock of the sensor
	clockDelta: Optional[int] = None  # the correction of its speed, in ticks; None: the sensor did not say

	@property
	def writable(self) -> bool:
		"""Whether the layout of the write is the one that was checked (firmware 5)."""
		return self.config.major >= 5 and len(self.config.raw) >= devicecfg.CONFIG_LENGTH


class Edits(NamedTuple):
	advertisingMs: float
	measureFactor: int
	averaging: int
	tempOffset: float  # degrees, from the base
	humOffset: float  # percent, from the base
	screenOff: bool
	txPower: int  # raw code
	bt5phy: bool
	name: str
	clockCorrection: float = 0.0  # seconds per day


def snapshotFrom(replies: Dict[int, bytes]) -> Optional[Snapshot]:
	"""The values that were read, or None when the sensor did not send its configuration."""
	data = replies.get(devicecfg.CMD_CONFIG, replies.get(devicecfg.CMD_CONFIG_ALT))
	config = devicecfg.parseConfig(data) if data is not None else None
	if config is None:
		return None
	sensor = devicecfg.parseSensorConfig(replies[devicecfg.CMD_SENSOR]) if devicecfg.CMD_SENSOR in replies else None
	if sensor is None:
		baseTemp = baseHum = 0
	elif (sensor.tempSlope, sensor.humSlope) == USUAL_SLOPES:
		baseTemp, baseHum = USUAL_ZEROS
	else:
		baseTemp, baseHum = sensor.tempZero, sensor.humZero
	name = replies.get(devicecfg.CMD_NAME)
	clock = replies.get(devicecfg.CMD_TIME)
	seconds = int.from_bytes(clock[:4], "little") if clock is not None and len(clock) >= 4 else None
	return Snapshot(
		config,
		sensor,
		name.decode("utf-8", errors="replace").rstrip("\x00") if name is not None else "",
		baseTemp,
		baseHum,
		seconds if seconds is not None and seconds >= 946684800 else None,
		int.from_bytes(clock[4:8], "little") if clock is not None and len(clock) >= 8 else None,
		devicecfg.parseClockDelta(replies.get(devicecfg.CMD_TADJUST, b"")),
	)


def _correction(delta: int) -> float:
	return round(devicecfg.secondsPerDay(delta), 2) + 0.0


def editsOf(snapshot: Snapshot) -> Edits:
	"""The values as they are now in the sensor."""
	c, s = snapshot.config, snapshot.sensor
	return Edits(
		advertisingMs=c.advertisingMs,
		measureFactor=c.measureFactor,
		averaging=c.averaging,
		tempOffset=round((s.tempZero - snapshot.baseTemp) / 100.0, 2) if s else 0.0,
		humOffset=round((s.humZero - snapshot.baseHum) / 100.0, 2) if s else 0.0,
		screenOff=bool(c.flg2 >> _BIT_SCREEN_OFF & 1),
		txPower=c.txPower,
		bt5phy=bool(c.flg2 >> _BIT_BT5 & 1),
		name=snapshot.name,
		clockCorrection=0.0 if snapshot.clockDelta is None else _correction(snapshot.clockDelta),
	)


def txChoices(current: int) -> List[Tuple[int, str]]:
	"""(raw code, text) of the transmit powers, the strongest first. A code that is not in the table is added."""
	table = dict(devicecfg.TX_POWER)
	items = sorted(table.items(), key=lambda item: -float(item[1]))
	choices = [(code, "%s dBm" % text) for code, text in items]
	if current not in table:
		choices.insert(0, (current, "? (raw %d)" % current))
	return choices


def _byte(value: float, low: int, high: int, what: str) -> int:
	number = int(round(value))
	if not low <= number <= high:
		raise ValueError("%s out of range: %s" % (what, value))
	return number


def configCommand(snapshot: Snapshot, edits: Edits) -> bytes:
	"""The command that would write the device configuration: 0x55 and the eleven bytes after the version."""
	b = bytearray(snapshot.config.raw)
	b[5] = _byte(edits.advertisingMs / ADVERTISING_STEP, 1, 255, "advertising interval")
	b[6] = _byte(edits.measureFactor, MIN_FACTOR, MAX_FACTOR, "measure interval factor")
	b[7] = _byte(edits.txPower, 0, 255, "transmit power")
	b[11] = _byte(edits.averaging, 0, 255, "recording")
	flags2 = b[2] & ~(1 << _BIT_SCREEN_OFF | 1 << _BIT_BT5) & 255
	if edits.screenOff:
		flags2 |= 1 << _BIT_SCREEN_OFF
	if edits.bt5phy:
		flags2 |= 1 << _BIT_BT5
	b[2] = flags2
	return bytes([devicecfg.CMD_CONFIG]) + bytes(b[1:devicecfg.CONFIG_LENGTH])


def sensorCommand(snapshot: Snapshot, edits: Edits) -> Optional[bytes]:
	"""The command with the sensor settings and the new zero offsets, or None when they do not change."""
	sensor = snapshot.sensor
	if sensor is None:
		return None
	tempZero = snapshot.baseTemp + int(round(edits.tempOffset * 100))
	humZero = snapshot.baseHum + int(round(edits.humOffset * 100))
	if (tempZero, humZero) == (sensor.tempZero, sensor.humZero):
		return None
	b = bytearray(sensor.raw[:devicecfg.COEFFICIENTS_LENGTH])
	b[8:10] = tempZero.to_bytes(2, "little", signed=True)
	b[10:12] = humZero.to_bytes(2, "little", signed=True)
	return bytes([devicecfg.CMD_SENSOR]) + bytes(b)


def normalized(edits: Edits) -> Edits:
	"""The edited values as the sensor can hold them: the advertising interval in its steps and a name that fits."""
	name = edits.name.strip().encode("utf-8")[:MAX_NAME].decode("utf-8", errors="ignore").strip()
	return edits._replace(
		advertisingMs=round(edits.advertisingMs / ADVERTISING_STEP) * ADVERTISING_STEP, name=name,
		clockCorrection=_correction(devicecfg.clockDeltaFor(edits.clockCorrection)),
	)


def correctionCommand(snapshot: Snapshot, edits: Edits) -> Optional[bytes]:
	if snapshot.clockDelta is None or edits.clockCorrection == _correction(snapshot.clockDelta):
		return None
	delta = devicecfg.clockDeltaFor(edits.clockCorrection)
	if not -32768 <= delta <= 32767:
		raise ValueError("clock correction out of range: %s" % edits.clockCorrection)
	return bytes([devicecfg.CMD_TADJUST]) + delta.to_bytes(2, "little", signed=True)


# The shortest time since the clock was set from which a correction is suggested: the difference is only known to
# about a second.
MIN_DRIFT_SECONDS = 12 * 3600


def suggestCorrection(snapshot: Snapshot, readAt: float, localOffset: float) -> Optional[float]:
	"""The correction that would have kept the clock right since it was set, or None when that is too recent or not
	known. readAt: the time of this computer when the clock was read."""
	clock, setAt = snapshot.clock, snapshot.clockSetAt
	if snapshot.clockDelta is None or clock is None or setAt is None or setAt < 946684800:
		return None
	elapsed = clock - setAt
	if elapsed < MIN_DRIFT_SECONDS:
		return None
	drift = (clock - readAt - localOffset) * 86400.0 / elapsed
	return round(_correction(snapshot.clockDelta) - drift, 2)


def writeCommands(shown: Snapshot, edits: Edits) -> List[bytes]:
	"""The commands that write what differs from the shown values. The name comes last: the sensor restarts after
	it. Raises ValueError for a value that is out of range."""
	commands = []
	sensor = sensorCommand(shown, edits)
	if sensor is not None:
		commands.append(sensor)
	config = configCommand(shown, edits)
	if config != configCommand(shown, editsOf(shown)):
		commands.append(config)
	correction = correctionCommand(shown, edits)
	if correction is not None:
		commands.append(correction)
	name = nameCommand(shown, edits)
	if name is not None:
		commands.append(name)
	return commands


def checkFresh(shown: Snapshot, commands: List[bytes], replies: Dict[int, bytes]) -> None:
	"""Makes sure that what is going to be overwritten is still what the form showed. replies are the answers just
	read from the sensor. Raises devicecfg.WriteRefused."""
	for command in commands:
		code = command[0]
		data = replies.get(code)
		if data is None:
			# Translators: Why a value was not written to a sensor.
			raise devicecfg.WriteRefused(_("Nothing was written: the sensor did not send its settings. Try again."))
		if code == devicecfg.CMD_SENSOR:
			length = devicecfg.COEFFICIENTS_LENGTH
			same = shown.sensor is not None and data[:length] == shown.sensor.raw[:length]
		elif code == devicecfg.CMD_CONFIG:
			length = devicecfg.CONFIG_LENGTH
			same = data[:length] == shown.config.raw[:length]
		elif code == devicecfg.CMD_TADJUST:
			same = devicecfg.parseClockDelta(data) == shown.clockDelta
		else:
			same = data.decode("utf-8", errors="replace").rstrip("\x00") == shown.name
		if not same:
			# Translators: Why a value was not written to a sensor.
			raise devicecfg.WriteRefused(_(
				"Nothing was written: the settings of the sensor changed since they were read. Read again, then write."
			))


def clockCommand(now: float, localOffset: float) -> bytes:
	"""Sets the clock: the local time counted as if it were UTC, as the web page of the firmware does."""
	return bytes([devicecfg.CMD_TIME]) + int(round(now + localOffset)).to_bytes(4, "little")


def clockDifference(replies: Dict[int, bytes], now: float, localOffset: float) -> Optional[int]:
	"""How many seconds the clock of the sensor is ahead of this computer; None when it is not known or not set."""
	data = replies.get(devicecfg.CMD_TIME)
	if data is None or len(data) < 4:
		return None
	seconds = int.from_bytes(data[:4], "little")
	return int(round(seconds - now - localOffset)) if seconds >= 946684800 else None


def appendBackup(path: str, address: str, name: str, replies: Dict[int, bytes], commands: List[bytes]) -> None:
	"""Adds the settings as they were before a write to a text file. Raises OSError."""
	parts = [datetime.now().astimezone().isoformat(timespec="seconds"), address, name]
	for code in (devicecfg.CMD_CONFIG, devicecfg.CMD_SENSOR, devicecfg.CMD_NAME):
		if code in replies:
			parts.append("before 0x%02X: %s" % (code, _hex(replies[code])))
	parts.extend("write: %s" % _hex(command) for command in commands)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "a", encoding="utf-8") as f:
		f.write("; ".join(parts) + "\n")


def nameCommand(snapshot: Snapshot, edits: Edits) -> Optional[bytes]:
	name = edits.name.strip()
	if not name or name == snapshot.name:
		return None
	return bytes([devicecfg.CMD_NAME]) + name.encode("utf-8")[:MAX_NAME]


def _hex(data: bytes) -> str:
	return data.hex(" ").upper()


def _number(value: float) -> str:
	return ("%.3f" % value).rstrip("0").rstrip(".")


def changeLines(snapshot: Snapshot, edits: Edits) -> List[str]:
	"""One line for each value that differs from what the sensor holds."""
	old = editsOf(snapshot)
	lines = []

	def add(label: str, before: str, after: str) -> None:
		# Translators: A line of the preview of the changes. {label} is a setting, {before} its value in the sensor
		# and {after} the value that was chosen.
		lines.append(_("{label}: {before} to {after}").format(label=label, before=before, after=after))

	if edits.advertisingMs != old.advertisingMs:
		# Translators: A setting of the sensor in the preview of the changes. ms is milliseconds.
		add(_("Advertising interval"), "%s ms" % _number(old.advertisingMs), "%s ms" % _number(edits.advertisingMs))
	if edits.measureFactor != old.measureFactor:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Measure interval factor"), str(old.measureFactor), str(edits.measureFactor))
	if edits.averaging != old.averaging:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Measurements per record of the memory"), str(old.averaging), str(edits.averaging))
	if edits.tempOffset != old.tempOffset:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Temperature offset"), "%+.2f" % old.tempOffset, "%+.2f" % edits.tempOffset)
	if edits.humOffset != old.humOffset:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Humidity offset"), "%+.2f" % old.humOffset, "%+.2f" % edits.humOffset)
	if edits.screenOff != old.screenOff:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Screen off"), devicecfg._onOff(old.screenOff), devicecfg._onOff(edits.screenOff))
	if edits.txPower != old.txPower:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Transmit power"), str(old.txPower), str(edits.txPower))
	if edits.bt5phy != old.bt5phy:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("BT5.0 PHY"), devicecfg._onOff(old.bt5phy), devicecfg._onOff(edits.bt5phy))
	if edits.name.strip() != old.name:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Name"), old.name, edits.name.strip())
	if edits.clockCorrection != old.clockCorrection:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Clock correction, seconds per day"), "%+.2f" % old.clockCorrection, "%+.2f" % edits.clockCorrection)
	return lines


def previewLines(snapshot: Snapshot, edits: Edits) -> List[str]:
	"""What would be changed and the bytes that would be sent. Nothing is sent."""
	lines = changeLines(snapshot, edits)
	if not lines:
		# Translators: The preview of the changes of a sensor when nothing was changed.
		return [_("Nothing was changed.")]
	# Translators: A line of the preview of the changes.
	lines.insert(0, _("Changes:"))
	lines.append("")
	if not snapshot.writable:
		# Translators: A line of the preview of the changes: the firmware of this sensor is not the one that was checked.
		lines.append(_("The firmware of this sensor is older than 5: writing its configuration was not checked."))
		return lines
	# Translators: A line of the preview of the changes.
	lines.append(_("Bytes that would be sent (nothing is sent now):"))
	command = configCommand(snapshot, edits)
	if command != bytes([devicecfg.CMD_CONFIG]) + snapshot.config.raw[1:devicecfg.CONFIG_LENGTH]:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal; the web page of the
		# firmware shows the same bytes in its log as "Custom config HEX string".
		lines.append(_("Device configuration: {data}").format(data=_hex(command)))
	sensor = sensorCommand(snapshot, edits)
	if sensor is not None:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal.
		lines.append(_("Sensor settings: {data}").format(data=_hex(sensor)))
	clock = correctionCommand(snapshot, edits)
	if clock is not None:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal.
		lines.append(_("Clock correction: {data}").format(data=_hex(clock)))
	name = nameCommand(snapshot, edits)
	if name is not None:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal.
		lines.append(_("Name (the sensor restarts after it): {data}").format(data=_hex(name)))
	return lines


# What is kept in the table of the sensors ----------------------------------------------------------------

def makeInfo(snapshot: Snapshot, now: float) -> Tuple[Tuple[str, int], ...]:
	"""The numbers kept in the table of the sensors (devices.json), sorted by name."""
	c, edits = snapshot.config, editsOf(snapshot)
	values = {
		"fw": c.raw[0],
		"hw": c.hwCfg & 15,
		"adv": c.raw[5],
		"factor": c.measureFactor,
		"averaging": c.averaging,
		"tx": c.txPower,
		"flags2": c.flg2,
		"tempOffset": int(round(edits.tempOffset * 100)),
		"humOffset": int(round(edits.humOffset * 100)),
		"readAt": int(now),
	}
	return tuple(sorted(values.items()))


def offsetsText(info) -> str:
	"""The offsets that were read, for the list of sensors; empty when the sensor was not read."""
	values = dict(info)
	if "tempOffset" not in values or "humOffset" not in values:
		return ""
	# Translators: The offsets of temperature (degrees) and humidity (percent) that were read from a sensor.
	return _("Temperature {temperature}, humidity {humidity}").format(
		temperature="%+.2f" % (values["tempOffset"] / 100.0), humidity="%+.2f" % (values["humOffset"] / 100.0)
	)

``n
## File: advdialog.py
`py
"""The advanced settings of one sensor: a form with the values that were read from the sensor.

The clock is first, then the values in the order in which they are likely to be changed, the most often first. "Write to the sensor" writes what
was changed: the old settings are saved to a file first and the new ones are read back. "Set the clock" sets the clock
of the sensor. The button that resets the sensor does not work yet.

Next to each offset there is a button that suggests a value from the readings of the sensors that stood side by side
(three or more, each with its settings read once). Without them the two buttons are hidden and disabled.
"""

import os
import time

import addonHandler
import gui
import wx
from gui import guiHelper, nvdaControls

from . import advanced, calibration, devicecfg, hwdialog
from .alertsdialogs import _addSpin

addonHandler.initTranslation()

# The periods of the readings that are compared, in hours: the first one that has enough comparisons is used.
_PERIODS = (24, 72, 168)
# The settings before each write, in the data folder.
_BACKUP_FILE = "config-backups.txt"
# How many of the newest records of the memory are read.
_RECORDS = 50


def _readOnly(dialog, helper, label, size=None):
	return helper.addLabeledControl(label, wx.TextCtrl, style=wx.TE_READONLY, size=dialog.FromDIP(size or (260, -1)))


def _seconds(value: float) -> str:
	# Translators: A time in seconds. {seconds} is a number.
	return _("{seconds} s").format(seconds=devicecfg._seconds(value))


class SensorAdvancedDialog(hwdialog.ReadingDialog):
	"""Reads one sensor and shows its settings in a form. self.info holds the numbers to keep in the table of the
	sensors once a reading has worked."""

	def __init__(self, parent, name, address, plugin=None, devices=()):
		# Translators: Title of the window with the advanced settings of a sensor. {name} is its name.
		super().__init__(parent, _("Advanced settings: {name}").format(name=name), address, plugin)
		self._name = name
		self._wanted = None
		self._devices = list(devices)
		self._snapshot = None
		self._txRaw = []
		self.info = ()
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# The letters A and C are not used as mnemonics: in the Settings dialog of NVDA they belong to its Apply
		# button and its list of categories.
		# Translators: Label of the field that shows what the window is doing and the values that were read.
		self.statusEdit = sHelper.addLabeledControl(
			_("&Status and raw values:"), wx.TextCtrl, style=wx.TE_MULTILINE | wx.TE_READONLY,
			size=self.FromDIP((620, 130)),
		)
		# The clock comes first: it drifts, so it is the value that is looked at most often.
		# Translators: Label of a read-only field in the advanced settings of a sensor: how far its clock is from this computer.
		self.clockEdit = _readOnly(self, sHelper, _("Clock of the sensor compared with this computer:"), (360, -1))
		# Translators: Label of a button that would set the clock of the sensor to the time of this computer.
		self.clockButton = sHelper.addItem(wx.Button(self, label=_("Set the c&lock to the time of this computer")))
		self.clockButton.Bind(wx.EVT_BUTTON, self.onSetClock)
		self.clockCorrectionEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: how many seconds a day are added
			# to its clock (negative: the clock is slowed down).
			_("Cloc&k correction, seconds per day:"), min=-170.0, max=170.0, initial=0.0, inc=0.1,
		)
		self.clockCorrectionEdit.SetDigits(2)
		# Translators: Label of a button that suggests the clock correction from how far the clock went wrong.
		self.suggestClockButton = sHelper.addItem(wx.Button(self, label=_("Suggest the clock correction...")))
		self.suggestClockButton.Bind(wx.EVT_BUTTON, self.onSuggestClock)
		# The other controls are in the order in which they are likely to be changed, the most often first.
		self.advertisingEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: the time between two advertisements.
			_("Ad&vertising interval (ms):"),
			min=advanced.MIN_ADVERTISING_MS, max=advanced.MAX_ADVERTISING_MS, initial=5000.0, inc=advanced.ADVERTISING_STEP,
		)
		self.advertisingEdit.SetDigits(1)
		self.factorEdit = sHelper.addLabeledControl(
			# Translators: Label of a number field in the advanced settings of a sensor: how many advertising intervals
			# make the time between two measurements.
			_("&Measure interval factor (advertising intervals, 2 to 25):"),
			nvdaControls.SelectOnFocusSpinCtrl, min=advanced.MIN_FACTOR, max=advanced.MAX_FACTOR, initial=5,
		)
		# Translators: Label of a read-only field in the advanced settings: the time between two measurements.
		self.measureEdit = _readOnly(self, sHelper, _("Measure interval (calculated):"))
		self.averagingEdit = sHelper.addLabeledControl(
			# Translators: Label of a number field in the advanced settings of a sensor: how many measurements make one
			# record of its memory; zero means that nothing is recorded.
			_("Memory &recording: measurements per record (0 for none):"),
			nvdaControls.SelectOnFocusSpinCtrl, min=0, max=255, initial=0,
		)
		# Translators: Label of a read-only field in the advanced settings: the time between two records of the memory.
		self.recordEdit = _readOnly(self, sHelper, _("Time between two records (calculated):"))
		self.tempOffsetEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: a correction of the temperature.
			_("&Temperature offset (degrees):"), min=-10.0, max=10.0, initial=0.0, inc=0.05,
		)
		self.tempOffsetEdit.SetDigits(2)
		# Translators: Label of a button that suggests the temperature offset from the readings of the sensors.
		self.suggestTempButton = sHelper.addItem(wx.Button(self, label=_("S&uggest the temperature offset...")))
		self.suggestTempButton.Bind(wx.EVT_BUTTON, self.onSuggestTemperature)
		self.humOffsetEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: a correction of the humidity.
			_("&Humidity offset (percent):"), min=-20.0, max=20.0, initial=0.0, inc=0.1,
		)
		self.humOffsetEdit.SetDigits(2)
		# Translators: Label of a button that suggests the humidity offset from the readings of the sensors.
		self.suggestHumButton = sHelper.addItem(wx.Button(self, label=_("Suggest the humidit&y offset...")))
		self.suggestHumButton.Bind(wx.EVT_BUTTON, self.onSuggestHumidity)
		# Translators: Label of a check box in the advanced settings of a sensor: its screen is switched off.
		self.screenOffCheck = sHelper.addItem(wx.CheckBox(self, label=_("Screen o&ff")))
		# Translators: Label of a choice in the advanced settings of a sensor: the power of its radio.
		self.txChoice = sHelper.addLabeledControl(_("Transmit &power:"), wx.Choice, choices=[])
		# Translators: Label of a check box in the advanced settings of a sensor: Bluetooth 5 physical layers.
		self.bt5Check = sHelper.addItem(wx.CheckBox(self, label=_("&BT5.0 PHY")))
		# Translators: Label of a text field in the advanced settings of a sensor: its name (up to 11 characters).
		self.nameEdit = sHelper.addLabeledControl(_("&Name (up to 11 characters):"), wx.TextCtrl)
		self.nameEdit.SetMaxLength(advanced.MAX_NAME)
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button that shows what would be changed and the bytes that would be sent.
		self.previewButton = bHelper.addButton(self, label=_("Pr&eview the changes"))
		self.previewButton.Bind(wx.EVT_BUTTON, self.onPreview)
		# Translators: Label of a button that would write the changes to the sensor.
		self.writeButton = bHelper.addButton(self, label=_("&Write to the sensor"))
		self.writeButton.Bind(wx.EVT_BUTTON, self.onWrite)
		# Translators: Label of a button that would reset the sensor to the settings of the firmware.
		self.resetButton = bHelper.addButton(self, label=_("Reset to f&irmware defaults"))
		self.resetButton.Bind(wx.EVT_BUTTON, self.onReset)
		bHelper2 = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button that reads the sensor again.
		self.readButton = bHelper2.addButton(self, label=_("Read a&gain"))
		self.readButton.Bind(wx.EVT_BUTTON, self.onRead)
		# Translators: Label of a button that reads the newest records of the memory of the sensor.
		self.recordsButton = bHelper2.addButton(self, label=_("Read memory recor&ds"))
		self.recordsButton.Bind(wx.EVT_BUTTON, self.onRecords)
		# Translators: Label of a button that closes the window.
		self.closeButton = bHelper2.addButton(self, id=wx.ID_CLOSE, label=_("Cl&ose"))
		self.closeButton.Bind(wx.EVT_BUTTON, self.onClose)
		self.SetEscapeId(wx.ID_CLOSE)
		self._controls = [
			self.advertisingEdit, self.factorEdit, self.averagingEdit, self.tempOffsetEdit, self.humOffsetEdit,
			self.suggestTempButton, self.suggestHumButton, self.screenOffCheck, self.txChoice, self.bt5Check,
			self.nameEdit, self.clockButton, self.clockCorrectionEdit, self.suggestClockButton, self.previewButton, self.writeButton, self.resetButton, self.recordsButton,
		]
		for edit in (self.advertisingEdit, self.factorEdit, self.averagingEdit):
			edit.Bind(wx.EVT_SPINCTRL, self.onCalculated)
			edit.Bind(wx.EVT_TEXT, self.onCalculated)
		mainSizer.Add(sHelper.sizer, 1, wx.EXPAND | wx.ALL, 8)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self._enable(False)
		self._showSuggestions(False)
		self.statusEdit.SetFocus()
		self._start()

	# Reading ----------------------------------------------------------------------------

	def _enable(self, flag: bool) -> None:
		for control in self._controls:
			control.Enable(flag)
		if flag and self._snapshot is not None and self._snapshot.clockDelta is None:
			self.clockCorrectionEdit.Enable(False)
			self.suggestClockButton.Enable(False)

	def _show(self, text: str) -> None:
		self.statusEdit.SetValue(text)
		self.statusEdit.SetInsertionPoint(0)

	def setStatus(self, text: str) -> None:
		self._enable(False)
		self.statusEdit.SetValue(text)

	def showError(self, text: str) -> None:
		self._show(text)
		if self._written:  # what the sensor holds is not known any more
			self._snapshot = None
		if self._snapshot is not None:  # an earlier reading is still in the form
			self._enable(True)
			self._updateSuggestions()
		self.statusEdit.SetFocus()

	def showResult(self, result) -> None:
		if self._records:
			offset = time.localtime().tm_gmtoff or 0
			self._show("\n".join(devicecfg.describeRecords(result.records, result.replies, time.time(), offset, self._records)))
			if self._snapshot is not None:
				self._enable(True)
				self._updateSuggestions()
			self.statusEdit.SetFocus()
			return
		snapshot = advanced.snapshotFrom(result.replies)
		codes = [devicecfg.READ_BACK.get(command[0], command[0]) for command in result.written]
		if codes and (snapshot is None or any(code not in result.replies for code in codes)):
			# Translators: Shown when a value was sent to a sensor but could not be read back.
			text = _("The value was sent but could not be read back. Read again to see what the sensor holds.")
			self._snapshot = None
			self.showError(text)
			return text
		now = result.clockAt or time.time()
		offset = time.localtime().tm_gmtoff or 0
		if codes == [devicecfg.CMD_TIME]:
			return self._showClockSet(snapshot, result, now, offset)
		if snapshot is None:
			# Translators: Shown when a sensor answered but did not send its configuration.
			self.showError(_("The sensor did not send its configuration. Read again."))
			return
		self._snapshot = snapshot
		self.info = advanced.makeInfo(snapshot, time.time())
		self._fill(snapshot, now)
		lines = devicecfg.describeReplies(result.replies, now, offset, result.others)
		spoken = None
		if codes:
			wrong = advanced.changeLines(snapshot, self._wanted) if self._wanted is not None else []
			if self._wanted is None:
				# Translators: Shown after the sensor was reset to the defaults of the firmware.
				spoken = _("Reset done. The sensor now holds these values:")
				lines[0:0] = [spoken, ""]
			elif wrong:
				# Translators: Shown after a write; a list follows. Each line has what the sensor holds, then what was wanted.
				spoken = _("The sensor did not take these values (what it holds, then what was wanted):")
				lines[0:0] = [spoken] + wrong + [""]
			else:
				# Translators: Shown after a write.
				spoken = _("Written and checked")
				lines[0:0] = [spoken, ""]
		self._show("\n".join(lines))
		self._enable(True)
		self._updateSuggestions()
		(self.statusEdit if codes else self.clockEdit).SetFocus()
		return spoken

	def _showClockSet(self, snapshot, result, now, offset) -> str:
		"""Only the clock was written: the other fields keep what the person has in them."""
		after = advanced.clockDifference(result.replies, now, offset)
		if snapshot is not None and self._snapshot is not None:
			self._snapshot = self._snapshot._replace(clock=snapshot.clock, clockSetAt=snapshot.clockSetAt)
			self._readAt = now
			self._clockText(self._snapshot, now)
		# Translators: A clock of a sensor that was not set.
		before = _("not set") if self._clockBefore is None else "%+d s" % self._clockBefore
		# Translators: Shown after the clock of a sensor was set. {after} and {before} are how far its clock is from
		# this computer now and was before, for example "+0 s".
		spoken = _("Clock set. Difference now {after}, before {before}").format(
			after=_("not set") if after is None else "%+d s" % after, before=before)
		self._show(spoken + "\n\n" + "\n".join(devicecfg.describeReplies(result.replies, now, offset, result.others)))
		self._enable(True)
		self._updateSuggestions()
		self.statusEdit.SetFocus()
		return spoken

	def _fill(self, snapshot, now=None) -> None:
		values = advanced.editsOf(snapshot)
		self.advertisingEdit.SetRange(
			min(advanced.MIN_ADVERTISING_MS, values.advertisingMs), max(advanced.MAX_ADVERTISING_MS, values.advertisingMs)
		)
		self.advertisingEdit.SetValue(values.advertisingMs)
		self.factorEdit.SetValue(values.measureFactor)
		self.averagingEdit.SetValue(values.averaging)
		self.tempOffsetEdit.SetValue(values.tempOffset)
		self.humOffsetEdit.SetValue(values.humOffset)
		self.screenOffCheck.SetValue(values.screenOff)
		choices = advanced.txChoices(values.txPower)
		self._txRaw = [code for code, text in choices]
		self.txChoice.Set([text for code, text in choices])
		self.txChoice.SetSelection(self._txRaw.index(values.txPower))
		self.bt5Check.SetValue(values.bt5phy)
		self.nameEdit.SetValue(values.name)
		self._clockText(snapshot, now)
		self.clockCorrectionEdit.SetValue(values.clockCorrection)
		self._readAt = now or time.time()
		self.onCalculated(None)

	def _clockText(self, snapshot, now=None) -> None:
		if snapshot.clock is None:
			# Translators: Shown in the advanced settings when the clock of the sensor was never set.
			self.clockEdit.SetValue(_("not set"))
			return
		seconds = int(round(snapshot.clock - (now or time.time()) - (time.localtime().tm_gmtoff or 0)))
		# Translators: Shown in the advanced settings: the clock of the sensor is this many seconds ahead of (positive)
		# or behind (negative) the clock of this computer. {seconds} is a number with its sign.
		self.clockEdit.SetValue(_("{seconds} s").format(seconds="%+d" % seconds))

	def onCalculated(self, evt):
		factor, advertising = self.factorEdit.GetValue(), float(self.advertisingEdit.GetValue())
		measure = advertising * factor / 1000.0
		self.measureEdit.SetValue(_seconds(measure))
		averaging = self.averagingEdit.GetValue()
		if averaging:
			# Translators: The time between two records of the memory of a sensor, in minutes. {minutes} is a number.
			self.recordEdit.SetValue(_("{minutes} minutes").format(minutes="%.1f" % (measure * averaging / 60.0)))
		else:
			# Translators: Shown when the memory of a sensor records nothing.
			self.recordEdit.SetValue(_("no recording"))
		if evt is not None:
			evt.Skip()

	def edits(self) -> advanced.Edits:
		"""The values as they are now in the form."""
		return advanced.Edits(
			advertisingMs=float(self.advertisingEdit.GetValue()),
			measureFactor=int(self.factorEdit.GetValue()),
			averaging=int(self.averagingEdit.GetValue()),
			tempOffset=round(float(self.tempOffsetEdit.GetValue()), 2),
			humOffset=round(float(self.humOffsetEdit.GetValue()), 2),
			screenOff=bool(self.screenOffCheck.GetValue()),
			txPower=self._txRaw[self.txChoice.GetSelection()],
			bt5phy=bool(self.bt5Check.GetValue()),
			name=self.nameEdit.GetValue(),
			clockCorrection=round(float(self.clockCorrectionEdit.GetValue()), 2),
		)

	# Suggested offsets ------------------------------------------------------------------

	def _eligible(self):
		"""The sensors that can be compared: this one (it was just read) and those whose settings were read before."""
		return [
			device for device in self._devices
			if device.address == self._address or device.infoValue("tempOffset") is not None
		]

	def _showSuggestions(self, flag: bool) -> None:
		"""Both buttons are shown and enabled together, or hidden and disabled together."""
		for button in (self.suggestTempButton, self.suggestHumButton):
			button.Show(flag)
			button.Enable(flag)
		self.Layout()

	def _updateSuggestions(self) -> None:
		eligible = self._eligible()
		self._showSuggestions(len(eligible) >= calibration.MIN_SENSORS and self._snapshot is not None)

	def _compare(self):
		"""(the result, the period in hours): the first period in which enough comparisons were found."""
		store = self._plugin.store.sensors() if self._plugin is not None else {}
		result, hours = None, _PERIODS[0]
		for hours in _PERIODS:
			start = time.time() - hours * 3600
			series = {}
			for device in self._eligible():
				sensor = store.get(device.address)
				if sensor is not None:
					readings = sensor.between(start, None)
					if len(readings):
						series[device.address] = readings
			result = calibration.compare(series)
			if not result.problem:
				break
		return result, hours

	def _suggest(self, humidity: bool) -> None:
		if self._snapshot is None:
			return
		result, hours = self._compare()
		current = advanced.editsOf(self._snapshot)
		text, new = calibration.suggest(result, self._address, humidity, current.humOffset if humidity else current.tempOffset, hours)
		# Translators: Title of the message that suggests an offset of a sensor.
		title = _("Suggested humidity offset") if humidity else _("Suggested temperature offset")
		edit = self.humOffsetEdit if humidity else self.tempOffsetEdit
		if new is None:
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
		elif gui.messageBox(text, title, wx.YES_NO | wx.ICON_QUESTION, self) == wx.YES:
			edit.SetValue(new)
		edit.SetFocus()

	def onSuggestTemperature(self, evt):
		self._suggest(False)

	def onSuggestHumidity(self, evt):
		self._suggest(True)

	# Buttons ----------------------------------------------------------------------------

	def onPreview(self, evt):
		if self._snapshot is None:
			return
		try:
			lines = advanced.previewLines(self._snapshot, self.edits())
		except ValueError as e:
			lines = [str(e)]
		# Translators: Title of the message that shows what would be changed in a sensor.
		gui.messageBox("\n".join(lines), _("Preview the changes"), wx.OK | wx.ICON_INFORMATION, self)

	def onWrite(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the messages about writing to a sensor.
		title = _("Write to the sensor")
		shown, edits = self._snapshot, self.edits()
		if not shown.writable or shown.sensor is None or self._plugin is None:
			# Translators: Why nothing can be written to a sensor.
			text = _("This sensor cannot be written: its firmware or its settings are not those that were checked.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		wanted = advanced.normalized(edits)
		if not wanted.name:
			wanted = wanted._replace(name=shown.name)
		try:
			commands = advanced.writeCommands(shown, wanted)
		except ValueError as e:
			gui.messageBox(str(e), title, wx.OK | wx.ICON_ERROR, self)
			return
		if not commands:
			# Translators: Message when the write button is used and nothing was changed.
			gui.messageBox(_("Nothing was changed."), title, wx.OK | wx.ICON_INFORMATION, self)
			return
		# Translators: Question before a write; {name} is the sensor. The list of changes follows.
		text = _("Write these changes to {name}?").format(name=self._name)
		text += "\n\n" + "\n".join(advanced.changeLines(shown, wanted))
		old = advanced.editsOf(shown)
		if wanted.name != old.name or wanted.bt5phy != old.bt5phy:
			# Translators: Part of the question before a write.
			text += "\n\n" + _("The sensor restarts after this. Check its clock afterwards.")
		if gui.messageBox(text, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self) != wx.YES:
			return
		self._wanted = wanted
		setClock = any(command[0] == devicecfg.CMD_TADJUST for command in commands)
		path = os.path.join(self._plugin.store.folder, _BACKUP_FILE)
		address, name = self._address, self._name

		def plan(replies):
			"""Runs in the thread of the connection: no window may be touched here."""
			advanced.checkFresh(shown, commands, replies)
			try:
				advanced.appendBackup(path, address, name, replies, commands)
			except OSError as e:
				# Translators: Why a value was not written to a sensor. {detail} is the technical reason.
				raise devicecfg.WriteRefused(
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			if setClock:  # the drift is measured from here with the new correction
				now = time.time()
				return commands + [advanced.clockCommand(now, time.localtime().tm_gmtoff or 0)]
			return commands

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onSetClock(self, evt):
		if self._snapshot is None:
			return
		self._clockBefore = None

		def plan(replies):
			"""Runs in the thread of the connection, so the time is that of the moment of sending."""
			offset = time.localtime().tm_gmtoff or 0
			now = time.time()
			self._clockBefore = advanced.clockDifference(replies, now, offset)
			return [advanced.clockCommand(now, offset)]

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onSuggestClock(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the message that suggests the clock correction.
		title = _("Suggested clock correction")
		new = advanced.suggestCorrection(self._snapshot, self._readAt, time.localtime().tm_gmtoff or 0)
		if new is None:
			# Translators: Message when no clock correction can be suggested yet.
			text = _(
				"Set the clock, wait at least 12 hours (a few days is more exact), read the sensor again, then ask again."
			)
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
		else:
			# Translators: Question of the suggestion of the clock correction. {now} and {new} are seconds per day.
			text = _("Change the clock correction from {now} to {new} seconds per day?").format(
				now="%+.2f" % advanced.editsOf(self._snapshot).clockCorrection, new="%+.2f" % new)
			if gui.messageBox(text, title, wx.YES_NO | wx.ICON_QUESTION, self) == wx.YES:
				self.clockCorrectionEdit.SetValue(new)
		self.clockCorrectionEdit.SetFocus()

	def onReset(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the messages about resetting a sensor.
		title = _("Reset to firmware defaults")
		if not self._snapshot.writable or self._plugin is None:
			# Translators: Why nothing can be written to a sensor.
			text = _("This sensor cannot be written: its firmware or its settings are not those that were checked.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		# Translators: Question before a sensor is reset. {name} is the sensor.
		text = _(
			"Reset {name} to the defaults of its firmware? The device configuration (intervals, memory recording, "
			"transmit power, screen and the other options) and the offsets of the temperature and the humidity go back "
			"to their defaults. Its name, its clock, the clock correction and the records of its memory stay. The old "
			"settings are saved to a file first."
		).format(name=self._name)
		if gui.messageBox(text, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING, self) != wx.YES:
			return
		self._wanted = None
		commands = [bytes([devicecfg.CMD_CFG_DEFAULT]), bytes([devicecfg.CMD_SENSOR_DEFAULT])]
		path = os.path.join(self._plugin.store.folder, _BACKUP_FILE)
		address, name = self._address, self._name

		def plan(replies):
			"""Runs in the thread of the connection: no window may be touched here."""
			try:
				advanced.appendBackup(path, address, name, replies, commands)
			except OSError as e:
				# Translators: Why a value was not written to a sensor. {detail} is the technical reason.
				raise devicecfg.WriteRefused(
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			return commands

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onRead(self, evt):
		self._start()

	def onRecords(self, evt):
		self._start(_RECORDS)

	def onClose(self, evt):
		self.EndModal(wx.ID_CLOSE)

``n
## File: alerts.py
`py
"""Alerts: the settings, the rules that decide when an alert is due, and the texts of the messages.

Pure Python apart from the translation hook: no NVDA and no wx modules, so everything here can be tested
anywhere. The times that the engine gets are seconds of a monotonic clock, given by the caller.

An alert is due when a value has been beyond a limit for the hold time. After that the same alert is not
repeated for the quiet time (cooldown), also when the value moves back and forth around the limit. The value is
"back to normal" only when it is a margin inside the limit, so a value that stays near a limit does not make
a new alert every few seconds.
"""

import threading
from typing import Dict, List, NamedTuple, Optional, Tuple

import addonHandler

from . import formatter
from .devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits

addonHandler.initTranslation()

CONDITIONS = ("tempHigh", "tempLow", "humHigh", "humLow")
# The events that can have a sound file of their own.
SOUND_EVENTS = ("tempHigh", "tempLow", "humHigh", "humLow", "normal", "silent")
MIN_TEMPERATURE, MAX_TEMPERATURE = -40.0, 100.0
DEFAULT_VALUES = Limits(30.0, 18.0, 70.0, 30.0)

_LIMIT_KEYS = (
	("tempHigh", "alertTempHigh"),
	("tempLow", "alertTempLow"),
	("humHigh", "alertHumHigh"),
	("humLow", "alertHumLow"),
)


def _soundKey(event: str) -> str:
	return "alertSound" + event[0].upper() + event[1:]


CONFIG_SPEC = {
	"alertsEnabled": "boolean(default=False)",
	"alertTempHighOn": "boolean(default=False)",
	"alertTempHigh": "float(default=30.0, min=-40.0, max=100.0)",
	"alertTempLowOn": "boolean(default=False)",
	"alertTempLow": "float(default=18.0, min=-40.0, max=100.0)",
	"alertHumHighOn": "boolean(default=False)",
	"alertHumHigh": "float(default=70.0, min=0.0, max=100.0)",
	"alertHumLowOn": "boolean(default=False)",
	"alertHumLow": "float(default=30.0, min=0.0, max=100.0)",
	"alertSilentOn": "boolean(default=False)",
	"alertSilentMinutes": "integer(default=15, min=1, max=1440)",
	"alertNotifyNormal": "boolean(default=False)",
	"alertSpeak": "boolean(default=True)",
	"alertBeep": "boolean(default=True)",
	"alertPlaySounds": "boolean(default=False)",
	"alertHoldSeconds": "integer(default=60, min=0, max=3600)",
	"alertTempMargin": "float(default=0.5, min=0.0, max=20.0)",
	"alertHumMargin": "float(default=3.0, min=0.0, max=50.0)",
	"alertCooldownMinutes": "integer(default=30, min=0, max=1440)",
	"alertReminderMinutes": "integer(default=0, min=0, max=1440)",
}
# The sound file of each event: the name of a file in the sounds folder, or empty (a double beep).
CONFIG_SPEC.update({_soundKey(event): "string(default='')" for event in SOUND_EVENTS})


# Units ---------------------------------------------------------------------------------------

def toDisplay(celsius: float, fahrenheit: bool) -> float:
	return celsius * 9 / 5 + 32 if fahrenheit else celsius


def fromDisplay(value: float, fahrenheit: bool) -> float:
	"""A temperature typed in the display unit, in degrees Celsius with two decimals."""
	return round((value - 32) * 5 / 9 if fahrenheit else value, 2)


def deltaToDisplay(celsius: float, fahrenheit: bool) -> float:
	return celsius * 9 / 5 if fahrenheit else celsius


def deltaFromDisplay(value: float, fahrenheit: bool) -> float:
	return round(value * 5 / 9 if fahrenheit else value, 2)


# Settings ------------------------------------------------------------------------------------

class AlertSettings(NamedTuple):
	enabled: bool = False
	limits: Limits = Limits()  # the default limits that are on
	values: Limits = DEFAULT_VALUES  # the numbers of all four limits, also of those that are off (remembered)
	silentOn: bool = False
	silentMinutes: int = 15
	notifyNormal: bool = False
	speak: bool = True
	beep: bool = True
	sounds: bool = False
	holdSeconds: int = 60
	tempMargin: float = 0.5  # degrees Celsius
	humMargin: float = 3.0  # percent
	cooldownMinutes: int = 30
	reminderMinutes: int = 0  # 0: never
	soundFiles: Tuple[Tuple[str, str], ...] = ()  # (event, file) of the events that have a file

	def soundFile(self, event: str) -> str:
		return dict(self.soundFiles).get(event, "")


def loadSettings(section) -> AlertSettings:
	"""The settings from the configuration section (anything that supports section["key"])."""
	on = {name: bool(section[prefix + "On"]) for name, prefix in _LIMIT_KEYS}
	numbers = {name: float(section[prefix]) for name, prefix in _LIMIT_KEYS}
	return AlertSettings(
		enabled=bool(section["alertsEnabled"]),
		limits=Limits(**{name: numbers[name] if on[name] else None for name in numbers}),
		values=Limits(**numbers),
		silentOn=bool(section["alertSilentOn"]),
		silentMinutes=int(section["alertSilentMinutes"]),
		notifyNormal=bool(section["alertNotifyNormal"]),
		speak=bool(section["alertSpeak"]),
		beep=bool(section["alertBeep"]),
		sounds=bool(section["alertPlaySounds"]),
		holdSeconds=int(section["alertHoldSeconds"]),
		tempMargin=float(section["alertTempMargin"]),
		humMargin=float(section["alertHumMargin"]),
		cooldownMinutes=int(section["alertCooldownMinutes"]),
		reminderMinutes=int(section["alertReminderMinutes"]),
		soundFiles=tuple((event, section[_soundKey(event)]) for event in SOUND_EVENTS if section[_soundKey(event)]),
	)


def saveSettings(section, settings: AlertSettings) -> None:
	section["alertsEnabled"] = settings.enabled
	for name, prefix in _LIMIT_KEYS:
		section[prefix + "On"] = getattr(settings.limits, name) is not None
		section[prefix] = float(getattr(settings.values, name))
	section["alertSilentOn"] = settings.silentOn
	section["alertSilentMinutes"] = settings.silentMinutes
	section["alertNotifyNormal"] = settings.notifyNormal
	section["alertSpeak"] = settings.speak
	section["alertBeep"] = settings.beep
	section["alertPlaySounds"] = settings.sounds
	section["alertHoldSeconds"] = settings.holdSeconds
	section["alertTempMargin"] = float(settings.tempMargin)
	section["alertHumMargin"] = float(settings.humMargin)
	section["alertCooldownMinutes"] = settings.cooldownMinutes
	section["alertReminderMinutes"] = settings.reminderMinutes
	files = dict(settings.soundFiles)
	for event in SOUND_EVENTS:
		section[_soundKey(event)] = files.get(event, "")


def limitsOf(device: Device, settings: AlertSettings) -> Limits:
	"""The limits that count for a sensor: the default ones, its own, or none."""
	if device.alertMode == MODE_OFF:
		return Limits()
	if device.alertMode == MODE_OWN:
		return device.limits
	return settings.limits


def isOutside(temperature: float, humidity: float, limits: Limits) -> bool:
	"""Whether a reading is beyond one of the limits."""
	return bool(
		(limits.tempHigh is not None and temperature > limits.tempHigh)
		or (limits.tempLow is not None and temperature < limits.tempLow)
		or (limits.humHigh is not None and humidity > limits.humHigh)
		or (limits.humLow is not None and humidity < limits.humLow)
	)


# The rules -----------------------------------------------------------------------------------

class Event(NamedTuple):
	"""Something to tell the user. kind: "alert", "reminder" or "normal"."""

	address: str
	condition: str  # one of CONDITIONS, or "silent"
	kind: str
	value: Optional[float] = None  # Celsius or percent; for "silent" the seconds without a reading

	@property
	def soundKey(self) -> str:
		return "normal" if self.kind == "normal" else self.condition


_OK, _PENDING, _ACTIVE = 0, 1, 2


class _State:
	__slots__ = ("phase", "since", "lastNotice", "announced")

	def __init__(self):
		self.phase = _OK
		self.since = 0.0
		self.lastNotice = 0.0
		self.announced = False


class AlertEngine:
	"""Decides when an alert is due. It is used by the scanner thread and by the timer thread of the silent
	sensors, so every method takes the lock."""

	def __init__(self):
		self._lock = threading.Lock()
		self._states: Dict[Tuple[str, str], _State] = {}
		self._fired: Dict[Tuple[str, str], float] = {}  # when an alert was last announced
		self._heard: Dict[str, float] = {}
		self._silent: Dict[str, bool] = {}  # address -> whether the alert for it was announced
		self._startedAt: Optional[float] = None

	def reset(self, now: float) -> None:
		"""Forget everything: scanning started, or the settings changed. A silent sensor is counted from now."""
		with self._lock:
			self._states.clear()
			self._fired.clear()
			self._heard.clear()
			self._silent.clear()
			self._startedAt = now

	def forget(self, address: str) -> None:
		with self._lock:
			self._forget(address)

	def keep(self, addresses) -> None:
		"""Forget the sensors that are not in the collection."""
		wanted = set(addresses)
		with self._lock:
			known = {key[0] for key in self._states} | {key[0] for key in self._fired} | set(self._heard) | set(self._silent)
			for address in known - wanted:
				self._forget(address)

	def _forget(self, address: str) -> None:
		for table in (self._states, self._fired):
			for key in [key for key in table if key[0] == address]:
				del table[key]
		self._heard.pop(address, None)
		self._silent.pop(address, None)

	def evaluate(
		self, address: str, now: float, temperature: float, humidity: float, limits: Limits, settings: AlertSettings
	) -> List[Event]:
		"""A value was heard from a sensor: the events that are due."""
		events: List[Event] = []
		with self._lock:
			self._heard[address] = now
			announced = self._silent.pop(address, None)
			if announced and settings.notifyNormal:
				events.append(Event(address, "silent", "normal"))
			for condition, value in (
				("tempHigh", temperature), ("tempLow", temperature), ("humHigh", humidity), ("humLow", humidity),
			):
				event = self._step(address, condition, now, value, getattr(limits, condition), settings)
				if event is not None:
					events.append(event)
		return events

	def _step(self, address, condition, now, value, limit, settings) -> Optional[Event]:
		key = (address, condition)
		if limit is None:
			self._states.pop(key, None)
			return None
		high = condition.endswith("High")
		margin = settings.tempMargin if condition.startswith("temp") else settings.humMargin
		violated = value > limit if high else value < limit
		back = value <= limit - margin if high else value >= limit + margin
		state = self._states.get(key)
		if state is None:
			state = self._states[key] = _State()
		if state.phase == _OK:
			if not violated:
				return None
			state.phase, state.since = _PENDING, now
		if state.phase == _PENDING:
			if not violated:
				state.phase = _OK
				return None
			if now - state.since < settings.holdSeconds:
				return None
			state.phase = _ACTIVE
			last = self._fired.get(key)
			if last is not None and now - last < settings.cooldownMinutes * 60:
				state.announced, state.lastNotice = False, last
				return None
			self._fired[key] = now
			state.announced, state.lastNotice = True, now
			return Event(address, condition, "alert", value)
		if back:
			state.phase = _OK
			if state.announced and settings.notifyNormal:
				return Event(address, condition, "normal", value)
			return None
		if (
			violated and state.announced and settings.reminderMinutes
			and now - state.lastNotice >= settings.reminderMinutes * 60
		):
			state.lastNotice = now
			return Event(address, condition, "reminder", value)
		return None

	def checkSilent(self, now: float, addresses, settings: AlertSettings) -> List[Event]:
		"""The sensors that have not been heard for the silent time, if they were not reported already."""
		events: List[Event] = []
		limit = settings.silentMinutes * 60
		with self._lock:
			for address in addresses:
				if address in self._silent:
					continue
				reference = self._heard.get(address, self._startedAt)
				if reference is None or now - reference < limit:
					continue
				key = (address, "silent")
				last = self._fired.get(key)
				if last is not None and now - last < settings.cooldownMinutes * 60:
					self._silent[address] = False
					continue
				self._fired[key] = now
				self._silent[address] = True
				events.append(Event(address, "silent", "alert", now - reference))
		return events


# Texts ---------------------------------------------------------------------------------------

def alertMessage(event: Event, name: str, fahrenheit: bool, temperatureDecimals: int, humidityDecimals: int) -> str:
	"""The spoken message of an event. name is the name of the sensor."""
	unit = "F" if fahrenheit else "C"
	value = event.value
	if event.condition == "silent":
		if event.kind == "normal":
			# Translators: Spoken when a sensor that was silent is heard again. {name} is the name of the sensor.
			return _("{name}: heard again").format(name=name)
		minutes = max(1, int(round((value or 0) / 60)))
		# Translators: Spoken alert when no reading of a sensor was heard for some time. {name} is the name of the
		# sensor and {count} the number of minutes.
		return ngettext(
			"{name}: no reading for {count} minute", "{name}: no reading for {count} minutes", minutes
		).format(name=name, count=minutes)
	if event.condition.startswith("temp"):
		text = formatter.formatNumber(toDisplay(value, fahrenheit), temperatureDecimals)
		if event.kind == "normal":
			# Translators: Spoken when the temperature is back to normal. {name} is the name of the sensor, {value}
			# the temperature and {unit} C or F.
			return _("{name}: temperature back to normal, {value} degrees {unit}").format(name=name, value=text, unit=unit)
		if event.condition == "tempHigh":
			# Translators: Spoken alert. {name} is the name of the sensor, {value} the temperature and {unit} C or F.
			return _("{name}: temperature high, {value} degrees {unit}").format(name=name, value=text, unit=unit)
		# Translators: Spoken alert. {name} is the name of the sensor, {value} the temperature and {unit} C or F.
		return _("{name}: temperature low, {value} degrees {unit}").format(name=name, value=text, unit=unit)
	text = formatter.formatNumber(value, humidityDecimals)
	if event.kind == "normal":
		# Translators: Spoken when the humidity is back to normal. {name} is the name of the sensor and {value} the
		# relative humidity in percent.
		return _("{name}: humidity back to normal, {value}%").format(name=name, value=text)
	if event.condition == "humHigh":
		# Translators: Spoken alert. {name} is the name of the sensor and {value} the relative humidity in percent.
		return _("{name}: humidity high, {value}%").format(name=name, value=text)
	# Translators: Spoken alert. {name} is the name of the sensor and {value} the relative humidity in percent.
	return _("{name}: humidity low, {value}%").format(name=name, value=text)


def soundEventLabels() -> List[Tuple[str, str]]:
	"""(event, name) of the events that can have a sound file."""
	return [
		# Translators: Name of an alert event in the list of sounds.
		("tempHigh", _("Temperature high")),
		# Translators: Name of an alert event in the list of sounds.
		("tempLow", _("Temperature low")),
		# Translators: Name of an alert event in the list of sounds.
		("humHigh", _("Humidity high")),
		# Translators: Name of an alert event in the list of sounds.
		("humLow", _("Humidity low")),
		# Translators: Name of an alert event in the list of sounds: a value is back inside its limits.
		("normal", _("Back to normal")),
		# Translators: Name of an alert event in the list of sounds: no reading of a sensor was heard for a while.
		("silent", _("Sensor silent")),
	]


def modeChoices() -> List[str]:
	"""The choices of the alerts of one sensor, in the order of MODE_DEFAULT, MODE_OWN and MODE_OFF."""
	return [
		# Translators: A choice of the alerts of one sensor: the limits of the settings are used.
		_("Use the default limits"),
		# Translators: A choice of the alerts of one sensor: the sensor has limits of its own.
		_("Use limits of my own"),
		# Translators: A choice of the alerts of one sensor: no alerts at all.
		_("No alerts for this sensor"),
	]


def modeColumn(mode: int) -> str:
	"""The text of the Alerts column in the list of sensors."""
	if mode == MODE_OWN:
		# Translators: In the list of followed sensors, the alerts of a sensor that has limits of its own.
		return _("Own limits")
	if mode == MODE_OFF:
		# Translators: In the list of followed sensors, the alerts of a sensor that has none.
		return _("Off")
	# Translators: In the list of followed sensors, the alerts of a sensor that uses the default limits.
	return _("Default")

``n
## File: alertsdialogs.py
`py
"""The dialogs of the alerts: the settings, the timing, the sound files, and the limits of one sensor."""

import os

import addonHandler
import gui
import ui
import wx
from gui import guiHelper, nvdaControls

from . import alertsounds, alerts
from .decimaledit import DecimalEdit
from .devices import MODE_OWN, Limits

addonHandler.initTranslation()

_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
# The order of the alert methods in the check list.
_SPEAK, _BEEP, _SOUNDS = 0, 1, 2


def _limitSpecs(unit):
	"""(key, label of the check box, label of the number, is a temperature) of the four limits."""
	return (
		(
			"tempHigh",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the temperature is above a limit.
			_("Alert when the temperature is a&bove a limit"),
			# Translators: Label of the number of the high temperature limit. {unit} is C or F.
			_("High temperature limit (degrees {unit}):").format(unit=unit),
			True,
		),
		(
			"tempLow",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the temperature is below a limit.
			_("Alert when the temperature is be&low a limit"),
			# Translators: Label of the number of the low temperature limit. {unit} is C or F.
			_("Low temperature limit (degrees {unit}):").format(unit=unit),
			True,
		),
		(
			"humHigh",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the humidity is above a limit.
			_("Alert when the &humidity is above a limit"),
			# Translators: Label of the number of the high humidity limit.
			_("High humidity limit (percent):"),
			False,
		),
		(
			"humLow",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the humidity is below a limit.
			_("Alert when the h&umidity is below a limit"),
			# Translators: Label of the number of the low humidity limit.
			_("Low humidity limit (percent):"),
			False,
		),
	)


class LimitRows:
	"""The four limits as a check box and a number each. The numbers are in the display unit of the temperature."""

	def __init__(self, dialog, helper, active, values, fahrenheit):
		self._fahrenheit = fahrenheit
		self._enabled = True
		self._rows = []
		for key, checkLabel, numberLabel, isTemperature in _limitSpecs("F" if fahrenheit else "C"):
			check = helper.addItem(wx.CheckBox(dialog, label=checkLabel))
			check.SetValue(getattr(active, key) is not None)
			value = getattr(values, key)
			if isTemperature:
				low = alerts.toDisplay(alerts.MIN_TEMPERATURE, fahrenheit)
				high = alerts.toDisplay(alerts.MAX_TEMPERATURE, fahrenheit)
				shown, digits, step = alerts.toDisplay(value, fahrenheit), 1, 0.5
			else:
				low, high, shown, digits, step = 0.0, 100.0, value, 0, 1.0
			number = _addSpin(
				dialog, helper, numberLabel, min=low, max=high, initial=min(max(shown, low), high), inc=step
			)
			number.SetDigits(digits)
			check.Bind(wx.EVT_CHECKBOX, self.onCheck)
			self._rows.append((key, check, number, isTemperature))
		self.update()

	def onCheck(self, evt):
		self.update()

	def setEnabled(self, enabled):
		self._enabled = enabled
		self.update()

	def update(self):
		for key, check, number, isTemperature in self._rows:
			check.Enable(self._enabled)
			number.Enable(self._enabled and check.GetValue())

	def get(self):
		"""(the limits that are on, the numbers of all four limits), the temperatures in degrees Celsius."""
		active, values = {}, {}
		for key, check, number, isTemperature in self._rows:
			raw = number.GetValue()
			value = alerts.fromDisplay(raw, self._fahrenheit) if isTemperature else round(float(raw), 1)
			values[key] = value
			active[key] = value if check.GetValue() else None
		return Limits(**active), Limits(**values)

	def problem(self):
		"""What is wrong with the limits, or None. The control to go back to comes with it."""
		limits = self.get()[0]
		controls = {row[0]: row[2] for row in self._rows}
		if None not in (limits.tempHigh, limits.tempLow) and limits.tempHigh <= limits.tempLow:
			# Translators: Error in the dialogs of the alerts.
			return _("The high temperature limit must be above the low one."), controls["tempHigh"]
		if None not in (limits.humHigh, limits.humLow) and limits.humHigh <= limits.humLow:
			# Translators: Error in the dialogs of the alerts.
			return _("The high humidity limit must be above the low one."), controls["humHigh"]
		return None


def _addSpin(dialog, helper, label, **kwargs):
	"""A number field with decimals and its label. It is a text field (see decimaledit): NVDA does not find the label of
	a wx.SpinCtrlDouble. The label is made here, right before the field, which is how a screen reader finds the name."""
	row = wx.BoxSizer(wx.HORIZONTAL)
	text = wx.StaticText(dialog, label=label)
	spin = DecimalEdit(dialog, **kwargs)
	row.Add(text, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
	row.Add(spin, 0)
	helper.addItem(row)
	return spin


def _error(dialog, message, field):
	# Translators: Title of an error message in the dialogs of the alerts.
	gui.messageBox(message, _("Alerts"), wx.OK | wx.ICON_ERROR, dialog)
	field.SetFocus()


def _layout(dialog, mainSizer, helper):
	helper.addDialogDismissButtons(dialog.CreateButtonSizer(wx.OK | wx.CANCEL))
	mainSizer.Add(helper.sizer, 1, wx.EXPAND | wx.ALL, 8)
	dialog.SetSizerAndFit(mainSizer)
	dialog.CentreOnScreen()


class AlertsDialog(wx.Dialog):
	"""The alerts: the limits, the silent sensors, the messages and the methods. The timing and the sound files
	have dialogs of their own. The result is read with chosen() and applies when the Settings dialog is saved."""

	def __init__(self, parent, settings, fahrenheit, plugin):
		# Translators: Title of the dialog in which the alerts are set.
		super().__init__(parent, title=_("Alerts"))
		self._settings = settings  # also holds the timing and the sound files, which other dialogs change
		self._fahrenheit = fahrenheit
		self._plugin = plugin
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of a check box in the alerts dialog: the alerts are on or off.
		self.enabledCheck = sHelper.addItem(wx.CheckBox(self, label=_("&Enable alerts")))
		self.enabledCheck.SetValue(settings.enabled)
		self.limitRows = LimitRows(self, sHelper, settings.limits, settings.values, fahrenheit)
		# Translators: Label of a check box in the alerts dialog: an alert when a sensor is not heard for a while.
		self.silentCheck = sHelper.addItem(wx.CheckBox(self, label=_("Alert when a sensor is s&ilent for a long time")))
		self.silentCheck.SetValue(settings.silentOn)
		# Translators: Label of a number field in the alerts dialog: the minutes without a reading of a silent sensor.
		self.silentMinutesEdit = sHelper.addLabeledControl(
			_("Minutes without a reading:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=1,
			max=1440,
			initial=settings.silentMinutes,
		)
		# Translators: Label of a check box in the alerts dialog: say when a value is inside its limits again.
		self.normalCheck = sHelper.addItem(wx.CheckBox(self, label=_("Announce when a value is back to &normal")))
		self.normalCheck.SetValue(settings.notifyNormal)
		# Translators: Label of the list of the alert methods in the alerts dialog.
		self.methodsList = sHelper.addLabeledControl(
			_("Alert &methods:"),
			nvdaControls.CustomCheckListBox,
			choices=[
				# Translators: An alert method: a message is spoken.
				_("Speak a message"),
				# Translators: An alert method: two beeps.
				_("Play a double beep"),
				# Translators: An alert method: the sound files chosen for the alerts are played.
				_("Play sound files"),
			],
		)
		for index, checked in enumerate((settings.speak, settings.beep, settings.sounds)):
			self.methodsList.Check(index, checked)
		self.methodsList.SetSelection(0)
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the alerts dialog that opens the dialog of the sound files.
		self.soundsButton = bHelper.addButton(self, label=_("&Sounds..."))
		self.soundsButton.Bind(wx.EVT_BUTTON, self.onSounds)
		# Translators: Label of a button in the alerts dialog that opens the dialog of the timing.
		self.timingButton = bHelper.addButton(self, label=_("&Timing..."))
		self.timingButton.Bind(wx.EVT_BUTTON, self.onTiming)
		self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)
		_layout(self, mainSizer, sHelper)
		self.enabledCheck.SetFocus()

	def onSounds(self, evt):
		dialog = AlertSoundsDialog(self, dict(self._settings.soundFiles), self._plugin)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				files = dialog.chosen()
				self._settings = self._settings._replace(
					soundFiles=tuple((event, files[event]) for event in alerts.SOUND_EVENTS if files.get(event))
				)
				if files and not self.methodsList.IsChecked(_SOUNDS):
					self.methodsList.Check(_SOUNDS, True)  # the files are of no use if they are not played
		finally:
			dialog.Destroy()
		self.soundsButton.SetFocus()

	def onTiming(self, evt):
		dialog = AlertTimingDialog(self, self._settings, self._fahrenheit)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._settings = self._settings._replace(**dialog.chosen())
		finally:
			dialog.Destroy()
		self.timingButton.SetFocus()

	def onOk(self, evt):
		problem = self.limitRows.problem()
		if problem is not None:
			_error(self, *problem)
			return
		if not any(self.methodsList.IsChecked(index) for index in (_SPEAK, _BEEP, _SOUNDS)):
			# Translators: Error in the alerts dialog when no alert method is checked.
			_error(self, _("Choose at least one alert method."), self.methodsList)
			return
		evt.Skip()

	def chosen(self):
		"""The settings as they are now in the dialog."""
		limits, values = self.limitRows.get()
		return self._settings._replace(
			enabled=self.enabledCheck.GetValue(),
			limits=limits,
			values=values,
			silentOn=self.silentCheck.GetValue(),
			silentMinutes=self.silentMinutesEdit.GetValue(),
			notifyNormal=self.normalCheck.GetValue(),
			speak=self.methodsList.IsChecked(_SPEAK),
			beep=self.methodsList.IsChecked(_BEEP),
			sounds=self.methodsList.IsChecked(_SOUNDS),
		)


class AlertTimingDialog(wx.Dialog):
	"""How long a value must be beyond a limit before an alert, how far inside it must be to be normal again, and
	how often an alert is repeated."""

	def __init__(self, parent, settings, fahrenheit):
		# Translators: Title of the dialog in which the timing of the alerts is set.
		super().__init__(parent, title=_("Timing of the alerts"))
		self._fahrenheit = fahrenheit
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of a number field in the timing dialog: seconds that a value must be beyond a limit.
		self.holdEdit = sHelper.addLabeledControl(
			_("&Hold time before an alert (seconds):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=3600,
			initial=settings.holdSeconds,
		)
		unit = "F" if fahrenheit else "C"
		# Translators: Label of a number field in the timing dialog. {unit} is C or F. A value is back to normal when
		# it is this many degrees inside its limit.
		self.temperatureMarginEdit = _addSpin(
			self,
			sHelper,
			_("Temperature &margin to be back to normal (degrees {unit}):").format(unit=unit),
			min=0.0,
			max=alerts.deltaToDisplay(20.0, fahrenheit),
			initial=alerts.deltaToDisplay(settings.tempMargin, fahrenheit),
			inc=0.1,
		)
		self.temperatureMarginEdit.SetDigits(1)
		# Translators: Label of a number field in the timing dialog. A value is back to normal when it is this many
		# percent inside its limit.
		self.humidityMarginEdit = _addSpin(
			self,
			sHelper,
			_("Humidity margin to be back to normal (&percent):"),
			min=0.0,
			max=50.0,
			initial=settings.humMargin,
			inc=1.0,
		)
		self.humidityMarginEdit.SetDigits(0)
		# Translators: Label of a number field in the timing dialog: the same alert is not repeated within this time.
		self.cooldownEdit = sHelper.addLabeledControl(
			_("&Quiet time between two alerts of the same kind (minutes):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=1440,
			initial=settings.cooldownMinutes,
		)
		# Translators: Label of a number field in the timing dialog: an alert that is still true is repeated this
		# often; zero means never.
		self.reminderEdit = sHelper.addLabeledControl(
			_("&Repeat an alert that is still true every (minutes, 0 for never):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=1440,
			initial=settings.reminderMinutes,
		)
		_layout(self, mainSizer, sHelper)
		self.holdEdit.SetFocus()

	def chosen(self):
		"""The fields of the settings that this dialog changes."""
		return dict(
			holdSeconds=self.holdEdit.GetValue(),
			tempMargin=alerts.deltaFromDisplay(self.temperatureMarginEdit.GetValue(), self._fahrenheit),
			humMargin=round(float(self.humidityMarginEdit.GetValue()), 1),
			cooldownMinutes=self.cooldownEdit.GetValue(),
			reminderMinutes=self.reminderEdit.GetValue(),
		)


class AlertSoundsDialog(wx.Dialog):
	"""A sound file for each event. An event without a file gets a double beep. A file that was just chosen is a
	path until the Settings dialog is saved, when it is copied into the data folder (alertsounds.install)."""

	def __init__(self, parent, files, plugin):
		# Translators: Title of the dialog in which the sound files of the alerts are chosen.
		super().__init__(parent, title=_("Alert sounds"))
		self._files = dict(files)
		self._plugin = plugin
		self._events = alerts.soundEventLabels()
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of the list of events in the dialog of the alert sounds.
		self.eventList = sHelper.addLabeledControl(
			_("&Events:"), wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=self.FromDIP((460, 170))
		)
		# Translators: Column header in the list of the alert sounds: the event.
		self.eventList.InsertColumn(0, _("Event"), width=self.FromDIP(180))
		# Translators: Column header in the list of the alert sounds: the sound file of the event.
		self.eventList.InsertColumn(1, _("File"), width=self.FromDIP(250))
		for index, (event, label) in enumerate(self._events):
			self.eventList.InsertItem(index, label)
			self._setRow(index)
		self.eventList.SetItemState(0, _SELECTED, _SELECTED)
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the dialog of the alert sounds: choose a file for the selected event.
		self.browseButton = bHelper.addButton(self, label=_("&Browse..."))
		self.browseButton.Bind(wx.EVT_BUTTON, self.onBrowse)
		# Translators: Label of a button in the dialog of the alert sounds: play the sound of the selected event.
		self.playButton = bHelper.addButton(self, label=_("&Play"))
		self.playButton.Bind(wx.EVT_BUTTON, self.onPlay)
		# Translators: Label of a button in the dialog of the alert sounds: remove the file of the selected event.
		self.clearButton = bHelper.addButton(self, label=_("&Clear"))
		self.clearButton.Bind(wx.EVT_BUTTON, self.onClear)
		self.eventList.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.onBrowse)
		self.eventList.Bind(wx.EVT_KEY_DOWN, self.onKey)
		self.eventList.Bind(wx.EVT_CONTEXT_MENU, self.onContextMenu)
		_layout(self, mainSizer, sHelper)
		self.eventList.SetFocus()

	def _setRow(self, index):
		value = self._files.get(self._events[index][0], "")
		# Translators: In the list of the alert sounds, the file of an event that has none: it gets a double beep.
		self.eventList.SetItem(index, 1, os.path.basename(value) if value else _("Double beep"))

	def _selected(self):
		index = self.eventList.GetFirstSelected()
		return index if 0 <= index < len(self._events) else -1

	def _path(self, value):
		"""The path of the file of an event: a file just chosen is a path, a copied one is in the sounds folder."""
		if not value:
			return None
		if alertsounds.isStored(value):
			return alertsounds.soundPath(self._plugin.soundsFolder, value) if self._plugin is not None else None
		return value

	def onBrowse(self, evt):
		index = self._selected()
		if index < 0:
			return
		with wx.FileDialog(
			self,
			# Translators: Title of the dialog in which the sound file of an alert is chosen.
			_("Choose a sound file"),
			# Translators: Name of the file type in the dialog that chooses a sound file. Keep the part after the bar.
			wildcard=_("WAV sound files (*.wav)") + "|*.wav",
			style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			path = dialog.GetPath()
		problem = alertsounds.check(path)
		if problem is not None:
			_error(self, problem, self.eventList)
			return
		self._files[self._events[index][0]] = path
		self._setRow(index)

	def onPlay(self, evt):
		index = self._selected()
		if index < 0 or self._plugin is None:
			return
		self._plugin.playAlertSound(self._path(self._files.get(self._events[index][0], "")))

	def onClear(self, evt):
		index = self._selected()
		if index < 0:
			return
		self._files.pop(self._events[index][0], None)
		self._setRow(index)
		self.eventList.SetFocus()

	def onKey(self, evt):
		keyCode = evt.GetKeyCode()
		if keyCode == wx.WXK_DELETE and not evt.HasAnyModifiers():
			self.onClear(evt)
		elif keyCode == wx.WXK_F2 and not evt.HasAnyModifiers():
			self.onPlay(evt)
		else:
			evt.Skip()

	def onContextMenu(self, evt):
		if self._selected() < 0:
			return
		menu = wx.Menu()
		for label, handler in (
			# Translators: Item of the context menu of the list of alert sounds. The letter after & is the shortcut key.
			(_("&Browse..."), self.onBrowse),
			# Translators: Item of the context menu of the list of alert sounds, followed by its key. The letter after &
			# is the shortcut key.
			(_("&Play\tF2"), self.onPlay),
			# Translators: Item of the context menu of the list of alert sounds, followed by its key. The letter after &
			# is the shortcut key.
			(_("&Clear\tDelete"), self.onClear),
		):
			item = menu.Append(wx.ID_ANY, label)
			self.Bind(wx.EVT_MENU, lambda e, handler=handler: handler(e), item)
		self.eventList.PopupMenu(menu)
		menu.Destroy()

	def chosen(self):
		"""{event: file}: a name in the sounds folder, or the path of a file that is still to be copied."""
		return dict(self._files)


class SensorAlertsDialog(wx.Dialog):
	"""The alerts of one sensor: the default limits, limits of its own, or no alerts."""

	def __init__(self, parent, name, device, settings, fahrenheit):
		# Translators: Title of the dialog in which the alerts of one sensor are set. {name} is the name of the sensor.
		super().__init__(parent, title=_("Alerts of {name}").format(name=name))
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of the choice between the default limits, limits of its own and no alerts for a sensor.
		self.modeChoice = sHelper.addLabeledControl(_("&Alerts:"), wx.Choice, choices=alerts.modeChoices())
		self.modeChoice.SetSelection(device.alertMode)
		# What is shown first: the limits of the sensor, or the default ones as a start for limits of its own.
		active = device.limits if device.limits.active() else settings.limits
		values = Limits(*(
			own if own is not None else number for own, number in zip(active, settings.values)
		))
		self.limitRows = LimitRows(self, sHelper, active, values, fahrenheit)
		self.modeChoice.Bind(wx.EVT_CHOICE, self.onMode)
		self.onMode(None)
		self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)
		_layout(self, mainSizer, sHelper)
		self.modeChoice.SetFocus()

	def onMode(self, evt):
		self.limitRows.setEnabled(self.modeChoice.GetSelection() == MODE_OWN)

	def onOk(self, evt):
		if self.modeChoice.GetSelection() == MODE_OWN:
			problem = self.limitRows.problem()
			if problem is not None:
				_error(self, *problem)
				return
		evt.Skip()

	def chosen(self):
		"""(mode, the limits of the sensor). The limits are kept only for the mode that uses them."""
		mode = self.modeChoice.GetSelection()
		return mode, self.limitRows.get()[0] if mode == MODE_OWN else Limits()

``n
## File: alertsounds.py
`py
"""The sounds of the alerts: checking a sound file, keeping a copy of it in the data folder, and playing.

The files chosen by the user are copied into the folder "sounds" next to the readings and referred to by their
file name, so an alert still has its sound when the original file is moved or deleted. A sound plays in a thread
of its own, one at a time, so the scanner thread and NVDA's main thread never wait for it. An event that has no
file, or whose file cannot be played, gets a double beep.
"""

import os
import threading
import time
from typing import Dict, Iterable, Optional

import addonHandler
import nvwave
import tones
from logHandler import log

addonHandler.initTranslation()

# A longer sound would hold the next alert back.
MAX_SECONDS = 30.0


def check(path: str) -> Optional[str]:
	"""None if the file is a WAV sound that can be used for an alert, otherwise the reason why not."""
	try:
		import wave  # not every Python of NVDA has every module of the standard library: only here, and guarded
	except ImportError:
		return None
	try:
		with wave.open(path, "rb") as sound:
			frames, rate = sound.getnframes(), sound.getframerate()
	except (OSError, EOFError, wave.Error):
		# Translators: Error when a file chosen as the sound of an alert cannot be used.
		return _("This is not a WAV sound file that can be played.")
	if rate <= 0 or frames / rate > MAX_SECONDS:
		# Translators: Error when a file chosen as the sound of an alert is too long. {seconds} is a number.
		return _("The sound is longer than {seconds} seconds.").format(seconds=int(MAX_SECONDS))
	return None


def isStored(value: str) -> bool:
	"""Whether a value is the name of a file in the sounds folder (otherwise it is the path of a file to copy)."""
	return bool(value) and os.path.basename(value) == value


def soundPath(folder: str, name: str) -> str:
	return os.path.join(folder, os.path.basename(name))


def _sameContent(first: str, second: str) -> bool:
	try:
		if os.path.getsize(first) != os.path.getsize(second):
			return False
		with open(first, "rb") as a, open(second, "rb") as b:
			while True:
				chunk = a.read(65536)
				if chunk != b.read(65536):
					return False
				if not chunk:
					return True
	except OSError:
		return False


def _copy(source: str, target: str) -> None:
	with open(source, "rb") as a, open(target, "wb") as b:
		while True:
			chunk = a.read(65536)
			if not chunk:
				return
			b.write(chunk)


def install(source: str, folder: str) -> str:
	"""Copies a sound file into the folder and returns its name there. The same file is not copied twice, and a
	different file with the same name gets a number."""
	os.makedirs(folder, exist_ok=True)
	base = os.path.basename(source)
	stem, extension = os.path.splitext(base)
	name, number = base, 1
	while True:
		target = os.path.join(folder, name)
		if not os.path.exists(target):
			_copy(source, target)
			return name
		if _sameContent(source, target):
			return name
		number += 1
		name = "%s-%d%s" % (stem, number, extension)


def installAll(files: Dict[str, str], folder: str) -> Dict[str, str]:
	"""Every file that is still a path is copied into the folder; the result refers to names only. A file that
	cannot be copied is left out (the event gets a beep)."""
	result = {}
	for event, value in files.items():
		if isStored(value):
			result[event] = value
			continue
		try:
			result[event] = install(value, folder)
		except OSError:
			log.error("XiaomiThermoStat: could not copy the sound file %s" % value, exc_info=True)
	return result


def removeUnused(folder: str, names: Iterable[str]) -> None:
	"""Deletes files of the folder that no event uses any more."""
	for name in names:
		if not isStored(name):
			continue
		try:
			os.remove(os.path.join(folder, name))
		except OSError:
			pass


class AlertPlayer:
	def __init__(self):
		self._lock = threading.Lock()
		self._closed = False
		self._reported = set()

	def close(self) -> None:
		self._closed = True

	def play(self, path: Optional[str] = None) -> None:
		"""Plays a sound file, or a double beep when there is no file. Returns at once."""
		if self._closed:
			return
		threading.Thread(target=self._run, args=(path,), name="XiaomiThermoStatAlertSound", daemon=True).start()

	def _run(self, path: Optional[str]) -> None:
		with self._lock:  # NVDA stops the wave that is playing when another one starts: one sound at a time
			if self._closed:
				return
			if path:
				try:
					if not os.path.isfile(path):
						raise FileNotFoundError(path)
					nvwave.playWaveFile(path, asynchronous=False)
					return
				except Exception:
					if path not in self._reported:
						self._reported.add(path)
						log.warning("XiaomiThermoStat: could not play the alert sound %s" % path, exc_info=True)
			self._beep()

	@staticmethod
	def _beep() -> None:
		try:
			tones.beep(880, 100)
			time.sleep(0.15)
			tones.beep(1175, 100)
		except Exception:
			log.error("XiaomiThermoStat: could not play the alert beep", exc_info=True)

``n
## File: calibration.py
`py
"""Suggests offsets for sensors that stood side by side: each sensor is compared with the others.

The sensors have to be in the same place (three or more, so that the one that differs can be told from the others)
while the readings are made. At each moment the readings of all the sensors are compared with a reference: the median
of the sensors (robust: one sensor that is far off does not move it) or their average. The mean difference of a sensor
over the period is how much it reads above or below the others, and the change of its offset that would remove that is
the opposite of it.

This makes the sensors agree with each other. It does not tell which of them is right: for that a reference
thermometer or hygrometer is needed. A temperature that is too high or too low also changes the relative humidity, so
the temperature should be adjusted first and the humidity looked at again afterwards.

Pure Python apart from the translation hook: no NVDA, no wx and no BLE modules.
"""

import statistics
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import addonHandler

addonHandler.initTranslation()

MIN_SENSORS = 3
MIN_BUCKETS = 10  # comparisons (moments at which all the sensors have a reading)
# A change smaller than this is not worth making (the sensors are not more exact than that).
MIN_TEMP_CHANGE, MIN_HUM_CHANGE = 0.05, 0.3
# A period in which the temperature of the group changed more than this is a poor one: sensors that react at
# different speeds differ while it changes.
MAX_GROUP_RANGE = 3.0
REFERENCES = ("median", "average")


class SensorFit(NamedTuple):
	address: str
	count: int
	tempDiff: float  # how much it reads above the reference, degrees (mean)
	humDiff: float
	tempSpread: float  # standard deviation of the differences
	humSpread: float
	tempChange: float  # the change of the offset that is suggested: the opposite of the difference, or 0
	humChange: float


class Result(NamedTuple):
	fits: List[SensorFit]
	buckets: int
	bucketSeconds: float
	groupTempRange: float
	problem: str = ""  # "", "sensors" (fewer than MIN_SENSORS with readings) or "buckets" (too few comparisons)
	reference: str = "median"


def _arrays(data):
	if hasattr(data, "whens"):
		return list(data.whens()), list(data.temps()), list(data.hums())
	return [s.when for s in data], [s.temperature for s in data], [s.humidity for s in data]


def _spacing(whens: Sequence[float]) -> Optional[float]:
	diffs = [b - a for a, b in zip(whens[:300], whens[1:300]) if b > a]
	return statistics.median(diffs) if len(diffs) >= 5 else None


def _reference(values: Sequence[float], kind: str) -> float:
	return statistics.median(values) if kind == "median" else statistics.fmean(values)


def _change(difference: float, spread: float, count: int, minimum: float) -> float:
	"""The change of the offset to suggest: none when it is too small, or not clearly different from the noise."""
	if abs(difference) < minimum or abs(difference) < 2 * spread / max(count, 1) ** 0.5:
		return 0.0
	return round(-difference, 2)


def compare(series: Dict[str, object], reference: str = "median", bucketSeconds: Optional[float] = None) -> Result:
	"""series: address -> the readings of the sensor in the period (a store.Series, or a list of store.Sample)."""
	data = {}
	for address, readings in series.items():
		whens, temps, hums = _arrays(readings)
		if whens:
			data[address] = (whens, temps, hums)
	if len(data) < MIN_SENSORS:
		return Result([], 0, 60.0, 0.0, "sensors", reference)
	if bucketSeconds is None:
		spacings = [s for s in (_spacing(whens) for whens, t, h in data.values()) if s is not None]
		bucketSeconds = max(60.0, statistics.median(spacings)) if spacings else 60.0
	moments: Dict[int, Dict[str, tuple]] = {}
	for address, (whens, temps, hums) in data.items():
		for when, t, h in zip(whens, temps, hums):
			moments.setdefault(int(when // bucketSeconds), {}).setdefault(address, (t, h))
	complete = [row for row in moments.values() if len(row) == len(data)]
	if len(complete) < MIN_BUCKETS:
		return Result([], len(complete), bucketSeconds, 0.0, "buckets", reference)
	diffs = {address: ([], []) for address in data}
	groupTemps = []
	for row in complete:
		refT = _reference([v[0] for v in row.values()], reference)
		refH = _reference([v[1] for v in row.values()], reference)
		groupTemps.append(refT)
		for address, (t, h) in row.items():
			diffs[address][0].append(t - refT)
			diffs[address][1].append(h - refH)
	fits = []
	for address, (dt, dh) in diffs.items():
		meanT, meanH = statistics.fmean(dt), statistics.fmean(dh)
		spreadT = statistics.stdev(dt) if len(dt) > 1 else 0.0
		spreadH = statistics.stdev(dh) if len(dh) > 1 else 0.0
		fits.append(SensorFit(
			address, len(dt), round(meanT, 3), round(meanH, 3), round(spreadT, 3), round(spreadH, 3),
			_change(meanT, spreadT, len(dt), MIN_TEMP_CHANGE), _change(meanH, spreadH, len(dh), MIN_HUM_CHANGE),
		))
	return Result(fits, len(complete), bucketSeconds, round(max(groupTemps) - min(groupTemps), 2), "", reference)


def _period(hours: int) -> str:
	if hours % 24 == 0:
		days = hours // 24
		# Translators: A period of time in days, in the suggestion of an offset. {days} is a number.
		return ngettext("{days} day", "{days} days", days).format(days=days)
	# Translators: A period of time in hours, in the suggestion of an offset. {hours} is a number.
	return ngettext("{hours} hour", "{hours} hours", hours).format(hours=hours)


def suggest(result: Result, address: str, humidity: bool, current: float, hours: int) -> Tuple[str, Optional[float]]:
	"""The question to put to the person about the offset of one sensor, and the offset that would be set if the
	answer is yes (None: there is nothing to ask). humidity: the humidity offset, otherwise the temperature offset.
	current is the offset that the sensor has now, hours the period that was compared."""
	if result.problem == "sensors":
		# Translators: A message of the suggestion of an offset.
		return _(
			"At least three sensors with readings in this period are needed: with two it cannot be told which of "
			"them is the one that differs. Put the sensors side by side, let them read for some hours, then try again."
		), None
	if result.problem == "buckets":
		# Translators: A message of the suggestion of an offset. {count} and {minimum} are numbers.
		return _(
			"Only {count} moments were found at which all the sensors have a reading; at least {minimum} are needed. "
			"Let the sensors read side by side for longer, then try again."
		).format(count=result.buckets, minimum=MIN_BUCKETS), None
	fit = next((fit for fit in result.fits if fit.address == address), None)
	if fit is None:
		# Translators: A message of the suggestion of an offset.
		return _("This sensor has no readings in the period."), None
	# Translators: What the sensors are compared with in the suggestion of an offset (two choices).
	reference = _("median of the sensors") if result.reference == "median" else _("average of the sensors")
	difference, change = (fit.humDiff, fit.humChange) if humidity else (fit.tempDiff, fit.tempChange)
	# Translators: Part of the suggestion of an offset. {difference} is how much the sensor reads above (positive) or
	# below (negative) the others, with its unit (degrees or percent), {reference} what it is compared with, {count}
	# a number of comparisons and {period} the period, for example "1 day".
	text = _("In the last {period} this sensor read {difference} compared with the {reference} ({count} comparisons).").format(
		period=_period(hours), difference=_signed(difference, humidity), reference=reference, count=result.buckets)
	if result.groupTempRange > MAX_GROUP_RANGE:
		# Translators: Part of the suggestion of an offset. {range} is a number of degrees.
		text += " " + _(
			"The temperature changed by {range} degrees in that time: sensors that react at different speeds differ "
			"while it changes, so a quiet period gives a better suggestion."
		).format(range="%.1f" % result.groupTempRange)
	if not change:
		# Translators: Part of the suggestion of an offset: nothing to change.
		return text + " " + _("No change of the offset is worth making."), None
	new = round(current + change, 2)
	if humidity:
		# Translators: The question of the suggestion of the humidity offset. {now} and {new} are numbers (percent).
		question = _("Change the humidity offset from {now} to {new}? Adjust the temperature first: a temperature that is off also moves the humidity.")
	else:
		# Translators: The question of the suggestion of the temperature offset. {now} and {new} are numbers (degrees).
		question = _("Change the temperature offset from {now} to {new}?")
	return text + "\n\n" + question.format(now="%+.2f" % current, new="%+.2f" % new), new


def _signed(value: float, humidity: bool) -> str:
	if humidity:
		# Translators: A difference of humidity, for example "+0.67 percent".
		return _("{value} percent").format(value="%+.2f" % value)
	# Translators: A difference of temperature, for example "+0.09 degrees".
	return _("{value} degrees").format(value="%+.2f" % value)

``n
## File: decimaledit.py
`py
"""A field for a number with decimals, as a text field.

wx.SpinCtrlDouble is not used: on Windows it is built from several windows, and NVDA does not find the label that is
written before it, so the field is read without its name. A text field gets its label like every other one, and the
keys Up, Down, Page Up and Page Down change the number by a step, as in a spin field, and say the new number.
"""

import math
from typing import Optional

import ui
import wx


class DecimalModel:
	"""The number of a DecimalEdit: its limits, its step, its decimals, and how it is read from and written as text."""

	def __init__(self, minimum: float = 0.0, maximum: float = 100.0, initial: float = 0.0, step: float = 1.0, digits: int = 2):
		self.minimum, self.maximum, self.step, self.digits = minimum, maximum, step, digits
		self.value = self.clamp(initial)

	def clamp(self, number: float) -> float:
		return min(max(number, self.minimum), self.maximum)

	def format(self, number: Optional[float] = None) -> str:
		return "%.*f" % (self.digits, self.value if number is None else number)

	@staticmethod
	def parse(text: str) -> Optional[float]:
		"""The number in a text (a comma or a point for the decimals, a minus sign or the sign of Unicode), or None."""
		try:
			number = float(text.strip().replace(",", ".").replace("\u2212", "-"))
		except ValueError:
			return None
		return number if math.isfinite(number) else None

	def read(self, text: str) -> float:
		"""The number of a text, within the limits; a text that is not a number leaves the last number."""
		number = self.parse(text)
		if number is not None:
			self.value = self.clamp(number)
		return self.value

	def moved(self, direction: int, big: bool = False) -> float:
		"""The number one step up (1) or down (-1), or ten steps with big, rounded to the decimals of the field."""
		number = self.value + direction * self.step * (10 if big else 1)
		self.value = self.clamp(round(number, self.digits + 2))
		return self.value


class DecimalEdit(wx.TextCtrl):
	"""A text field with a number. GetValue and SetValue use floats."""

	def __init__(self, parent, min=0.0, max=100.0, initial=0.0, inc=1.0, digits=2):
		super().__init__(parent)
		self._model = DecimalModel(min, max, initial, inc, digits)
		self.ChangeValue(self._model.format())
		self.Bind(wx.EVT_KEY_DOWN, self._onKeyDown)
		self.Bind(wx.EVT_KILL_FOCUS, self._onKillFocus)
		self.Bind(wx.EVT_SET_FOCUS, self._onSetFocus)

	def GetValue(self) -> float:
		return self._model.read(super().GetValue())

	def SetValue(self, number: float) -> None:
		self._model.value = self._model.clamp(float(number))
		super().SetValue(self._model.format())

	def SetDigits(self, digits: int) -> None:
		self._model.digits = digits
		self.ChangeValue(self._model.format())

	def SetRange(self, minimum: float, maximum: float) -> None:
		self._model.minimum, self._model.maximum = minimum, maximum
		self.ChangeValue(self._model.format(self._model.clamp(self._model.value)))

	def _onKeyDown(self, evt):
		keyCode = evt.GetKeyCode()
		if keyCode in (wx.WXK_UP, wx.WXK_DOWN, wx.WXK_PAGEUP, wx.WXK_PAGEDOWN) and not evt.HasAnyModifiers():
			self._model.read(super().GetValue())
			number = self._model.moved(1 if keyCode in (wx.WXK_UP, wx.WXK_PAGEUP) else -1, keyCode in (wx.WXK_PAGEUP, wx.WXK_PAGEDOWN))
			super().SetValue(self._model.format(number))
			ui.message(self._model.format(number))
			return
		evt.Skip()

	def _onKillFocus(self, evt):
		self.ChangeValue(self._model.format(self._model.read(super().GetValue())))
		evt.Skip()

	def _onSetFocus(self, evt):
		evt.Skip()
		wx.CallAfter(self._selectAll)

	def _selectAll(self) -> None:
		try:
			self.SelectAll()
		except RuntimeError:
			pass  # the field is gone already

``n
## File: decoder.py
`py
"""Decoders for the BLE advertisement payloads of the supported thermometers.

Pure Python: no NVDA and no BLE imports, so everything here can be tested anywhere.
Supported: BTHome v2 (unencrypted, service data UUID 0xFCD2) and the ATC1441 format
(13 bytes, service data UUID 0x181A) of the ATC / pvvx custom firmware.
"""

from typing import Dict, NamedTuple, Optional

BTHOME_UUID = "0000fcd2-0000-1000-8000-00805f9b34fb"
ATC_UUID = "0000181a-0000-1000-8000-00805f9b34fb"


class Reading(NamedTuple):
	temperature: float  # degrees Celsius
	humidity: float  # percent
	batteryPct: Optional[int] = None
	batteryMv: Optional[int] = None
	fmt: str = ""  # which format was decoded, for diagnostics


# BTHome v2 object id -> (data length in bytes, signed, factor, value name or None to skip).
# The ids of one advertisement are sorted ascending; a parser must stop at an id it does not
# know, because it cannot tell how long that object is.
_BTHOME_OBJECTS = {
	0x00: (1, False, 1, None),  # packet id
	0x01: (1, False, 1, "batteryPct"),
	0x02: (2, True, 0.01, "temperature"),
	0x03: (2, False, 0.01, "humidity"),
	0x04: (3, False, 0.01, None),  # pressure
	0x05: (3, False, 0.01, None),  # illuminance
	0x0C: (2, False, 0.001, "voltage"),  # volts
	0x0F: (1, False, 1, None),  # generic boolean
	0x10: (1, False, 1, None),  # power (boolean)
	0x11: (1, False, 1, None),  # opening (boolean)
	0x2E: (1, False, 1, "humidity"),  # humidity, 1 % resolution
}

# A coin cell measured by the sensor: anything outside this is not a battery voltage.
_MIN_MV, _MAX_MV = 1500, 4500

_BTHOME_FLAG_ENCRYPTED = 0x01
_BTHOME_FLAG_MAC_INCLUDED = 0x02


def _plausible(temperature: float, humidity: float, batteryPct: Optional[int]) -> bool:
	if not -40.0 <= temperature <= 100.0:
		return False
	if not 0.0 <= humidity <= 100.0:
		return False
	return batteryPct is None or 0 <= batteryPct <= 100


def _parseBtHome(data: bytes) -> Optional[Dict[str, float]]:
	"""The values of the objects of BTHome v2 service data (the bytes after the UUID), or None if it is not a
	plain BTHome v2 packet."""
	if not data:
		return None
	info = data[0]
	if info & _BTHOME_FLAG_ENCRYPTED or (info >> 5) != 2:
		return None
	pos = 1
	if info & _BTHOME_FLAG_MAC_INCLUDED:
		pos += 6
	values: Dict[str, float] = {}
	while pos < len(data):
		spec = _BTHOME_OBJECTS.get(data[pos])
		if spec is None:
			break
		length, signed, factor, name = spec
		raw = data[pos + 1:pos + 1 + length]
		if len(raw) < length:
			break
		if name is not None:
			values.setdefault(name, round(int.from_bytes(raw, "little", signed=signed) * factor, 3))
		pos += 1 + length
	return values


def decodeBtHome(data: bytes) -> Optional[Reading]:
	"""Decode the service data of UUID 0xFCD2 (the bytes after the UUID)."""
	values = _parseBtHome(data)
	if values is None or "temperature" not in values or "humidity" not in values:
		return None
	batteryPct = int(values["batteryPct"]) if "batteryPct" in values else None
	batteryMv = int(round(values["voltage"] * 1000)) if "voltage" in values else None
	if not _plausible(values["temperature"], values["humidity"], batteryPct):
		return None
	return Reading(values["temperature"], values["humidity"], batteryPct, batteryMv, "BTHome v2")


def decodeAtc1441(data: bytes) -> Optional[Reading]:
	"""Decode the 13 byte ATC1441 frame (big-endian, temperature in 0.1 degree)."""
	if len(data) != 13:
		return None
	temperature = int.from_bytes(data[6:8], "big", signed=True) / 10.0
	humidity = data[8]
	batteryPct = data[9]
	batteryMv = int.from_bytes(data[10:12], "big")
	if not _plausible(temperature, humidity, batteryPct):
		return None
	return Reading(temperature, float(humidity), batteryPct, batteryMv, "ATC1441")


def decodeServiceData(serviceData: Dict[str, bytes]) -> Optional[Reading]:
	"""Decode the service data dictionary of one advertisement (keys: lowercase 128-bit UUIDs)."""
	data = serviceData.get(BTHOME_UUID)
	if data is not None:
		reading = decodeBtHome(bytes(data))
		if reading is not None:
			return reading
	data = serviceData.get(ATC_UUID)
	if data is not None:
		return decodeAtc1441(bytes(data))
	return None


def decodeBatteryVoltage(serviceData: Dict[str, bytes]) -> Optional[int]:
	"""The battery voltage in millivolts of a BTHome v2 packet that carries it, or None.

	A sensor in BTHome mode sends the voltage in a packet of its own, between the packets with the
	temperature and the humidity, for example 40 00 9a 0c a4 0b 10 00 11 01: packet id, 2980 mV, two flags."""
	data = serviceData.get(BTHOME_UUID)
	if data is None:
		return None
	values = _parseBtHome(bytes(data))
	if values is None or "voltage" not in values:
		return None
	millivolts = int(round(values["voltage"] * 1000))
	return millivolts if _MIN_MV <= millivolts <= _MAX_MV else None

``n
## File: devicecfg.py
`py
"""What a sensor with the pvvx firmware tells about its own configuration, as text for people.

The sensor answers a command (one byte) written to its characteristic 0x1F1F with a notification that starts with
the same byte. This module decodes the answers; it reads nothing and writes nothing. The layout of the device
configuration (command 0x55) is the one of the python-interface of the pvvx repository for firmware 4.3 and later;
the layout of the sensor configuration (command 0x25) was confirmed against the web page of the firmware for two sensors. Every value is
shown together with its raw number or bytes, so that it can be compared with the web page of the firmware.

Pure Python apart from the translation hook: no NVDA, no wx and no BLE modules.
"""

from datetime import datetime, timezone
from typing import Dict, List, NamedTuple, Optional

import addonHandler

addonHandler.initTranslation()

CMD_NAME = 0x01
CMD_TIME = 0x23
CMD_CFG_DEFAULT = 0x56  # sets the device configuration to the defaults of the firmware and saves it
CMD_SENSOR_DEFAULT = 0x26  # sets the sensor settings to the defaults, in RAM only: 0x25 saves them afterwards
# The command that reads back what a command wrote (these two are not read with their own number).
ANSWER = {CMD_CFG_DEFAULT: 0x55}  # the answer of 0x56 is the configuration, as for a write of 0x55
READ_BACK = {CMD_CFG_DEFAULT: 0x55, CMD_SENSOR_DEFAULT: 0x25}
CMD_TADJUST = 0x24  # the correction of the speed of the clock
TICKS_PER_SECOND = 16000000  # ticks of the timer that make a second of the clock, without correction
CMD_SENSOR = 0x25
CMD_CONFIG = 0x55
CMD_MEMORY = 0x35  # reads the records that the sensor keeps in its flash memory (it deletes nothing)
CMD_CONFIG_ALT = 0x5A  # the same without saving to the flash; tried when 0x55 gets no answer
# The commands that are read. None of them changes anything in the sensor.
READ_COMMANDS = (CMD_CONFIG, CMD_SENSOR, CMD_TIME, CMD_NAME, CMD_TADJUST)
CONFIG_LENGTH = 12
RECORD_LENGTH = 10
SENSOR_LENGTH = 18
COEFFICIENTS_LENGTH = 12  # the part of the sensor settings that can be written

# Raw value of the transmit power -> dBm (python-interface of the pvvx repository).
TX_POWER = {
	23: "+3.23", 25: "+3.94", 27: "+4.57", 29: "+5.13", 31: "+5.65", 33: "+6.14", 35: "+6.60", 37: "+7.02",
	39: "+7.41", 41: "+7.79", 43: "+8.13", 45: "+8.44", 47: "+8.73", 49: "+8.97", 51: "+9.24", 53: "+9.48",
	56: "+9.81", 58: "+10.01", 61: "+10.29", 63: "+10.46", 128: "-50", 130: "-25.18", 132: "-19.27",
	134: "-15.88", 136: "-13.29", 138: "-11.4", 140: "-9.89", 142: "-8.65", 144: "-7.65", 146: "-6.67",
	148: "-5.81", 150: "-5.03", 152: "-4.26", 154: "-3.61", 156: "-3.03", 158: "-2.48", 160: "-1.89",
	162: "-1.42", 164: "-0.97", 168: "-0.14", 169: "+0.04", 172: "+0.58", 174: "+0.90", 176: "+1.17",
	178: "+1.45", 180: "+1.73", 182: "+1.99", 185: "+2.39", 187: "+2.61", 189: "+2.81", 191: "+3.01",
	255: "-30",
}
HARDWARE = {
	0: "LYWSD03MMC B1.4", 1: "MHO-C401", 2: "CGG1-M", 3: "LYWSD03MMC B1.9", 4: "LYWSD03MMC B1.6",
	5: "LYWSD03MMC B1.7", 6: "CGDK2", 7: "CGG1-M-2022", 8: "MHO-C401-2022", 9: "MJWSD05MMC", 10: "LYWSD03MMC B1.5", 14: "LYWSD03MMC B1.1",
}
ADVERTISING_TYPES = {0: "ATC1441", 1: "custom (pvvx)", 2: "Mi", 3: "BTHome v2"}


class Config(NamedTuple):
	"""The device configuration (command 0x55) as the numbers that the sensor holds."""

	raw: bytes
	major: int
	minor: int
	flg: int
	flg2: int
	tempOffset: float  # degrees, from a signed byte of tenths
	humOffset: float  # percent, from a signed byte of tenths
	advertisingMs: float  # the byte times 62.5
	measureFactor: int  # the measure interval is this many advertising intervals
	txPower: int  # raw code
	connectLatency: float  # seconds
	lcdStep: float  # seconds
	hwCfg: int
	averaging: int  # the recording step of the memory, in measure intervals; 0: no recording
	extra: bytes  # bytes after the known ones (a newer firmware may send more)

	@property
	def measureSeconds(self) -> float:
		return self.advertisingMs * self.measureFactor / 1000.0

	@property
	def recordSeconds(self) -> float:
		return self.measureSeconds * self.averaging


class WriteRefused(Exception):
	"""A write that is not made. The text says why, for the person."""


def parseClockDelta(payload: bytes) -> Optional[int]:
	"""How many ticks are added to a second of the clock (positive: the clock runs slower), from the answer, which
	holds the ticks of one second."""
	if len(payload) < 4:
		return None
	return int.from_bytes(payload[:4], "little") - TICKS_PER_SECOND


def secondsPerDay(delta: int) -> float:
	"""The correction as seconds that the clock gains in a day (negative: it is slowed down)."""
	return -delta * 86400.0 / TICKS_PER_SECOND


def clockDeltaFor(correction: float) -> int:
	return int(round(-correction * TICKS_PER_SECOND / 86400.0))


def _signed(value: int) -> int:
	return value - 256 if value > 127 else value


def parseConfig(payload: bytes) -> Optional[Config]:
	"""The configuration from the bytes after the command byte, or None when there are too few of them."""
	if len(payload) < CONFIG_LENGTH:
		return None
	b = payload
	return Config(
		raw=bytes(payload),
		major=b[0] >> 4,
		minor=b[0] & 15,
		flg=b[1],
		flg2=b[2],
		tempOffset=_signed(b[3]) / 10.0,
		humOffset=_signed(b[4]) / 10.0,
		advertisingMs=b[5] * 62.5,
		measureFactor=b[6],
		txPower=b[7],
		connectLatency=(b[8] + 1) * 0.02,
		lcdStep=b[9] * 0.05,
		hwCfg=b[10],
		averaging=b[11],
		extra=bytes(payload[CONFIG_LENGTH:]),
	)


class SensorConfig(NamedTuple):
	"""The sensor settings (command 0x25): the conversion of the readings of the sensor chip. Slopes and zero
	offsets are in hundredths (the web page shows 175.00 and -45.00 for a temperature that is not calibrated)."""

	raw: bytes
	tempSlope: int
	humSlope: int
	tempZero: int
	humZero: int
	sensorId: int
	i2cAddress: int
	kind: int
	extra: bytes


def parseSensorConfig(payload: bytes) -> Optional[SensorConfig]:
	"""The sensor settings from the bytes after the command byte, or None when there are too few of them. Layout:
	four bytes each for the two slopes, two bytes each for the two zero offsets, four bytes for the identifier of
	the chip, the I2C address and a type code (read from MyThermo2 and Bedroom, and equal to the web page)."""
	if len(payload) < SENSOR_LENGTH:
		return None
	b = bytes(payload)
	return SensorConfig(
		raw=b,
		tempSlope=int.from_bytes(b[0:4], "little", signed=True),
		humSlope=int.from_bytes(b[4:8], "little", signed=True),
		tempZero=int.from_bytes(b[8:10], "little", signed=True),
		humZero=int.from_bytes(b[10:12], "little", signed=True),
		sensorId=int.from_bytes(b[12:16], "little"),
		i2cAddress=b[16],
		kind=b[17],
		extra=b[SENSOR_LENGTH:],
	)


def sensorLines(sensor: SensorConfig) -> List[str]:
	"""The lines that describe the sensor settings."""
	lines = [
		# Translators: A line of the window that shows the settings of a sensor: a factor of the temperature.
		_row(_("Temperature slope factor"), "%.2f" % (sensor.tempSlope / 100.0), str(sensor.tempSlope)),
		# Translators: A line of the window that shows the settings of a sensor: a zero offset of the temperature.
		_row(_("Temperature zero offset"), "%.2f" % (sensor.tempZero / 100.0), str(sensor.tempZero)),
		# Translators: A line of the window that shows the settings of a sensor: a factor of the humidity.
		_row(_("Humidity slope factor"), "%.2f" % (sensor.humSlope / 100.0), str(sensor.humSlope)),
		# Translators: A line of the window that shows the settings of a sensor: a zero offset of the humidity.
		_row(_("Humidity zero offset"), "%.2f" % (sensor.humZero / 100.0), str(sensor.humZero)),
		# Translators: A line of the window that shows the settings of a sensor: the identifier of the sensor chip.
		_row(_("Sensor chip identifier"), "%08X" % sensor.sensorId),
		# Translators: A line of the window that shows the settings of a sensor: the address of the sensor chip.
		_row(_("I2C address"), "0x%02X" % sensor.i2cAddress),
		# Translators: A line of the window that shows the settings of a sensor: a code for the type of sensor chip.
		_row(_("Sensor type code"), str(sensor.kind)),
	]
	if sensor.extra:
		# Translators: A line of the window that shows the settings of a sensor: bytes that this add-on does not know.
		lines.append(_row(_("Further bytes (not decoded)"), _hex(sensor.extra)))
	return lines


class MemoryRecord(NamedTuple):
	"""One record of the memory of the sensor. index 1 is the newest."""

	index: int
	time: int  # seconds of the clock of the sensor; 0xFFFFFFFE when the clock was not set
	temperature: float
	humidity: float
	millivolts: int
	raw: bytes


def parseRecord(data: bytes) -> Optional[MemoryRecord]:
	"""A record from the bytes of a notification after the command byte: the index (two bytes) and ten bytes of
	data: time (four bytes), temperature and humidity in hundredths and the battery in mV (two bytes each). The order
	was checked with the records of a real sensor (3211, 7253 and 3043 are 32.11 degrees, 72.53 percent and 3043 mV)."""
	if len(data) < 2 + RECORD_LENGTH:
		return None
	b = bytes(data)
	return MemoryRecord(
		index=b[0] | b[1] << 8,
		time=int.from_bytes(b[2:6], "little"),
		temperature=int.from_bytes(b[6:8], "little", signed=True) / 100.0,
		humidity=int.from_bytes(b[8:10], "little") / 100.0,
		millivolts=int.from_bytes(b[10:12], "little"),
		raw=b,
	)


def _hex(data: bytes) -> str:
	return data.hex(" ").upper() if data else "-"


def _onOff(flag: bool) -> str:
	# Translators: The state of a setting of the sensor that is switched on, in the window that shows its settings.
	return _("on") if flag else _("off")


def _row(label: str, value: str, raw: Optional[str] = None) -> str:
	if raw is None:
		return "%s: %s" % (label, value)
	# Translators: A value read from the sensor followed by its raw number. {label} is the name of the setting,
	# {value} its meaning and {raw} the number that the sensor holds.
	return _("{label}: {value} (raw {raw})").format(label=label, value=value, raw=raw)


def _seconds(value: float) -> str:
	return ("%.3f" % value).rstrip("0").rstrip(".")


def configLines(config: Config) -> List[str]:
	"""The lines that describe a device configuration."""
	flg, flg2 = config.flg, config.flg2
	bit = lambda value, number: bool(value >> number & 1)  # noqa: E731
	adv = flg & 3
	hwver = config.hwCfg & 15
	tx = TX_POWER.get(config.txPower)
	record = (
		# Translators: The memory of the sensor does not record readings.
		_("not recording")
		if config.averaging == 0
		# Translators: A time between two recordings of the memory of the sensor. {seconds} is a number.
		else _("{seconds} s between recordings").format(seconds=_seconds(config.recordSeconds))
	)
	lines = [
		# Translators: A line of the window that shows the settings of a sensor: the version of its firmware.
		_row(_("Firmware version"), "%d.%d" % (config.major, config.minor), "0x%02X" % config.raw[0]),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Hardware"), HARDWARE.get(hwver, "?"), str(hwver)),
		# Translators: A line of the window that shows the settings of a sensor: the type of its temperature sensor chip.
		_row(_("Sensor chip"), "SHTC3" if bit(config.hwCfg, 7) else "SHT4x"),
		# Translators: A line of the window that shows the settings of a sensor. ms is milliseconds.
		_row(_("Advertising interval"), "%s ms" % _seconds(config.advertisingMs), str(config.raw[5])),
		# Translators: A line of the window that shows the settings of a sensor: the factor of the measure interval.
		_row(_("Measure interval factor"), str(config.measureFactor)),
		# Translators: A line of the window that shows the settings of a sensor: the time between two measurements.
		_row(_("Measure interval"), "%s s" % _seconds(config.measureSeconds)),
		# Translators: A line of the window that shows the settings of a sensor. dBm is a unit of power.
		_row(_("Transmit power"), "%s dBm" % tx if tx else "?", str(config.txPower)),
		# Translators: A line of the window that shows the settings of a sensor: the memory that records readings.
		_row(_("Memory recording"), record, str(config.averaging)),
		# Translators: A line of the window that shows the settings of a sensor: the connection latency.
		_row(_("Connection latency"), "%s s" % _seconds(config.connectLatency), str(config.raw[8])),
		# Translators: A line of the window that shows the settings of a sensor: how often the screen is updated.
		_row(_("Screen update step"), "%s s" % _seconds(config.lcdStep), str(config.raw[9])),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Advertising type"), ADVERTISING_TYPES.get(adv, "?"), str(adv)),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Screen off"), _onOff(bit(flg2, 7)), "flags2 bit 7"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Long range"), _onOff(bit(flg2, 6)), "flags2 bit 6"),
		# Translators: A line of the window that shows the settings of a sensor: Bluetooth 5 physical layers.
		_row(_("BT5.0 PHY"), _onOff(bit(flg2, 5)), "flags2 bit 5"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Advertising flags"), _onOff(bit(flg2, 4)), "flags2 bit 4"),
		# Translators: A line of the window that shows the settings of a sensor: encrypted beacon.
		_row(_("Encrypted beacon"), _onOff(bit(flg2, 3)), "flags2 bit 3"),
		# Translators: A line of the window that shows the settings of a sensor: which smiley the screen shows.
		_row(_("Smiley mode"), str(flg2 & 7), "flags2 bits 0 to 2"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Low power measurements"), _onOff(bit(flg, 7)), "flags bit 7"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Send all measurements while connected"), _onOff(bit(flg, 6)), "flags bit 6"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Show the battery"), _onOff(bit(flg, 5)), "flags bit 5"),
		# Translators: A line of the window that shows the settings of a sensor: the unit of the screen.
		_row(_("Screen unit"), "F" if bit(flg, 4) else "C", "flags bit 4"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Blinking time instead of the smiley"), _onOff(bit(flg, 3)), "flags bit 3"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Comfort smiley"), _onOff(bit(flg, 2)), "flags bit 2"),
	]
	if config.major >= 5:
		# From firmware 5 the two bytes hold the random delay of the advertising and the number of duplicates of an
		# event beacon (the web page of the firmware shows them so); the offsets are in the sensor settings.
		lines[3:3] = [
			# Translators: A line of the window that shows the settings of a sensor: a random delay added to the
			# advertising interval. ms is milliseconds.
			_row(_("Random delay of the advertising"), "%s ms" % _seconds(config.raw[3] * 0.625), str(config.raw[3])),
			# Translators: A line of the window that shows the settings of a sensor: how many times an event
			# beacon is sent.
			_row(_("Duplicates of an event beacon"), str(config.raw[4])),
		]
	else:
		lines[3:3] = [
			# Translators: A line of the window that shows the settings of a sensor.
			_row(_("Temperature offset"), "%.1f" % config.tempOffset, str(_signed(config.raw[3]))),
			# Translators: A line of the window that shows the settings of a sensor.
			_row(_("Humidity offset"), "%.1f" % config.humOffset, str(_signed(config.raw[4]))),
		]
	if config.extra:
		# Translators: A line of the window that shows the settings of a sensor: bytes that this add-on does not know.
		lines.append(_row(_("Further bytes (not decoded)"), _hex(config.extra)))
	return lines


_YEAR_2000 = 946684800


def _utc(seconds: int) -> str:
	try:
		return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
	except (OverflowError, OSError, ValueError):
		return "?"


def describeTime(payload: bytes, now: float, localOffset: float = 0.0) -> List[str]:
	"""The clock of the sensor (seconds in the first four bytes, the moment it was set in the next four) and how
	far it is from this computer's clock: from the real UTC time and from the local time counted as if it were UTC
	(the web page sets the clock that way)."""
	if len(payload) < 4:
		return []
	seconds = int.from_bytes(payload[:4], "little")
	if seconds < _YEAR_2000:
		# Translators: A line of the window that shows the settings of a sensor: its clock counts from zero, it was
		# never set. {seconds} is the number that it holds.
		return [_("The clock of the sensor was not set (it holds {seconds} s).").format(seconds=seconds)]
	lines = [
		# Translators: A line of the window that shows the settings of a sensor: its clock.
		_row(_("Clock of the sensor"), _utc(seconds), str(seconds)),
		# Translators: A line of the window that shows the settings of a sensor: how far its clock is from the
		# clock of this computer. {seconds} is a number that can be negative.
		_row(_("Difference to UTC of this computer"), _("{seconds} s").format(seconds=int(round(seconds - now)))),
		# Translators: A line of the window that shows the settings of a sensor: how far its clock is from the
		# local time of this computer. {seconds} is a number that can be negative.
		_row(
			_("Difference to the local time of this computer"),
			_("{seconds} s").format(seconds=int(round(seconds - now - localOffset))),
		),
	]
	if len(payload) >= 8:
		setAt = int.from_bytes(payload[4:8], "little")
		# Translators: A line of the window that shows the settings of a sensor: when its clock was last set.
		lines.append(_row(_("Clock was set at"), _utc(setAt), str(setAt)))
	return lines


def describeReplies(
	replies: Dict[int, bytes], now: float, localOffset: float = 0.0, others=()
) -> List[str]:
	"""All the lines of the window, from the answers of the sensor (command -> the bytes after the command)."""
	lines: List[str] = []
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Device configuration (command {command})").format(command="0x%02X" % CMD_CONFIG))
	configData = replies.get(CMD_CONFIG, replies.get(CMD_CONFIG_ALT))
	if configData is None:
		# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
		lines.append(_("No answer."))
	else:
		config = parseConfig(configData)
		if config is None:
			# Translators: A line of the window that shows the settings of a sensor. {count} is a number of bytes.
			lines.append(_("The answer has {count} bytes, which is too short to understand.").format(count=len(configData)))
		else:
			lines += configLines(config)
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Sensor settings (command {command})").format(command="0x%02X" % CMD_SENSOR))
	if CMD_SENSOR not in replies:
		# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
		lines.append(_("No answer."))
	else:
		sensorConfig = parseSensorConfig(replies[CMD_SENSOR])
		if sensorConfig is None:
			# Translators: A line of the window that shows the settings of a sensor. {count} is a number of bytes.
			lines.append(_("The answer has {count} bytes, which is too short to understand.").format(count=len(replies[CMD_SENSOR])))
		else:
			lines += sensorLines(sensorConfig)
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Clock (command {command})").format(command="0x%02X" % CMD_TIME))
	timeLines = describeTime(replies[CMD_TIME], now, localOffset) if CMD_TIME in replies else []
	# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
	lines += timeLines or [_("No answer.")]
	delta = parseClockDelta(replies.get(CMD_TADJUST, b""))
	if delta is not None:
		# Translators: A line of the window that shows the settings of a sensor. {value} is in seconds per day.
		lines.append(_row(_("Clock correction, seconds per day"), "%+.2f" % secondsPerDay(delta), str(delta)))
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Name (command {command})").format(command="0x%02X" % CMD_NAME))
	if CMD_NAME in replies:
		# Translators: A line of the window that shows the settings of a sensor: its name.
		lines.append(_row(_("Name"), replies[CMD_NAME].decode("utf-8", errors="replace").rstrip("\x00")))
	else:
		# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
		lines.append(_("No answer."))
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor: the bytes as the sensor sent them.
	lines.append(_("Raw answers"))
	for command in READ_COMMANDS + (CMD_CONFIG_ALT,):
		# Translators: A line of the window that shows the raw bytes of an answer. {command} is a hexadecimal
		# number and {data} the bytes.
		lines.append(_("Command {command}: {data}").format(
			command="0x%02X" % command, data=_hex(replies[command]) if command in replies else "-"))
	for data in others:
		# Translators: A line of the window that shows the settings of a sensor: a notification that the sensor sent
		# although it was not asked for it. {data} are its bytes.
		lines.append(_("Other notification: {data}").format(data=_hex(data)))
	return lines


def _local(seconds: float) -> str:
	"""A time of the clock of the sensor (the local time counted as if it were UTC) as text."""
	try:
		return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
	except (OverflowError, OSError, ValueError):
		return "?"


def describeRecords(
	records, replies: Dict[int, bytes], now: float, localOffset: float = 0.0, wanted: int = 0
) -> List[str]:
	"""The lines that show the records read from the memory, newest first. The times are those of the clock of the
	sensor; when the clock could be read, the time by the clock of this computer is shown too."""
	parsed = [record for record in (parseRecord(data) for data in records) if record is not None]
	parsed.sort(key=lambda record: record.index)
	delta = None
	clock = replies.get(CMD_TIME)
	if clock is not None and len(clock) >= 4:
		sensorNow = int.from_bytes(clock[:4], "little")
		if sensorNow >= _YEAR_2000:
			delta = sensorNow - (now + localOffset)
	# Translators: A heading in the window that shows the records of the memory of a sensor. {command} is a
	# hexadecimal number.
	lines = [_("Memory records (command {command})").format(command="0x%02X" % CMD_MEMORY)]
	if not parsed:
		# Translators: A line of the window that shows the records of the memory of a sensor.
		lines.append(_("No records were received."))
		return lines
	# Translators: A line of the window that shows the records of the memory of a sensor. {count} is the number of
	# records read and {wanted} the number that was asked for. The newest record comes first.
	lines.append(_("{count} records read of {wanted} asked for, the newest first.").format(count=len(parsed), wanted=wanted))
	for record in parsed:
		if record.time < _YEAR_2000 or record.time >= 0xFFFFFFF0:
			# Translators: The time of a record of the memory of a sensor whose clock had not been set then.
			when = _("clock not set")
		elif delta is None:
			when = _local(record.time)
		else:
			# Translators: The time of a record of the memory of a sensor. {sensor} is by the clock of the sensor and
			# {computer} by the clock of this computer, which is corrected by the difference measured now.
			when = _("{sensor} by its clock, {computer} by this computer").format(
				sensor=_local(record.time), computer=_local(record.time - delta))
		# Translators: A record of the memory of a sensor. {index} is its number (1 is the newest), {when} its
		# time, {temperature} in degrees Celsius, {humidity} in percent and {voltage} the battery in millivolts.
		lines.append(_("{index}: {when}; {temperature} degrees, {humidity} percent, {voltage} mV").format(
			index=record.index, when=when, temperature="%.2f" % record.temperature,
			humidity="%.2f" % record.humidity, voltage=record.millivolts))
	# Translators: A line of the window that shows the records of the memory of a sensor: the bytes of the
	# newest record, as the sensor sent them. {data} are the bytes.
	lines.append(_("Bytes of the newest record: {data}").format(data=_hex(parsed[0].raw)))
	return lines

``n
## File: deviceclient.py
`py
"""Reads the configuration of one sensor over a connection (pvvx firmware: service 0x1F10, characteristic 0x1F1F).

The commands that are read (devicecfg.READ_COMMANDS) change nothing. A write is made only when the caller gives a
planner: it gets the fresh answers of the same connection and returns the commands to send; after each one the same
value is read back.
The work is done in a thread of its own, with its own asyncio loop, like the scanner; bleak is imported inside the
thread, so a missing or broken bleak never stops the add-on from loading. The result is given to a callback that
runs in that thread: it must not touch NVDA's user interface directly.

A sensor that advertises only every few seconds is hard to connect to: the computer has to catch one of its
advertisements. So the connection is tried again and again, for CONNECT_WINDOW seconds at most, and the reading can be
cancelled at any time (the cancel event is looked at between two attempts).

A sensor that is connected does not advertise, so the scanner hears nothing from it for a few seconds. The sensor
accepts one connection at a time, so only one reading runs at a time here too.
"""

import asyncio
import threading
import time
from typing import Callable, Dict, NamedTuple, Optional, Sequence, Tuple

from . import devicecfg

CHARACTERISTIC = "00001f1f-0000-1000-8000-00805f9b34fb"
CONNECT_TIMEOUT = 20.0  # one attempt to connect
SCAN_TIMEOUT = 4.0  # looking for the sensor before an attempt
RETRY_PAUSE = 0.5
CONNECT_WINDOW = 180.0  # all the attempts together
REPLY_TIMEOUT = 3.0
# How often a command that got no answer is sent again (the first answer after a connection is sometimes lost).
ATTEMPTS = 2
MEMORY_TIMEOUT = 5.0  # without a new record
MEMORY_LIMIT = 80.0  # for all the records
TOTAL_TIMEOUT = CONNECT_WINDOW + 90.0

# What went wrong, for ReadResult.error.
BUSY, UNAVAILABLE, FAILED, CANCELLED, REFUSED = "busy", "unavailable", "failed", "cancelled", "refused"

_busy = threading.Lock()


class ReadResult(NamedTuple):
	replies: Dict[int, bytes]  # command -> the bytes after the command byte of the answer
	error: str = ""  # empty, or BUSY, UNAVAILABLE or FAILED
	detail: str = ""  # the exception, for the person who has to report it
	others: Tuple[bytes, ...] = ()  # notifications that were not the answer to a command that was sent
	records: Tuple[bytes, ...] = ()  # the records of the memory: index (two bytes) and data, newest first
	written: Tuple[bytes, ...] = ()  # the write commands that were sent (or whose sending was started)
	clockAt: float = 0.0  # time.time() when the last answer with the clock of the sensor came


def _say(log, text: str) -> None:
	if log is not None:
		try:
			log(text)
		except Exception:
			pass


async def _connect(
	address: str, connectTimeout: float, window: float, cancel: Optional[threading.Event], log=None, device=None
):
	"""A connected client. When the scanner of the add-on has heard the sensor, that device is used as it is:
	bleak then does not look for it again, which failed ("device not found") whenever no advertisement came
	within a few seconds. Otherwise the sensor is looked for first. The connection is tried again until it
	works, the window is over, or the reading is cancelled."""
	from bleak import BleakClient, BleakScanner

	loop = asyncio.get_running_loop()
	deadline = loop.time() + window
	attempts, last = 0, ""
	started = loop.time()
	while True:
		if cancel is not None and cancel.is_set():
			raise asyncio.CancelledError()
		attempts += 1
		client = None
		try:
			target = device
			if target is None:
				target = await BleakScanner.find_device_by_address(address, timeout=SCAN_TIMEOUT)
			client = BleakClient(target if target is not None else address, timeout=connectTimeout)
			await client.connect()
			_say(log, "connected after %d attempts in %.1f s" % (attempts, loop.time() - started))
			return client
		except Exception as e:
			last = "%s: %s" % (type(e).__name__, e)
			_say(log, "connection attempt %d failed after %.1f s: %s" % (attempts, loop.time() - started, last))
			if client is not None:
				try:
					await client.disconnect()
				except Exception:
					pass
		if loop.time() >= deadline:
			raise RuntimeError("%s, after %d attempts" % (last, attempts))
		await asyncio.sleep(RETRY_PAUSE)


async def _readAll(
	address: str,
	commands: Sequence[int],
	connectTimeout: float,
	replyTimeout: float,
	cancel=None,
	log=None,
	device=None,
	records=0,
	write=None,
	written=None,
	clockAt=None,
):
	"""(the answers, the other notifications). A command without an answer is sent again; when the device
	configuration still has none, its second command (0x5A) is tried."""
	replies: Dict[int, bytes] = {}
	others = []
	wanted = list(commands)
	if devicecfg.CMD_CONFIG in wanted:
		wanted.append(devicecfg.CMD_CONFIG_ALT)
	arrived = {command: asyncio.Event() for command in wanted}
	memory: Dict[int, bytes] = {}
	memoryEnd = asyncio.Event()

	def onNotify(sender, data) -> None:
		data = bytes(data)
		if records and len(data) >= 3 and data[0] == devicecfg.CMD_MEMORY:
			index = data[1] | data[2] << 8
			if index == 0:
				memoryEnd.set()  # the sensor has sent all that it has (or all that was asked for)
			else:
				memory[index] = data[1:]
		elif data and data[0] in arrived and data[0] not in replies:
			replies[data[0]] = data[1:]
			if data[0] == devicecfg.CMD_TIME and clockAt is not None:
				clockAt[:] = [time.time()]
			arrived[data[0]].set()
		elif data and len(others) < 20:
			others.append(data)

	client = await _connect(address, connectTimeout, CONNECT_WINDOW, cancel, log, device)
	try:
		await client.start_notify(CHARACTERISTIC, onNotify)
		try:
			for command in wanted:
				if command == devicecfg.CMD_CONFIG_ALT and devicecfg.CMD_CONFIG in replies:
					continue
				for attempt in range(ATTEMPTS):
					await client.write_gatt_char(CHARACTERISTIC, bytes([command]), response=True)
					try:
						await asyncio.wait_for(arrived[command].wait(), replyTimeout)
						break
					except asyncio.TimeoutError:
						pass  # no answer to this command: the others may still come
			if write is not None:
				commands = list(write(dict(replies)))  # raises devicecfg.WriteRefused when nothing may be written
				if cancel is not None and cancel.is_set():
					raise asyncio.CancelledError()

				async def send(data, answer=None) -> None:
					"""Sends a command and waits for its answer, which has the same number unless answer says other."""
					answer = data[0] if answer is None else answer
					event = arrived.setdefault(answer, asyncio.Event())
					replies.pop(answer, None)
					event.clear()
					await client.write_gatt_char(CHARACTERISTIC, data, response=True)
					try:
						await asyncio.wait_for(event.wait(), replyTimeout)
					except asyncio.TimeoutError:
						pass

				for command in commands:
					code = command[0]
					written.append(command)  # before sending: from here on the sensor may have changed
					_say(log, "writing %s" % command.hex(" "))
					await send(command, devicecfg.ANSWER.get(code))
					if code == devicecfg.CMD_SENSOR_DEFAULT:
						# The defaults are only in RAM until they are written like any sensor settings.
						coefficients = replies.get(code)
						if coefficients is None or len(coefficients) < devicecfg.COEFFICIENTS_LENGTH:
							raise RuntimeError("no answer to the default sensor settings")
						save = bytes([devicecfg.CMD_SENSOR]) + bytes(coefficients[:devicecfg.COEFFICIENTS_LENGTH])
						written.append(save)
						_say(log, "writing %s" % save.hex(" "))
						await send(save)
					# Read back. The answer to the write itself is thrown away.
					back = devicecfg.READ_BACK.get(code, code)
					if code != devicecfg.CMD_CFG_DEFAULT:
						replies.pop(back, None)
					for attempt in range(ATTEMPTS):
						if back in replies:
							break
						await send(bytes([back]))
			# records may be a function of the answers: how many to ask for.
			count = records(dict(replies)) if callable(records) else records
			if count:
				# A request that brought nothing is sent once more.
				for attempt in range(ATTEMPTS):
					memoryEnd.clear()
					await client.write_gatt_char(
						CHARACTERISTIC, bytes([devicecfg.CMD_MEMORY, count & 255, count >> 8]), response=True
					)
					deadline = asyncio.get_running_loop().time() + MEMORY_LIMIT
					while asyncio.get_running_loop().time() < deadline:
						received = len(memory)
						try:
							await asyncio.wait_for(memoryEnd.wait(), MEMORY_TIMEOUT)
							break
						except asyncio.TimeoutError:
							if len(memory) == received:
								break  # nothing more comes: what came is used
					if memory:
						break
					_say(log, "no memory records after request %d" % (attempt + 1))
		finally:
			try:
				await client.stop_notify(CHARACTERISTIC)
			except Exception:
				pass
	finally:
		try:
			await client.disconnect()
		except Exception:
			pass
	return replies, tuple(others), tuple(memory[index] for index in sorted(memory))


def _run(
	address: str, commands: Sequence[int], onDone: Callable[[ReadResult], None], cancel, log=None, device=None, records=0,
	write=None,
) -> None:
	written, clockAt = [], []
	try:
		try:
			replies, others, memory = asyncio.run(
				asyncio.wait_for(
					_readAll(address, commands, CONNECT_TIMEOUT, REPLY_TIMEOUT, cancel, log, device, records, write, written, clockAt),
					TOTAL_TIMEOUT,
				)
			)
			result = ReadResult(replies, others=others, records=memory)
		except asyncio.CancelledError:
			result = ReadResult({}, CANCELLED)
		except ImportError as e:
			result = ReadResult({}, UNAVAILABLE, repr(e))
		except devicecfg.WriteRefused as e:
			result = ReadResult({}, REFUSED, str(e))
		except Exception as e:
			result = ReadResult({}, FAILED, "%s: %s" % (type(e).__name__, e))
	finally:
		_busy.release()
	if written:
		result = result._replace(written=tuple(written))
	if clockAt:
		result = result._replace(clockAt=clockAt[0])
	onDone(result)


def read(
	address: str,
	onDone: Callable[[ReadResult], None],
	commands: Sequence[int] = devicecfg.READ_COMMANDS,
	cancel: Optional[threading.Event] = None,
	log: Optional[Callable[[str], None]] = None,
	device=None,
	records: int = 0,
	write: Optional[Callable[[Dict[int, bytes]], bytes]] = None,
) -> None:
	"""Starts reading a sensor and returns at once; onDone gets the result in another thread. Setting the cancel
	event ends the attempts to connect. log, if given, gets a line of text for every attempt (in that thread).
	device is the BLEDevice that the scanner heard, if any. records: how many records of the memory of the sensor
	to read after the commands (the newest ones; 0: none). write is the planner of a write (see the module text)."""
	if not _busy.acquire(blocking=False):
		onDone(ReadResult({}, BUSY))
		return
	threading.Thread(
		target=_run,
		args=(address, tuple(commands), onDone, cancel, log, device, records, write),
		name="XiaomiThermoStatSensorRead",
		daemon=True,
	).start()

``n
## File: devices.py
`py
"""The list of followed sensors, kept in a small JSON file next to the readings.

Pure Python: no NVDA imports. The address is the key everywhere (it is what the readings file
stores); the nickname is only for speaking and may be changed at any time.
"""

import json
import math
import os
from typing import List, NamedTuple, Optional, Tuple

# How a sensor takes part in the alerts: with the default limits of the settings, with limits of its own, or not at all.
MODE_DEFAULT, MODE_OWN, MODE_OFF = 0, 1, 2
_MODE_NAMES = ("default", "own", "off")


class Limits(NamedTuple):
	"""The limits of the alerts. None: no alert for that value. Temperatures are in degrees Celsius."""

	tempHigh: Optional[float] = None
	tempLow: Optional[float] = None
	humHigh: Optional[float] = None
	humLow: Optional[float] = None

	def active(self) -> bool:
		return any(value is not None for value in self)


class Device(NamedTuple):
	address: str  # Bluetooth address, upper case
	name: str = ""  # nickname chosen by the user, for example the room; empty: a default name is used
	bleName: str = ""  # the name the sensor advertises, shown in lists only
	interval: int = 0  # seconds between two stored readings of this sensor; 0: the interval of the settings
	alertMode: int = MODE_DEFAULT  # MODE_DEFAULT, MODE_OWN or MODE_OFF
	limits: Limits = Limits()  # the limits that are used when alertMode is MODE_OWN
	info: Tuple[Tuple[str, int], ...] = ()  # numbers read from the sensor itself (see advanced.makeInfo), sorted by name
	importMemory: bool = False  # fill gaps from the memory of the sensor when NVDA starts

	def infoValue(self, name: str) -> Optional[int]:
		return dict(self.info).get(name)


def _number(value) -> Optional[float]:
	if isinstance(value, bool):
		return None
	try:
		number = float(value)
	except (TypeError, ValueError):
		return None
	return number if math.isfinite(number) else None


def _loadAlerts(item) -> tuple:
	"""(mode, limits) from the "alerts" entry of a sensor; anything that is not understood means the default."""
	raw = item.get("alerts")
	if not isinstance(raw, dict):
		return MODE_DEFAULT, Limits()
	mode = _MODE_NAMES.index(raw["mode"]) if raw.get("mode") in _MODE_NAMES else MODE_DEFAULT
	return mode, Limits(*(_number(raw.get(field)) for field in Limits._fields))


def _loadInfo(item) -> Tuple[Tuple[str, int], ...]:
	raw = item.get("info")
	if not isinstance(raw, dict):
		return ()
	return tuple(sorted(
		(str(key), int(value)) for key, value in raw.items()
		if isinstance(value, int) and not isinstance(value, bool)
	))


def load(path: str) -> List[Device]:
	"""The saved devices in their saved order. A missing or damaged file gives an empty list."""
	try:
		with open(path, encoding="utf-8") as f:
			data = json.load(f)
	except (OSError, ValueError):
		return []
	items = data.get("devices") if isinstance(data, dict) else None
	result: List[Device] = []
	seen = set()
	for item in items if isinstance(items, list) else []:
		if not isinstance(item, dict):
			continue
		address = str(item.get("address", "")).strip().upper()
		if not address or address in seen:
			continue
		seen.add(address)
		try:
			interval = max(0, int(item.get("interval", 0)))
		except (TypeError, ValueError):
			interval = 0
		mode, limits = _loadAlerts(item)
		result.append(Device(
			address, str(item.get("name", "")), str(item.get("bleName", "")), interval, mode, limits, _loadInfo(item),
			item.get("import") is True
		))
	return result


def _saveAlerts(device: Device) -> dict:
	data = {"mode": _MODE_NAMES[device.alertMode if 0 <= device.alertMode < len(_MODE_NAMES) else 0]}
	data.update({field: value for field, value in device.limits._asdict().items() if value is not None})
	return data


def save(path: str, devices: List[Device]) -> None:
	folder = os.path.dirname(path)
	if folder:
		os.makedirs(folder, exist_ok=True)
	data = {
		"devices": [
			{
				"address": d.address,
				"name": d.name,
				"bleName": d.bleName,
				"interval": d.interval,
				"alerts": _saveAlerts(d),
				**({"info": dict(d.info)} if d.info else {}),
				**({"import": True} if d.importMemory else {}),
			}
			for d in devices
		]
	}
	temporary = path + ".tmp"
	with open(temporary, "w", encoding="utf-8") as f:
		json.dump(data, f, ensure_ascii=False, indent=2)
	os.replace(temporary, path)

``n
## File: diagnostics.py
`py
"""A diagnostic log in a text file of the data folder.

NVDA's own log is hard to filter when something has to be watched for days, so the lines about the reception of the
sensors go into a file of their own, which can be renamed and sent as it is. The file is kept short: when it gets
too long its older half is dropped. Pure standard library; nothing else of the add-on depends on it.
"""

import os
import threading
from datetime import datetime

FILE_NAME = "reception-log.txt"
MAX_BYTES = 400000


class DiagnosticLog:
	def __init__(self, path: str, maxBytes: int = MAX_BYTES):
		self._path = path
		self._maxBytes = maxBytes
		self._lock = threading.Lock()

	@property
	def path(self) -> str:
		return self._path

	def write(self, text: str) -> None:
		"""Adds a line that starts with the date and time. A problem with the file is never a problem of the add-on."""
		line = "%s %s\n" % (datetime.now().astimezone().isoformat(timespec="seconds"), text)
		with self._lock:
			try:
				folder = os.path.dirname(self._path)
				if folder:
					os.makedirs(folder, exist_ok=True)
				with open(self._path, "a", encoding="utf-8", newline="") as f:
					f.write(line)
				if os.path.getsize(self._path) > self._maxBytes:
					self._trim()
			except OSError:
				pass

	def _trim(self) -> None:
		with open(self._path, "rb") as f:
			data = f.read()
		kept = data[len(data) // 2:]
		cut = kept.find(b"\n")
		kept = kept[cut + 1:] if cut >= 0 else b""  # the first line of the kept half may be cut
		temporary = self._path + ".tmp"
		with open(temporary, "wb") as f:
			f.write(kept)
		os.replace(temporary, self._path)

``n
## File: dialogs.py
`py
"""The small dialogs of the statistics window: the choice of columns and the custom period."""

import addonHandler
import gui
import tones
import ui
import wx

from . import stats

addonHandler.initTranslation()


def orderColumns(columns, visible, required):
	"""The ids of the columns that can be chosen: the shown ones in their order, then the hidden ones.

	Returns (ids, number of shown columns). The required columns are not in the list."""
	names = {column[0] for column in columns}
	shown = []
	for columnId in visible:
		if columnId in names and columnId not in required and columnId not in shown:
			shown.append(columnId)
	hidden = [column[0] for column in columns if column[0] not in required and column[0] not in shown]
	return shown + hidden, len(shown)


def chosenColumns(columns, ids, checked, required):
	"""The ids to show: the required ones, then the checked ones in the order of the list."""
	return [column[0] for column in columns if column[0] in required] + [
		columnId for index, columnId in enumerate(ids) if index in checked
	]


class ColumnsDialog(wx.Dialog):
	"""Choose and order the columns of the lists: a check box for each column of each list.

	Control+Shift+Up and Control+Shift+Down move the current column in its list.
	groups: a list of (label, columns, visible ids, required ids)."""

	def __init__(self, parent, groups):
		# Translators: Title of the dialog in which the columns of the statistics lists are chosen.
		super().__init__(parent, title=_("Choose columns"))
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		self._lists = []
		for label, columns, visible, required in groups:
			names = {column[0]: column[1] for column in columns}
			ids, shownCount = orderColumns(columns, visible, required)
			mainSizer.Add(wx.StaticText(self, label=label), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
			checkList = gui.nvdaControls.CustomCheckListBox(self, choices=[names[columnId] for columnId in ids])
			checkList.CheckedItems = list(range(shownCount))
			if ids:
				checkList.SetSelection(0)
			mainSizer.Add(checkList, 1, wx.EXPAND | wx.ALL, 8)
			self._lists.append((columns, required, ids, checkList))
		mainSizer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		# The hook sees Control+Shift+Up and Down before the list does.
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self._lists[0][3].SetFocus()

	def _onCharHook(self, evt):
		keyCode = evt.GetKeyCode()
		focus = self.FindFocus()
		if (
			keyCode in (wx.WXK_UP, wx.WXK_DOWN)
			and evt.ControlDown()
			and evt.ShiftDown()
			and not evt.AltDown()
			and any(focus == item[3] for item in self._lists)
		):
			self._moveColumn(focus, -1 if keyCode == wx.WXK_UP else 1)
			return
		evt.Skip()

	def _moveColumn(self, checkList, step):
		"""Move the current column of a list up (step -1) or down (step 1). Its check box moves with it."""
		ids = next(item[2] for item in self._lists if item[3] == checkList)
		index = checkList.GetSelection()
		if index == wx.NOT_FOUND:
			return
		target = index + step
		if not 0 <= target < len(ids):
			tones.beep(220, 60)  # the column is already at the end of the list
			return
		labels = (checkList.GetString(index), checkList.GetString(target))
		checked = (checkList.IsChecked(index), checkList.IsChecked(target))
		checkList.SetString(index, labels[1])
		checkList.SetString(target, labels[0])
		checkList.Check(index, checked[1])
		checkList.Check(target, checked[0])
		ids[index], ids[target] = ids[target], ids[index]
		checkList.SetSelection(target)
		# Translators: Spoken after a column was moved in the list of columns. {number} is its new position
		# and {total} how many columns there are.
		ui.message(_("{number} of {total}").format(number=target + 1, total=len(ids)))

	def chosenIds(self):
		"""For each list, the ids of the columns to show, in order."""
		return [
			chosenColumns(columns, ids, set(checkList.CheckedItems), required)
			for columns, required, ids, checkList in self._lists
		]


class CustomRangeDialog(wx.Dialog):
	"""Two dates, written as YYYY-MM-DD: the first and the last day of the period."""

	def __init__(self, parent, firstText, lastText):
		# Translators: Title of the dialog in which the first and the last day of a period are written.
		super().__init__(parent, title=_("Custom period"))
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: Label of a field: the first day of the period, written as year-month-day.
		mainSizer.Add(wx.StaticText(self, label=_("&From (YYYY-MM-DD):")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.firstEdit = wx.TextCtrl(self, value=firstText)
		mainSizer.Add(self.firstEdit, 0, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of a field: the last day of the period, written as year-month-day.
		mainSizer.Add(wx.StaticText(self, label=_("&To (YYYY-MM-DD):")), 0, wx.LEFT | wx.RIGHT, 8)
		self.lastEdit = wx.TextCtrl(self, value=lastText)
		mainSizer.Add(self.lastEdit, 0, wx.EXPAND | wx.ALL, 8)
		mainSizer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.Bind(wx.EVT_BUTTON, self._onOk, id=wx.ID_OK)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.firstEdit.SetFocus()

	def problem(self):
		"""What is wrong with the two dates, or None. The field to go back to comes with it."""
		first = stats.parseDate(self.firstEdit.GetValue())
		last = stats.parseDate(self.lastEdit.GetValue())
		if first is None:
			# Translators: Error in the custom period dialog.
			return _("The first day is not a date in the form YYYY-MM-DD."), self.firstEdit
		if last is None:
			# Translators: Error in the custom period dialog.
			return _("The last day is not a date in the form YYYY-MM-DD."), self.lastEdit
		if last < first:
			# Translators: Error in the custom period dialog.
			return _("The last day is before the first day."), self.lastEdit
		return None

	def _onOk(self, evt):
		problem = self.problem()
		if problem is not None:
			message, field = problem
			# Translators: Title of an error message in the custom period dialog.
			gui.messageBox(message, _("Custom period"), wx.OK | wx.ICON_ERROR, self)
			field.SetFocus()
			return
		evt.Skip()

	def chosen(self):
		"""The two texts: the first and the last day."""
		return self.firstEdit.GetValue().strip(), self.lastEdit.GetValue().strip()

``n
## File: exporter.py
`py
"""Formats the rows of a statistics list for export: text, Markdown, CSV, TSV, JSON and HTML.

Only the standard library is used. The values can be numbers or None (an empty cell): JSON keeps the numbers.
After the table come notes: how the values were calculated, and ideas for analysing them, which are written for
people and AI assistants that the exported table is given to.
"""

import csv
import html
import io
import json
from datetime import datetime
from typing import List, Optional, Sequence, Tuple

import addonHandler

from . import stats

addonHandler.initTranslation()

# A list of sections: (heading, lines).
Sections = Sequence[Tuple[str, Sequence[str]]]


def exportFormats():
	return (
		# Translators: Items of the Export menu of the statistics window, file formats: the letter after & is
		# the shortcut key. The last value is the extension of the file.
		("text", _("&Plain text"), "txt"),
		# Translators: Item of the Export menu: the Markdown table format. The letter after & is the shortcut key.
		("markdown", _("&Markdown table"), "md"),
		# Translators: Item of the Export menu: the CSV format. The letter after & is the shortcut key.
		("csv", _("&CSV"), "csv"),
		# Translators: Item of the Export menu: tab-separated values. The letter after & is the shortcut key.
		("tsv", _("&Tab-separated values (for spreadsheets)"), "tsv"),
		# Translators: Item of the Export menu: the JSON format. The letter after & is the shortcut key.
		("json", _("&JSON"), "json"),
		# Translators: Item of the Export menu: the HTML table format. The letter after & is the shortcut key.
		("html", _("&HTML table"), "html"),
	)


def valueNotes(kind: str) -> List[str]:
	"""How the values were calculated. kind: summary, readings or periods."""
	notes = [
		# Translators: Note at the end of an export of the statistics.
		_("Times are the local time of this computer. A reading is stored for each sensor every few minutes."),
		# Translators: Note at the end of an export. Temperatures in the detailed columns are in Celsius.
		_("The columns with detailed values always use degrees Celsius, percent and ISO 8601 times."),
	]
	if kind != "readings":
		notes += [
			# Translators: Note at the end of an export. {factor} is a number.
			_(
				"Averages are weighted by time: a reading counts until the next one, but for at most {factor} times "
				"the usual spacing between readings, so periods without data are not counted."
			).format(factor=stats.GAP_FACTOR),
			# Translators: Note at the end of an export. {factor} is a number.
			_(
				"Coverage is the share of the period in which readings exist. A gap is a pause between two readings "
				"longer than {factor} times the usual spacing, for example while the computer was off or the sensor "
				"was out of range."
			).format(factor=stats.GAP_FACTOR),
		]
	if kind == "summary":
		notes += [
			# Translators: Note at the end of an export of the summary.
			_("The trend compares the average temperature with the period of the same length right before it."),
			# Translators: Note at the end of an export of the summary.
			_(
				"Lowest and highest are those of the stored readings, so a short peak between two readings is not seen."
			),
			# Translators: Note at the end of an export of the summary.
			_(
				"Dew point and absolute humidity are calculated from temperature and relative humidity "
				"(Magnus formula). The daily range is the average of highest minus lowest temperature of each day, "
				"leaving out days with fewer than half of their readings (usually the first and the last day)."
			),
			# Translators: Note at the end of an export. The numbers are percentages of relative humidity.
			_("The shares of time are the time with relative humidity from 30 to 50 percent, and above 70 percent."),
			# Translators: Note at the end of an export of the summary.
			_(
				"The time outside the limits is the share of the period in which the temperature or the humidity was "
				"above a high limit or below a low limit of the alerts of the sensor. It is empty for a sensor that has "
				"no limit. The limits are those that are set now, also for earlier readings."
			),
			# Translators: Note at the end of an export. {rise}, {days} and {points} are numbers.
			_(
				"The battery estimate is a straight line through the battery percent since the last battery "
				"replacement (a rise of {rise} points or more), starting where the level was last at its highest "
				"because the percent often stays at 100 for months. It needs at least {days} days and a fall of "
				"{points} points, so it is empty for a long time after a new battery. The percent is a coarse value "
				"that the sensor calculates from the voltage."
			).format(rise=stats.BATTERY_REPLACED_RISE, days=int(stats.BATTERY_MIN_DAYS), points=stats.BATTERY_MIN_DROP),
		]
	if kind == "periods":
		notes.append(
			# Translators: Note at the end of an export of days, months or hours of the day.
			_(
				"For the hours of the day, every row holds the values of all the days of the period together, so "
				"it shows when it is usually warm or humid."
			)
		)
	# Translators: Note at the end of an export. Accuracy of the sensor.
	notes.append(_("The accuracy of the sensor is limited, so differences and trends are more reliable than single values."))
	return notes


def analysisIdeas() -> List[str]:
	"""Things that can be calculated from the exported readings, for people and AI assistants."""
	return [
		# Translators: Idea for analysing the exported data.
		_(
			"Dew point and absolute humidity: check whether a cold wall, window or the back of a cupboard can get "
			"wet (its temperature is below the dew point). The sensor measures the air, not the surface."
		),
		# Translators: Idea for analysing the exported data. This is not medical advice.
		_(
			"Mould and dust mites: count the hours with relative humidity above 80 percent over weeks, and the "
			"daily mean humidity (below 50 percent limits dust mites). The share of time with humidity from 30 to "
			"50 percent is a simple weekly score. These are indicators of a trend, not a diagnosis."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Air conditioning: minutes below about 23 to 24 degrees while someone is in the room show overcooling. "
			"Compare weeks with the set point changed by one degree, and use the hours of the day to see when it runs."
		),
		# Translators: Idea for analysing the exported data. T is temperature, tau a time constant.
		_(
			"Cooling time of a room: after the air conditioner has been off for several hours at night, fit "
			"T(t) = Tout + (T0 - Tout) * exp(-t / tau) with the outdoor temperature. The time constant tau compares "
			"rooms, or the room before and after insulation or window film."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Activities: a quick rise of absolute humidity (better than relative humidity) with a slow fall suggests "
			"a shower or cooking, and a quick change toward the outdoor values an open window. The speed of the fall "
			"gives a rough air change rate."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Heat comfort: wet-bulb temperature, Humidex or Heat Index can be calculated from temperature and "
			"humidity. They describe conditions in the shade only."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Equipment rooms and dry cabinets: hours outside the recommended range (for example 18 to 27 degrees for "
			"IT equipment, about 40 to 50 percent humidity for cameras and lenses), and how fast the humidity "
			"returns after the door was opened."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Data quality first: look for gaps, flat lines (a stuck sensor) and impossible values. Humidity "
			"sensors drift, and a salt test (saturated sodium chloride gives about 75 percent at 25 degrees) can "
			"check one."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Unusual days: compare each day with the same hours of the days before, group days by their 24 hour "
			"profile, or look for a change point after something changed in the room."
		),
		# Translators: Idea for analysing the exported data, for the person who gives the table to an AI assistant.
		_(
			"When this table is given to an AI assistant, also say where the sensor is, the time zone, and what "
			"changed in the room or in the use of the air conditioner."
		),
	]


def exportSections(kind: str) -> List[Tuple[str, List[str]]]:
	return [
		# Translators: Heading of the notes at the end of an export of the statistics.
		(_("Notes"), valueNotes(kind)),
		# Translators: Heading of the ideas at the end of an export of the statistics.
		(_("Ideas for analysis"), analysisIdeas()),
	]


def _cell(value) -> str:
	return "" if value is None else str(value)


def formatExport(
	fmt: str,
	title: str,
	headers: Sequence[str],
	rows: Sequence[Sequence],
	sections: Optional[Sections] = None,
	pageTitle: str = "XiaomiThermoStat",
) -> str:
	"""The rows in one of the export formats. The sections, if any, come at the end."""
	sections = sections or []
	if fmt == "json":
		data = {
			"title": title,
			"exported": datetime.now().isoformat(timespec="seconds"),
			"rows": [dict(zip(headers, row)) for row in rows],
		}
		for heading, lines in sections:
			data[heading] = list(lines)
		return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
	cells = [[_cell(value) for value in row] for row in rows]
	if fmt == "csv":
		buffer = io.StringIO()
		writer = csv.writer(buffer, lineterminator="\r\n")
		writer.writerow(headers)
		writer.writerows(cells)
		for heading, lines in sections:
			writer.writerow([])
			writer.writerow([heading])
			writer.writerows([[line] for line in lines])
		return buffer.getvalue()
	if fmt == "tsv":

		def clean(cell):
			return cell.replace("\t", " ").replace("\r", " ").replace("\n", " ")

		table = [list(headers), *cells]
		for heading, lines in sections:
			table += [[], [heading], *[[line] for line in lines]]
		return "".join("\t".join(clean(cell) for cell in row) + "\r\n" for row in table)
	if fmt == "markdown":

		def escape(cell):
			return cell.replace("|", "\\|").replace("\n", " ")

		out = [
			"# " + title,
			"",
			"| " + " | ".join(escape(h) for h in headers) + " |",
			"| " + " | ".join("---" for h in headers) + " |",
		]
		out += ["| " + " | ".join(escape(cell) for cell in row) + " |" for row in cells]
		for heading, lines in sections:
			out += ["", "## " + heading, "", *["- " + line for line in lines]]
		return "\n".join(out) + "\n"
	if fmt == "html":
		escape = html.escape
		head = "".join('<th scope="col">%s</th>' % escape(h) for h in headers)
		body = "".join(
			"<tr>" + "".join("<td>%s</td>" % escape(cell) for cell in row) + "</tr>\n" for row in cells
		)
		extra = "".join(
			"<h2>%s</h2>\n<ul>\n%s</ul>\n" % (escape(heading), "".join("<li>%s</li>\n" % escape(line) for line in lines))
			for heading, lines in sections
		)
		# Translators: Line below the title of the HTML report of the statistics, with the date and time.
		exported = escape(_("Exported {date}").format(date=datetime.now().strftime("%Y-%m-%d %H:%M")))
		return (
			'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
			"<title>%s</title></head>\n<body>\n<h1>%s</h1>\n<p>%s</p>\n<h2>%s</h2>\n"
			'<table border="1">\n<thead><tr>%s</tr></thead>\n<tbody>\n%s</tbody>\n</table>\n%s</body></html>\n'
		) % (escape(pageTitle), escape(pageTitle), exported, escape(title), head, body, extra)
	# Plain text: one line of "Header: value" pairs for each row.
	out = [title]
	for row in cells:
		out.append("; ".join("%s: %s" % (h, v) for h, v in zip(headers, row) if v))
	for heading, lines in sections:
		out += ["", heading + ":", *["- " + line for line in lines]]
	return "\n".join(out) + "\n"

``n
## File: formatter.py
`py
"""Builds the spoken report from a template.

Pure Python: no NVDA imports, so everything here can be tested anywhere. A template is plain
text with variables such as $temp and $hum; unknown variables are left as they are. With several
sensors every per-sensor variable also exists with the sensor's two-digit position: $temp01 is
the temperature of the first sensor, $temp02 of the second. Without a number it is the first one.
"""

import re
from string import Template
from typing import Dict, List, Optional

from .store import Record

PER_DEVICE = ("device", "temp", "hum", "when", "time", "date", "battery", "mv")
_NUMBERABLE = re.compile(r"\$(%s)\b" % "|".join(PER_DEVICE))


def formatNumber(value: float, decimals: int) -> str:
	text = "%.*f" % (decimals, value)
	if float(text) == 0:
		text = text.lstrip("-")  # never speak "minus zero"
	return text


def buildValues(
	record: Optional[Record],
	deviceName: str,
	ageText: str,
	fahrenheit: bool,
	temperatureDecimals: int,
	humidityDecimals: int,
) -> Dict[str, str]:
	"""The template variables of one sensor. Values that are not known are empty."""
	values = {"device": deviceName, "when": ageText, "unit": "F" if fahrenheit else "C"}
	if record is None:
		values.update(temp="", hum="", time="", date="", battery="", mv="")
		return values
	reading = record.reading
	temperature = reading.temperature * 9 / 5 + 32 if fahrenheit else reading.temperature
	values.update(
		temp=formatNumber(temperature, temperatureDecimals),
		hum=formatNumber(reading.humidity, humidityDecimals),
		time=record.when.strftime("%H:%M"),
		date=record.when.strftime("%Y-%m-%d"),
		battery="" if reading.batteryPct is None else str(reading.batteryPct),
		mv="" if reading.batteryMv is None else str(reading.batteryMv),
	)
	return values


def mergeValues(perDevice: List[Dict[str, str]]) -> Dict[str, str]:
	"""One dictionary for all sensors: numbered variables for each, plain ones for the first."""
	merged: Dict[str, str] = {}
	if perDevice:
		merged["unit"] = perDevice[0]["unit"]
	for number, values in enumerate(perDevice, 1):
		for name in PER_DEVICE:
			merged["%s%02d" % (name, number)] = values[name]
			if number == 1:
				merged[name] = values[name]
	return merged


def suffixVariables(text: str, number: int) -> str:
	"""Turns $temp into $temp01 (and so on) for the sensor at the given position."""
	return _NUMBERABLE.sub(lambda match: match.group(0) + "%02d" % number, text)


def render(template: str, values: Dict[str, str]) -> str:
	return Template(template).safe_substitute(values).strip()


def encodeTemplate(text: str) -> str:
	"""A template as one line for the configuration file: a new line becomes \\n."""
	text = text.replace("\r\n", "\n").replace("\r", "\n")
	return text.replace("\\", "\\\\").replace("\n", "\\n")


def decodeTemplate(text: str) -> str:
	return re.sub(r"\\(.)", lambda match: "\n" if match.group(1) == "n" else match.group(1), text)

``n
## File: hwdialog.py
`py
"""The base of the windows that connect to one sensor and read it, and the texts that they share."""

import threading

import addonHandler
import tones
import ui
import wx
from logHandler import log

from . import deviceclient, devicecfg

addonHandler.initTranslation()

# Milliseconds between two beeps while the connection is tried.
_BEEP_MS = 1500

def errorText(result: deviceclient.ReadResult) -> str:
	if result.error == deviceclient.REFUSED:
		return result.detail
	if result.written:
		# Translators: Shown when the connection failed after a write was started. {detail} is the technical reason.
		return _(
			"The connection failed while writing ({detail}). The sensor may or may not have the new value. "
			"Read again to see what it holds."
		).format(detail=result.detail)
	if result.error == deviceclient.BUSY:
		# Translators: Shown when a sensor is read while another reading is still going on.
		return _("Another reading of a sensor is still going on. Wait a few seconds and read again.")
	if result.error == deviceclient.UNAVAILABLE:
		# Translators: Shown when the Bluetooth library of NVDA cannot be loaded.
		return _("The Bluetooth library of NVDA could not be loaded.")
	# Translators: Shown when a sensor could not be read. {detail} is the technical reason.
	return _(
		"The sensor could not be read ({detail}).\n"
		"Make sure that it is in range, that its battery is not low (a sensor with less than about 40 percent of "
		"battery often refuses a connection), that Bluetooth audio (speakers, headphones) is disconnected, and that "
		"no other program, for example the PVVX web page, is connected to it. Then read again."
	).format(detail=result.detail)


def connectingText() -> str:
	# Translators: Shown while a sensor is being connected to.
	return _(
		"Connecting to the sensor. This can take up to three minutes: a beep sounds every second and a half while "
		"it is tried. Close this window to stop. Disconnect Bluetooth audio (speakers, headphones) first: it slows "
		"the connection down a lot, and may stop it. While it is connected the sensor does not send readings."
	)


class ReadingDialog(wx.Dialog):
	"""A window that connects to one sensor and reads it. The connection is tried again and again (up to three
	minutes), a beep sounds meanwhile, and closing the window stops it. The window that derives from this one shows
	what was read: it makes setStatus, showResult and showError."""

	def __init__(self, parent, title, address, plugin=None):
		super().__init__(parent, title=title)
		self._address = address
		self._plugin = plugin
		self._cancel = threading.Event()
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self.onBeepTimer, self._timer)
		self._closed = False
		self._busy = False
		self._records = 0
		self._writing = False
		self._written = ()
		self._token = 0

	def setStatus(self, text: str) -> None:
		raise NotImplementedError

	def showResult(self, result) -> None:
		raise NotImplementedError

	def showError(self, text: str) -> None:
		raise NotImplementedError

	def _start(self, records: int = 0, write=None) -> None:
		if self._busy:
			# Translators: Spoken when the sensor is read again while it is still being read.
			ui.message(_("Still reading the sensor"))
			return
		self._busy = True
		self._token += 1
		token = self._token
		self._cancel = threading.Event()
		self._records = records
		self._writing = write is not None
		self._written = ()
		self._timer.Start(_BEEP_MS)  # a beep tells that the connection is still being tried
		self.setStatus(connectingText())
		deviceclient.read(
			self._address,
			lambda result: wx.CallAfter(self._onResult, token, result),
			(devicecfg.CMD_TIME,) if records else devicecfg.READ_COMMANDS,
			cancel=self._cancel,
			log=getattr(self._plugin, "diagnostic", None),
			device=self._plugin.bleDevice(self._address) if hasattr(self._plugin, "bleDevice") else None,
			records=records,
			**({"write": write} if write is not None else {}),
		)

	def onBeepTimer(self, evt):
		if self._busy and not self._closed:
			tones.beep(660, 40)

	def _onResult(self, token, result) -> None:
		if self._closed or token != self._token:
			return
		try:
			self._busy = False
			self._timer.Stop()
			self._written = result.written
			if result.error:
				log.info("XiaomiThermoStat: TEMP sensor read failed: %s %s" % (result.error, result.detail))
				self.showError(errorText(result))
				if self._writing:
					# Translators: Spoken when a value could not be written to a sensor.
					message = _("Writing failed")
				else:
					# Translators: Spoken when a sensor could not be read.
					message = _("Reading failed")
			else:
				spoken = self.showResult(result)
				# Translators: Spoken when the settings of a sensor were read.
				message = spoken or _("Reading finished")
			ui.message(message)
		except RuntimeError as e:
			if "deleted" not in str(e):
				raise

	def EndModal(self, code):
		self._closed = True
		self._cancel.set()
		self._timer.Stop()
		super().EndModal(code)

``n
## File: importer.py
`py
"""Fills gaps in the stored readings from the memory of the sensors.

For each sensor the newest records of its memory are read over a connection, their times are corrected with the
difference of the clock of the sensor measured in the same connection, and the store adds those that fall into
storage intervals that have no reading. Records without a set clock are useless and are not added.

The work runs in a thread of its own. No NVDA and no wx modules here.
"""

import math
import threading
import time
from typing import Callable, Dict, Sequence, Tuple

from . import deviceclient, devicecfg

DAYS = 7  # how far back the memory is used
MAX_RECORDS = 2000
_HEAR_SECONDS = 90.0  # how long to wait until the scanner has heard the sensor
_BUSY_PAUSE = 10.0
_BUSY_TRIES = 30
_RETRY_PAUSE = 3.0
_YEAR_2000 = 946684800

# The outcome of one sensor: (status, number of readings added).
ADDED, NO_CLOCK, OFF, FAILED = "added", "noclock", "off", "failed"


def _config(replies):
	data = replies.get(devicecfg.CMD_CONFIG, replies.get(devicecfg.CMD_CONFIG_ALT))
	return devicecfg.parseConfig(data) if data is not None else None


def recordCount(replies: Dict[int, bytes]) -> int:
	"""How many records cover the last days; 0 when the sensor records nothing or did not say."""
	config = _config(replies)
	if config is None or not config.recordSeconds:
		return 0
	return min(MAX_RECORDS, int(math.ceil(DAYS * 86400.0 / config.recordSeconds)) + 1)


def samplesFrom(records, replies: Dict[int, bytes], now: float, localOffset: float):
	"""(time, temperature, humidity, millivolts) of the records of the last days, with the time of this computer.
	None when the clock of the sensor is not known.

	The clock of the sensor holds the local time counted as UTC. It drifts, so the difference measured now is
	taken in proportion to the time since the clock was set; records from before that are not corrected."""
	clock = replies.get(devicecfg.CMD_TIME)
	if clock is None or len(clock) < 4:
		return None
	sensorNow = int.from_bytes(clock[:4], "little")
	if sensorNow < _YEAR_2000:
		return None
	delta = sensorNow - (now + localOffset)
	setAt = int.from_bytes(clock[4:8], "little") if len(clock) >= 8 else 0
	result = []
	for data in records:
		record = devicecfg.parseRecord(data)
		if record is None or not _YEAR_2000 <= record.time <= sensorNow:
			continue
		if _YEAR_2000 <= setAt < sensorNow:
			share = max(0.0, (record.time - setAt) / (sensorNow - setAt))
		else:
			share = 1.0
		when = record.time - delta * share - localOffset
		if when >= now - DAYS * 86400.0:
			result.append((when, record.temperature, record.humidity, record.millivolts))
	return result


def _read(address: str, device, cancel: threading.Event, log):
	"""The result of one connection, or None when cancelled."""
	for attempt in range(_BUSY_TRIES):
		done, got = threading.Event(), []
		deviceclient.read(
			address,
			lambda result: (got.append(result), done.set()),
			(devicecfg.CMD_CONFIG, devicecfg.CMD_TIME),
			cancel=cancel,
			log=log,
			device=device,
			records=recordCount,
		)
		while not done.wait(1.0):
			if cancel.is_set():
				return None
		if got[0].error != deviceclient.BUSY:
			return got[0]
		if cancel.wait(_BUSY_PAUSE):
			return None
	return got[0]


def importSensor(store, address: str, interval: float, device, cancel: threading.Event, log=None):
	"""(status, readings added) for one sensor, or None when cancelled."""
	for attempt in (1, 2):
		result = _read(address, device, cancel, log)
		if result is not None and log is not None:
			log("attempt %d: error=%r detail=%r config=%s wanted=%d records=%d" % (
				attempt, result.error, result.detail, _config(result.replies) is not None,
				recordCount(result.replies), len(result.records)))
		# Once more when the connection worked but something was missing, or it broke off. Not after a connection that
		# was tried for minutes.
		if attempt == 2 or result is None or result.error == deviceclient.CANCELLED or " attempts" in result.detail:
			break
		config = _config(result.replies)
		if not result.error and config is not None and (result.records or not recordCount(result.replies)):
			break
		if cancel.wait(_RETRY_PAUSE):
			return None
	if result is None or result.error == deviceclient.CANCELLED:
		return None
	if result.error:
		return FAILED, 0
	if _config(result.replies) is None:
		return FAILED, 0
	if not recordCount(result.replies):
		return OFF, 0
	now = result.clockAt or time.time()
	samples = samplesFrom(result.records, result.replies, now, time.localtime().tm_gmtoff or 0)
	if samples is None:
		return NO_CLOCK, 0
	if not result.records:
		return FAILED, 0
	try:
		return ADDED, store.merge(address, samples, interval)
	except OSError:
		return FAILED, 0


def run(
	store,
	sensors: Sequence[Tuple[object, float]],
	bleDevice: Callable[[str], object],
	report: Callable[[object, str, int], None],
	cancel: threading.Event,
	log=None,
) -> None:
	"""sensors: (Device, storage interval in seconds). One after the other; report gets the outcome of each."""
	for sensor, interval in sensors:
		deadline = time.monotonic() + _HEAR_SECONDS
		while bleDevice(sensor.address) is None and time.monotonic() < deadline:
			if cancel.wait(2.0):
				return
		outcome = importSensor(store, sensor.address, interval, bleDevice(sensor.address), cancel, log)
		if outcome is None:
			return
		report(sensor, *outcome)

``n
## File: intervals.py
`py
"""The time between two stored readings: a number and a unit (seconds, minutes, hours).

Pure Python apart from the translation hook. The interval is kept in seconds everywhere else.
"""

import addonHandler

addonHandler.initTranslation()

# A sensor measures about every 10 seconds, so a shorter interval would only store the same reading again, and
# the file would grow without telling anything new.
MIN_SECONDS = 10
# The largest number the field accepts. There is no limit of the interval itself.
MAX_VALUE = 999999
_UNIT_SECONDS = (1, 60, 3600)


def unitNames():
	return (
		# Translators: A unit of time in the choice of the storage interval.
		_("seconds"),
		# Translators: A unit of time in the choice of the storage interval.
		_("minutes"),
		# Translators: A unit of time in the choice of the storage interval.
		_("hours"),
	)


def split(seconds: int):
	"""(number, index of the unit) that show an interval: the largest unit that divides it exactly."""
	seconds = max(int(seconds), 1)
	for index in (2, 1):
		if seconds % _UNIT_SECONDS[index] == 0:
			return seconds // _UNIT_SECONDS[index], index
	return seconds, 0


def join(number: int, unitIndex: int) -> int:
	"""The interval in seconds, never shorter than MIN_SECONDS."""
	return max(MIN_SECONDS, int(number) * _UNIT_SECONDS[unitIndex])


def minimumNumber(unitIndex: int) -> int:
	"""The smallest number that the field accepts for a unit."""
	return MIN_SECONDS if unitIndex == 0 else 1


def describe(seconds: int) -> str:
	number, unitIndex = split(seconds)
	if unitIndex == 2:
		# Translators: An interval in hours. {count} is a number.
		return ngettext("{count} hour", "{count} hours", number).format(count=number)
	if unitIndex == 1:
		# Translators: An interval in minutes. {count} is a number.
		return ngettext("{count} minute", "{count} minutes", number).format(count=number)
	# Translators: An interval in seconds. {count} is a number.
	return ngettext("{count} second", "{count} seconds", number).format(count=number)

``n
## File: scanner.py
`py
"""Continuous BLE advertisement scanner running in its own thread.

Uses the bleak library that NVDA bundles. bleak is imported inside the thread, so a missing
or broken bleak never stops the add-on from loading. Callbacks run in the scanner thread:
they must not touch NVDA UI objects directly.
"""

import asyncio
import threading
from typing import Callable, Dict, Optional


class Scanner:
	def __init__(
		self,
		onAdvertisement: Callable[[str, Dict[str, bytes], Optional[int], Optional[str]], None],
		onFailure: Callable[[BaseException], None],
	):
		self._onAdvertisement = onAdvertisement
		self._onFailure = onFailure
		self._thread: Optional[threading.Thread] = None
		self._loop: Optional[asyncio.AbstractEventLoop] = None
		self._stopEvent: Optional[asyncio.Event] = None
		self._stopRequested = False
		# "active": the computer asks each sensor for its scan response too; "passive": it only listens.
		self.mode = "active"
		# The last BLEDevice heard of each address that sent service data (limited), for a connection to a sensor.
		self._devices: Dict[str, object] = {}

	@property
	def running(self) -> bool:
		thread = self._thread
		return thread is not None and thread.is_alive()

	def deviceFor(self, address: str) -> Optional[object]:
		"""The BLEDevice that was heard last with this address, or None."""
		return self._devices.get(address.upper())

	def start(self) -> None:
		if self.running:
			return
		self._stopRequested = False
		self._thread = threading.Thread(target=self._run, name="XiaomiThermoStatScanner", daemon=True)
		self._thread.start()

	def stop(self, timeout: float = 2.0) -> None:
		self._stopRequested = True
		loop, event = self._loop, self._stopEvent
		if loop is not None and event is not None:
			try:
				loop.call_soon_threadsafe(event.set)
			except RuntimeError:
				pass  # the loop is already closed
		thread = self._thread
		if thread is not None and thread is not threading.current_thread():
			thread.join(timeout)

	def _run(self) -> None:
		try:
			asyncio.run(self._main())
		except Exception as e:
			self._onFailure(e)
		finally:
			self._loop = None
			self._stopEvent = None

	async def _main(self) -> None:
		from bleak import BleakScanner

		def callback(device, advertisementData):
			if advertisementData.service_data:
				address = str(device.address).upper()
				if address in self._devices or len(self._devices) < 100:
					self._devices[address] = device
			self._onAdvertisement(
				device.address,
				advertisementData.service_data,
				advertisementData.rssi,
				getattr(advertisementData, "local_name", None),
			)

		self._loop = asyncio.get_running_loop()
		self._stopEvent = asyncio.Event()
		if self._stopRequested:
			return
		async with BleakScanner(detection_callback=callback, scanning_mode=self.mode):
			await self._stopEvent.wait()

``n
## File: sensorsdialog.py
`py
"""The dialog of the followed sensors: the list, and what can be done with each sensor (rename, remove, move, storage
interval, alert limits, advanced settings), and the dialogs for adding a sensor and for its storage interval.

The list is changed here and the result is read with chosen(); it is kept and saved when the Settings dialog is saved.
"""

import addonHandler
import gui
import tones
import ui
import wx
from gui import guiHelper
from gui.settingsDialogs import SettingsDialog

from . import advanced, alertsdialogs, alerts, intervals
from .devices import Device

addonHandler.initTranslation()

_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
# How often the list of detected sensors looks for new ones.
_PICKER_REFRESH_MS = 1500


class SensorPickerDialog(SettingsDialog):
	"""Lists the sensors heard since NVDA started and lets the user pick one."""

	# Translators: Title of the dialog that lists the detected thermometer sensors.
	title = _("Detected sensors")

	def __init__(self, parent, exclude=(), plugin=None):
		"""exclude: the addresses of the sensors that are in the list of followed sensors already."""
		self._plugin = plugin
		self.chosenAddress = ""
		self.chosenName = ""
		self._sensors = []
		self._exclude = {address.upper() for address in exclude}
		self._timer = None
		super().__init__(parent)

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		# Translators: Label of the list of detected thermometer sensors.
		self.sensorList = sHelper.addLabeledControl(
			_("&Sensors:"),
			wx.ListCtrl,
			style=wx.LC_REPORT | wx.LC_SINGLE_SEL,
			size=self.scaleSize((760, 150)),
		)
		for column, (title, width) in enumerate((
			# Translators: Column header in the list of detected sensors: the name the sensor advertises.
			(_("Name"), 140),
			# Translators: Column header in the list of detected sensors: the Bluetooth address.
			(_("Address"), 150),
			# Translators: Column header in the list of detected sensors.
			(_("Temperature"), 110),
			# Translators: Column header in the list of detected sensors.
			(_("Humidity"), 90),
			# Translators: Column header in the list of detected sensors: radio signal strength in dBm.
			(_("Signal"), 90),
			# Translators: Column header in the list of detected sensors: how long ago it was last heard.
			(_("Last heard"), 150),
		)):
			self.sensorList.InsertColumn(column, title, width=self.scaleSize(width))
		# Translators: Label of the button that reloads the list of detected sensors.
		self.refreshButton = sHelper.addItem(wx.Button(self, label=_("&Refresh")))
		self.refreshButton.Bind(wx.EVT_BUTTON, self.onRefresh)
		self._fillList()

	def postInit(self):
		self._updateOk()
		# The list looks for new sensors by itself, as the scanning goes on in the background.
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self.onTimer, self._timer)
		self._timer.Start(_PICKER_REFRESH_MS)
		if self._sensors:
			self._focusList()
			return
		plugin = self._plugin
		if plugin is not None and not plugin.isScanning:
			# Translators: Spoken when the sensor list is empty because scanning is switched off.
			text = _("Scanning is not running, so no sensors can be detected. Start scanning first.")
		else:
			# Translators: Spoken when the sensor list is empty although scanning is running. A beep tells when a
			# sensor appears.
			text = _(
				"No new sensors detected yet. Make sure the sensor is not connected to another program. "
				"The list updates by itself, and a beep tells when a sensor appears."
			)
		wx.CallAfter(ui.message, text)

	def _stopTimer(self) -> None:
		if self._timer is not None:
			self._timer.Stop()
			self._timer = None

	def Destroy(self):
		self._stopTimer()
		return super().Destroy()

	def onCancel(self, evt):
		self._stopTimer()
		super().onCancel(evt)

	def onTimer(self, evt):
		try:
			self._addNewSensors()
		except RuntimeError:
			self._stopTimer()  # the dialog is already gone

	def _updateOk(self) -> None:
		okButton = self.FindWindowById(wx.ID_OK)
		if okButton is not None:
			okButton.Enable(bool(self._sensors))

	def _fillList(self) -> None:
		self.sensorList.DeleteAllItems()
		self._sensors = []
		for sensor in self._detected():
			self._addRow(*sensor)

	def _detected(self):
		"""The sensors heard, strongest signal first, without those that are followed already."""
		plugin = self._plugin
		sensors = plugin.detectedSensors() if plugin is not None else []
		return [sensor for sensor in sensors if sensor[0].upper() not in self._exclude]

	def _addRow(self, address, record, rssi, name) -> None:
		from . import _ageOf, _describeAge

		index = self.sensorList.InsertItem(self.sensorList.GetItemCount(), name)
		self.sensorList.SetItem(index, 1, address)
		self.sensorList.SetItem(index, 2, "%.1f" % record.reading.temperature)
		self.sensorList.SetItem(index, 3, "%.0f%%" % record.reading.humidity)
		self.sensorList.SetItem(index, 4, "" if rssi is None else "%d dBm" % rssi)
		self.sensorList.SetItem(index, 5, _describeAge(_ageOf(record)))
		self._sensors.append((address, name))

	def _addNewSensors(self) -> None:
		"""Adds the sensors that were heard since the list was made, at its end, so that the list does not move under
		the user. A beep tells that there is something new."""
		known = {address for address, name in self._sensors}
		new = [sensor for sensor in self._detected() if sensor[0] not in known]
		if not new:
			return
		wasEmpty = not self._sensors
		for sensor in new:
			self._addRow(*sensor)
		if wasEmpty:
			self.sensorList.SetItemState(0, _SELECTED, _SELECTED)  # so that OK can use it; the focus is not moved
		self._updateOk()
		tones.beep(1000, 80)

	def _focusList(self) -> None:
		self.sensorList.SetFocus()
		self.sensorList.SetItemState(0, _SELECTED, _SELECTED)

	def onRefresh(self, evt):
		self._fillList()
		self._updateOk()
		if self._sensors:
			self._focusList()
		else:
			self.refreshButton.SetFocus()
			# Translators: Spoken when refreshing the sensor list finds no sensor.
			ui.message(_("No sensors detected"))

	def onOk(self, evt):
		self._stopTimer()
		index = self.sensorList.GetFirstSelected()
		if 0 <= index < len(self._sensors):
			self.chosenAddress, self.chosenName = self._sensors[index]
		super().onOk(evt)


class SensorIntervalDialog(wx.Dialog):
	"""The time between two stored readings of one sensor: the default one, or one of its own."""

	def __init__(self, parent, name, current, default):
		# Translators: Title of the dialog in which the storage interval of a sensor is chosen. {name} is the
		# name of the sensor.
		super().__init__(parent, title=_("Storage interval: {name}").format(name=name))
		self._default = default
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: Label of the choice between the default storage interval and an interval of its own.
		mainSizer.Add(wx.StaticText(self, label=_("&Interval:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.modeChoice = wx.Choice(
			self,
			choices=[
				# Translators: A choice of the storage interval of a sensor. {interval} is the interval of the
				# settings, for example "10 minutes".
				_("Use the default ({interval})").format(interval=intervals.describe(default)),
				# Translators: A choice of the storage interval of a sensor.
				_("Use an interval of my own"),
			],
		)
		self.modeChoice.SetSelection(1 if current else 0)
		mainSizer.Add(self.modeChoice, 0, wx.EXPAND | wx.ALL, 8)
		number, unit = intervals.split(current or default)
		# Translators: Label of the number of the storage interval of a sensor.
		mainSizer.Add(wx.StaticText(self, label=_("&Number:")), 0, wx.LEFT | wx.RIGHT, 8)
		self.numberEdit = wx.SpinCtrl(self, min=intervals.minimumNumber(unit), max=intervals.MAX_VALUE)
		self.numberEdit.SetValue(number)
		mainSizer.Add(self.numberEdit, 0, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of the unit of the storage interval of a sensor (seconds, minutes, hours).
		mainSizer.Add(wx.StaticText(self, label=_("&Unit:")), 0, wx.LEFT | wx.RIGHT, 8)
		self.unitChoice = wx.Choice(self, choices=list(intervals.unitNames()))
		self.unitChoice.SetSelection(unit)
		mainSizer.Add(self.unitChoice, 0, wx.EXPAND | wx.ALL, 8)
		mainSizer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.modeChoice.Bind(wx.EVT_CHOICE, self.onChange)
		self.unitChoice.Bind(wx.EVT_CHOICE, self.onUnit)
		self._update()
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.modeChoice.SetFocus()

	def _update(self) -> None:
		own = self.modeChoice.GetSelection() == 1
		self.numberEdit.Enable(own)
		self.unitChoice.Enable(own)

	def onChange(self, evt):
		self._update()

	def onUnit(self, evt):
		# Seconds cannot be shorter than the least interval; the other units start at one.
		self.numberEdit.SetRange(intervals.minimumNumber(self.unitChoice.GetSelection()), intervals.MAX_VALUE)

	def chosen(self) -> int:
		"""The interval in seconds, or 0 for the default one."""
		if self.modeChoice.GetSelection() != 1:
			return 0
		return intervals.join(self.numberEdit.GetValue(), self.unitChoice.GetSelection())


class SensorsDialog(wx.Dialog):
	"""The followed sensors. The list that is shown is a copy: chosen() gives (the sensors, the sensors whose stored
	readings are to be deleted) when the dialog was closed with OK."""

	def __init__(self, parent, plugin, devices, purge, defaultInterval, alertSettings, fahrenheit):
		# Translators: Title of the dialog of the followed sensors.
		super().__init__(parent, title=_("Sensors"))
		self._plugin = plugin
		self._pending = list(devices)
		# Sensors whose stored readings are deleted when the Settings dialog is saved.
		self._purge = set(purge)
		self._defaultInterval = defaultInterval  # seconds: the storage interval of a sensor that has none of its own
		self._alertSettings = alertSettings
		self._fahrenheit = fahrenheit
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of the list of followed sensors.
		self.deviceList = sHelper.addLabeledControl(
			_("S&ensors:"), wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=self.FromDIP((760, 160))
		)
		for column, (title, width) in enumerate((
			# Translators: Column header in the list of followed sensors: the position in the list.
			(_("Position"), 80),
			# Translators: Column header in the list of followed sensors: the name that is spoken.
			(_("Name"), 200),
			# Translators: Column header in the list of followed sensors: the Bluetooth address.
			(_("Address"), 170),
			# Translators: Column header in the list of followed sensors: the time between two stored readings.
			(_("Storage interval"), 140),
			# Translators: Column header in the list of followed sensors: whether the sensor has alerts of its own.
			(_("Alerts"), 110),
			# Translators: Column header in the list of followed sensors: the offsets of temperature and humidity that were read from the sensor.
			(_("Offsets"), 200),
		)):
			self.deviceList.InsertColumn(column, title, width=self.FromDIP(width))
		self.deviceList.Bind(wx.EVT_KEY_DOWN, self.onDeviceKey)
		self.deviceList.Bind(wx.EVT_CONTEXT_MENU, self.onDeviceContextMenu)
		for index in range(len(self._pending)):
			self.deviceList.InsertItem(index, "")
			self._setRow(index)
		if self._pending:
			self.deviceList.SetItemState(0, _SELECTED, _SELECTED)  # else the list has no current item
		# Translators: Label of a check box in the dialog of the sensors; it belongs to the selected sensor.
		self.importCheck = sHelper.addItem(wx.CheckBox(self, label=_("&Fill gaps from its memory at start and after a break")))
		self.importCheck.Bind(wx.EVT_CHECKBOX, self.onImportCheck)
		self.deviceList.Bind(wx.EVT_LIST_ITEM_FOCUSED, self.onDeviceFocused)
		if self._pending:
			self.importCheck.SetValue(self._pending[0].importMemory)
		else:
			self.importCheck.Disable()
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the dialog of the sensors that opens the list of detected sensors.
		self.addButton = bHelper.addButton(self, label=_("&Detect and add..."))
		self.addButton.Bind(wx.EVT_BUTTON, self.onAdd)
		# Translators: Label of a button in the dialog of the sensors that renames the selected sensor.
		self.renameButton = bHelper.addButton(self, label=_("&Rename..."))
		self.renameButton.Bind(wx.EVT_BUTTON, self.onRename)
		# Translators: Label of a button in the dialog of the sensors that removes the selected sensor.
		self.removeButton = bHelper.addButton(self, label=_("Remo&ve"))
		self.removeButton.Bind(wx.EVT_BUTTON, self.onRemove)
		# Translators: Label of a button in the dialog of the sensors that sets the storage interval of the selected sensor.
		self.intervalButton = bHelper.addButton(self, label=_("Stora&ge interval..."))
		self.intervalButton.Bind(wx.EVT_BUTTON, self.onSensorInterval)
		# Translators: Label of a button in the dialog of the sensors that sets the alert limits of the selected sensor.
		self.sensorAlertsButton = bHelper.addButton(self, label=_("Alert li&mits..."))
		self.sensorAlertsButton.Bind(wx.EVT_BUTTON, self.onSensorAlerts)
		# Translators: Label of a button in the dialog of the sensors that opens the advanced settings of the selected sensor.
		self.hardwareButton = bHelper.addButton(self, label=_("Advanced &BLE settings..."))
		self.hardwareButton.Bind(wx.EVT_BUTTON, self.onSensorHardware)
		# Translators: Label of a button that fills gaps of the selected sensor from its memory at once.
		self.importButton = bHelper.addButton(self, label=_("Import memory no&w"))
		self.importButton.Bind(wx.EVT_BUTTON, self.onImportNow)
		sHelper.addDialogDismissButtons(self.CreateButtonSizer(wx.OK | wx.CANCEL))
		mainSizer.Add(sHelper.sizer, 1, wx.EXPAND | wx.ALL, 8)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.deviceList.SetFocus()

	def chosen(self):
		"""(the sensors, the addresses of the sensors whose stored readings are to be deleted)."""
		return list(self._pending), set(self._purge)

	# The list of sensors ----------------------------------------------------------------

	def _setRow(self, index: int) -> None:
		from . import deviceLabel

		device = self._pending[index]
		self.deviceList.SetItem(index, 0, str(index + 1))
		self.deviceList.SetItem(index, 1, deviceLabel(device, index))
		self.deviceList.SetItem(index, 2, device.address)
		# Translators: In the list of followed sensors, the storage interval of a sensor that uses the default one.
		self.deviceList.SetItem(index, 3, intervals.describe(device.interval) if device.interval else _("Default"))
		self.deviceList.SetItem(index, 4, alerts.modeColumn(device.alertMode))
		self.deviceList.SetItem(index, 5, advanced.offsetsText(device.info))

	def _selectDevice(self, index: int) -> None:
		count = self.deviceList.GetItemCount()
		if not count:
			return
		index = max(0, min(index, count - 1))
		self.deviceList.SetFocus()
		self.deviceList.SetItemState(index, _SELECTED, _SELECTED)
		self.deviceList.EnsureVisible(index)

	def _addDevice(self, address: str, bleName: str) -> None:
		for index, device in enumerate(self._pending):
			if device.address == address:
				self._selectDevice(index)
				return
		self._pending.append(Device(address, bleName, bleName))  # the name that the sensor advertises is the first name
		self._purge.discard(address)
		index = self.deviceList.InsertItem(self.deviceList.GetItemCount(), "")
		self._setRow(index)
		self._selectDevice(index)

	def _renameDevice(self, index: int, name: str) -> None:
		self._pending[index] = self._pending[index]._replace(name=name.strip())
		self._setRow(index)

	def _removeDevice(self, index: int) -> None:
		del self._pending[index]
		self.deviceList.DeleteItem(index)
		for row in range(index, len(self._pending)):
			self._setRow(row)
		if self._pending:
			self._selectDevice(index)
		else:
			self.addButton.SetFocus()

	def _moveDevice(self, index: int, step: int) -> bool:
		target = index + step
		if not 0 <= target < len(self._pending):
			return False
		self._pending[index], self._pending[target] = self._pending[target], self._pending[index]
		self._setRow(index)
		self._setRow(target)
		self.deviceList.SetItemState(index, 0, _SELECTED)
		self.deviceList.SetItemState(target, _SELECTED, _SELECTED)
		self.deviceList.EnsureVisible(target)
		return True

	def onDeviceFocused(self, evt):
		index = evt.GetIndex()
		if 0 <= index < len(self._pending):
			self.importCheck.Enable(True)
			self.importCheck.SetValue(self._pending[index].importMemory)
		evt.Skip()

	def onImportCheck(self, evt):
		index = self.deviceList.GetFirstSelected()
		if 0 <= index < len(self._pending):
			self._pending[index] = self._pending[index]._replace(importMemory=bool(self.importCheck.GetValue()))

	def onImportNow(self, evt):
		index = self.deviceList.GetFirstSelected()
		if self._plugin is None or not 0 <= index < len(self._pending):
			return
		# Translators: Spoken when an import from the memory of a sensor starts.
		ui.message(_("Importing in the background"))
		self._plugin.importMemory([self._pending[index]], manual=True)

	def onDeviceKey(self, evt):
		keyCode = evt.GetKeyCode()
		if evt.ControlDown() and keyCode in (wx.WXK_UP, wx.WXK_DOWN):
			self._moveSelected(-1 if keyCode == wx.WXK_UP else 1)
			return
		if keyCode == wx.WXK_F2 and not evt.HasAnyModifiers():
			self._renameSelected()
			return
		if keyCode == wx.WXK_DELETE and not evt.HasAnyModifiers():
			self._removeSelected()
			return
		evt.Skip()

	def onDeviceContextMenu(self, evt):
		if self.deviceList.GetFirstSelected() < 0:
			return
		menu = wx.Menu()
		for label, handler in (
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("&Rename...\tF2"), self._renameSelected),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Remo&ve\tDelete"), self._removeSelected),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Move &up\tCtrl+Up"), lambda: self._moveSelected(-1)),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Move &down\tCtrl+Down"), lambda: self._moveSelected(1)),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Storage &interval..."), self._intervalSelected),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Alert &limits..."), self._alertSelected),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Advanced &BLE settings..."), self._hardwareSelected),
		):
			item = menu.Append(wx.ID_ANY, label)
			self.Bind(wx.EVT_MENU, lambda e, handler=handler: handler(), item)
		self.deviceList.PopupMenu(menu)
		menu.Destroy()

	def _moveSelected(self, step: int) -> None:
		index = self.deviceList.GetFirstSelected()
		if index >= 0:
			self._moveDevice(index, step)

	def _removeSelected(self) -> None:
		from . import deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		name = deviceLabel(device, index)
		answer = gui.messageBox(
			# Translators: Question before a sensor is removed from the list of followed sensors. {name} is its name.
			_("Remove the sensor {name} from the list?").format(name=name),
			# Translators: Title of the questions before a sensor is removed from the list.
			_("Remove sensor"),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		)
		if answer != wx.YES:
			return
		plugin = self._plugin
		if plugin is not None and plugin.hasReadings(device.address):
			answer = gui.messageBox(
				# Translators: Second question before a sensor is removed. {name} is its name.
				_(
					"Also delete all the readings that are stored for {name}? This cannot be undone. "
					"They are deleted when you press OK or Apply, and kept if you cancel."
				).format(name=name),
				# Translators: Title of the second question before a sensor is removed.
				_("Delete stored readings"),
				wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
				self,
			)
			if answer == wx.YES:
				self._purge.add(device.address)
		self._removeDevice(index)

	def onAdd(self, evt):
		dialog = SensorPickerDialog(self, [device.address for device in self._pending], self._plugin)
		if dialog.ShowModal() == wx.ID_OK and dialog.chosenAddress:
			self._addDevice(dialog.chosenAddress, dialog.chosenName)

	def onRename(self, evt):
		self._renameSelected()

	def _renameSelected(self) -> None:
		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		dialog = wx.TextEntryDialog(
			self,
			# Translators: Message of the dialog that renames a sensor.
			_("Name of this sensor, for example the room it is in. Leave it empty for the default name."),
			# Translators: Title of the dialog that renames a sensor.
			_("Rename sensor"),
			value=self._pending[index].name,
		)
		if dialog.ShowModal() == wx.ID_OK:
			self._renameDevice(index, dialog.GetValue())
		dialog.Destroy()
		self._selectDevice(index)

	def onRemove(self, evt):
		self._removeSelected()

	def onSensorInterval(self, evt):
		self._intervalSelected()

	def _intervalSelected(self) -> None:
		from . import deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = SensorIntervalDialog(self, deviceLabel(device, index), device.interval, self._defaultInterval)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._pending[index] = device._replace(interval=dialog.chosen())
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)

	def onSensorAlerts(self, evt):
		self._alertSelected()

	def _alertSelected(self) -> None:
		from . import deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = alertsdialogs.SensorAlertsDialog(
			self,
			deviceLabel(device, index),
			device,
			self._alertSettings,
			self._fahrenheit,
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				mode, limits = dialog.chosen()
				self._pending[index] = device._replace(alertMode=mode, limits=limits)
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)

	def onSensorHardware(self, evt):
		self._hardwareSelected()

	def _hardwareSelected(self) -> None:
		from . import advdialog, deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = advdialog.SensorAdvancedDialog(
			self, deviceLabel(device, index), device.address, self._plugin, self._pending
		)
		try:
			dialog.ShowModal()
			if dialog.info:  # what was read is kept with the sensor (saved with OK or Apply)
				self._pending[index] = self._pending[index]._replace(info=dialog.info)
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)

``n
## File: settings.py
`py
# XiaomiThermoStat: the settings panel.

import addonHandler
import config
import gui
import wx
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import NVDASettingsDialog, SettingsPanel

from . import alertsdialogs, alerts, formatter, intervals

addonHandler.initTranslation()

_SECTION = "XiaomiThermoStat"
_plugin = None  # the running GlobalPlugin, set by register()
# The shortcut key of each template variable in the Insert variable menu: a letter of its name.
_VARIABLE_KEYS = {
	"device": "d", "temp": "t", "hum": "h", "when": "w", "time": "i", "date": "a", "battery": "b", "mv": "m",
	"unit": "u",
}


def register(plugin) -> None:
	"""Adds the XiaomiThermoStat category to NVDA's Settings dialog."""
	global _plugin
	_plugin = plugin
	if XiaomiThermoStatSettingsPanel not in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.append(XiaomiThermoStatSettingsPanel)


def unregister() -> None:
	"""Removes the XiaomiThermoStat category again (plugin termination)."""
	global _plugin
	_plugin = None
	if XiaomiThermoStatSettingsPanel in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.remove(XiaomiThermoStatSettingsPanel)


def openSettings() -> None:
	"""Opens NVDA's Settings dialog on the XiaomiThermoStat category."""
	wx.CallAfter(gui.mainFrame.popupSettingsDialog, NVDASettingsDialog, XiaomiThermoStatSettingsPanel)


def _variables():
	"""The template variables: (name, description) of the per-sensor ones, then the others."""
	return [
		# Translators: Description of a template variable: the name of the sensor.
		("device", _("sensor name")),
		# Translators: Description of a template variable.
		("temp", _("temperature")),
		# Translators: Description of a template variable.
		("hum", _("humidity")),
		# Translators: Description of a template variable: how long ago the reading was made.
		("when", _("how long ago the reading was made")),
		# Translators: Description of a template variable.
		("time", _("time of the reading (hh:mm)")),
		# Translators: Description of a template variable.
		("date", _("date of the reading")),
		# Translators: Description of a template variable.
		("battery", _("battery percent")),
		# Translators: Description of a template variable.
		("mv", _("battery millivolts")),
	]


class XiaomiThermoStatSettingsPanel(SettingsPanel):
	# Translators: Title of the add-on's category in NVDA's Settings dialog.
	title = _("XiaomiThermoStat")

	def makeSettings(self, settingsSizer):
		from . import defaultTemplateText

		section = config.conf[_SECTION]
		plugin = _plugin
		self._pending = list(plugin.devices) if plugin is not None else []
		# Sensors whose stored readings are deleted when OK or Apply is pressed.
		self._purge = set()
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		# Translators: Label of a check box in the XiaomiThermoStat settings.
		self.autoStartCheckBox = sHelper.addItem(wx.CheckBox(self, label=_("&Start scanning when NVDA starts")))
		self.autoStartCheckBox.SetValue(section["autoStart"])
		# Translators: Label of a check box in the XiaomiThermoStat settings: the readings of months that are over are compressed.
		self.compressCheckBox = sHelper.addItem(
			wx.CheckBox(self, label=_("Compress the readings of past months to &free disk space"))
		)
		self.compressCheckBox.SetValue(section["compressOldData"])
		# Translators: Label of a choice in the XiaomiThermoStat settings: how the computer listens for the sensors.
		self.scanModeChoice = sHelper.addLabeledControl(
			_("Bluetooth scanning mode:"),
			wx.Choice,
			# Translators: Choices of the scanning mode: the default one, and the one that only listens.
			choices=[_("Active (default)"), _("Passive (listens only)")],
		)
		self.scanModeChoice.SetSelection(1 if section["scanMode"] == "passive" else 0)
		self._alertSettings = alerts.loadSettings(section)
		number, unit = intervals.split(section["storeIntervalSeconds"])
		# Translators: Label of a number field in the XiaomiThermoStat settings: the time between two stored readings
		# (the unit is chosen in the next field).
		self.intervalEdit = sHelper.addLabeledControl(
			_("Store a reading every (&number):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=intervals.minimumNumber(unit),
			max=intervals.MAX_VALUE,
			initial=number,
		)
		# Translators: Label of a choice in the XiaomiThermoStat settings: the unit of the time between two stored readings.
		self.intervalUnitChoice = sHelper.addLabeledControl(_("Interval unit:"), wx.Choice, choices=list(intervals.unitNames()))
		self.intervalUnitChoice.SetSelection(unit)
		self.intervalUnitChoice.Bind(wx.EVT_CHOICE, self.onIntervalUnit)
		# Translators: Label of a choice in the XiaomiThermoStat settings: Celsius or Fahrenheit.
		self.unitChoice = sHelper.addLabeledControl(
			_("Temperature &unit:"),
			wx.Choice,
			# Translators: A temperature unit choice.
			choices=[_("Celsius"), _("Fahrenheit")],
		)
		self.unitChoice.SetSelection(1 if section["temperatureUnit"] == "fahrenheit" else 0)
		# Translators: Label of a number field in the XiaomiThermoStat settings: digits after the decimal point.
		self.temperatureDecimalsEdit = sHelper.addLabeledControl(
			_("Temperature decimal &places:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=2,
			initial=section["temperatureDecimals"],
		)
		# Translators: Label of a number field in the XiaomiThermoStat settings: digits after the decimal point.
		self.humidityDecimalsEdit = sHelper.addLabeledControl(
			_("&Humidity decimal places:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=2,
			initial=section["humidityDecimals"],
		)
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the dialog of the sensors.
		self.sensorsButton = sHelper.addItem(wx.Button(self, label=_("S&ensors...")))
		self.sensorsButton.Bind(wx.EVT_BUTTON, self.onSensors)
		# Translators: Label of a multi-line field in the XiaomiThermoStat settings: the template of the spoken reading.
		self.templateEdit = sHelper.addLabeledControl(
			_("Message &template:"),
			wx.TextCtrl,
			style=wx.TE_MULTILINE,
			size=self.scaleSize((560, 90)),
		)
		template = formatter.decodeTemplate(section["template"]).strip()
		self.templateEdit.SetValue(template or defaultTemplateText(len(self._pending)))
		self.templateEdit.Bind(wx.EVT_CHAR_HOOK, self.onTemplateCharHook)
		self.templateEdit.Bind(wx.EVT_CONTEXT_MENU, self.onTemplateContextMenu)
		self.templateEdit.Bind(wx.EVT_TEXT, self.onPreviewChange)
		# Translators: Label of a button in the XiaomiThermoStat settings that inserts a template variable.
		self.insertButton = sHelper.addItem(wx.Button(self, label=_("&Insert variable...")))
		self.insertButton.Bind(wx.EVT_BUTTON, self.onInsertVariable)
		# Translators: Label of a read-only field in the XiaomiThermoStat settings: how the spoken message will sound.
		self.previewEdit = sHelper.addLabeledControl(
			_("Previe&w:"),
			wx.TextCtrl,
			style=wx.TE_MULTILINE | wx.TE_READONLY,
			size=self.scaleSize((560, 90)),
		)
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the dialog of the alerts.
		self.alertsButton = sHelper.addItem(wx.Button(self, label=_("A&lerts...")))
		self.alertsButton.Bind(wx.EVT_BUTTON, self.onAlerts)
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the statistics window.
		self.statsButton = sHelper.addItem(wx.Button(self, label=_("&Open statistics...")))
		self.statsButton.Bind(wx.EVT_BUTTON, self.onOpenStatistics)
		self.unitChoice.Bind(wx.EVT_CHOICE, self.onPreviewChange)
		for edit in (self.temperatureDecimalsEdit, self.humidityDecimalsEdit):
			edit.Bind(wx.EVT_SPINCTRL, self.onPreviewChange)
			edit.Bind(wx.EVT_TEXT, self.onPreviewChange)
		self._updatePreview()

	# The sensors -------------------------------------------------------------------------

	def onSensors(self, evt):
		from . import sensorsdialog

		dialog = sensorsdialog.SensorsDialog(
			self,
			_plugin,
			self._pending,
			self._purge,
			intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection()),
			self._alertSettings,
			self.unitChoice.GetSelection() == 1,
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._setSensors(*dialog.chosen())
		finally:
			dialog.Destroy()
		self.sensorsButton.SetFocus()

	def _setSensors(self, devices, purge) -> None:
		"""The sensors as the dialog of the sensors left them; they are saved with the settings."""
		self._pending = list(devices)
		self._purge = set(purge)
		self._updatePreview()

	def onAlerts(self, evt):
		dialog = alertsdialogs.AlertsDialog(
			self, self._alertSettings, self.unitChoice.GetSelection() == 1, _plugin
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._alertSettings = dialog.chosen()
		finally:
			dialog.Destroy()
		self.alertsButton.SetFocus()

	def onIntervalUnit(self, evt):
		# Seconds cannot be shorter than the least interval; the other units start at one.
		self.intervalEdit.SetRange(intervals.minimumNumber(self.intervalUnitChoice.GetSelection()), intervals.MAX_VALUE)

	def onOpenStatistics(self, evt):
		from . import statswindow

		plugin = _plugin
		if plugin is not None:
			statswindow.showStatistics(plugin, self)

	# The template -----------------------------------------------------------------------

	def onTemplateCharHook(self, evt):
		if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			evt.DoAllowNextEvent()  # a new line in the template, not "OK" of the whole dialog
		else:
			evt.Skip()

	def _insertText(self, text: str) -> None:
		self.templateEdit.WriteText(text)
		self.templateEdit.SetFocus()

	def _addInsertItem(self, menu, text: str, description: str, key: str = "") -> None:
		label = text
		at = text.find(key, 1) if key else -1
		if at > 0:  # the letter of the variable name that is the shortcut key of the item
			label = text[:at] + "&" + text[at:]
		item = menu.Append(wx.ID_ANY, "%s: %s" % (label, description))
		self.Bind(wx.EVT_MENU, lambda evt, text=text: self._insertText(text), item)

	def _buildVariableMenu(self):
		from . import deviceLabel

		menu = wx.Menu()
		variables = _variables()
		for name, description in variables:
			self._addInsertItem(menu, "$" + name, description, _VARIABLE_KEYS.get(name, ""))
		# Translators: Description of the template variable that holds the temperature unit, C or F.
		self._addInsertItem(menu, "$unit", _("C or F"), _VARIABLE_KEYS["unit"])
		for index, device in enumerate(self._pending):
			submenu = wx.Menu()
			for name, description in variables:
				self._addInsertItem(
					submenu, "$%s%02d" % (name, index + 1), description, _VARIABLE_KEYS.get(name, "")
				)
			# Translators: Name of a submenu of the template variables of one sensor. {number} is the position
			# of the sensor and {name} its name.
			title = _("Sensor {number}: {name}").format(
				number=index + 1, name=deviceLabel(device, index).replace("&", "&&")
			)
			# The digit of the position is the shortcut key of the submenu (for the first nine sensors).
			menu.AppendSubMenu(submenu, "&%d. %s" % (index + 1, title) if index < 9 else title)
		return menu

	def onInsertVariable(self, evt):
		menu = self._buildVariableMenu()
		self.insertButton.PopupMenu(menu, (0, self.insertButton.GetSize().height))
		menu.Destroy()

	def onTemplateContextMenu(self, evt):
		menu = self._buildVariableMenu()
		self.templateEdit.PopupMenu(menu)
		menu.Destroy()

	def onPreviewChange(self, evt):
		self._updatePreview()
		evt.Skip()

	def _updatePreview(self) -> None:
		from . import deviceLabel

		plugin = _plugin
		if plugin is None:
			return
		self.previewEdit.SetValue(
			plugin.previewReport(
				self.templateEdit.GetValue(),
				self.unitChoice.GetSelection() == 1,
				self.temperatureDecimalsEdit.GetValue(),
				self.humidityDecimalsEdit.GetValue(),
				[deviceLabel(device, index) for index, device in enumerate(self._pending)],
			)
		)

	# Saving -----------------------------------------------------------------------------

	def onSave(self):
		from . import defaultTemplateText

		section = config.conf[_SECTION]
		section["autoStart"] = self.autoStartCheckBox.GetValue()
		section["compressOldData"] = self.compressCheckBox.GetValue()
		section["scanMode"] = "passive" if self.scanModeChoice.GetSelection() == 1 else "active"
		section["storeIntervalSeconds"] = intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection())
		section["temperatureUnit"] = "fahrenheit" if self.unitChoice.GetSelection() == 1 else "celsius"
		section["temperatureDecimals"] = self.temperatureDecimalsEdit.GetValue()
		section["humidityDecimals"] = self.humidityDecimalsEdit.GetValue()
		plugin = _plugin
		counts = {len(self._pending)}
		if plugin is not None:
			counts.add(len(plugin.devices))
		text = self.templateEdit.GetValue()
		if not text.strip() or text.strip() in {defaultTemplateText(count) for count in counts}:
			section["template"] = ""
		else:
			section["template"] = formatter.encodeTemplate(text)
		if plugin is None:
			alerts.saveSettings(section, self._alertSettings)
			return
		alerts.saveSettings(section, plugin.installAlertSounds(self._alertSettings))
		plugin.reloadSettings()
		if self._pending != plugin.devices:
			plugin.setDevices(self._pending)
		for address in sorted(self._purge):
			if all(device.address != address for device in self._pending):
				plugin.deleteReadings(address)
		self._purge.clear()

``n
## File: stats.py
`py
"""Statistics of the stored readings: summaries, periods and the tables that the statistics window shows.

Pure Python apart from the translation hook: no wx and no NVDA modules, so everything here can be tested
anywhere. Times are epoch seconds; days, months and hours are those of the local time of this computer.

Averages are weighted by time: a reading counts until the next one, but for at most GAP_FACTOR times the usual
spacing of the readings, so a period without data (the computer was off, the sensor was out of range) does not
count. The same weights give the coverage and the shares of time.
"""

import heapq
import math
import operator
import statistics
from array import array
from bisect import bisect_left
from itertools import repeat
from datetime import date, datetime, time, timedelta
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import addonHandler

from . import formatter
from .alerts import isOutside
from .devices import Limits
from .store import Sample, Series

addonHandler.initTranslation()

DAY = 86400.0
DEFAULT_SPACING = 600.0  # seconds between two readings when there are too few to tell
GAP_FACTOR = 3  # a gap longer than this many usual spacings is a period without data
COMFORT_LOW, COMFORT_HIGH = 30.0, 50.0  # relative humidity (percent) that is usually called healthy
HIGH_HUMIDITY = 70.0
BATTERY_REPLACED_RISE = 22  # points above the lowest level: the battery was replaced
BATTERY_MIN_DAYS = 3.0
BATTERY_MIN_DROP = 5  # points
STABLE_RANGE = 0.3  # degrees Celsius: a smaller change of the average is "stable"

PERIODS = ("24h", "7d", "30d", "month", "year", "all", "custom")
VIEWS = ("readings", "day", "hour", "month", "gaps")

_when = operator.attrgetter("when")


# Psychrometrics ----------------------------------------------------------------------------

def saturationPressure(celsius: float) -> float:
	"""Saturation vapour pressure in hPa (Magnus). Every derived value uses this one function."""
	return 6.112 * math.exp(17.62 * celsius / (243.12 + celsius))


def dewPoint(celsius: float, humidity: float) -> Optional[float]:
	if humidity <= 0:
		return None
	g = math.log(humidity / 100.0) + 17.62 * celsius / (243.12 + celsius)
	return 243.12 * g / (17.62 - g)


def absoluteHumidity(celsius: float, humidity: float) -> float:
	"""Grams of water vapour per cubic metre of air."""
	return 216.7 * saturationPressure(celsius) * humidity / 100.0 / (273.15 + celsius)


# Display ------------------------------------------------------------------------------------

class Fmt(NamedTuple):
	"""How numbers are shown: the unit and the decimals of the settings."""

	fahrenheit: bool = False
	temperatureDecimals: int = 1
	humidityDecimals: int = 0

	def temp(self, celsius: Optional[float]) -> str:
		if celsius is None:
			return ""
		value = celsius * 9 / 5 + 32 if self.fahrenheit else celsius
		return formatter.formatNumber(value, self.temperatureDecimals)

	def delta(self, celsius: Optional[float]) -> str:
		"""A difference of temperatures: no offset in Fahrenheit."""
		if celsius is None:
			return ""
		value = celsius * 9 / 5 if self.fahrenheit else celsius
		return formatter.formatNumber(value, self.temperatureDecimals)

	def hum(self, value: Optional[float]) -> str:
		return "" if value is None else formatter.formatNumber(value, self.humidityDecimals)


def _clock(epoch: Optional[float]) -> str:
	return "" if epoch is None else datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M")


def _clockSeconds(epoch: float) -> str:
	return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")


def _iso(epoch: Optional[float]) -> Optional[str]:
	return None if epoch is None else datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def _percent(share: Optional[float]) -> str:
	return "" if share is None else "%d%%" % round(share * 100)


def _round(value, digits: int = 2):
	return None if value is None else round(value, digits)


def _percentValue(share: Optional[float]):
	return None if share is None else round(share * 100, 1)


def formatDuration(seconds: Optional[float]) -> str:
	if seconds is None:
		return ""
	if seconds >= 2 * DAY:
		days = round(seconds / DAY, 1)
		# Translators: A duration in days, for example "2.5 days".
		return _("{days} days").format(days=int(days) if days == int(days) else days)
	totalMinutes = int(seconds // 60)
	hours, minutes = divmod(totalMinutes, 60)
	if hours == 0:
		# Translators: A duration in minutes only, for example "45 min".
		return _("{minutes} min").format(minutes=minutes)
	if minutes == 0:
		# Translators: A duration in whole hours only, for example "2 hr".
		return _("{hours} hr").format(hours=hours)
	# Translators: A duration in hours and minutes, for example "1 hr 25 min".
	return _("{hours} hr {minutes} min").format(hours=hours, minutes=minutes)


# Periods ------------------------------------------------------------------------------------

def parseDate(text: str) -> Optional[date]:
	"""A date written as YYYY-MM-DD, or None."""
	try:
		return date.fromisoformat(text.strip())
	except ValueError:
		return None


def dayStart(day: date) -> float:
	return datetime.combine(day, time.min).timestamp()


def customRange(first: date, last: date) -> Tuple[float, float]:
	"""From the start of the first day to the end of the last day."""
	return dayStart(first), dayStart(last + timedelta(days=1))


def periodRange(
	period: str,
	now: float,
	custom: Optional[Tuple[float, float]] = None,
	firstTime: Optional[float] = None,
) -> Tuple[float, float]:
	"""(start, end) of a period. The end is never later than now."""
	today = datetime.fromtimestamp(now).date()
	if period == "custom" and custom is not None:
		start, end = custom
	elif period == "24h":
		start, end = now - DAY, now
	elif period == "30d":
		start, end = now - 30 * DAY, now
	elif period == "month":
		start, end = dayStart(today.replace(day=1)), now
	elif period == "year":
		start, end = dayStart(date(today.year, 1, 1)), now
	elif period == "all":
		start, end = (firstTime if firstTime is not None else now - DAY), now
	else:
		start, end = now - 7 * DAY, now
	end = min(end, now)
	return min(start, end), end


def previousRange(period: str, start: float, end: float) -> Optional[Tuple[float, float]]:
	"""The period of the same length right before; none for all the data."""
	if period == "all" or end <= start:
		return None
	return start - (end - start), start


def _between(samples: Sequence[Sample], start: float, end: float) -> Sequence[Sample]:
	"""The samples of [start, end) from a list (or Series) sorted by time."""
	return samples[bisect_left(samples, start, key=_when):bisect_left(samples, end, key=_when)]


# A Series (the readings as they are stored) gives its columns at once; a list of Sample is read one by one.

def _whens(samples) -> Sequence[float]:
	return samples.whens() if isinstance(samples, Series) else [s.when for s in samples]


def _temps(samples) -> List[float]:
	return samples.temps() if isinstance(samples, Series) else [s.temperature for s in samples]


def _hums(samples) -> List[float]:
	return samples.hums() if isinstance(samples, Series) else [s.humidity for s in samples]


def _mvs(samples) -> List[Optional[int]]:
	return samples.mvs() if isinstance(samples, Series) else [s.batteryMv for s in samples]


class ListData:
	"""A sensor whose readings are in a list: what the statistics ask of a sensor (the stored ones, see
	store.StoredSensor, offer the same without keeping every reading in memory)."""

	def __init__(self, samples: Sequence[Sample]):
		self._samples = samples

	@property
	def first(self) -> Optional[float]:
		return self._samples[0].when if len(self._samples) else None

	def recent(self):
		return self._samples

	def between(self, start: Optional[float], end: Optional[float]):
		return _between(self._samples, start, end)

	def batteryUpTo(self, end: float):
		return self._samples[:bisect_left(self._samples, end, key=_when)]


# Weights ------------------------------------------------------------------------------------

_MIN_DIFFS = 10  # fewer differences than this do not tell the usual spacing


def spacingOf(samples: Sequence[Sample], fallback: float = DEFAULT_SPACING) -> float:
	"""The usual time between two readings (median of the differences).

	With only a few readings, for example in a period in which the sensor was nearly always out of range, the
	spacing is not guessed from them: the fallback (the usual spacing of the whole sensor) is used."""
	whens = _whens(samples)
	diffs = [b - a for a, b in zip(whens, whens[1:]) if b > a]
	return statistics.median(diffs) if len(diffs) >= _MIN_DIFFS else fallback


def weightsOf(samples: Sequence[Sample], spacing: float) -> List[float]:
	"""For each reading the seconds that it stands for: until the next reading, at most GAP_FACTOR spacings."""
	if not samples:
		return []
	cap = spacing * GAP_FACTOR
	whens = _whens(samples)
	weights = [min(max(b - a, 0.0), cap) for a, b in zip(whens, whens[1:])]
	weights.append(spacing)
	return weights


def _mean(values: Sequence[Optional[float]], weights: Sequence[float]) -> Optional[float]:
	pairs = [(v, w) for v, w in zip(values, weights) if v is not None]
	total = sum(w for v, w in pairs)
	return sum(v * w for v, w in pairs) / total if total > 0 else None


def _share(flags: Sequence[bool], weights: Sequence[float]) -> Optional[float]:
	total = sum(weights)
	return sum(w for f, w in zip(flags, weights) if f) / total if total > 0 else None


def temperatureMean(samples: Sequence[Sample]) -> Optional[float]:
	if not samples:
		return None
	return _mean(_temps(samples), weightsOf(samples, spacingOf(samples)))


# Battery ------------------------------------------------------------------------------------

def batteryEstimate(samples: Sequence[Sample]) -> Tuple[Optional[int], Optional[float], Optional[float]]:
	"""(level now, points lost per day, days left) from a straight line through the levels since the last
	replacement of the battery. The last two are None while there is too little to tell."""
	points = [(s.when, s.batteryPct) for s in samples if s.batteryPct is not None]
	if not points:
		return None, None, None
	level = points[-1][1]
	segment, low = 0, points[0][1]
	for index, (when, percent) in enumerate(points):
		if percent >= low + BATTERY_REPLACED_RISE:
			segment, low = index, percent
		elif percent < low:
			low = percent
	points = points[segment:]
	# The percent often stays at 100 for months: the line starts where it was last at the highest level, or the
	# long plateau would make the battery look much better than it is.
	peak = max(p for t, p in points)
	points = points[max(index for index, (t, p) in enumerate(points) if p == peak):]
	span = points[-1][0] - points[0][0]
	levels = [p for t, p in points]
	if span < BATTERY_MIN_DAYS * DAY or max(levels) - min(levels) < BATTERY_MIN_DROP:
		return level, None, None
	days = [(t - points[0][0]) / DAY for t, p in points]
	meanDay, meanLevel = sum(days) / len(days), sum(levels) / len(levels)
	variance = sum((d - meanDay) ** 2 for d in days)
	if variance <= 0:
		return level, None, None
	slope = sum((d - meanDay) * (p - meanLevel) for d, p in zip(days, levels)) / variance
	if slope >= 0:
		return level, None, None
	return level, -slope, level / -slope


# Summary of one sensor ----------------------------------------------------------------------

class Summary(NamedTuple):
	count: int = 0
	lastAt: Optional[float] = None
	coverage: Optional[float] = None
	tLast: Optional[float] = None
	tMin: Optional[float] = None
	tMinAt: Optional[float] = None
	tMax: Optional[float] = None
	tMaxAt: Optional[float] = None
	tAvg: Optional[float] = None
	tMedian: Optional[float] = None
	hLast: Optional[float] = None
	hMin: Optional[float] = None
	hMax: Optional[float] = None
	hAvg: Optional[float] = None
	dewAvg: Optional[float] = None
	dewMax: Optional[float] = None
	ahAvg: Optional[float] = None
	dailyRange: Optional[float] = None
	trend: Optional[float] = None
	humComfort: Optional[float] = None
	humHigh: Optional[float] = None
	gapCount: int = 0
	longestGap: Optional[float] = None
	battery: Optional[int] = None
	batteryMv: Optional[int] = None
	drain: Optional[float] = None
	daysLeft: Optional[float] = None
	outside: Optional[float] = None


def summarize(
	samples: Sequence[Sample],
	start: float,
	end: float,
	firstEver: Optional[float] = None,
	previous: Sequence[Sample] = (),
	batterySamples: Optional[Sequence[Sample]] = None,
	fallbackSpacing: float = DEFAULT_SPACING,
	limits: Optional[Limits] = None,
) -> Summary:
	"""The statistics of the samples of one sensor in [start, end), sorted by time.

	firstEver: when the sensor was first stored (the time before that is not missing data).
	previous: the samples of the period of the same length before, for the trend.
	batterySamples: all the samples of the sensor up to the end, for the battery estimate.
	limits: the limits of the alerts of the sensor, for the share of time outside them.
	"""
	if not samples:
		return Summary()
	spacing = spacingOf(samples, fallbackSpacing)
	weights = weightsOf(samples, spacing)
	cap = spacing * GAP_FACTOR
	whens = _whens(samples)
	temps = _temps(samples)
	hums = _hums(samples)
	dews = [dewPoint(t, h) for t, h in zip(temps, hums)]
	validDews = [d for d in dews if d is not None]
	tMin, tMax = min(temps), max(temps)
	byDay: Dict[date, List[float]] = {}
	for when, t in zip(whens, temps):
		bounds = byDay.setdefault(datetime.fromtimestamp(when).date(), [t, t, 0])
		bounds[0] = min(bounds[0], t)
		bounds[1] = max(bounds[1], t)
		bounds[2] += 1
	# The first and the last day of a period are usually partial: their range would be too small.
	ranges = [hi - lo for lo, hi, count in byDay.values() if count >= 0.5 * DAY / spacing]
	gaps = [b - a for a, b in zip(whens, whens[1:]) if b - a > cap]
	effectiveStart = max(start, firstEver) if firstEver is not None else start
	length = end - effectiveStart
	coverage = min(1.0, sum(weights) / length) if length > 0 else None
	previousMean = temperatureMean(previous)
	tAvg = _mean(temps, weights)
	battery, drain, daysLeft = batteryEstimate(samples if batterySamples is None else batterySamples)
	voltages = [value for value in _mvs(samples) if value is not None]
	return Summary(
		count=len(samples),
		lastAt=whens[-1],
		coverage=coverage,
		tLast=temps[-1],
		tMin=tMin,
		tMinAt=whens[temps.index(tMin)],
		tMax=tMax,
		tMaxAt=whens[temps.index(tMax)],
		tAvg=tAvg,
		tMedian=statistics.median(temps),
		hLast=hums[-1],
		hMin=min(hums),
		hMax=max(hums),
		hAvg=_mean(hums, weights),
		dewAvg=_mean(dews, weights),
		dewMax=max(validDews) if validDews else None,
		ahAvg=_mean([absoluteHumidity(t, h) for t, h in zip(temps, hums)], weights),
		dailyRange=sum(ranges) / len(ranges) if ranges else None,
		trend=tAvg - previousMean if tAvg is not None and previousMean is not None else None,
		humComfort=_share([COMFORT_LOW <= h <= COMFORT_HIGH for h in hums], weights),
		humHigh=_share([h > HIGH_HUMIDITY for h in hums], weights),
		outside=_share([isOutside(t, h, limits) for t, h in zip(temps, hums)], weights)
		if limits is not None and limits.active()
		else None,
		gapCount=len(gaps),
		longestGap=max(gaps) if gaps else None,
		battery=battery,
		batteryMv=voltages[-1] if voltages else None,
		drain=drain,
		daysLeft=daysLeft,
	)


# Days, months and hours of the day ----------------------------------------------------------

class PeriodRow(NamedTuple):
	label: str
	count: int
	tMin: float
	tAvg: Optional[float]
	tMax: float
	hMin: float
	hAvg: Optional[float]
	hMax: float
	coverage: Optional[float]


def _bucketKey(when: float, mode: str):
	moment = datetime.fromtimestamp(when)
	if mode == "hour":
		return moment.hour
	if mode == "month":
		return (moment.year, moment.month)
	return (moment.year, moment.month, moment.day)


def _bucketLabel(key, mode: str) -> str:
	if mode == "hour":
		return "%02d:00" % key
	if mode == "month":
		return "%04d-%02d" % key
	return "%04d-%02d-%02d" % key


def _bucketBounds(key, mode: str) -> Tuple[float, float]:
	if mode == "month":
		first = date(key[0], key[1], 1)
		following = date(key[0] + (key[1] == 12), key[1] % 12 + 1, 1)
		return dayStart(first), dayStart(following)
	day = date(*key)
	return dayStart(day), dayStart(day + timedelta(days=1))


def periodRows(
	samples: Sequence[Sample],
	mode: str,
	start: float,
	end: float,
	firstEver: Optional[float] = None,
	fallbackSpacing: float = DEFAULT_SPACING,
) -> List[PeriodRow]:
	"""One row per day, month or hour of the day for the samples of one sensor (sorted by time).

	The days and months come newest first, the hours of the day from 00:00. The values of an hour are those of
	all the days together, so the row says when it is usually warm."""
	if not samples:
		return []
	weights = weightsOf(samples, spacingOf(samples, fallbackSpacing))
	buckets: Dict[object, list] = {}
	for when, t, h, w in zip(_whens(samples), _temps(samples), _hums(samples), weights):
		b = buckets.setdefault(_bucketKey(when, mode), [0, 0.0, 0.0, 0.0, t, t, h, h])
		b[0] += 1
		b[1] += t * w
		b[2] += h * w
		b[3] += w
		b[4] = min(b[4], t)
		b[5] = max(b[5], t)
		b[6] = min(b[6], h)
		b[7] = max(b[7], h)
	rows = []
	for key in sorted(buckets, reverse=(mode != "hour")):
		count, sumT, sumH, sumW, tMin, tMax, hMin, hMax = buckets[key]
		coverage = None
		if mode != "hour":
			bucketStart, bucketEnd = _bucketBounds(key, mode)
			lower = max(bucketStart, start, firstEver if firstEver is not None else start)
			length = min(bucketEnd, end) - lower
			coverage = min(1.0, sumW / length) if length > 0 else None
		rows.append(PeriodRow(
			_bucketLabel(key, mode), count, tMin, sumT / sumW if sumW > 0 else None, tMax,
			hMin, sumH / sumW if sumW > 0 else None, hMax, coverage,
		))
	return rows


def gapRows(samples: Sequence[Sample], spacing: float, others: Sequence[object]) -> List[Tuple[float, float, int, int]]:
	"""The gaps of one sensor, newest first: (last reading before, heard again at, other sensors silent in it, other
	sensors that existed then). A gap is a pause longer than GAP_FACTOR usual spacings, as in the summary. The others
	are sensors as the statistics get them (first, between)."""
	whens = _whens(samples)
	cap = spacingOf(samples, spacing) * GAP_FACTOR
	rows = []
	for a, b in zip(whens, whens[1:]):
		if b - a <= cap:
			continue
		total = silent = 0
		for other in others:
			first = other.first
			if first is None or first > a:
				continue
			total += 1
			if not len(other.between(a + 0.001, b)):
				silent += 1
		rows.append((a, b, silent, total))
	rows.reverse()
	return rows


def _alsoText(silent: int, total: int) -> str:
	if not total:
		return ""
	if silent == total:
		# Translators: In the list of gaps: no other sensor was heard in the gap either (the computer was off or the
		# radio was blocked).
		return _("All other sensors were silent too")
	if not silent:
		# Translators: In the list of gaps: the other sensors were heard in the gap (a problem of this sensor).
		return _("This sensor only")
	# Translators: In the list of gaps. {silent} and {total} are numbers of sensors.
	return _("{silent} of {total} other sensors were silent").format(silent=silent, total=total)


# Columns ------------------------------------------------------------------------------------
# A column is (id, header, width). The cells of a row come in the order of the columns of its list.

SUMMARY_REQUIRED = ("sensor",)
READING_REQUIRED = ("sensor", "time")
# Columns that are not shown until the user chooses them.
SUMMARY_HIDDEN = (
	"tminat", "tmaxat", "tmedian", "dewavg", "dewmax", "ah", "dailyrange", "humcomfort", "humhigh",
	"gaps", "longestgap", "drain", "daysleft",
)
READING_HIDDEN = ()


def summaryColumns():
	return (
		# Translators: Column headers of the summary list of the statistics window.
		("sensor", _("Sensor"), 150),
		# Translators: Column header of the summary list of the statistics window.
		("count", _("Readings"), 80),
		# Translators: Column header of the summary list of the statistics window.
		("coverage", _("Coverage"), 90),
		# Translators: Column header of the summary list of the statistics window.
		("tlast", _("Temperature now"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("tmin", _("Temperature lowest"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("tminat", _("Lowest at"), 140),
		# Translators: Column header of the summary list of the statistics window.
		("tmax", _("Temperature highest"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("tmaxat", _("Highest at"), 140),
		# Translators: Column header of the summary list of the statistics window.
		("tavg", _("Temperature average"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("tmedian", _("Temperature median"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("dailyrange", _("Daily range"), 100),
		# Translators: Column header of the summary list of the statistics window.
		("trend", _("Trend"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("hlast", _("Humidity now"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("hmin", _("Humidity lowest"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("hmax", _("Humidity highest"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("havg", _("Humidity average"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("humcomfort", _("Humidity 30 to 50"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("humhigh", _("Humidity above 70"), 120),
		# Translators: Column header of the summary list of the statistics window: the share of the time in which a
		# value was beyond a limit of the alerts.
		("outside", _("Time outside limits"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("dewavg", _("Dew point average"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("dewmax", _("Dew point highest"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("ah", _("Absolute humidity average"), 150),
		# Translators: Column header of the summary list of the statistics window.
		("gaps", _("Gaps"), 70),
		# Translators: Column header of the summary list of the statistics window.
		("longestgap", _("Longest gap"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("battery", _("Battery"), 80),
		# Translators: Column header of the summary list of the statistics window.
		("voltage", _("Battery voltage"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("drain", _("Battery use"), 100),
		# Translators: Column header of the summary list of the statistics window.
		("daysleft", _("Battery left (est.)"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("lastheard", _("Last reading"), 140),
	)


def readingColumns():
	return (
		# Translators: Column headers of the list of readings in the statistics window.
		("sensor", _("Sensor"), 150),
		# Translators: Column header of the list of readings in the statistics window.
		("time", _("Time"), 160),
		# Translators: Column header of the list of readings in the statistics window.
		("temperature", _("Temperature"), 110),
		# Translators: Column header of the list of readings in the statistics window.
		("humidity", _("Humidity"), 90),
		# Translators: Column header of the list of readings in the statistics window.
		("dew", _("Dew point"), 100),
		# Translators: Column header of the list of readings in the statistics window.
		("battery", _("Battery"), 80),
		# Translators: Column header of the list of readings in the statistics window.
		("mv", _("Millivolts"), 90),
	)


def periodColumns(mode: str):
	labels = {
		# Translators: Column header of the list of days in the statistics window.
		"day": _("Day"),
		# Translators: Column header of the list of months in the statistics window.
		"month": _("Month"),
		# Translators: Column header of the list of hours of the day in the statistics window.
		"hour": _("Hour of the day"),
	}
	return (
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("sensor", _("Sensor"), 150),
		("label", labels.get(mode, ""), 120),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("count", _("Readings"), 80),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("tmin", _("Temperature lowest"), 130),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("tavg", _("Temperature average"), 130),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("tmax", _("Temperature highest"), 130),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("hmin", _("Humidity lowest"), 110),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("havg", _("Humidity average"), 110),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("hmax", _("Humidity highest"), 110),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("coverage", _("Coverage"), 90),
	)


def gapColumns():
	return (
		# Translators: Column header of the list of gaps in the statistics window.
		("sensor", _("Sensor"), 150),
		# Translators: Column header of the list of gaps: when the sensor was last heard before the gap.
		("from", _("Last reading before"), 150),
		# Translators: Column header of the list of gaps: when the sensor was heard again.
		("to", _("Heard again at"), 150),
		# Translators: Column header of the list of gaps: how long it was not heard.
		("length", _("Length"), 110),
		# Translators: Column header of the list of gaps: whether the other sensors were silent too.
		("also", _("Other sensors"), 190),
	)


def gapDetailHeaders():
	return (
		# Translators: Extra column header of the exports of the gaps.
		_("Address"),
		# Translators: Extra column header of the exports of the gaps.
		_("Last reading before (ISO 8601)"),
		# Translators: Extra column header of the exports of the gaps.
		_("Heard again at (ISO 8601)"),
		# Translators: Extra column header of the exports of the gaps.
		_("Length (s)"),
		# Translators: Extra column header of the exports of the gaps: how many of the other sensors had no readings.
		_("Other sensors silent (number)"),
		# Translators: Extra column header of the exports of the gaps: how many other sensors there were then.
		_("Other sensors (number)"),
	)


def detailColumns(view: str):
	if view == "gaps":
		return gapColumns()
	return readingColumns() if view == "readings" else periodColumns(view)


def summaryDetailHeaders():
	# Translators: Extra column headers of the exports with detailed values. Temperatures are in degrees Celsius.
	return (
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Address"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Readings (number)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Coverage (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature now (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature lowest (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Lowest at (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature highest (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Highest at (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature average (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature median (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Daily range (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Trend (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity now (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity lowest (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity highest (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity average (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Time with humidity 30 to 50 (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Time with humidity above 70 (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Time outside the limits (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Dew point average (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Dew point highest (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Absolute humidity average (g/m3)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Gaps (number)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Longest gap (s)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery voltage (mV)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery use (points/day)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery left (days)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Last reading (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Period start (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Period end (ISO 8601)"),
	)


def readingDetailHeaders():
	# Translators: Extra column headers of the exports of the readings with detailed values.
	return (
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Address"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Time (ISO 8601)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Temperature (C)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Humidity (%)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Dew point (C)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Absolute humidity (g/m3)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Battery (%)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Battery (mV)"),
	)


def periodDetailHeaders():
	# Translators: Extra column headers of the exports of days, months and hours with detailed values.
	return (
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Address"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Temperature lowest (C)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Temperature average (C)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Temperature highest (C)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Humidity lowest (%)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Humidity average (%)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Humidity highest (%)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Coverage (%)"),
	)


# Tables -------------------------------------------------------------------------------------

class ListTable:
	"""Rows that were calculated: the cells to show, the exact values for the exports, the sensor of each row."""

	def __init__(self, rows, details, devices, detailHeaders):
		self._rows = rows
		self._details = details
		self._devices = devices
		self.detailHeaders = tuple(detailHeaders)

	def __len__(self) -> int:
		return len(self._rows)

	def cells(self, index: int) -> tuple:
		return self._rows[index]

	def detail(self, index: int) -> tuple:
		return self._details[index]

	def device(self, index: int) -> str:
		return self._devices[index]


def _mergeOrder(parts: Sequence[Sequence[Sample]]):
	"""For the rows of several sorted parts together in time order: (the part of each row, its place in the part)."""
	partOf, place = array("H"), array("I")
	if len(parts) == 1:
		partOf.extend(repeat(0, len(parts[0])))
		place.extend(range(len(parts[0])))
	else:
		streams = [zip(_whens(part), repeat(number), range(len(part))) for number, part in enumerate(parts)]
		for when, number, position in heapq.merge(*streams):
			partOf.append(number)
			place.append(position)
	return partOf, place


class ReadingsTable:
	"""The readings as rows. The cells are made when they are asked for: there can be a hundred thousand."""

	def __init__(self, parts: Sequence[Sequence[Sample]], names: Dict[str, str], fmt: Fmt, newestFirst: bool = True):
		"""parts: the readings of each sensor in the period, each sorted by time. The rows of all of them come
		together in time order; only two numbers are kept for each row: the part and the place in it."""
		self._parts = parts
		self._partOf, self._place = _mergeOrder(parts)
		self._names = names
		self._fmt = fmt
		self._newestFirst = newestFirst
		self.detailHeaders = readingDetailHeaders()

	def __len__(self) -> int:
		return len(self._partOf)

	def _sample(self, index: int) -> Sample:
		row = len(self._partOf) - 1 - index if self._newestFirst else index
		return self._parts[self._partOf[row]][self._place[row]]

	def cells(self, index: int) -> tuple:
		s = self._sample(index)
		fmt = self._fmt
		return (
			self._names.get(s.device, s.device),
			_clockSeconds(s.when),
			fmt.temp(s.temperature),
			fmt.hum(s.humidity),
			fmt.temp(dewPoint(s.temperature, s.humidity)),
			"" if s.batteryPct is None else "%d%%" % s.batteryPct,
			"" if s.batteryMv is None else str(s.batteryMv),
		)

	def detail(self, index: int) -> tuple:
		s = self._sample(index)
		return (
			s.device,
			_iso(s.when),
			_round(s.temperature),
			_round(s.humidity),
			_round(dewPoint(s.temperature, s.humidity)),
			_round(absoluteHumidity(s.temperature, s.humidity)),
			s.batteryPct,
			s.batteryMv,
		)

	def device(self, index: int) -> str:
		return self._sample(index).device


def _summaryCells(label: str, s: Summary, fmt: Fmt) -> tuple:
	if s.trend is None:
		trend = ""
	elif abs(s.trend) < STABLE_RANGE:
		# Translators: Trend of the temperature: the average is about the same as in the period before.
		trend = _("stable")
	elif s.trend > 0:
		# Translators: Trend of the temperature, for example "1.2 warmer" than in the period before.
		trend = _("{value} warmer").format(value=fmt.delta(s.trend))
	else:
		# Translators: Trend of the temperature, for example "1.2 cooler" than in the period before.
		trend = _("{value} cooler").format(value=fmt.delta(-s.trend))
	values = {
		"sensor": label,
		"count": str(s.count),
		"coverage": _percent(s.coverage),
		"tlast": fmt.temp(s.tLast),
		"tmin": fmt.temp(s.tMin),
		"tminat": _clock(s.tMinAt),
		"tmax": fmt.temp(s.tMax),
		"tmaxat": _clock(s.tMaxAt),
		"tavg": fmt.temp(s.tAvg),
		"tmedian": fmt.temp(s.tMedian),
		"dailyrange": fmt.delta(s.dailyRange),
		"trend": trend,
		"hlast": fmt.hum(s.hLast),
		"hmin": fmt.hum(s.hMin),
		"hmax": fmt.hum(s.hMax),
		"havg": fmt.hum(s.hAvg),
		"humcomfort": _percent(s.humComfort),
		"humhigh": _percent(s.humHigh),
		"outside": _percent(s.outside),
		"dewavg": fmt.temp(s.dewAvg),
		"dewmax": fmt.temp(s.dewMax),
		"ah": "" if s.ahAvg is None else "%.1f" % s.ahAvg,
		"gaps": str(s.gapCount) if s.count else "",
		"longestgap": formatDuration(s.longestGap),
		"battery": "" if s.battery is None else "%d%%" % s.battery,
		"voltage": "" if s.batteryMv is None else "%d mV" % s.batteryMv,
		# Translators: Battery points lost per day, for example "0.4%/day".
		"drain": "" if s.drain is None else _("{rate}%/day").format(rate="%.1f" % s.drain),
		"daysleft": "" if s.daysLeft is None else formatDuration(s.daysLeft * DAY),
		"lastheard": _clock(s.lastAt),
	}
	return tuple(values[column[0]] for column in summaryColumns())


def _summaryDetail(address: str, s: Summary, start: float, end: float) -> tuple:
	return (
		address,
		s.count,
		_percentValue(s.coverage),
		_round(s.tLast),
		_round(s.tMin),
		_iso(s.tMinAt),
		_round(s.tMax),
		_iso(s.tMaxAt),
		_round(s.tAvg),
		_round(s.tMedian),
		_round(s.dailyRange),
		_round(s.trend),
		_round(s.hLast),
		_round(s.hMin),
		_round(s.hMax),
		_round(s.hAvg),
		_percentValue(s.humComfort),
		_percentValue(s.humHigh),
		_percentValue(s.outside),
		_round(s.dewAvg),
		_round(s.dewMax),
		_round(s.ahAvg),
		s.gapCount,
		None if s.longestGap is None else int(round(s.longestGap)),
		s.battery,
		s.batteryMv,
		_round(s.drain),
		_round(s.daysLeft, 1),
		_iso(s.lastAt),
		_iso(start),
		_iso(end),
	)


def _periodCells(label: str, row: PeriodRow, fmt: Fmt) -> tuple:
	return (
		label, row.label, str(row.count), fmt.temp(row.tMin), fmt.temp(row.tAvg), fmt.temp(row.tMax),
		fmt.hum(row.hMin), fmt.hum(row.hAvg), fmt.hum(row.hMax), _percent(row.coverage),
	)


def _periodDetail(address: str, row: PeriodRow) -> tuple:
	return (
		address, _round(row.tMin), _round(row.tAvg), _round(row.tMax), _round(row.hMin), _round(row.hAvg),
		_round(row.hMax), _percentValue(row.coverage),
	)


# Everything the window shows ----------------------------------------------------------------

class Result(NamedTuple):
	summary: ListTable
	detail: object  # ListTable or ReadingsTable
	total: int  # readings of the chosen sensors in the period
	entries: List[Tuple[str, str]]  # (address, name) of every sensor: the followed ones, then those only in the data
	start: float
	end: float


def compute(
	samples: Sequence[Sample],
	devices: Sequence[Tuple[str, str]],
	selected: Optional[str],
	period: str,
	custom: Optional[Tuple[float, float]],
	view: str,
	fmt: Fmt,
	newestFirst: bool,
	now: float,
	limits: Optional[Dict[str, Limits]] = None,
) -> Result:
	"""Both tables of the statistics window.

	samples: the stored sensors (ReadingStore.sensors(): address -> StoredSensor), or every stored reading as a
	list sorted by time. devices: (address, name) of the followed sensors, in order.
	selected: the address of the only sensor to show, or None for all of them.
	limits: the limits of the alerts of each sensor (by address), for the share of time outside them."""
	if hasattr(samples, "items"):
		data = dict(samples)
	else:
		groups: Dict[str, List[Sample]] = {}
		for s in samples:
			groups.setdefault(s.device, []).append(s)
		data = {address: ListData(group) for address, group in groups.items()}
	followed = [(address.upper(), name) for address, name in devices]
	known = {address for address, name in followed}
	entries = followed + [(address, address) for address in sorted(data) if address not in known]
	names = dict(entries)
	chosen = [entry for entry in entries if selected is None or entry[0] == selected.upper()]
	firstTime = min((d.first for d in data.values() if d.first is not None), default=None)
	start, end = periodRange(period, now, custom, firstTime)
	previous = previousRange(period, start, end)
	summaryRows, summaryDetails, summaryDevices = [], [], []
	perDevice = []
	total = 0
	for address, name in chosen:
		sensor = data.get(address)
		if sensor is None:
			sensor = ListData([])
		first, spacing = sensor.first, spacingOf(sensor.recent())
		inRange = sensor.between(start, end)
		summary = summarize(
			inRange,
			start,
			end,
			first,
			sensor.between(*previous) if previous else (),
			sensor.batteryUpTo(end),
			spacing,
			limits.get(address) if limits else None,
		)
		total += summary.count
		perDevice.append((address, name, inRange, first, spacing))
		summaryRows.append(_summaryCells(name, summary, fmt))
		summaryDetails.append(_summaryDetail(address, summary, start, end))
		summaryDevices.append(address)
	summaryTable = ListTable(summaryRows, summaryDetails, summaryDevices, summaryDetailHeaders())
	if view == "readings":
		detail = ReadingsTable([item[2] for item in perDevice], names, fmt, newestFirst)
	elif view == "gaps":
		rows, details, devicesOfRows = [], [], []
		for address, name, inRange, first, spacing in perDevice:
			others = [data[a] for a, n in followed if a != address and a in data]
			for start, stop, silent, total in gapRows(inRange, spacing, others):
				rows.append((name, _clock(start), _clock(stop), formatDuration(stop - start), _alsoText(silent, total)))
				details.append((address, _iso(start), _iso(stop), int(round(stop - start)), silent, total))
				devicesOfRows.append(address)
		detail = ListTable(rows, details, devicesOfRows, gapDetailHeaders())
	else:
		rows, details, devicesOfRows = [], [], []
		for address, name, inRange, first, spacing in perDevice:
			for row in periodRows(inRange, view, start, end, first, spacing):
				rows.append(_periodCells(name, row, fmt))
				details.append(_periodDetail(address, row))
				devicesOfRows.append(address)
		detail = ListTable(rows, details, devicesOfRows, periodDetailHeaders())
	return Result(summaryTable, detail, total, entries, start, end)

``n
## File: statswindow.py
`py
"""The statistics window: a summary for each sensor, and a list of the readings, days, hours or months.

Both lists are virtual lists. The numbers are calculated in a background thread (stats.compute); the window
only shows the tables that come back. The columns of the summary and of the readings can be chosen.
"""

import functools
import os
import tempfile
import threading
import time
from datetime import date, timedelta

import addonHandler
import api
import config
import gui
import ui
import wx
from logHandler import log

from . import exporter, stats
from .dialogs import ColumnsDialog, CustomRangeDialog

addonHandler.initTranslation()

_SECTION = "XiaomiThermoStat"
# Only one calculation at a time; a request that was replaced meanwhile is dropped before it starts.
_loadLock = threading.Lock()
_dialog = None
# More rows than this are not copied to the clipboard: they are saved to a file.
_MAX_CLIPBOARD_ROWS = 20000


def _periodChoices():
	return (
		# Translators: Choices of the period in the statistics window.
		("24h", _("Last 24 hours")),
		# Translators: Choice of the period in the statistics window.
		("7d", _("Last 7 days")),
		# Translators: Choice of the period in the statistics window.
		("30d", _("Last 30 days")),
		# Translators: Choice of the period in the statistics window.
		("month", _("This month")),
		# Translators: Choice of the period in the statistics window.
		("year", _("This year")),
		# Translators: Choice of the period in the statistics window.
		("all", _("All data")),
		# Translators: Choice of the period: opens a dialog in which the first and the last day are written.
		("custom", _("Custom period...")),
	)


def _viewChoices():
	return (
		# Translators: Choices of what the second list of the statistics window shows.
		("readings", _("Readings")),
		# Translators: Choice of what the second list shows: the days.
		("day", _("Days")),
		# Translators: Choice of what the second list shows: the hours of the day.
		("hour", _("Hours of the day")),
		# Translators: Choice of what the second list shows: the months.
		("month", _("Months")),
		# Translators: Choice of what the second list shows: the pauses in the readings of each sensor.
		("gaps", _("Gaps")),
	)


def _ignoreDeleted(method):
	"""A completion that arrives after the window was closed does nothing (the widgets are gone)."""

	@functools.wraps(method)
	def wrapper(self, *args, **kwargs):
		if self._closed:
			return None
		try:
			return method(self, *args, **kwargs)
		except RuntimeError as e:
			if "deleted" not in str(e):
				raise
			return None

	return wrapper


def _visibleIds(configKey, columns, hidden):
	"""The ids of the columns to show, in order: the saved choice, or every column that is not hidden at first."""
	saved = [part for part in config.conf[_SECTION][configKey].split(",") if part]
	ids = [column[0] for column in columns]
	if not saved:
		return [columnId for columnId in ids if columnId not in hidden]
	chosen = []
	for columnId in saved:
		if columnId in ids and columnId not in chosen:
			chosen.append(columnId)
	return chosen


def _rowText(headers, values):
	"""A row as "Header: value" pairs. Empty values are left out."""
	return "; ".join("%s: %s" % (header, value) for header, value in zip(headers, values) if value)


class _StatsListCtrl(wx.ListCtrl):
	"""A virtual list: the text of a cell is asked for only when the cell is drawn. Several rows can be selected."""

	def __init__(self, parent, height):
		super().__init__(parent, style=wx.LC_REPORT | wx.LC_VIRTUAL, size=(1000, height))
		self.columns = []  # (id, header, width) of every column; the cells of a row come in this order
		self.visibleIndexes = []  # positions in columns of the columns that are shown, in order
		self.table = None
		self._cached = (None, ())

	def setColumns(self, columns, visibleIds):
		"""Other columns: the rows are emptied, because their cells belong to the old columns."""
		self.table = None
		self._cached = (None, ())
		self.SetItemCount(0)
		self.columns = columns
		self.setVisible(visibleIds)

	def setVisible(self, ids):
		"""Show only the columns with these ids, in this order."""
		self.DeleteAllColumns()
		positions = {column[0]: index for index, column in enumerate(self.columns)}
		self.visibleIndexes = [positions[columnId] for columnId in ids if columnId in positions]
		for position, index in enumerate(self.visibleIndexes):
			columnId, header, width = self.columns[index]
			self.InsertColumn(position, header, width=width)
		self.Refresh()

	def visibleIds(self):
		return [self.columns[index][0] for index in self.visibleIndexes]

	def focusedRow(self):
		"""The index of the current row, or -1."""
		index = self.GetFocusedItem()
		return index if self.table is not None and 0 <= index < len(self.table) else -1

	def selectedIndexes(self):
		indexes = []
		index = self.GetFirstSelected()
		while index != -1:
			indexes.append(index)
			index = self.GetNextSelected(index)
		return indexes

	def setTable(self, table):
		"""Show a table. The focus stays on the same row number when there is one."""
		previous = max(self.GetFocusedItem(), 0)
		self.SetItemState(-1, 0, wx.LIST_STATE_SELECTED)
		self.table = table
		self._cached = (None, ())
		self.SetItemCount(len(table))
		self.Refresh()
		if not len(table):
			return
		index = min(previous, len(table) - 1)
		self.Focus(index)
		self.SetItemState(index, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED)
		self.EnsureVisible(index)

	def OnGetItemText(self, item, column):
		table = self.table
		if table is None or not 0 <= item < len(table) or column >= len(self.visibleIndexes):
			return ""
		if self._cached[0] != item:
			self._cached = (item, table.cells(item))
		return self._cached[1][self.visibleIndexes[column]]


class StatisticsDialog(wx.Dialog):
	"""The summary of each sensor and the list of readings, days, hours of the day or months."""

	def __init__(self, parent, plugin):
		# Translators: Title of the statistics window.
		super().__init__(parent, title=_("XiaomiThermoStat statistics"))
		section = config.conf[_SECTION]
		self._plugin = plugin
		self._closed = False
		self._token = 0
		self._firstLoad = True
		self._selected = None  # the address of the only sensor shown, or None for all of them
		self._entries = []
		self._sensorAddresses = [None]
		self._custom = None  # (start, end) of the custom period
		self._customTexts = None
		self._summaryTable = None
		self._detailTable = None
		self._exportScope = "sensor"
		self._exportDetailed = section["statsExportDetailed"]
		self._exportNotes = section["statsExportNotes"]
		self._newestFirst = section["statsNewestFirst"]
		periods = [item[0] for item in _periodChoices()]
		self._period = section["statsPeriod"] if section["statsPeriod"] in periods[:-1] else "7d"
		views = [item[0] for item in _viewChoices()]
		self._view = section["statsView"] if section["statsView"] in views else "readings"
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		top = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: Label of the choice of the sensor in the statistics window.
		top.Add(wx.StaticText(self, label=_("&Sensor:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 8)
		# Translators: The first choice of the sensors: the statistics of all of them.
		self.sensorChoice = wx.Choice(self, choices=[_("All sensors")] + self._sensorLabels())
		self.sensorChoice.SetSelection(0)
		top.Add(self.sensorChoice, 0, wx.ALL, 8)
		# Translators: Label of the choice of the period in the statistics window.
		top.Add(wx.StaticText(self, label=_("&Period:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 8)
		self.periodChoice = wx.Choice(self, choices=[item[1] for item in _periodChoices()])
		self.periodChoice.SetSelection(periods.index(self._period))
		top.Add(self.periodChoice, 0, wx.ALL, 8)
		# Translators: Label of the choice of what the second list shows (readings, days, hours, months).
		top.Add(wx.StaticText(self, label=_("&View:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 8)
		self.viewChoice = wx.Choice(self, choices=[item[1] for item in _viewChoices()])
		self.viewChoice.SetSelection(views.index(self._view))
		top.Add(self.viewChoice, 0, wx.ALL, 8)
		mainSizer.Add(top, 0, wx.EXPAND)
		# The label of a list is created right before it, so that screen readers use it as the name of the list.
		# Translators: Label of the list with a summary line for each sensor.
		mainSizer.Add(wx.StaticText(self, label=_("S&ummary per sensor:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.summaryList = _StatsListCtrl(self, 120)
		self.summaryList.setColumns(
			stats.summaryColumns(), _visibleIds("statsSummaryColumns", stats.summaryColumns(), stats.SUMMARY_HIDDEN)
		)
		mainSizer.Add(self.summaryList, 1, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of the second list: the readings, days, hours of the day or months.
		mainSizer.Add(wx.StaticText(self, label=_("&Details:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.detailList = _StatsListCtrl(self, 260)
		self._setDetailColumns()
		mainSizer.Add(self.detailList, 1, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of the button that closes the statistics window.
		closeButton = wx.Button(self, wx.ID_CLOSE, label=_("&Close"))
		closeButton.SetDefault()
		closeButton.Bind(wx.EVT_BUTTON, lambda evt: self.EndModal(wx.ID_CLOSE))
		self.SetEscapeId(wx.ID_CLOSE)
		mainSizer.Add(closeButton, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.sensorChoice.Bind(wx.EVT_CHOICE, self._onSensorChoice)
		self.periodChoice.Bind(wx.EVT_CHOICE, self._onPeriodChoice)
		self.viewChoice.Bind(wx.EVT_CHOICE, self._onViewChoice)
		for statsList in (self.summaryList, self.detailList):
			statsList.Bind(wx.EVT_KEY_DOWN, self._onKeyDown)
			statsList.Bind(wx.EVT_CONTEXT_MENU, self._onContextMenu)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.sensorChoice.SetFocus()
		self._startLoad()

	# Choices ----------------------------------------------------------------------------

	def _sensorLabels(self):
		from . import deviceLabel

		return [deviceLabel(device, index) for index, device in enumerate(self._plugin.devices)]

	def _setDetailColumns(self):
		columns = stats.detailColumns(self._view)
		if self._view == "readings":
			visible = _visibleIds("statsReadingColumns", columns, stats.READING_HIDDEN)
		else:
			visible = [column[0] for column in columns]
		self.detailList.setColumns(columns, visible)

	def _syncSensors(self, entries):
		"""The choice of sensors: the followed ones, then those that are only in the stored readings."""
		if entries == self._entries:
			return
		self._entries = list(entries)
		self._sensorAddresses = [None] + [address for address, name in entries]
		self.sensorChoice.Clear()
		# Translators: The first choice of the sensors: the statistics of all of them.
		self.sensorChoice.Append(_("All sensors"))
		for address, name in entries:
			self.sensorChoice.Append(name)
		index = self._sensorAddresses.index(self._selected) if self._selected in self._sensorAddresses else 0
		if index == 0:
			self._selected = None
		self.sensorChoice.SetSelection(index)

	def _onSensorChoice(self, evt):
		index = self.sensorChoice.GetSelection()
		if 0 <= index < len(self._sensorAddresses):
			self._selected = self._sensorAddresses[index]
			self._startLoad()

	def _onPeriodChoice(self, evt):
		ids = [item[0] for item in _periodChoices()]
		chosen = ids[self.periodChoice.GetSelection()]
		if chosen == "custom":
			today = date.today()
			first, last = self._customTexts or ((today - timedelta(days=6)).isoformat(), today.isoformat())
			dialog = CustomRangeDialog(self, first, last)
			try:
				if dialog.ShowModal() != wx.ID_OK:
					self.periodChoice.SetSelection(ids.index(self._period))
					return
				texts = dialog.chosen()
			finally:
				dialog.Destroy()
			self._customTexts = texts
			self._custom = stats.customRange(stats.parseDate(texts[0]), stats.parseDate(texts[1]))
		else:
			config.conf[_SECTION]["statsPeriod"] = chosen
		self._period = chosen
		self._startLoad()

	def _onViewChoice(self, evt):
		self._view = _viewChoices()[self.viewChoice.GetSelection()][0]
		config.conf[_SECTION]["statsView"] = self._view
		self._setDetailColumns()
		self._detailTable = None
		self._startLoad()

	# Loading ----------------------------------------------------------------------------

	def _startLoad(self):
		"""Calculate the tables again, in a background thread."""
		from . import deviceLabel

		self._token += 1
		section = config.conf[_SECTION]
		devices = [(device.address, deviceLabel(device, index)) for index, device in enumerate(self._plugin.devices)]
		# The statistics show the values with the two decimals of the sensor, whatever the spoken report uses.
		fmt = stats.Fmt(section["temperatureUnit"] == "fahrenheit", 2, 2)
		limits = {device.address: self._plugin.limitsOf(device) for device in self._plugin.devices}
		request = (
			devices, self._selected, self._period, self._custom, self._view, fmt, self._newestFirst, time.time(),
			limits,
		)
		threading.Thread(target=self._worker, args=(self._token, request), daemon=True).start()

	def _worker(self, token, request):
		result = None
		with _loadLock:
			if token != self._token or self._closed:
				return
			try:
				result = stats.compute(self._plugin.store.sensors(), *request)
			except Exception:
				log.error("XiaomiThermoStat: could not calculate the statistics", exc_info=True)
		wx.CallAfter(self._onLoaded, token, result)

	@_ignoreDeleted
	def _onLoaded(self, token, result):
		if token != self._token:
			return
		if result is None:
			# Translators: Spoken when the statistics could not be calculated.
			ui.message(_("The readings could not be read"))
			return
		self._syncSensors(result.entries)
		self._summaryTable, self._detailTable = result.summary, result.detail
		self.summaryList.setTable(result.summary)
		self.detailList.setTable(result.detail)
		if self._firstLoad:
			self._firstLoad = False
			self.summaryList.SetFocus()
		elif result.total:
			# Translators: Spoken when the statistics were calculated. {count} is the number of readings.
			ui.message(ngettext("{count} reading", "{count} readings", result.total).format(count=result.total))
		else:
			# Translators: Spoken when there are no readings in the chosen period.
			ui.message(_("No readings in this period"))

	def _tableOf(self, statsList):
		return self._summaryTable if statsList is self.summaryList else self._detailTable

	# Keys and menus ---------------------------------------------------------------------

	def _onKeyDown(self, evt):
		statsList = evt.GetEventObject()
		keyCode = evt.GetKeyCode()
		control = evt.ControlDown() and not evt.AltDown()
		if control and keyCode == ord("C"):
			# Control+C copies the current row, Control+Shift+C the summary of the current sensor.
			self._copyCurrent(statsList, evt.ShiftDown())
		elif control and keyCode == ord("E"):
			# Control+E exports the current sensor, Control+Shift+E all the rows of the list.
			self._popupExportMenu(statsList, "all" if evt.ShiftDown() else "sensor")
		elif keyCode == wx.WXK_F5 and not evt.HasAnyModifiers():
			self._startLoad()
		elif keyCode == wx.WXK_F2 and not evt.HasAnyModifiers():
			self._renameSensor(statsList)
		else:
			evt.Skip()

	def _addItem(self, menu, label, handler):
		item = menu.Append(wx.ID_ANY, label)
		self.Bind(wx.EVT_MENU, lambda evt: handler(), item)
		return item

	def _onContextMenu(self, evt):
		statsList = evt.GetEventObject()
		menu = wx.Menu()
		hasRow = statsList.focusedRow() >= 0
		# Translators: Items of the context menu of the statistics lists, some followed by their keys. The
		# letter after & is the shortcut key.
		self._addItem(menu, _("Choose &columns..."), self._chooseColumns)
		if self._view == "readings":
			orderMenu = wx.Menu()
			# Translators: Items of the Order submenu of the readings: the letter after & is the shortcut key.
			for newest, label in ((True, _("&Newest first")), (False, _("&Oldest first"))):
				item = orderMenu.AppendRadioItem(wx.ID_ANY, label)
				item.Check(self._newestFirst == newest)
				self.Bind(wx.EVT_MENU, lambda e, newest=newest: self._setNewestFirst(newest), item)
			# Translators: Submenu of the context menu of the readings: the order of the rows. The letter after & is the shortcut key.
			menu.AppendSubMenu(orderMenu, _("Reading &order"))
		menu.AppendSeparator()
		if hasRow:
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			self._addItem(menu, _("Rena&me sensor\tF2"), lambda: self._renameSensor(statsList))
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			self._addItem(menu, _("Copy &row\tCtrl+C"), lambda: self._copyCurrent(statsList, False))
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			self._addItem(menu, _("Copy se&nsor summary\tCtrl+Shift+C"), lambda: self._copyCurrent(statsList, True))
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			menu.AppendSubMenu(self._exportMenu(statsList), _("E&xport\tCtrl+E"))
		# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
		self._addItem(menu, _("Re&fresh\tF5"), self._startLoad)
		statsList.PopupMenu(menu)
		menu.Destroy()

	def _setNewestFirst(self, newest):
		self._newestFirst = newest
		config.conf[_SECTION]["statsNewestFirst"] = newest
		self._startLoad()

	def _chooseColumns(self):
		summaryColumns = stats.summaryColumns()
		readingColumns = stats.readingColumns()
		dialog = ColumnsDialog(
			self,
			[
				# Translators: Label above the list of the columns of the summary that can be shown or hidden.
				(
					# Translators: Label above the list of the columns of the summary that can be shown or hidden.
					_("&Summary columns (Control+Shift+Up or Down moves a column):"),
					summaryColumns,
					self.summaryList.visibleIds(),
					stats.SUMMARY_REQUIRED,
				),
				# Translators: Label above the list of the columns of the readings that can be shown or hidden.
				(
					# Translators: Label above the list of the columns of the readings that can be shown or hidden.
					_("&Reading columns (Control+Shift+Up or Down moves a column):"),
					readingColumns,
					_visibleIds("statsReadingColumns", readingColumns, stats.READING_HIDDEN),
					stats.READING_REQUIRED,
				),
			],
		)
		try:
			if dialog.ShowModal() != wx.ID_OK:
				return
			summaryIds, readingIds = dialog.chosenIds()
		finally:
			dialog.Destroy()
		section = config.conf[_SECTION]
		section["statsSummaryColumns"] = ",".join(summaryIds)
		section["statsReadingColumns"] = ",".join(readingIds)
		self.summaryList.setVisible(summaryIds)
		if self._view == "readings":
			self.detailList.setVisible(readingIds)

	# Copy and rename --------------------------------------------------------------------

	def _visiblePairs(self, statsList, cells):
		headers = [statsList.columns[index][1] for index in statsList.visibleIndexes]
		return headers, [cells[index] for index in statsList.visibleIndexes]

	def _copyCurrent(self, statsList, wholeSensor):
		table = self._tableOf(statsList)
		focused = statsList.focusedRow()
		if table is None or focused < 0:
			return
		if wholeSensor:
			summary = self._summaryTable
			device = table.device(focused)
			rows = [i for i in range(len(summary)) if summary.device(i) == device]
			if not rows:
				return
			headers = [column[1] for column in self.summaryList.columns]
			text = _rowText(headers, summary.cells(rows[0]))
		else:
			indexes = statsList.selectedIndexes() or [focused]
			lines = []
			for index in indexes:
				headers, values = self._visiblePairs(statsList, table.cells(index))
				lines.append(_rowText(headers, values))
			text = "\n".join(lines)
		if not api.copyToClip(text):
			# Translators: Spoken when the text could not be copied to the clipboard.
			ui.message(_("Could not copy to the clipboard"))
		elif wholeSensor:
			# Translators: Spoken after the summary of a sensor was copied from the statistics.
			ui.message(_("Sensor summary copied"))
		else:
			# Translators: Spoken after a row of the statistics was copied.
			ui.message(_("Row copied"))

	def _renameSensor(self, statsList):
		"""Ask for the name of the sensor of the current row. An empty name goes back to the default name."""
		from . import deviceLabel

		table = self._tableOf(statsList)
		focused = statsList.focusedRow()
		if table is None or focused < 0:
			return
		address = table.device(focused)
		devices = list(self._plugin.devices)
		position = next((i for i, device in enumerate(devices) if device.address == address), -1)
		if position < 0:
			# Translators: Spoken when renaming a sensor that is not in the list of followed sensors.
			ui.message(_("Only the sensors that are followed can be renamed"))
			return
		with wx.TextEntryDialog(
			self,
			# Translators: Message of the dialog that renames a sensor.
			_("Name of this sensor, for example the room it is in. Leave it empty for the default name."),
			# Translators: Title of the dialog that renames a sensor.
			_("Rename sensor"),
			value=devices[position].name,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			name = dialog.GetValue().strip()
		devices[position] = devices[position]._replace(name=name)
		self._plugin.setDevices(devices)
		self._startLoad()
		# Translators: Spoken after a sensor was renamed in the statistics. {name} is the new name.
		ui.message(_("Renamed to {name}").format(name=deviceLabel(devices[position], position)))

	# Export -----------------------------------------------------------------------------

	def _popupExportMenu(self, statsList, scope=None):
		if scope is not None:
			self._exportScope = scope
		menu = self._exportMenu(statsList)
		statsList.PopupMenu(menu)
		menu.Destroy()

	def _chooseExportScope(self, statsList, scope):
		"""Another scope was chosen: show the menu again, so that a format can be chosen."""
		self._exportScope = scope
		wx.CallAfter(self._popupExportMenu, statsList)

	def _exportMenu(self, statsList):
		menu = wx.Menu()
		scopes = (
			# Translators: What the Export menu exports; one choice is checked. The letter after & is the shortcut.
			("selected", _("&Selected rows ({count})").format(count=len(statsList.selectedIndexes()))),
			# Translators: Choice of what the Export menu exports: the current sensor. The letter after & is the shortcut key.
			("sensor", _("Current s&ensor")),
			# Translators: Choice of what the Export menu exports: all the rows. The letter after & is the shortcut key.
			("all", _("&All rows")),
		)
		for scope, label in scopes:
			item = menu.AppendRadioItem(wx.ID_ANY, label)
			item.Check(self._exportScope == scope)
			self.Bind(wx.EVT_MENU, lambda e, scope=scope: self._chooseExportScope(statsList, scope), item)
		menu.AppendSeparator()
		# Translators: A check item of the Export menu. When checked, an export has extra columns with exact
		# values (seconds, Celsius, ISO dates) and the address of the sensor.
		detailedItem = menu.AppendCheckItem(wx.ID_ANY, _("Include &detailed values"))
		detailedItem.Check(self._exportDetailed)
		self.Bind(wx.EVT_MENU, lambda e: self._setExportOption("statsExportDetailed", "_exportDetailed"), detailedItem)
		# Translators: A check item of the Export menu. When checked, an export ends with notes about how the
		# values were calculated and with ideas for analysing them.
		notesItem = menu.AppendCheckItem(wx.ID_ANY, _("Include &notes about the values"))
		notesItem.Check(self._exportNotes)
		self.Bind(wx.EVT_MENU, lambda e: self._setExportOption("statsExportNotes", "_exportNotes"), notesItem)
		menu.AppendSeparator()
		# Translators: Items of the Export menu: send the rows to the clipboard or to a file.
		for toFile, groupLabel in ((False, _("&Copy to clipboard as")), (True, _("Sa&ve to a file as"))):
			subMenu = wx.Menu()
			for fmt, label, extension in exporter.exportFormats():
				item = subMenu.Append(wx.ID_ANY, label)
				self.Bind(
					wx.EVT_MENU,
					lambda e, fmt=fmt, extension=extension, toFile=toFile: self._export(statsList, fmt, extension, toFile),
					item,
				)
			menu.AppendSubMenu(subMenu, groupLabel)
		# Translators: An item of the Export menu: make an HTML report and open it in the web browser.
		self._addItem(menu, _("&Open as an HTML report in the browser"), lambda: self._openReport(statsList))
		return menu

	def _setExportOption(self, configKey, attribute):
		value = not getattr(self, attribute)
		setattr(self, attribute, value)
		config.conf[_SECTION][configKey] = value

	def _exportTable(self, statsList):
		"""(title, headers, rows, name, kind) of the rows chosen by the export scope."""
		table = self._tableOf(statsList)
		summary = statsList is self.summaryList
		if table is None:
			return "", [], [], "", ""
		if self._exportScope == "selected":
			indexes = statsList.selectedIndexes()
		elif self._exportScope == "sensor" and statsList.focusedRow() >= 0:
			device = table.device(statsList.focusedRow())
			indexes = [i for i in range(len(table)) if table.device(i) == device]
		else:
			indexes = range(len(table))
		columns = statsList.columns
		if self._exportDetailed:
			headers = [column[1] for column in columns] + list(table.detailHeaders)
			rows = [table.cells(i) + table.detail(i) for i in indexes]
		else:
			headers = [columns[index][1] for index in statsList.visibleIndexes]
			rows = [tuple(table.cells(i)[index] for index in statsList.visibleIndexes) for i in indexes]
		if summary:
			# Translators: Title of an export of the summary list.
			title, name, kind = _("Summary per sensor"), "summary", "summary"
		else:
			titles = {
				# Translators: Titles of an export of the second list of the statistics window.
				"readings": _("Readings"),
				# Translators: Title of an export of the list of days.
				"day": _("Days"),
				# Translators: Title of an export of the list of hours of the day.
				"hour": _("Hours of the day"),
				# Translators: Title of an export of the list of months.
				"month": _("Months"),
				# Translators: Title of an export of the list of gaps.
				"gaps": _("Gaps"),
			}
			title, name = titles.get(self._view, ""), self._view
			kind = {"readings": "readings", "gaps": "gaps"}.get(self._view, "periods")
		return title, headers, rows, name, kind

	def _text(self, statsList, fmt):
		"""The export as text, the number of rows and the name for the file."""
		title, headers, rows, name, kind = self._exportTable(statsList)
		sections = exporter.exportSections(kind) if self._exportNotes else []
		# Translators: Title of the HTML report of the statistics.
		text = exporter.formatExport(fmt, title, headers, rows, sections, _("XiaomiThermoStat statistics"))
		return text, len(rows), name

	def _export(self, statsList, fmt, extension, toFile):
		"""Copy or save the rows chosen by the export scope, in a format."""
		text, count, name = self._text(statsList, fmt)
		if not count:
			# Translators: Spoken when there is nothing to export.
			ui.message(_("Nothing to export"))
			return
		if not toFile:
			if count > _MAX_CLIPBOARD_ROWS:
				# Translators: Spoken when too many rows were chosen for the clipboard. {count} is a number.
				ui.message(_("{count} rows are too many for the clipboard. Save them to a file instead.").format(count=count))
			elif api.copyToClip(text):
				# Translators: Spoken after rows of the statistics were copied to the clipboard.
				ui.message(ngettext("Copied {count} row", "Copied {count} rows", count).format(count=count))
			else:
				# Translators: Spoken when the text could not be copied to the clipboard.
				ui.message(_("Could not copy to the clipboard"))
			return
		with wx.FileDialog(
			self,
			# Translators: Title of the dialog in which the file of an export is chosen.
			_("Save statistics"),
			defaultFile="XiaomiThermoStat-%s.%s" % (name, extension),
			wildcard="*.%s|*.%s" % (extension, extension),
			style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			path = dialog.GetPath()
		if self._writeFile(path, fmt, text):
			# Translators: Spoken after the statistics were saved to a file.
			ui.message(ngettext("Saved {count} row", "Saved {count} rows", count).format(count=count))

	def _writeFile(self, path, fmt, text):
		try:
			# A byte order mark lets Excel read the letters of a CSV file correctly.
			with open(path, "w", encoding="utf-8-sig" if fmt == "csv" else "utf-8", newline="") as f:
				f.write(text)
		except OSError:
			log.error("XiaomiThermoStat: could not save the statistics", exc_info=True)
			# Translators: Spoken when saving the statistics to a file failed.
			ui.message(_("Could not save the file"))
			return False
		return True

	def _openReport(self, statsList):
		"""Make an HTML report of the rows chosen by the export scope and open it in the web browser."""
		text, count, name = self._text(statsList, "html")
		if not count:
			# Translators: Spoken when there is nothing to export.
			ui.message(_("Nothing to export"))
			return
		path = os.path.join(tempfile.gettempdir(), "XiaomiThermoStat-%s.html" % name)
		if not self._writeFile(path, "html", text):
			return
		try:
			os.startfile(path)
		except OSError:
			log.error("XiaomiThermoStat: could not open the report", exc_info=True)
			# Translators: Spoken when the HTML report could not be opened in the browser.
			ui.message(_("Could not open the report"))


def showStatistics(plugin, parent=None) -> None:
	"""Shows the statistics window, or says that nothing has been stored yet."""
	global _dialog
	if _dialog is not None:
		_dialog.Raise()  # already open: bring it forward instead of opening another one
		return
	if not plugin.store.hasData():
		gui.messageBox(
			# Translators: Message when the statistics window is opened and no reading has been stored yet.
			_("No readings have been stored yet."),
			# Translators: Title of the message box and of the HTML report of the statistics.
			_("XiaomiThermoStat statistics"),
			wx.OK | wx.ICON_INFORMATION,
			parent,
		)
		return
	dialog = _dialog = StatisticsDialog(parent, plugin)
	try:
		if parent is None:
			gui.mainFrame.prePopup()
		dialog.ShowModal()
	finally:
		if parent is None:
			gui.mainFrame.postPopup()
		dialog._closed = True
		dialog.Destroy()
		_dialog = None
		plugin.store.release()  # the readings that the window read are let go


def openStatistics(plugin) -> None:
	"""Opens the statistics window from a script. A modal window is not opened inside the script itself."""
	wx.CallAfter(showStatistics, plugin)

``n
## File: store.py
`py
"""Storage of the readings: a folder for each sensor, a CSV file for each month.

    <data folder>/readings/<address with dashes>/2026-12.csv        the month that is being written
    <data folder>/readings/<address with dashes>/2026-11.csv.gz     a month that is over, compressed
    <data folder>/readings/<address with dashes>/battery.csv        one battery value for each hour

A row has the time (ISO 8601 with UTC offset), the device, temperature, humidity, battery_pct and battery_mv. Plain
text, and a crash can at worst damage the last row, which the reader skips. Only the months that a statistics
period needs are read, and they are kept in memory as columns of numbers (about 15 bytes a reading, where a Python
object for each reading takes about 460), so a year of readings of several sensors stays small.
"""

import csv
import gzip
import os
import threading
from array import array
from bisect import bisect_left
from datetime import datetime
from typing import Dict, Iterable, Iterator, List, NamedTuple, Optional

from .decoder import Reading

HEADER = ["time", "device", "temperature", "humidity", "battery_pct", "battery_mv"]
BATTERY_HEADER = ["time", "battery_pct", "battery_mv"]
_HEADER_LINE = ",".join(HEADER)
_TAIL_BYTES = 8192
_MAX_TAIL_BYTES = 8 * 1024 * 1024
_RECENT_ROWS = 2000  # how many of the newest readings tell the usual spacing of a sensor
_BATTERY_FILE = "battery.csv"


class Record(NamedTuple):
	when: datetime
	device: str
	reading: Reading


class Sample(NamedTuple):
	"""A stored reading with the time as epoch seconds."""

	when: float
	device: str
	temperature: float
	humidity: float
	batteryPct: Optional[int] = None
	batteryMv: Optional[int] = None


def _parseSample(line: str) -> Optional[Sample]:
	parts = line.split(",")
	if len(parts) != len(HEADER) or parts[0] == HEADER[0]:
		return None
	try:
		return Sample(
			datetime.fromisoformat(parts[0]).timestamp(),
			parts[1],
			float(parts[2]),
			float(parts[3]),
			int(parts[4]) if parts[4] else None,
			int(parts[5]) if parts[5] else None,
		)
	except ValueError:
		return None


def _parseLine(line: str) -> Optional[Record]:
	row = next(csv.reader([line]), None)
	if row is None or len(row) != len(HEADER) or row[0] == HEADER[0]:
		return None
	try:
		return Record(
			datetime.fromisoformat(row[0]),
			row[1],
			Reading(
				float(row[2]),
				float(row[3]),
				int(row[4]) if row[4] else None,
				int(row[5]) if row[5] else None,
			),
		)
	except ValueError:
		return None


# Names ---------------------------------------------------------------------------------------

def folderName(address: str) -> str:
	"""The folder of a sensor: its address without the colons, which a file name cannot have."""
	return address.upper().replace(":", "-")


def addressOf(folder: str) -> str:
	parts = folder.upper().split("-")
	if len(parts) == 6 and all(len(part) == 2 for part in parts):
		return ":".join(parts)
	return folder.upper()


def monthKey(when) -> str:
	"""The month of a time (a datetime, or epoch seconds in the local time) as 2026-12."""
	if not isinstance(when, datetime):
		when = datetime.fromtimestamp(when)
	return when.strftime("%Y-%m")


def _month(name: str) -> Optional[str]:
	"""The month of a file name such as 2026-12.csv or 2026-12.csv.gz, or None."""
	for ending in (".csv.gz", ".csv"):
		if name.endswith(ending):
			stem = name[:-len(ending)]
			if len(stem) == 7 and stem[4] == "-" and stem[:4].isdigit() and stem[5:].isdigit():
				return stem
	return None


# Columns -------------------------------------------------------------------------------------

class Columns:
	"""The readings of one sensor as columns of numbers. Temperature and humidity are kept in hundredths, as the
	files have two decimals. A missing battery value is -1."""

	__slots__ = ("device", "when", "temp", "hum", "pct", "mv")

	def __init__(self, device: str):
		self.device = device
		self.when = array("d")
		self.temp = array("h")
		self.hum = array("H")
		self.pct = array("h")
		self.mv = array("h")

	def __len__(self) -> int:
		return len(self.when)

	def add(self, sample: Sample) -> bool:
		"""Adds a reading. False (and nothing added) if a value does not fit, which a plausible reading does."""
		try:
			temp = int(round(sample.temperature * 100))
			hum = int(round(sample.humidity * 100))
			pct = -1 if sample.batteryPct is None else sample.batteryPct
			mv = -1 if sample.batteryMv is None else sample.batteryMv
			# All the arrays are checked before the first one grows.
			array("h", (temp, pct, mv)), array("H", (hum,))
		except (OverflowError, ValueError):
			return False
		self.when.append(sample.when)
		self.temp.append(temp)
		self.hum.append(hum)
		self.pct.append(pct)
		self.mv.append(mv)
		return True

	def sample(self, index: int) -> Sample:
		pct, mv = self.pct[index], self.mv[index]
		return Sample(
			self.when[index],
			self.device,
			self.temp[index] / 100,
			self.hum[index] / 100,
			None if pct < 0 else pct,
			None if mv < 0 else mv,
		)

	def extend(self, other: "Columns", start: int = 0, stop: Optional[int] = None) -> None:
		stop = len(other) if stop is None else stop
		for name in ("when", "temp", "hum", "pct", "mv"):
			getattr(self, name).extend(getattr(other, name)[start:stop])

	def sortByTime(self) -> None:
		order = sorted(range(len(self.when)), key=self.when.__getitem__)
		for name in ("when", "temp", "hum", "pct", "mv"):
			column = getattr(self, name)
			column[:] = array(column.typecode, (column[i] for i in order))

	def isSorted(self, start: int = 0) -> bool:
		when = self.when
		return all(when[i - 1] <= when[i] for i in range(max(start, 1), len(when)))


class Series:
	"""A run of the readings of one sensor, sorted by time: rows [first, stop) of some Columns. It behaves like a
	list of Sample; a Sample is made only when it is asked for, so a long run costs no memory. The columns give the
	numbers of the whole run at once, for the calculations."""

	def __init__(self, columns: Columns, first: int = 0, stop: Optional[int] = None):
		self._columns = columns
		self._first = first
		self._stop = len(columns) if stop is None else stop

	def __len__(self) -> int:
		return self._stop - self._first

	def __bool__(self) -> bool:
		return self._stop > self._first

	def __getitem__(self, index):
		if isinstance(index, slice):
			start, stop, step = index.indices(len(self))
			if step != 1:
				return [self[i] for i in range(start, stop, step)]
			return Series(self._columns, self._first + start, self._first + max(start, stop))
		if index < 0:
			index += len(self)
		if not 0 <= index < len(self):
			raise IndexError("Series index out of range")
		return self._columns.sample(self._first + index)

	def __iter__(self) -> Iterator[Sample]:
		columns = self._columns
		for index in range(self._first, self._stop):
			yield columns.sample(index)

	def whens(self):
		return self._columns.when[self._first:self._stop]

	def temps(self) -> List[float]:
		return [value / 100 for value in self._columns.temp[self._first:self._stop]]

	def hums(self) -> List[float]:
		return [value / 100 for value in self._columns.hum[self._first:self._stop]]

	def pcts(self) -> List[Optional[int]]:
		return [None if value < 0 else value for value in self._columns.pct[self._first:self._stop]]

	def mvs(self) -> List[Optional[int]]:
		return [None if value < 0 else value for value in self._columns.mv[self._first:self._stop]]


def _concatenate(parts: List[Columns]) -> Columns:
	merged = Columns(parts[0].device)
	for part in parts:
		merged.extend(part)
	if not merged.isSorted():
		merged.sortByTime()
	return merged


class _Month:
	__slots__ = ("path", "columns", "offset")

	def __init__(self, path: str, device: str):
		self.path = path
		self.columns = Columns(device)
		self.offset = 0  # bytes of a plain file that were read


def _readBytes(path: str, offset: int = 0) -> bytes:
	if path.endswith(".gz"):
		with gzip.open(path, "rb") as f:
			return f.read()
	with open(path, "rb") as f:
		f.seek(offset)
		return f.read()


def _lines(path: str) -> List[str]:
	return _readBytes(path).decode("utf-8", errors="replace").splitlines()


class StoredSensor:
	"""The stored readings of one sensor, for the statistics (see stats.ListData for what a sensor offers)."""

	def __init__(self, store: "ReadingStore", address: str):
		self._store = store
		self.address = address

	@property
	def first(self) -> Optional[float]:
		"""When the sensor was first stored."""
		return self._store._firstOf(self.address)

	def recent(self) -> Series:
		"""The newest readings: they tell the usual spacing of the sensor."""
		return self._store._recent(self.address)

	def between(self, start: Optional[float], end: Optional[float]) -> Series:
		"""The readings from start (included) to end (not), or all of them when start is None."""
		return self._store._between(self.address, start, end)

	def batteryUpTo(self, end: float) -> List[Sample]:
		"""One reading with a battery value for each hour up to a time: what the battery estimate needs."""
		return self._store._battery(self.address, end)


class ReadingStore:
	def __init__(self, folder: str):
		self._folder = folder
		self._root = os.path.join(folder, "readings")
		# The months read so far, for the statistics: (address, month) -> _Month. A month that is being written is
		# read again from where it ended last time.
		self._lock = threading.Lock()
		# Appending a row, compressing a month and deleting a sensor never happen together.
		self._fileLock = threading.Lock()
		self._months: Dict[tuple, _Month] = {}
		self._firsts: Dict[str, float] = {}
		self._batteryHours: Dict[str, int] = {}

	@property
	def folder(self) -> str:
		return self._folder

	# Files -------------------------------------------------------------------------------------

	def _sensorFolder(self, address: str) -> str:
		return os.path.join(self._root, folderName(address))

	def _addresses(self) -> List[str]:
		try:
			names = sorted(os.listdir(self._root))
		except OSError:
			return []
		return [addressOf(name) for name in names if os.path.isdir(os.path.join(self._root, name))]

	def _monthFiles(self, address: str) -> Dict[str, str]:
		"""{month: path} of the files of a sensor. A plain file wins over a compressed one of the same month."""
		folder = self._sensorFolder(address)
		try:
			names = os.listdir(folder)
		except OSError:
			return {}
		found: Dict[str, str] = {}
		for name in sorted(names):
			month = _month(name)
			if month is not None and (name.endswith(".csv") or month not in found):
				found[month] = os.path.join(folder, name)
		return found

	def files(self, address: Optional[str] = None) -> List[str]:
		"""The files of the readings, oldest month first. For tools and tests."""
		addresses = [address.upper()] if address else self._addresses()
		return [path for a in addresses for month, path in sorted(self._monthFiles(a).items())]

	def lines(self, address: Optional[str] = None) -> List[str]:
		"""Every stored row as text, without the header lines. For tools and tests."""
		return [
			line for path in self.files(address) for line in _lines(path) if line and not line.startswith(HEADER[0] + ",")
		]

	def hasData(self) -> bool:
		"""Whether any reading is stored."""
		for address in self._addresses():
			for path in self._monthFiles(address).values():
				try:
					if path.endswith(".gz") or os.path.getsize(path) > len(_HEADER_LINE) + 1:
						return True
				except OSError:
					continue
		return False

	def sensors(self) -> Dict[str, StoredSensor]:
		"""The sensors that have stored readings: address -> StoredSensor."""
		return {address: StoredSensor(self, address) for address in self._addresses() if self._monthFiles(address)}

	def release(self) -> None:
		"""Lets go of what the statistics read, except the newest month of each sensor."""
		with self._lock:
			newest = {}
			for address, month in self._months:
				newest[address] = max(newest.get(address, month), month)
			for key in [key for key in self._months if key[1] != newest[key[0]]]:
				del self._months[key]

	# Writing -----------------------------------------------------------------------------------

	def append(self, record: Record) -> None:
		with self._fileLock:
			self._append(record)
			self._noteBattery(record)

	def _append(self, record: Record) -> None:
		folder = self._sensorFolder(record.device)
		os.makedirs(folder, exist_ok=True)
		path = os.path.join(folder, monthKey(record.when) + ".csv")
		if not os.path.exists(path) and os.path.exists(path + ".gz"):
			self._unarchive(path)  # a reading for a month that was compressed: the month is written again
		try:
			size = os.path.getsize(path)
		except OSError:
			size = 0
		needNewline = False
		if size > 0:
			with open(path, "rb") as f:
				f.seek(-1, os.SEEK_END)
				needNewline = f.read(1) != b"\n"
		reading = record.reading
		with open(path, "a", encoding="utf-8", newline="") as f:
			if needNewline:
				f.write("\n")
			writer = csv.writer(f, lineterminator="\n")
			if size == 0:
				writer.writerow(HEADER)
			writer.writerow([
				record.when.isoformat(timespec="seconds"),
				record.device,
				"%.2f" % reading.temperature,
				"%.2f" % reading.humidity,
				"" if reading.batteryPct is None else reading.batteryPct,
				"" if reading.batteryMv is None else reading.batteryMv,
			])

	def _noteBattery(self, record: Record) -> None:
		"""One battery value for each hour goes into battery.csv, which the battery estimate reads instead of every
		reading of a year."""
		reading = record.reading
		if reading.batteryPct is None and reading.batteryMv is None:
			return
		address = record.device.upper()
		hour = int(record.when.timestamp() // 3600)
		if address not in self._batteryHours:
			last = self._lastBatteryPoint(address)
			self._batteryHours[address] = int(last.when // 3600) if last is not None else -1
		if hour <= self._batteryHours[address]:
			return
		self._batteryHours[address] = hour
		path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
		new = not os.path.exists(path) or os.path.getsize(path) == 0
		with open(path, "a", encoding="utf-8", newline="") as f:
			writer = csv.writer(f, lineterminator="\n")
			if new:
				writer.writerow(BATTERY_HEADER)
			writer.writerow([
				record.when.isoformat(timespec="seconds"),
				"" if reading.batteryPct is None else reading.batteryPct,
				"" if reading.batteryMv is None else reading.batteryMv,
			])

	def _lastBatteryPoint(self, address: str) -> Optional[Sample]:
		points = self._readBatteryFile(address)
		return points[-1] if points else None

	def _readBatteryFile(self, address: str) -> List[Sample]:
		path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
		try:
			lines = _lines(path)
		except OSError:
			return []
		points = []
		for line in lines:
			parts = line.split(",")
			if len(parts) != 3 or parts[0] == BATTERY_HEADER[0]:
				continue
			try:
				points.append(Sample(
					datetime.fromisoformat(parts[0]).timestamp(), address, 0.0, 0.0,
					int(parts[1]) if parts[1] else None, int(parts[2]) if parts[2] else None))
			except ValueError:
				continue
		return points

	def _battery(self, address: str, end: float) -> List[Sample]:
		path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
		if not os.path.exists(path) and self._monthFiles(address):
			self._rebuildBattery(address)
		return [point for point in self._readBatteryFile(address) if point.when < end]

	def _rebuildBattery(self, address: str) -> None:
		"""Makes battery.csv again from the readings (it was deleted, or the readings were copied here)."""
		with self._fileLock:
			path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
			hour, rows = -1, []
			for month, source in sorted(self._monthFiles(address).items()):
				for line in _lines(source):
					sample = _parseSample(line)
					if sample is None or (sample.batteryPct is None and sample.batteryMv is None):
						continue
					if int(sample.when // 3600) > hour:
						hour = int(sample.when // 3600)
						parts = line.split(",")
						rows.append([parts[0], parts[4], parts[5]])
			temporary = path + ".tmp"
			with open(temporary, "w", encoding="utf-8", newline="") as f:
				writer = csv.writer(f, lineterminator="\n")
				writer.writerow(BATTERY_HEADER)
				writer.writerows(rows)
			os.replace(temporary, path)
			self._batteryHours.pop(address, None)

	def _unarchive(self, path: str) -> None:
		with gzip.open(path + ".gz", "rb") as source, open(path, "wb") as target:
			while True:
				chunk = source.read(1 << 20)
				if not chunk:
					break
				target.write(chunk)
		os.remove(path + ".gz")

	def merge(self, address: str, samples, interval: float) -> int:
		"""Adds readings of the past: samples of (time, temperature, humidity, millivolts). Only those are added whose
		storage interval has no reading yet. The month files are rewritten in time order, because the newest reading is
		taken from the end of a file. Returns how many were added. Raises OSError."""
		address = address.upper()
		months: Dict[str, list] = {}
		for sample in sorted(samples):
			months.setdefault(monthKey(sample[0]), []).append(sample)
		added = 0
		with self._fileLock:
			folder = self._sensorFolder(address)
			os.makedirs(folder, exist_ok=True)
			for month, items in months.items():
				path = os.path.join(folder, month + ".csv")
				if not os.path.exists(path) and os.path.exists(path + ".gz"):
					self._unarchive(path)
				rows = []
				for line in _lines(path) if os.path.exists(path) else []:
					sample = _parseSample(line)
					if sample is not None:
						rows.append((sample.when, line))
				used = {int(when // interval) for when, line in rows}
				new = 0
				for when, temperature, humidity, millivolts in items:
					bucket = int(when // interval)
					if bucket in used:
						continue
					used.add(bucket)
					new += 1
					rows.append((when, ",".join([
						datetime.fromtimestamp(when).astimezone().isoformat(timespec="seconds"), address,
						"%.2f" % temperature, "%.2f" % humidity, "", str(millivolts),
					])))
				if not new:
					continue
				rows.sort(key=lambda row: row[0])
				with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
					f.write("".join(line + "\n" for line in [_HEADER_LINE] + [row[1] for row in rows]))
				os.replace(path + ".tmp", path)
				with self._lock:
					self._months.pop((address, month), None)
					self._firsts.pop(address, None)
				added += new
		return added

	def archive(self, now: Optional[datetime] = None) -> int:
		"""Compresses every month that is over. Returns how many files were compressed. Meant for a thread of its
		own: a large month takes a few seconds."""
		current = monthKey(now or datetime.now())
		count = 0
		for address in self._addresses():
			for month, path in sorted(self._monthFiles(address).items()):
				if month < current and path.endswith(".csv"):
					try:
						self._compress(path)
						count += 1
					except OSError:
						pass
		return count

	def _compress(self, path: str) -> None:
		with self._fileLock:
			temporary = path + ".gz.tmp"
			with open(path, "rb") as source, gzip.open(temporary, "wb", compresslevel=6) as target:
				while True:
					chunk = source.read(1 << 20)
					if not chunk:
						break
					target.write(chunk)
			os.replace(temporary, path + ".gz")
			os.remove(path)

	def deleteDevice(self, device: str) -> int:
		"""Deletes every stored reading of a sensor. Returns how many readings were deleted."""
		address = device.upper()
		with self._fileLock:
			files = self._monthFiles(address)
			count = 0
			for path in files.values():
				try:
					count += sum(1 for line in _lines(path) if line and not line.startswith(HEADER[0] + ","))
				except OSError:
					pass
			folder = self._sensorFolder(address)
			try:
				names = os.listdir(folder)
			except OSError:
				return 0
			for name in names:
				try:
					os.remove(os.path.join(folder, name))
				except OSError:
					pass
			try:
				os.rmdir(folder)
			except OSError:
				pass
			with self._lock:
				for key in [key for key in self._months if key[0] == address]:
					del self._months[key]
				self._firsts.pop(address, None)
			self._batteryHours.pop(address, None)
			return count

	# Reading -----------------------------------------------------------------------------------

	def last(self, device: Optional[str] = None) -> Optional[Record]:
		"""The newest record, of the given device if one is given."""
		if device:
			return self._lastOf(device.upper())
		best = None
		for address in self._addresses():
			record = self._lastOf(address)
			if record is not None and (best is None or record.when > best.when):
				best = record
		return best

	def _lastOf(self, address: str) -> Optional[Record]:
		for month, path in sorted(self._monthFiles(address).items(), reverse=True):
			try:
				record = self._lastInFile(path)
			except OSError:
				continue
			if record is not None:
				return record
		return None

	@staticmethod
	def _lastInFile(path: str) -> Optional[Record]:
		if path.endswith(".gz"):
			for line in reversed(_lines(path)):
				record = _parseLine(line)
				if record is not None:
					return record
			return None
		size = os.path.getsize(path)
		window = _TAIL_BYTES
		while True:
			start = max(0, size - window)
			with open(path, "rb") as f:
				f.seek(start)
				chunk = f.read(size - start)
			lines = chunk.decode("utf-8", errors="replace").splitlines()
			if start > 0 and lines:
				lines = lines[1:]  # the first line may be cut off
			for line in reversed(lines):
				record = _parseLine(line)
				if record is not None:
					return record
			if start == 0 or window >= _MAX_TAIL_BYTES:
				return None
			window *= 4

	def _firstOf(self, address: str) -> Optional[float]:
		with self._lock:
			if address in self._firsts:
				return self._firsts[address]
		first = None
		for month, path in sorted(self._monthFiles(address).items()):
			try:
				for line in _lines(path) if path.endswith(".gz") else self._head(path):
					sample = _parseSample(line)
					if sample is not None:
						first = sample.when
						break
			except OSError:
				continue
			if first is not None:
				break
		if first is not None:
			with self._lock:
				self._firsts[address] = first
		return first

	@staticmethod
	def _head(path: str, count: int = 50) -> List[str]:
		with open(path, "rb") as f:
			return [line.decode("utf-8", errors="replace").rstrip("\r\n") for line in f.readlines(8192)][:count]

	def _columns(self, address: str, month: str) -> Optional[Columns]:
		"""The columns of one month of a sensor: read now, or the rows that were added since the last time."""
		for attempt in range(2):
			path = self._monthFiles(address).get(month)
			if path is None:
				return None
			try:
				return self._load(address, month, path)
			except FileNotFoundError:
				continue  # the month was compressed right now: look again
			except OSError:
				return None
		return None

	def _load(self, address: str, month: str, path: str) -> Columns:
		with self._lock:
			entry = self._months.get((address, month))
			if entry is None or entry.path != path:
				entry = self._months[(address, month)] = _Month(path, address)
			columns = entry.columns
			if path.endswith(".gz"):
				if len(columns):
					return columns  # a month that is over does not change
				data = _readBytes(path)
				complete = data
			else:
				size = os.path.getsize(path)
				if size < entry.offset:
					entry.columns = columns = Columns(address)
					entry.offset = 0
				if size == entry.offset:
					return columns
				data = _readBytes(path, entry.offset)
				end = data.rfind(b"\n")
				if end < 0:
					return columns  # a row that is still being written
				entry.offset += end + 1
				complete = data[:end + 1]
			before = len(columns)
			for line in complete.decode("utf-8", errors="replace").splitlines():
				sample = _parseSample(line)
				if sample is not None:
					columns.add(sample)
			if not columns.isSorted(before):
				columns.sortByTime()
			return columns

	def _between(self, address: str, start: Optional[float], end: Optional[float]) -> Series:
		months = sorted(self._monthFiles(address))
		if start is not None:
			months = [month for month in months if month >= monthKey(start)]
		if end is not None:
			months = [month for month in months if month <= monthKey(end - 0.001)]  # end itself is not included
		parts = [columns for columns in (self._columns(address, month) for month in months) if columns is not None]
		parts = [part for part in parts if len(part)]
		if not parts:
			return Series(Columns(address))
		columns = parts[0] if len(parts) == 1 else _concatenate(parts)
		first = 0 if start is None else bisect_left(columns.when, start)
		stop = len(columns) if end is None else bisect_left(columns.when, end)
		return Series(columns, first, max(first, stop))

	def _recent(self, address: str) -> Series:
		months = sorted(self._monthFiles(address), reverse=True)
		parts: List[Columns] = []
		total = 0
		for month in months:
			columns = self._columns(address, month)
			if columns is not None and len(columns):
				parts.insert(0, columns)
				total += len(columns)
			if total >= _RECENT_ROWS:
				break
		if not parts:
			return Series(Columns(address))
		columns = parts[0] if len(parts) == 1 else _concatenate(parts)
		return Series(columns, max(0, len(columns) - _RECENT_ROWS))

	def samples(self) -> List[Sample]:
		"""Every stored reading of every sensor as a list, sorted by time. A year of several sensors makes a list that
		takes a lot of memory, so this is for tools and tests: the statistics use sensors()."""
		merged: List[Sample] = []
		for sensor in self.sensors().values():
			merged.extend(sensor.between(None, None))
		merged.sort(key=lambda sample: sample.when)
		return merged

``n
## File: __init__.py
`py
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

``n
