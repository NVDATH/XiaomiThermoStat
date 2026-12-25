# Patch 10: alerts round, sample preview, removed options

Files to open before applying: exporter.py, settings.py, stats.py, statswindow.py, stubs.py, test_battery_packets.py, test_devices.py, test_plugin_smoke.py, test_settings.py

@@@ PATCH 1/44 | addon/globalPlugins/mithermo/settings.py | change 1
@@@ OLD
from . import formatter, intervals
@@@ NEW
from . import alertsdialogs, alerts, formatter, intervals
@@@ END

@@@ PATCH 2/44 | addon/globalPlugins/mithermo/settings.py | change 2
@@@ OLD
		self.autoStartCheckBox.SetValue(section["autoStart"])
@@@ NEW
		self.autoStartCheckBox.SetValue(section["autoStart"])
		self._alertSettings = alerts.loadSettings(section)
@@@ END

@@@ PATCH 3/44 | addon/globalPlugins/mithermo/settings.py | change 3
@@@ OLD
		self.intervalUnitChoice.Bind(wx.EVT_CHOICE, self.onIntervalUnit)
		# Translators: Label of a check box in the Mithermo settings.
		self.latestHeardCheckBox = sHelper.addItem(
			wx.CheckBox(self, label=_("Speak the &latest value heard (otherwise the last stored row)"))
		)
		self.latestHeardCheckBox.SetValue(section["useLatestHeard"])
@@@ NEW
		self.intervalUnitChoice.Bind(wx.EVT_CHOICE, self.onIntervalUnit)
@@@ END

@@@ PATCH 4/44 | addon/globalPlugins/mithermo/settings.py | change 4
@@@ OLD
		self.deviceList.InsertColumn(3, _("Storage interval"), width=self.scaleSize(140))
@@@ NEW
		self.deviceList.InsertColumn(3, _("Storage interval"), width=self.scaleSize(140))
		# Translators: Column header in the list of followed sensors: whether the sensor has alerts of its own.
		self.deviceList.InsertColumn(4, _("Alerts"), width=self.scaleSize(110))
@@@ END

@@@ PATCH 5/44 | addon/globalPlugins/mithermo/settings.py | change 5
@@@ OLD
		self.intervalButton.Bind(wx.EVT_BUTTON, self.onSensorInterval)
@@@ NEW
		self.intervalButton.Bind(wx.EVT_BUTTON, self.onSensorInterval)
		# Translators: Label of a button in the Mithermo settings that sets the alert limits of the selected sensor.
		self.sensorAlertsButton = bHelper.addButton(self, label=_("Alert li&mits..."))
		self.sensorAlertsButton.Bind(wx.EVT_BUTTON, self.onSensorAlerts)
@@@ END

@@@ PATCH 6/44 | addon/globalPlugins/mithermo/settings.py | change 6
@@@ OLD
		)
		# Translators: Label of a button in the Mithermo settings that opens the statistics window.
@@@ NEW
		)
		# Translators: Label of a button in the Mithermo settings that opens the dialog of the alerts.
		self.alertsButton = sHelper.addItem(wx.Button(self, label=_("A&lerts...")))
		self.alertsButton.Bind(wx.EVT_BUTTON, self.onAlerts)
		# Translators: Label of a button in the Mithermo settings that opens the statistics window.
@@@ END

@@@ PATCH 7/44 | addon/globalPlugins/mithermo/settings.py | change 7
@@@ OLD
		self.deviceList.SetItem(index, 3, intervals.describe(device.interval) if device.interval else _("Default"))
@@@ NEW
		self.deviceList.SetItem(index, 3, intervals.describe(device.interval) if device.interval else _("Default"))
		self.deviceList.SetItem(index, 4, alerts.modeColumn(device.alertMode))
@@@ END

@@@ PATCH 8/44 | addon/globalPlugins/mithermo/settings.py | change 8
@@@ OLD
			(_("Storage &interval..."), self._intervalSelected),
@@@ NEW
			(_("Storage &interval..."), self._intervalSelected),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Alert &limits..."), self._alertSelected),
@@@ END

@@@ PATCH 9/44 | addon/globalPlugins/mithermo/settings.py | change 9
@@@ OLD

	def onIntervalUnit(self, evt):
