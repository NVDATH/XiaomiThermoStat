# Patch 15: new storage (a folder for each sensor, a file for each month, compression), alert dialog fix, sensor picker, two decimals in the statistics

Files to open before applying: __init__.py alertsdialogs.py settings.py stats.py statswindow.py stubs.py test_alerts.py test_alerts_ui.py test_battery_packets.py test_plugin_smoke.py test_sensor_removal.py test_settings.py test_statswindow.py test_storage_interval.py

Whole files to replace: store.py, test_store.py, test_store_samples.py

@@@ PATCH 1/71 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 1
@@@ OLD
from .store import ReadingStore, Record
@@@ NEW
from .store import ReadingStore, Record, monthKey
@@@ END

@@@ PATCH 2/71 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 2
@@@ OLD
	"storeIntervalMinutes": "integer(default=0, min=0)",
@@@ NEW
	"storeIntervalMinutes": "integer(default=0, min=0)",
	# Compress the readings of the months that are over (the files of a month that is being written stay plain).
	"compressOldData": "boolean(default=True)",
@@@ END

@@@ PATCH 3/71 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 3
@@@ OLD
		self._store = ReadingStore(os.path.join(folder, "readings.csv"))
@@@ NEW
		self._store = ReadingStore(folder)
		self._compressOld: bool = bool(section["compressOldData"])
		self._archivedMonth: Optional[str] = None  # the month for which the old months were compressed
@@@ END

@@@ PATCH 4/71 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 4
@@@ OLD
				self._devices = (Device(address, "", name or ""),)
@@@ NEW
				self._devices = (Device(address, name or "", name or ""),)
@@@ END

@@@ PATCH 5/71 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 5
@@@ OLD
				self._store.append(record)
@@@ NEW
				self._store.append(record)
				self._maybeArchive(record.when)
@@@ END

@@@ PATCH 6/71 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 6
@@@ OLD
				log.error("XiaomiThermoStat: error while handling an advertisement", exc_info=True)
@@@ NEW
				log.error("XiaomiThermoStat: error while handling an advertisement", exc_info=True)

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
@@@ END

@@@ PATCH 7/71 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 7
@@@ OLD
		self._storeInterval = float(section["storeIntervalSeconds"])
@@@ NEW
		self._storeInterval = float(section["storeIntervalSeconds"])
		if bool(section["compressOldData"]) and not self._compressOld:
			self._archivedMonth = None  # compress the old months with the next reading
		self._compressOld = bool(section["compressOldData"])
@@@ END

