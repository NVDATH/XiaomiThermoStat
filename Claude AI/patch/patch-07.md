# Mithermo patch 07: storage interval in seconds, minutes or hours, with an interval of its own for each sensor

Apply the set once, in Notepad++, with the files below open. NEW FILES are separate attachments.

@@@ PATCH 1/23 | addon/globalPlugins/mithermo/devices.py | devices: an interval of its own for each sensor
@@@ OLD
	bleName: str = ""  # the name the sensor advertises, shown in lists only
@@@ NEW
	bleName: str = ""  # the name the sensor advertises, shown in lists only
	interval: int = 0  # seconds between two stored readings of this sensor; 0: the interval of the settings
@@@ END

@@@ PATCH 2/23 | addon/globalPlugins/mithermo/devices.py | devices: load the interval
@@@ OLD
		result.append(Device(address, str(item.get("name", "")), str(item.get("bleName", ""))))
@@@ NEW
		try:
			interval = max(0, int(item.get("interval", 0)))
		except (TypeError, ValueError):
			interval = 0
		result.append(Device(address, str(item.get("name", "")), str(item.get("bleName", "")), interval))
@@@ END

@@@ PATCH 3/23 | addon/globalPlugins/mithermo/devices.py | devices: save the interval
@@@ OLD
	data = {"devices": [{"address": d.address, "name": d.name, "bleName": d.bleName} for d in devices]}
@@@ NEW
	data = {
		"devices": [
			{"address": d.address, "name": d.name, "bleName": d.bleName, "interval": d.interval} for d in devices
		]
	}
@@@ END

@@@ PATCH 4/23 | addon/globalPlugins/mithermo/__init__.py | plugin: the storage interval is in seconds
@@@ OLD
	"storeIntervalMinutes": "integer(default=10, min=1, max=1440)",
@@@ NEW
	# Seconds between two stored readings of a sensor that has no interval of its own. No upper limit.
	"storeIntervalSeconds": "integer(default=600, min=10)",
	# Only read once: earlier versions counted minutes (0: not set).
	"storeIntervalMinutes": "integer(default=0, min=0)",
@@@ END

@@@ PATCH 5/23 | addon/globalPlugins/mithermo/__init__.py | plugin: move an interval of an earlier version to seconds
@@@ OLD
		self._storeInterval: float = section["storeIntervalMinutes"] * 60.0
@@@ NEW
		if section["storeIntervalMinutes"]:
			section["storeIntervalSeconds"] = max(10, section["storeIntervalMinutes"] * 60)
			section["storeIntervalMinutes"] = 0
		self._storeInterval: float = float(section["storeIntervalSeconds"])
@@@ END

@@@ PATCH 6/23 | addon/globalPlugins/mithermo/__init__.py | plugin: reload the interval in seconds
@@@ OLD
		self._storeInterval = config.conf[_SECTION]["storeIntervalMinutes"] * 60.0
@@@ NEW
		self._storeInterval = float(config.conf[_SECTION]["storeIntervalSeconds"])
@@@ END

@@@ PATCH 7/23 | addon/globalPlugins/mithermo/__init__.py | plugin: each sensor has its own interval
@@@ OLD
			elif all(device.address != address for device in followed):
				return
			self._latest[address] = record
			now = time.monotonic()
			last = self._lastStore.get(address)
			if last is None or now - last >= self._storeInterval:
@@@ NEW
			elif all(device.address != address for device in followed):
				return
			self._latest[address] = record
			device = next((d for d in self._devices if d.address == address), None)
			interval = (device.interval if device is not None else 0) or self._storeInterval
			now = time.monotonic()
			last = self._lastStore.get(address)
			if last is None or now - last >= interval:
@@@ END

@@@ PATCH 8/23 | addon/globalPlugins/mithermo/__init__.py | plugin: keep the interval of the sensors that are set
@@@ OLD
		items = [Device(item.address.upper(), item.name, item.bleName) for item in items]
@@@ NEW
		items = [item._replace(address=item.address.upper()) for item in items]
@@@ END

@@@ PATCH 9/23 | addon/globalPlugins/mithermo/settings.py | settings: import intervals
@@@ OLD
from . import formatter
@@@ NEW
from . import formatter, intervals
@@@ END

@@@ PATCH 10/23 | addon/globalPlugins/mithermo/settings.py | settings: a dialog for the interval of one sensor
@@@ OLD
class MithermoSettingsPanel(SettingsPanel):
@@@ NEW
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


class MithermoSettingsPanel(SettingsPanel):
@@@ END