@@@ NEW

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
			self.unitChoice.GetSelection() == 1,
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				mode, limits = dialog.chosen()
				self._pending[index] = device._replace(alertMode=mode, limits=limits)
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)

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
@@@ END

@@@ PATCH 10/44 | addon/globalPlugins/mithermo/settings.py | change 10
@@@ OLD
	def _updatePreview(self) -> None:
@@@ NEW
	def _updatePreview(self) -> None:
		from . import deviceLabel

@@@ END

@@@ PATCH 11/44 | addon/globalPlugins/mithermo/settings.py | change 11
@@@ OLD
				self.humidityDecimalsEdit.GetValue(),
@@@ NEW
				self.humidityDecimalsEdit.GetValue(),
				[deviceLabel(device, index) for index, device in enumerate(self._pending)],
@@@ END

@@@ PATCH 12/44 | addon/globalPlugins/mithermo/settings.py | change 12
@@@ OLD
		section["storeIntervalSeconds"] = intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection())
		section["useLatestHeard"] = self.latestHeardCheckBox.GetValue()
@@@ NEW
		section["storeIntervalSeconds"] = intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection())
@@@ END

@@@ PATCH 13/44 | addon/globalPlugins/mithermo/settings.py | change 13
@@@ OLD
		if plugin is None:
			return
		plugin.reloadSettings()
@@@ NEW
		if plugin is None:
			alerts.saveSettings(section, self._alertSettings)
			return
		alerts.saveSettings(section, plugin.installAlertSounds(self._alertSettings))
		plugin.reloadSettings()
@@@ END

@@@ PATCH 14/44 | addon/globalPlugins/mithermo/stats.py | change 14
@@@ OLD
from . import formatter
@@@ NEW
from . import formatter
from .alerts import isOutside
from .devices import Limits
@@@ END

@@@ PATCH 15/44 | addon/globalPlugins/mithermo/stats.py | change 15
@@@ OLD
	daysLeft: Optional[float] = None
@@@ NEW
	daysLeft: Optional[float] = None
	outside: Optional[float] = None
@@@ END

@@@ PATCH 16/44 | addon/globalPlugins/mithermo/stats.py | change 16
@@@ OLD
	fallbackSpacing: float = DEFAULT_SPACING,
) -> Summary:
@@@ NEW
	fallbackSpacing: float = DEFAULT_SPACING,
	limits: Optional[Limits] = None,
) -> Summary:
@@@ END

@@@ PATCH 17/44 | addon/globalPlugins/mithermo/stats.py | change 17
@@@ OLD
	batterySamples: all the samples of the sensor up to the end, for the battery estimate.
@@@ NEW
	batterySamples: all the samples of the sensor up to the end, for the battery estimate.
	limits: the limits of the alerts of the sensor, for the share of time outside them.
@@@ END

@@@ PATCH 18/44 | addon/globalPlugins/mithermo/stats.py | change 18
@@@ OLD
		humHigh=_share([h > HIGH_HUMIDITY for h in hums], weights),
@@@ NEW
		humHigh=_share([h > HIGH_HUMIDITY for h in hums], weights),
		outside=_share([isOutside(s.temperature, s.humidity, limits) for s in samples], weights)
		if limits is not None and limits.active()
		else None,
@@@ END

@@@ PATCH 19/44 | addon/globalPlugins/mithermo/stats.py | change 19
@@@ OLD
		("humhigh", _("Humidity above 70"), 120),
@@@ NEW
		("humhigh", _("Humidity above 70"), 120),
		# Translators: Column header of the summary list of the statistics window: the share of the time in which a
		# value was beyond a limit of the alerts.
		("outside", _("Time outside limits"), 130),
@@@ END

@@@ PATCH 20/44 | addon/globalPlugins/mithermo/stats.py | change 20
@@@ OLD
		_("Time with humidity above 70 (%)"),
@@@ NEW
		_("Time with humidity above 70 (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Time outside the limits (%)"),
@@@ END

@@@ PATCH 21/44 | addon/globalPlugins/mithermo/stats.py | change 21
@@@ OLD
		"humhigh": _percent(s.humHigh),
@@@ NEW
		"humhigh": _percent(s.humHigh),
		"outside": _percent(s.outside),
@@@ END

@@@ PATCH 22/44 | addon/globalPlugins/mithermo/stats.py | change 22
@@@ OLD
		_percentValue(s.humHigh),