@@@ PATCH 8/71 | addon/globalPlugins/XiaomiThermoStat/alertsdialogs.py | change 8
@@@ OLD
			number = helper.addLabeledControl(
				numberLabel, wx.SpinCtrlDouble, min=low, max=high, initial=min(max(shown, low), high), inc=step
@@@ NEW
			number = _addSpin(
				dialog, helper, numberLabel, min=low, max=high, initial=min(max(shown, low), high), inc=step
@@@ END

@@@ PATCH 9/71 | addon/globalPlugins/XiaomiThermoStat/alertsdialogs.py | change 9
@@@ OLD
			return _("The high humidity limit must be above the low one."), controls["humHigh"]
		return None

@@@ NEW
			return _("The high humidity limit must be above the low one."), controls["humHigh"]
		return None


def _addSpin(dialog, helper, label, **kwargs):
	"""A number field with decimals and its label. addLabeledControl of NVDA does not know a SpinCtrlDouble (it
	fails), so the label is made here, right before the field, which is how a screen reader finds the name."""
	row = wx.BoxSizer(wx.HORIZONTAL)
	text = wx.StaticText(dialog, label=label)
	spin = wx.SpinCtrlDouble(dialog, **kwargs)
	row.Add(text, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
	row.Add(spin, 0)
	helper.addItem(row)
	return spin

@@@ END

@@@ PATCH 10/71 | addon/globalPlugins/XiaomiThermoStat/alertsdialogs.py | change 10
@@@ OLD
		self.temperatureMarginEdit = sHelper.addLabeledControl(
			_("Temperature &margin to be back to normal (degrees {unit}):").format(unit=unit),
			wx.SpinCtrlDouble,
@@@ NEW
		self.temperatureMarginEdit = _addSpin(
			self,
			sHelper,
			_("Temperature &margin to be back to normal (degrees {unit}):").format(unit=unit),
@@@ END

@@@ PATCH 11/71 | addon/globalPlugins/XiaomiThermoStat/alertsdialogs.py | change 11
@@@ OLD
		self.humidityMarginEdit = sHelper.addLabeledControl(
			_("Humidity margin to be back to normal (&percent):"),
			wx.SpinCtrlDouble,
@@@ NEW
		self.humidityMarginEdit = _addSpin(
			self,
			sHelper,
			_("Humidity margin to be back to normal (&percent):"),
@@@ END

@@@ PATCH 12/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 12
@@@ OLD
import gui
import ui
@@@ NEW
import gui
import tones
import ui
@@@ END

@@@ PATCH 13/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 13
@@@ OLD
_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
@@@ NEW
_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
# How often the list of detected sensors looks for new ones.
_PICKER_REFRESH_MS = 1500
@@@ END

@@@ PATCH 14/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 14
@@@ OLD
	def __init__(self, parent):
@@@ NEW
	def __init__(self, parent, exclude=()):
		"""exclude: the addresses of the sensors that are in the list of followed sensors already."""
@@@ END

@@@ PATCH 15/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 15
@@@ OLD
		self._sensors = []
		super().__init__(parent)
@@@ NEW
		self._sensors = []
		self._exclude = {address.upper() for address in exclude}
		self._timer = None
		super().__init__(parent)
@@@ END

@@@ PATCH 16/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 16
@@@ OLD
	def postInit(self):
		self._updateOk()
		if self._sensors:
@@@ NEW
	def postInit(self):
		self._updateOk()
		# The list looks for new sensors by itself, as the scanning goes on in the background.
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self.onTimer, self._timer)
		self._timer.Start(_PICKER_REFRESH_MS)
		if self._sensors:
@@@ END

@@@ PATCH 17/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 17
@@@ OLD
			# Translators: Spoken when the sensor list is empty although scanning is running.
			text = _("No sensors detected yet. Make sure the sensor is not connected to another program.")
		wx.CallAfter(ui.message, text)
@@@ NEW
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
@@@ END

@@@ PATCH 18/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 18
@@@ OLD
		from . import _ageOf, _describeAge

		plugin = _plugin
		sensors = plugin.detectedSensors() if plugin is not None else []
		self.sensorList.DeleteAllItems()
		self._sensors = []
		for address, record, rssi, name in sensors:
			index = self.sensorList.InsertItem(self.sensorList.GetItemCount(), name)
			self.sensorList.SetItem(index, 1, address)
			self.sensorList.SetItem(index, 2, "%.1f" % record.reading.temperature)
			self.sensorList.SetItem(index, 3, "%.0f%%" % record.reading.humidity)
			self.sensorList.SetItem(index, 4, "" if rssi is None else "%d dBm" % rssi)
			self.sensorList.SetItem(index, 5, _describeAge(_ageOf(record)))
			self._sensors.append((address, name))
@@@ NEW
		self.sensorList.DeleteAllItems()
		self._sensors = []
		for sensor in self._detected():
			self._addRow(*sensor)

	def _detected(self):
		"""The sensors heard, strongest signal first, without those that are followed already."""
		plugin = _plugin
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
@@@ END

@@@ PATCH 19/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 19
@@@ OLD
	def onOk(self, evt):
@@@ NEW
	def onOk(self, evt):
		self._stopTimer()
@@@ END

@@@ PATCH 20/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 20
@@@ OLD
		self.autoStartCheckBox.SetValue(section["autoStart"])
@@@ NEW
		self.autoStartCheckBox.SetValue(section["autoStart"])
		# Translators: Label of a check box in the XiaomiThermoStat settings: the readings of months that are over are compressed.
		self.compressCheckBox = sHelper.addItem(
			wx.CheckBox(self, label=_("Compress the readings of past months to &free disk space"))
		)
		self.compressCheckBox.SetValue(section["compressOldData"])
@@@ END

@@@ PATCH 21/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 21
@@@ OLD
		self._pending.append(Device(address, "", bleName))
@@@ NEW
		self._pending.append(Device(address, bleName, bleName))  # the name that the sensor advertises is the first name
@@@ END

@@@ PATCH 22/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 22
@@@ OLD
		dialog = SensorPickerDialog(self)
@@@ NEW
		dialog = SensorPickerDialog(self, [device.address for device in self._pending])
@@@ END

@@@ PATCH 23/71 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 23
@@@ OLD
		section["autoStart"] = self.autoStartCheckBox.GetValue()
@@@ NEW
		section["autoStart"] = self.autoStartCheckBox.GetValue()
		section["compressOldData"] = self.compressCheckBox.GetValue()
@@@ END

@@@ PATCH 24/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 24
@@@ OLD
from bisect import bisect_left
@@@ NEW
from array import array
from bisect import bisect_left
from itertools import repeat
@@@ END

@@@ PATCH 25/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 25
@@@ OLD
from .store import Sample
@@@ NEW
from .store import Sample, Series
@@@ END

@@@ PATCH 26/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 26
@@@ OLD
def _between(samples: Sequence[Sample], start: float, end: float) -> List[Sample]:
	"""The samples of [start, end) from a list sorted by time."""
	return list(samples[bisect_left(samples, start, key=_when):bisect_left(samples, end, key=_when)])
@@@ NEW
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
@@@ END

@@@ PATCH 27/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 27
@@@ OLD
	diffs = [b.when - a.when for a, b in zip(samples, samples[1:]) if b.when > a.when]
@@@ NEW
	whens = _whens(samples)
	diffs = [b - a for a, b in zip(whens, whens[1:]) if b > a]
@@@ END

@@@ PATCH 28/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 28
@@@ OLD
	weights = [min(max(b.when - a.when, 0.0), cap) for a, b in zip(samples, samples[1:])]
@@@ NEW
	whens = _whens(samples)
	weights = [min(max(b - a, 0.0), cap) for a, b in zip(whens, whens[1:])]
@@@ END

@@@ PATCH 29/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 29
@@@ OLD
	return _mean([s.temperature for s in samples], weightsOf(samples, spacingOf(samples)))
@@@ NEW
	return _mean(_temps(samples), weightsOf(samples, spacingOf(samples)))
@@@ END

@@@ PATCH 30/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 30
@@@ OLD
	temps = [s.temperature for s in samples]
	hums = [s.humidity for s in samples]
	dews = [dewPoint(s.temperature, s.humidity) for s in samples]
@@@ NEW
	whens = _whens(samples)
	temps = _temps(samples)
	hums = _hums(samples)
	dews = [dewPoint(t, h) for t, h in zip(temps, hums)]
@@@ END

@@@ PATCH 31/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 31
@@@ OLD
	for s in samples:
		bounds = byDay.setdefault(datetime.fromtimestamp(s.when).date(), [s.temperature, s.temperature, 0])
		bounds[0] = min(bounds[0], s.temperature)
		bounds[1] = max(bounds[1], s.temperature)
@@@ NEW
	for when, t in zip(whens, temps):
		bounds = byDay.setdefault(datetime.fromtimestamp(when).date(), [t, t, 0])
		bounds[0] = min(bounds[0], t)
		bounds[1] = max(bounds[1], t)
@@@ END

@@@ PATCH 32/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 32
@@@ OLD
	gaps = [b.when - a.when for a, b in zip(samples, samples[1:]) if b.when - a.when > cap]
@@@ NEW
	gaps = [b - a for a, b in zip(whens, whens[1:]) if b - a > cap]
@@@ END

@@@ PATCH 33/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 33
@@@ OLD
	voltages = [s.batteryMv for s in samples if s.batteryMv is not None]
	return Summary(
		count=len(samples),
		lastAt=samples[-1].when,
@@@ NEW
	voltages = [value for value in _mvs(samples) if value is not None]
	return Summary(
		count=len(samples),
		lastAt=whens[-1],
@@@ END

@@@ PATCH 34/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 34
@@@ OLD
		tMinAt=samples[temps.index(tMin)].when,
		tMax=tMax,
		tMaxAt=samples[temps.index(tMax)].when,
@@@ NEW
		tMinAt=whens[temps.index(tMin)],
		tMax=tMax,
		tMaxAt=whens[temps.index(tMax)],
@@@ END

@@@ PATCH 35/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 35
@@@ OLD
		ahAvg=_mean([absoluteHumidity(s.temperature, s.humidity) for s in samples], weights),
@@@ NEW
		ahAvg=_mean([absoluteHumidity(t, h) for t, h in zip(temps, hums)], weights),
@@@ END

@@@ PATCH 36/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 36
@@@ OLD
		outside=_share([isOutside(s.temperature, s.humidity, limits) for s in samples], weights)
@@@ NEW
		outside=_share([isOutside(t, h, limits) for t, h in zip(temps, hums)], weights)
@@@ END

@@@ PATCH 37/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 37
@@@ OLD
	for s, w in zip(samples, weights):
		b = buckets.setdefault(
			_bucketKey(s.when, mode), [0, 0.0, 0.0, 0.0, s.temperature, s.temperature, s.humidity, s.humidity]
		)
		b[0] += 1
		b[1] += s.temperature * w
		b[2] += s.humidity * w
		b[3] += w
		b[4] = min(b[4], s.temperature)
		b[5] = max(b[5], s.temperature)
		b[6] = min(b[6], s.humidity)
		b[7] = max(b[7], s.humidity)
@@@ NEW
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
@@@ END

@@@ PATCH 38/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 38
@@@ OLD

class ReadingsTable:
@@@ NEW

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
@@@ END

@@@ PATCH 39/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 39
@@@ OLD
	def __init__(self, samples: Sequence[Sample], names: Dict[str, str], fmt: Fmt, newestFirst: bool = True):
		self._samples = samples
@@@ NEW
	def __init__(self, parts: Sequence[Sequence[Sample]], names: Dict[str, str], fmt: Fmt, newestFirst: bool = True):
		"""parts: the readings of each sensor in the period, each sorted by time. The rows of all of them come
		together in time order; only two numbers are kept for each row: the part and the place in it."""
		self._parts = parts
		self._partOf, self._place = _mergeOrder(parts)
@@@ END

@@@ PATCH 40/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 40
@@@ OLD
		return len(self._samples)

	def _sample(self, index: int) -> Sample:
		return self._samples[len(self._samples) - 1 - index if self._newestFirst else index]
@@@ NEW
		return len(self._partOf)

	def _sample(self, index: int) -> Sample:
		row = len(self._partOf) - 1 - index if self._newestFirst else index
		return self._parts[self._partOf[row]][self._place[row]]
@@@ END

@@@ PATCH 41/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 41
@@@ OLD
	samples: every stored reading, sorted by time. devices: (address, name) of the followed sensors, in order.
	selected: the address of the only sensor to show, or None for all of them.
	limits: the limits of the alerts of each sensor (by address), for the share of time outside them."""
	groups: Dict[str, List[Sample]] = {}
	for s in samples:
		groups.setdefault(s.device, []).append(s)
	followed = [(address.upper(), name) for address, name in devices]
	known = {address for address, name in followed}
	entries = followed + [(address, address) for address in sorted(groups) if address not in known]
	names = dict(entries)
	chosen = [entry for entry in entries if selected is None or entry[0] == selected.upper()]
	firstTime = min((g[0].when for g in groups.values()), default=None)
@@@ NEW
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
@@@ END

@@@ PATCH 42/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 42
@@@ OLD
		full = groups.get(address, [])
		inRange = _between(full, start, end)
@@@ NEW
		sensor = data.get(address)
		if sensor is None:
			sensor = ListData([])
		first, spacing = sensor.first, spacingOf(sensor.recent())
		inRange = sensor.between(start, end)
@@@ END

@@@ PATCH 43/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 43
@@@ OLD
			full[0].when if full else None,
			_between(full, *previous) if previous else (),
			full[:bisect_left(full, end, key=_when)],
			spacingOf(full),
@@@ NEW
			first,
			sensor.between(*previous) if previous else (),
			sensor.batteryUpTo(end),
			spacing,
@@@ END

@@@ PATCH 44/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 44
@@@ OLD
		perDevice.append((address, name, inRange, full[0].when if full else None, spacingOf(full)))
@@@ NEW
		perDevice.append((address, name, inRange, first, spacing))
@@@ END

@@@ PATCH 45/71 | addon/globalPlugins/XiaomiThermoStat/stats.py | change 45
@@@ OLD
		merged = heapq.merge(*[item[2] for item in perDevice], key=_when)
		detail = ReadingsTable(list(merged), names, fmt, newestFirst)
@@@ NEW
		detail = ReadingsTable([item[2] for item in perDevice], names, fmt, newestFirst)
@@@ END

@@@ PATCH 46/71 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 46
@@@ OLD
		fmt = stats.Fmt(
			section["temperatureUnit"] == "fahrenheit", section["temperatureDecimals"], section["humidityDecimals"]
		)
@@@ NEW
		# The statistics show the values with the two decimals of the sensor, whatever the spoken report uses.
		fmt = stats.Fmt(section["temperatureUnit"] == "fahrenheit", 2, 2)
@@@ END

@@@ PATCH 47/71 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 47
@@@ OLD
				result = stats.compute(self._plugin.store.samples(), *request)
@@@ NEW
				result = stats.compute(self._plugin.store.sensors(), *request)
@@@ END

@@@ PATCH 48/71 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 48
@@@ OLD
		_dialog = None
@@@ NEW
		_dialog = None
		plugin.store.release()  # the readings that the window read are let go
@@@ END

@@@ PATCH 49/71 | tests/stubs.py | change 49
@@@ OLD
	"deviceAddress": "", "autoStart": False, "storeIntervalMinutes": 0, "storeIntervalSeconds": 600,
@@@ NEW
	"deviceAddress": "", "autoStart": False, "storeIntervalMinutes": 0, "storeIntervalSeconds": 600,
	"compressOldData": False,
@@@ END

@@@ PATCH 50/71 | tests/stubs.py | change 50
@@@ OLD
		Menu=Anything, TextEntryDialog=Anything, MessageBox=lambda *a, **k: None, ID_OK=5100, ID_ANY=-1, OK=4,
@@@ NEW
		Menu=Anything, Timer=Anything, SpinCtrlDouble=Anything, TextEntryDialog=Anything, MessageBox=lambda *a, **k: None, ID_OK=5100, ID_ANY=-1, OK=4,
@@@ END

@@@ PATCH 51/71 | tests/test_alerts.py | change 51
@@@ OLD
		"asyncio", "bisect", "csv", "datetime", "functools", "heapq", "html", "io", "json", "math", "operator", "os",
		"re", "statistics", "string", "tempfile", "threading", "time", "typing",
	}
@@@ NEW
		"array", "asyncio", "bisect", "csv", "datetime", "functools", "gzip", "heapq", "html", "io", "itertools",
		"json", "math", "operator", "os", "re", "statistics", "string", "tempfile", "threading", "time", "typing",
	}  # gzip was tried in NVDA's Python console; array and itertools are built into python3xx.dll
@@@ END

@@@ PATCH 52/71 | tests/test_alerts_ui.py | change 52
@@@ OLD
	assert "outside" not in stats.SUMMARY_HIDDEN

@@@ NEW
	assert "outside" not in stats.SUMMARY_HIDDEN


def test_no_dialog_gives_a_spin_control_with_decimals_to_addlabeledcontrol():
	"""NVDA's addLabeledControl does not know wx.SpinCtrlDouble and fails with it (the alerts dialog did not open)."""
	import os
	with open(os.path.join(os.path.dirname(alertsdialogs.__file__), "alertsdialogs.py"), encoding="utf-8") as f:
		source = f.read()
	position = 0
	calls = 0
	while True:
		position = source.find("addLabeledControl(", position)
		if position < 0:
			break
		depth, end = 0, position + len("addLabeledControl")
		while True:
			depth += {"(": 1, ")": -1}.get(source[end], 0)
			end += 1
			if depth == 0:
				break
		assert "SpinCtrlDouble" not in source[position:end]
		calls += 1
		position = end
	assert calls >= 5


def test_every_dialog_of_the_alerts_can_be_built():
	settings = AlertSettings(limits=Limits(tempHigh=30.0), soundFiles=(("normal", "a.wav"),))
	for fahrenheit in (False, True):
		assert alertsdialogs.AlertsDialog(None, settings, fahrenheit, None) is not None
		assert alertsdialogs.AlertTimingDialog(None, settings, fahrenheit) is not None
		assert alertsdialogs.SensorAlertsDialog(None, "Kitchen", Device(A1, alertMode=MODE_OWN), settings, fahrenheit)
	assert alertsdialogs.AlertSoundsDialog(None, {"normal": "a.wav"}, None) is not None

@@@ END

@@@ PATCH 53/71 | tests/test_battery_packets.py | change 53
@@@ OLD
	return open(plugin._store.path, encoding="utf-8").read().splitlines()[1:]
@@@ NEW
	return plugin._store.lines()
@@@ END

@@@ PATCH 54/71 | tests/test_plugin_smoke.py | change 54
@@@ OLD
	return len(open(plugin._store.path, encoding="utf-8").read().splitlines())
@@@ NEW
	return len(plugin._store.lines())
@@@ END

@@@ PATCH 55/71 | tests/test_plugin_smoke.py | change 55
@@@ OLD
	assert plugin.devices == [Device(A1, "", "ATC_DDEE01")]
@@@ NEW
	assert plugin.devices == [Device(A1, "ATC_DDEE01", "ATC_DDEE01")]
@@@ END

@@@ PATCH 56/71 | tests/test_plugin_smoke.py | change 56
@@@ OLD
	assert rows(plugin) == 2
	# a second advertisement inside the interval updates the latest value but writes nothing
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 2
@@@ NEW
	assert rows(plugin) == 1
	# a second advertisement inside the interval updates the latest value but writes nothing
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 1
@@@ END

@@@ PATCH 57/71 | tests/test_plugin_smoke.py | change 57
@@@ OLD
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 3

@@@ NEW
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 2

@@@ END

@@@ PATCH 58/71 | tests/test_plugin_smoke.py | change 58
@@@ OLD
	assert A2 not in plugin._latest and rows(plugin) == 2
@@@ NEW
	assert A2 not in plugin._latest and rows(plugin) == 1
@@@ END

@@@ PATCH 59/71 | tests/test_plugin_smoke.py | change 59
@@@ OLD
	assert rows(plugin) == 3 and UI == []
@@@ NEW
	assert rows(plugin) == 2 and UI == []
@@@ END

@@@ PATCH 60/71 | tests/test_plugin_smoke.py | change 60
@@@ OLD
	assert XiaomiThermoStat._describeAge(seconds) == text

@@@ NEW
	assert XiaomiThermoStat._describeAge(seconds) == text


def test_the_months_that_are_over_are_compressed_once_for_each_month_when_the_option_is_on(plugin, monkeypatch):
	from datetime import datetime

	class Now:
		def __init__(self, target, name=None, daemon=None):
			self.target = target

		def start(self):
			self.target()

	monkeypatch.setattr(XiaomiThermoStat.threading, "Thread", Now)
	calls = []
	plugin._archive = lambda: calls.append(1)
	plugin._maybeArchive(datetime(2026, 12, 1))
	assert calls == []  # the option is off
	CONF["conf"]["XiaomiThermoStat"]["compressOldData"] = True
	plugin.reloadSettings()
	plugin._maybeArchive(datetime(2026, 12, 1))
	plugin._maybeArchive(datetime(2026, 12, 20))
	assert calls == [1]
	plugin._maybeArchive(datetime(2027, 1, 1))
	assert calls == [1, 1]
	CONF["conf"]["XiaomiThermoStat"]["compressOldData"] = False
	plugin.reloadSettings()
	plugin._maybeArchive(datetime(2027, 2, 1))
	assert calls == [1, 1]
	CONF["conf"]["XiaomiThermoStat"]["compressOldData"] = True
	plugin.reloadSettings()
	plugin._maybeArchive(datetime(2027, 2, 2))  # switched on again: the old months are looked at again
	assert calls == [1, 1, 1]

@@@ END

@@@ PATCH 61/71 | tests/test_sensor_removal.py | change 61
@@@ OLD
	s = ReadingStore(str(tmp_path / "r.csv"))
@@@ NEW
	s = ReadingStore(str(tmp_path))
@@@ END

@@@ PATCH 62/71 | tests/test_sensor_removal.py | change 62
@@@ OLD
	assert [x.device for x in s.samples()] == [A2] * 4 or {x.device.upper() for x in s.samples()} == {A2}
	assert s.last(A1) is None and s.last(A2).reading.temperature == 30.0
	assert open(s.path, encoding="utf-8").read().splitlines()[0].startswith("time,device")  # the header stays
	assert s.deleteDevice(A1) == 0 and s.deleteDevice("AA:BB:CC:DD:EE:99") == 0
	s.append(rec(9, A1))  # appending still works after the file was rewritten
@@@ NEW
	assert {x.device.upper() for x in s.samples()} == {A2} and len(s.samples()) == 4
	assert s.last(A1) is None and s.last(A2).reading.temperature == 30.0
	assert s.files(A1) == [] and not (tmp_path / "readings" / "AA-BB-CC-DD-EE-01").exists()  # its folder is gone
	assert s.files(A2) and s.lines(A2)  # the other sensor is untouched
	assert s.deleteDevice(A1) == 0 and s.deleteDevice("AA:BB:CC:DD:EE:99") == 0
	s.append(rec(9, A1))  # appending still works after the folder was deleted
@@@ END

@@@ PATCH 63/71 | tests/test_sensor_removal.py | change 63
@@@ OLD
	assert plugin.devices == [Device(A1, "", "ATC_1")]
@@@ NEW
	assert plugin.devices == [Device(A1, "ATC_1", "ATC_1")]
@@@ END

@@@ PATCH 64/71 | tests/test_settings.py | change 64
@@@ OLD
from stubs import ANSWERS, CONF, CONF_DEFAULTS, MESSAGES, OPENED, UI  # noqa: E402
@@@ NEW
from stubs import ANSWERS, BEEPS, CONF, CONF_DEFAULTS, MESSAGES, OPENED, UI  # noqa: E402
@@@ END

@@@ PATCH 65/71 | tests/test_settings.py | change 65
@@@ OLD
	panel.autoStartCheckBox, panel.intervalEdit, panel.intervalUnitChoice = Box(False), Box(10), Box(1)
@@@ NEW
	panel.autoStartCheckBox, panel.intervalEdit, panel.intervalUnitChoice = Box(False), Box(10), Box(1)
	panel.compressCheckBox = Box(True)
@@@ END

@@@ PATCH 66/71 | tests/test_settings.py | change 66
@@@ OLD
		"autoStartCheckBox", "intervalEdit", "intervalUnitChoice", "intervalButton", "sensorAlertsButton", "alertsButton", "unitChoice", "temperatureDecimalsEdit",
@@@ NEW
		"autoStartCheckBox", "compressCheckBox", "intervalEdit", "intervalUnitChoice", "intervalButton", "sensorAlertsButton", "alertsButton", "unitChoice", "temperatureDecimalsEdit",
@@@ END

@@@ PATCH 67/71 | tests/test_settings.py | change 67
@@@ OLD
	dialog.chosenAddress, dialog.chosenName, dialog._sensors, dialog.sensorList = "", "", [], FakeList()
@@@ NEW
	dialog.chosenAddress, dialog.chosenName, dialog._sensors, dialog.sensorList = "", "", [], FakeList()
	dialog._exclude, dialog._timer = set(), None
@@@ END

@@@ PATCH 68/71 | tests/test_settings.py | change 68
@@@ OLD
	assert OPENED[0][1] is settings.XiaomiThermoStatSettingsPanel

@@@ NEW
	assert OPENED[0][1] is settings.XiaomiThermoStatSettingsPanel


def pickerDialog(exclude=()):
	dialog = settings.SensorPickerDialog.__new__(settings.SensorPickerDialog)
	dialog.chosenAddress, dialog.chosenName, dialog._sensors, dialog.sensorList = "", "", [], FakeList()
	dialog._exclude, dialog._timer = {a.upper() for a in exclude}, None
	dialog.sensorList.SetFocus = lambda: None
	dialog.FindWindowById = lambda windowId: dialog.okButton
	dialog.okButton = Box()
	dialog.okButton.Enable = lambda flag: setattr(dialog.okButton, "enabled", flag)
	return dialog


def test_the_picker_does_not_list_sensors_that_are_followed_already(plugin):
	plugin._onAdvertisement(A1, SD, -70, "ATC_1")
	plugin._onAdvertisement(A2, SD, -40, "ATC_2")
	dialog = pickerDialog(exclude=[A2.lower()])
	dialog._fillList()
	assert dialog._sensors == [(A1, "ATC_1")]


def test_the_picker_finds_new_sensors_by_itself_adds_them_at_the_end_and_beeps(plugin):
	dialog = pickerDialog()
	dialog._fillList()
	dialog._updateOk()
	assert dialog._sensors == [] and dialog.okButton.enabled is False
	BEEPS.clear()
	dialog._addNewSensors()
	assert BEEPS == []  # nothing new: no beep
	plugin._onAdvertisement(A1, SD, -70, "ATC_1")
	dialog._addNewSensors()
	assert dialog._sensors == [(A1, "ATC_1")] and len(BEEPS) == 1 and dialog.okButton.enabled is True
	assert dialog.sensorList.states[0] is True  # the first one is selected, so that OK can use it
	plugin._onAdvertisement(A2, SD, -30, "ATC_2")  # a stronger signal, but the list does not move under the user
	dialog._addNewSensors()
	assert dialog._sensors == [(A1, "ATC_1"), (A2, "ATC_2")] and len(BEEPS) == 2
	dialog._addNewSensors()
	assert len(BEEPS) == 2
	plugin._onAdvertisement("AA:BB:CC:DD:EE:03", SD, -60, "ATC_3")
	dialog._exclude = {"AA:BB:CC:DD:EE:03"}
	dialog._addNewSensors()
	assert len(dialog._sensors) == 2 and len(BEEPS) == 2  # a sensor that is followed is not announced


def test_a_sensor_that_is_added_takes_the_name_that_it_advertises(plugin):
	panel = fakePanel(plugin)
	panel._addDevice(A1, "ATC_DDEE01")
	panel._addDevice(A2, "")
	assert panel._pending == [Device(A1, "ATC_DDEE01", "ATC_DDEE01"), Device(A2)]
	assert [row[1] for row in panel.deviceList.rows] == ["ATC_DDEE01", "Sensor 2"]

@@@ END

@@@ PATCH 69/71 | tests/test_statswindow.py | change 69
@@@ OLD
	assert not any(level == "error" for level, text in stubs.LOG), stubs.LOG

@@@ NEW
	assert not any(level == "error" for level, text in stubs.LOG), stubs.LOG


def test_the_statistics_show_two_decimals_whatever_the_spoken_report_uses(plugin):
	fill(plugin)
	CONF["conf"]["XiaomiThermoStat"].update(temperatureDecimals=0, humidityDecimals=0)
	d = window(plugin)
	d._startLoad()
	joinThreads()
	ids = [c[0] for c in stats.summaryColumns()]
	cells = d.summaryList.table.cells(0)
	assert cells[ids.index("tlast")].count(".") == 1 and len(cells[ids.index("tlast")].split(".")[1]) == 2
	assert len(cells[ids.index("hlast")].split(".")[1]) == 2
	assert len(d.detailList.table.cells(0)[2].split(".")[1]) == 2

@@@ END

@@@ PATCH 70/71 | tests/test_storage_interval.py | change 70
@@@ OLD
	return len(open(plugin._store.path, encoding="utf-8").read().splitlines()) - 1
@@@ NEW
	return len(plugin._store.lines())
@@@ END

@@@ PATCH 71/71 | tests/test_storage_interval.py | change 71
@@@ OLD
	stored = [line.split(",")[1] for line in open(plugin._store.path, encoding="utf-8").read().splitlines()[1:]]
@@@ NEW
	stored = [line.split(",")[1] for line in plugin._store.lines()]
@@@ END