@@@ PATCH 11/23 | addon/globalPlugins/mithermo/settings.py | settings: number and unit of the storage interval
@@@ OLD
		# Translators: Label of a number field in the Mithermo settings: minutes between two stored readings.
		self.intervalEdit = sHelper.addLabeledControl(
			_("Store a reading every (&minutes):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=1,
			max=1440,
			initial=section["storeIntervalMinutes"],
		)
@@@ NEW
		number, unit = intervals.split(section["storeIntervalSeconds"])
		# Translators: Label of a number field in the Mithermo settings: the time between two stored readings
		# (the unit is chosen in the next field).
		self.intervalEdit = sHelper.addLabeledControl(
			_("Store a reading every (&number):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=intervals.minimumNumber(unit),
			max=intervals.MAX_VALUE,
			initial=number,
		)
		# Translators: Label of a choice in the Mithermo settings: the unit of the time between two stored readings.
		self.intervalUnitChoice = sHelper.addLabeledControl(_("Interval unit:"), wx.Choice, choices=list(intervals.unitNames()))
		self.intervalUnitChoice.SetSelection(unit)
		self.intervalUnitChoice.Bind(wx.EVT_CHOICE, self.onIntervalUnit)
@@@ END

@@@ PATCH 12/23 | addon/globalPlugins/mithermo/settings.py | settings: column of the storage interval
@@@ OLD
		self.deviceList.InsertColumn(2, _("Address"), width=self.scaleSize(170))
@@@ NEW
		self.deviceList.InsertColumn(2, _("Address"), width=self.scaleSize(170))
		# Translators: Column header in the list of followed sensors: the time between two stored readings.
		self.deviceList.InsertColumn(3, _("Storage interval"), width=self.scaleSize(140))
@@@ END

@@@ PATCH 13/23 | addon/globalPlugins/mithermo/settings.py | settings: button of the storage interval
@@@ OLD
		self.removeButton.Bind(wx.EVT_BUTTON, self.onRemove)
@@@ NEW
		self.removeButton.Bind(wx.EVT_BUTTON, self.onRemove)
		# Translators: Label of a button in the Mithermo settings that sets the storage interval of the selected sensor.
		self.intervalButton = bHelper.addButton(self, label=_("Stora&ge interval..."))
		self.intervalButton.Bind(wx.EVT_BUTTON, self.onSensorInterval)
@@@ END

@@@ PATCH 14/23 | addon/globalPlugins/mithermo/settings.py | settings: show the interval of a sensor in its row
@@@ OLD
		self.deviceList.SetItem(index, 2, device.address)
@@@ NEW
		self.deviceList.SetItem(index, 2, device.address)
		# Translators: In the list of followed sensors, the storage interval of a sensor that uses the default one.
		self.deviceList.SetItem(index, 3, intervals.describe(device.interval) if device.interval else _("Default"))
@@@ END

@@@ PATCH 15/23 | addon/globalPlugins/mithermo/settings.py | settings: the storage interval from the context menu of the sensors
@@@ OLD
			(_("Move &down\tCtrl+Down"), lambda: self._moveSelected(1)),
		):
@@@ NEW
			(_("Move &down\tCtrl+Down"), lambda: self._moveSelected(1)),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Storage &interval..."), self._intervalSelected),
		):
@@@ END

@@@ PATCH 16/23 | addon/globalPlugins/mithermo/settings.py | settings: choose the interval of the selected sensor, and the unit of the default one
@@@ OLD
	def onRemove(self, evt):
		self._removeSelected()
@@@ NEW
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
		default = intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection())
		dialog = SensorIntervalDialog(self, deviceLabel(device, index), device.interval, default)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._pending[index] = device._replace(interval=dialog.chosen())
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)

	def onIntervalUnit(self, evt):
		# Seconds cannot be shorter than the least interval; the other units start at one.
		self.intervalEdit.SetRange(intervals.minimumNumber(self.intervalUnitChoice.GetSelection()), intervals.MAX_VALUE)
@@@ END

@@@ PATCH 17/23 | addon/globalPlugins/mithermo/settings.py | settings: save the interval in seconds
@@@ OLD
		section["storeIntervalMinutes"] = self.intervalEdit.GetValue()
@@@ NEW
		section["storeIntervalSeconds"] = intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection())
@@@ END

@@@ PATCH 18/23 | tests/stubs.py | tests: the interval of the settings is in seconds
@@@ OLD
"storeIntervalMinutes": 10, "useLatestHeard": False,
@@@ NEW
"storeIntervalMinutes": 0, "storeIntervalSeconds": 600, "useLatestHeard": False,
@@@ END

@@@ PATCH 19/23 | tests/test_plugin_smoke.py | tests: reload the interval in seconds
@@@ OLD
	CONF["conf"]["mithermo"]["storeIntervalMinutes"] = 2
@@@ NEW
	CONF["conf"]["mithermo"]["storeIntervalSeconds"] = 120
@@@ END

@@@ PATCH 20/23 | tests/test_settings.py | tests: the panel has number and unit of the interval
@@@ OLD
	panel.autoStartCheckBox, panel.intervalEdit = Box(False), Box(10)
@@@ NEW
	panel.autoStartCheckBox, panel.intervalEdit, panel.intervalUnitChoice = Box(False), Box(10), Box(1)
@@@ END

@@@ PATCH 21/23 | tests/test_settings.py | tests: the panel builds the unit choice and the button
@@@ OLD
		"autoStartCheckBox", "intervalEdit", "latestHeardCheckBox",
@@@ NEW
		"autoStartCheckBox", "intervalEdit", "intervalUnitChoice", "intervalButton", "latestHeardCheckBox",
@@@ END

@@@ PATCH 22/23 | tests/test_settings.py | tests: the panel saves the interval in seconds
@@@ OLD
	panel.autoStartCheckBox, panel.intervalEdit, panel.latestHeardCheckBox = Box(True), Box(30), Box(True)
@@@ NEW
	panel.autoStartCheckBox, panel.intervalEdit, panel.latestHeardCheckBox = Box(True), Box(30), Box(True)
	panel.intervalUnitChoice = Box(1)  # minutes
@@@ END

@@@ PATCH 23/23 | tests/test_settings.py | tests: saved interval
@@@ OLD
conf["storeIntervalMinutes"] == 30 and
@@@ NEW
conf["storeIntervalSeconds"] == 1800 and
@@@ END