@@@ NEW
		_percentValue(s.humHigh),
		_percentValue(s.outside),
@@@ END

@@@ PATCH 23/44 | addon/globalPlugins/mithermo/stats.py | change 23
@@@ OLD
	now: float,
) -> Result:
@@@ NEW
	now: float,
	limits: Optional[Dict[str, Limits]] = None,
) -> Result:
@@@ END

@@@ PATCH 24/44 | addon/globalPlugins/mithermo/stats.py | change 24
@@@ OLD
	selected: the address of the only sensor to show, or None for all of them."""
@@@ NEW
	selected: the address of the only sensor to show, or None for all of them.
	limits: the limits of the alerts of each sensor (by address), for the share of time outside them."""
@@@ END

@@@ PATCH 25/44 | addon/globalPlugins/mithermo/stats.py | change 25
@@@ OLD
			spacingOf(full),
@@@ NEW
			spacingOf(full),
			limits.get(address) if limits else None,
@@@ END

@@@ PATCH 26/44 | addon/globalPlugins/mithermo/statswindow.py | change 26
@@@ OLD
		request = (
			devices, self._selected, self._period, self._custom, self._view, fmt, self._newestFirst, time.time()
@@@ NEW
		limits = {device.address: self._plugin.limitsOf(device) for device in self._plugin.devices}
		request = (
			devices, self._selected, self._period, self._custom, self._view, fmt, self._newestFirst, time.time(),
			limits,
@@@ END

@@@ PATCH 27/44 | addon/globalPlugins/mithermo/exporter.py | change 27
@@@ OLD
			_("The shares of time are the time with relative humidity from 30 to 50 percent, and above 70 percent."),
@@@ NEW
			_("The shares of time are the time with relative humidity from 30 to 50 percent, and above 70 percent."),
			# Translators: Note at the end of an export of the summary.
			_(
				"The time outside the limits is the share of the period in which the temperature or the humidity was "
				"above a high limit or below a low limit of the alerts of the sensor. It is empty for a sensor that has "
				"no limit. The limits are those that are set now, also for earlier readings."
			),
@@@ END

@@@ PATCH 28/44 | tests/stubs.py | change 28
@@@ OLD
CONF_DEFAULTS = {
	"deviceAddress": "", "autoStart": False, "storeIntervalMinutes": 0, "storeIntervalSeconds": 600, "useLatestHeard": False,
	"temperatureUnit": "celsius", "temperatureDecimals": 1, "humidityDecimals": 0, "template": "",
	"statsPeriod": "7d", "statsView": "readings", "statsNewestFirst": True, "statsSummaryColumns": "",
	"statsReadingColumns": "", "statsExportDetailed": True, "statsExportNotes": True}
@@@ NEW
BEEPS, WAVES = [], []
CONF_DEFAULTS = {
	"deviceAddress": "", "autoStart": False, "storeIntervalMinutes": 0, "storeIntervalSeconds": 600,
	"temperatureUnit": "celsius", "temperatureDecimals": 1, "humidityDecimals": 0, "template": "",
	"statsPeriod": "7d", "statsView": "readings", "statsNewestFirst": True, "statsSummaryColumns": "",
	"statsReadingColumns": "", "statsExportDetailed": True, "statsExportNotes": True,
	"alertsEnabled": False, "alertTempHighOn": False, "alertTempHigh": 30.0, "alertTempLowOn": False,
	"alertTempLow": 18.0, "alertHumHighOn": False, "alertHumHigh": 70.0, "alertHumLowOn": False,
	"alertHumLow": 30.0, "alertSilentOn": False, "alertSilentMinutes": 15, "alertNotifyNormal": False,
	"alertSpeak": True, "alertBeep": True, "alertPlaySounds": False, "alertHoldSeconds": 60,
	"alertTempMargin": 0.5, "alertHumMargin": 3.0, "alertCooldownMinutes": 30, "alertReminderMinutes": 0,
	"alertSoundTempHigh": "", "alertSoundTempLow": "", "alertSoundHumHigh": "", "alertSoundHumLow": "",
	"alertSoundNormal": "", "alertSoundSilent": ""}
@@@ END

@@@ PATCH 29/44 | tests/stubs.py | change 29
@@@ OLD
		def __init__(self, parent, sizer=None, orientation=None):
			pass
@@@ NEW
		def __init__(self, parent, sizer=None, orientation=None):
			self.sizer = sizer if sizer is not None else Anything()

		def addDialogDismissButtons(self, buttons, separated=False):
			return None
@@@ END

@@@ PATCH 30/44 | tests/stubs.py | change 30
@@@ OLD
	mod("tones", beep=lambda *a, **k: None)
	mod("logHandler", log=SimpleNamespace(
		info=lambda m, **k: LOG.append(("info", m)), error=lambda m, **k: LOG.append(("error", m))))
@@@ NEW
	mod("tones", beep=lambda *a, **k: BEEPS.append(a))
	mod("nvwave", playWaveFile=lambda path, asynchronous=True, **k: WAVES.append(path))
	mod("logHandler", log=SimpleNamespace(
		info=lambda m, **k: LOG.append(("info", m)), error=lambda m, **k: LOG.append(("error", m)),
		warning=lambda m, **k: LOG.append(("warning", m))))
@@@ END

@@@ PATCH 31/44 | tests/test_battery_packets.py | change 31
@@@ OLD
	plugin.script_speakBattery(None)
	assert UI == ["Battery 97 percent, 2980 millivolts"]
@@@ NEW
	CONF["conf"]["mithermo"]["template"] = "$battery $mv"  # the battery is part of the template, not a command
	plugin.script_speakLatest(None)
	assert UI == ["97 2980"]
@@@ END

@@@ PATCH 32/44 | tests/test_plugin_smoke.py | change 32
@@@ OLD
	plugin.script_speakBattery(None)
	assert UI == ["No reading available", "Battery level not available"]
@@@ NEW
	assert UI == ["No reading available"]
	assert not hasattr(plugin, "script_speakBattery")  # the battery is a variable of the template
@@@ END

@@@ PATCH 33/44 | tests/test_plugin_smoke.py | change 33
@@@ OLD
	plugin.script_speakBattery(None)
	assert UI[1] == DEFAULT_TEXT
	assert UI[2] == "Battery 95 percent, 3083 millivolts"
@@@ NEW
	assert UI[1] == DEFAULT_TEXT
@@@ END

@@@ PATCH 34/44 | tests/test_plugin_smoke.py | change 34
@@@ OLD
		"Sensor 2: temperature 20.0 degrees C, humidity 100%, just now")
	plugin.script_speakBattery(None)
	assert UI[-1].splitlines()[0] == "Kitchen: Battery 95 percent, 3083 millivolts"
@@@ NEW
		"Sensor 2: temperature 20.0 degrees C, humidity 100%, just now")
@@@ END

@@@ PATCH 35/44 | tests/test_plugin_smoke.py | change 35
@@@ OLD
def test_latest_heard_value_reports_its_own_age(plugin):
	CONF["conf"]["mithermo"]["useLatestHeard"] = True
	plugin._onAdvertisement(A1, SD, -60)
@@@ NEW
def test_the_value_heard_last_is_spoken_with_its_own_age(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\njust now")
@@@ END

@@@ PATCH 36/44 | tests/test_plugin_smoke.py | change 36
@@@ OLD
def test_last_stored_row_is_the_default_source_and_its_age_is_used(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin._store.append(plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5)))
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\n5 minutes ago")
	CONF["conf"]["mithermo"]["useLatestHeard"] = True
	plugin.script_speakLatest(None)
@@@ NEW
def test_after_a_start_the_last_stored_row_is_spoken_until_the_sensor_is_heard(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin._store.append(plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5)))
	again = mithermo.GlobalPlugin()
	again.script_speakLatest(None)
	assert UI[-1].endswith("\njust now") is False and UI[-1].endswith("\n5 minutes ago")
	again._onAdvertisement(A1, SD, -60)
	again.script_speakLatest(None)
@@@ END

@@@ PATCH 37/44 | tests/test_plugin_smoke.py | change 37
@@@ OLD
def test_preview_uses_a_sample_without_readings_and_the_real_reading_otherwise(plugin):
	assert plugin.previewReport("", False, 1, 0) == "temperature: 22.5 degrees C\nhumidity 55%\njust now"
	plugin._onAdvertisement(A1, OTHER, -60)
	assert plugin.previewReport("$temp$unit $hum", True, 0, 0) == "68F 100"
@@@ NEW
def test_preview_always_uses_invented_values_for_the_sensors_it_is_given(plugin):
	assert plugin.previewReport("", False, 1, 0) == "temperature: 22.5 degrees C\nhumidity 55%\njust now"
	plugin._onAdvertisement(A1, OTHER, -60)  # a real reading does not change the preview
	assert plugin.previewReport("$temp$unit $hum", True, 0, 0) == "72F 55"
	assert plugin.previewReport("$device01 $temp01|$device02 $temp02|$temp03", False, 1, 0, ["Kitchen", "Hall"]) == (
		"Kitchen 22.5|Hall 24.0|$temp03")
	default = plugin.previewReport("", False, 1, 0, ["Kitchen", "Hall"])
	assert default.splitlines()[0].startswith("Kitchen: temperature 22.5") and "Hall: temperature 24.0" in default
@@@ END

@@@ PATCH 38/44 | tests/test_settings.py | change 38
@@@ OLD
from mithermo import decoder, settings  # noqa: E402
@@@ NEW
from mithermo import alerts, decoder, settings  # noqa: E402
@@@ END

@@@ PATCH 39/44 | tests/test_settings.py | change 39
@@@ OLD
	panel.latestHeardCheckBox, panel.unitChoice = Box(False), Box(0)
@@@ NEW
	panel.unitChoice = Box(0)
	panel._alertSettings = alerts.loadSettings(CONF["conf"]["mithermo"])
@@@ END

@@@ PATCH 40/44 | tests/test_settings.py | change 40
@@@ OLD
		"autoStartCheckBox", "intervalEdit", "intervalUnitChoice", "intervalButton", "latestHeardCheckBox", "unitChoice", "temperatureDecimalsEdit",
@@@ NEW
		"autoStartCheckBox", "intervalEdit", "intervalUnitChoice", "intervalButton", "sensorAlertsButton", "alertsButton", "unitChoice", "temperatureDecimalsEdit",
@@@ END

@@@ PATCH 41/44 | tests/test_settings.py | change 41
@@@ OLD
	assert [row[1] for row in panel.deviceList.rows] == ["Kitchen", "Sensor 2"]
@@@ NEW
	assert [row[1] for row in panel.deviceList.rows] == ["Kitchen", "Sensor 2"]
	assert [row[4] for row in panel.deviceList.rows] == ["Default", "Default"]
@@@ END

@@@ PATCH 42/44 | tests/test_settings.py | change 42
@@@ OLD
	panel.autoStartCheckBox, panel.intervalEdit, panel.latestHeardCheckBox = Box(True), Box(30), Box(True)
@@@ NEW
	panel.autoStartCheckBox, panel.intervalEdit = Box(True), Box(30)
@@@ END

@@@ PATCH 43/44 | tests/test_settings.py | change 43
@@@ OLD
	assert conf["autoStart"] is True and conf["storeIntervalSeconds"] == 1800 and conf["useLatestHeard"] is True
@@@ NEW
	assert conf["autoStart"] is True and conf["storeIntervalSeconds"] == 1800
@@@ END

@@@ PATCH 44/44 | tests/test_devices.py | change 44
@@@ OLD
	assert devices.load(str(path)) == [Device("AA:BB", "A", "")]

@@@ NEW
	assert devices.load(str(path)) == [Device("AA:BB", "A", "")]


def test_the_alerts_of_a_sensor_roundtrip_and_damaged_entries_mean_the_default(tmp_path):
	path = str(tmp_path / "d.json")
	items = [
		Device("AA:01", "A", "", 0, devices.MODE_OWN, devices.Limits(tempHigh=30.0, humLow=25.5)),
		Device("AA:02", "B", "", 0, devices.MODE_OFF),
		Device("AA:03"),
	]
	devices.save(path, items)
	assert devices.load(path) == items
	data = json.load(open(path, encoding="utf-8"))
	data["devices"][0]["alerts"] = {"mode": "sometimes", "tempHigh": "hot", "humLow": True, "humHigh": 70}
	data["devices"][1]["alerts"] = "off"
	del data["devices"][2]["alerts"]
	json.dump(data, open(path, "w", encoding="utf-8"))
	loaded = devices.load(path)
	assert loaded[0] == Device("AA:01", "A", "", 0, devices.MODE_DEFAULT, devices.Limits(humHigh=70.0))
	assert loaded[1] == Device("AA:02", "B") and loaded[2] == Device("AA:03")

@@@ END
