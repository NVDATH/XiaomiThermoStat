# Patch 14: every name becomes XiaomiThermoStat (data folder, configuration section, classes, threads)

Apply after patch-13.

Files: __init__.py alertsounds.py scanner.py settings.py statswindow.py make_sample_readings.py stubs.py test_alerts_ui.py test_battery_packets.py test_plugin_smoke.py test_settings.py test_statswindow.py test_storage_interval.py

@@@ PATCH 1/41 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 1
@@@ OLD
# The old name of the add-on: the configuration section and the data folder keep it, so that the saved settings
# and the stored readings stay where they are.
_SECTION = "mithermo"
@@@ NEW
_SECTION = "XiaomiThermoStat"
@@@ END

@@@ PATCH 2/41 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 2
@@@ OLD
		folder = os.path.join(globalVars.appArgs.configPath, "mithermo")
@@@ NEW
		folder = os.path.join(globalVars.appArgs.configPath, "XiaomiThermoStat")
@@@ END

@@@ PATCH 3/41 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 3
@@@ OLD
		self._ticker = threading.Thread(target=self._tickerLoop, args=(stop,), name="MithermoAlerts", daemon=True)
@@@ NEW
		self._ticker = threading.Thread(target=self._tickerLoop, args=(stop,), name="XiaomiThermoStatAlerts", daemon=True)
@@@ END

@@@ PATCH 4/41 | addon/globalPlugins/XiaomiThermoStat/alertsounds.py | change 4
@@@ OLD
		threading.Thread(target=self._run, args=(path,), name="MithermoAlertSound", daemon=True).start()
@@@ NEW
		threading.Thread(target=self._run, args=(path,), name="XiaomiThermoStatAlertSound", daemon=True).start()
@@@ END

@@@ PATCH 5/41 | addon/globalPlugins/XiaomiThermoStat/scanner.py | change 5
@@@ OLD
		self._thread = threading.Thread(target=self._run, name="MithermoScanner", daemon=True)
@@@ NEW
		self._thread = threading.Thread(target=self._run, name="XiaomiThermoStatScanner", daemon=True)
@@@ END

@@@ PATCH 6/41 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 6
@@@ OLD
_SECTION = "mithermo"
@@@ NEW
_SECTION = "XiaomiThermoStat"
@@@ END

@@@ PATCH 7/41 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 7
@@@ OLD
	if MithermoSettingsPanel not in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.append(MithermoSettingsPanel)
@@@ NEW
	if XiaomiThermoStatSettingsPanel not in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.append(XiaomiThermoStatSettingsPanel)
@@@ END

@@@ PATCH 8/41 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 8
@@@ OLD
	if MithermoSettingsPanel in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.remove(MithermoSettingsPanel)
@@@ NEW
	if XiaomiThermoStatSettingsPanel in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.remove(XiaomiThermoStatSettingsPanel)
@@@ END

@@@ PATCH 9/41 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 9
@@@ OLD
	wx.CallAfter(gui.mainFrame.popupSettingsDialog, NVDASettingsDialog, MithermoSettingsPanel)
@@@ NEW
	wx.CallAfter(gui.mainFrame.popupSettingsDialog, NVDASettingsDialog, XiaomiThermoStatSettingsPanel)
@@@ END

@@@ PATCH 10/41 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 10
@@@ OLD
class MithermoSettingsPanel(SettingsPanel):
@@@ NEW
class XiaomiThermoStatSettingsPanel(SettingsPanel):
@@@ END

@@@ PATCH 11/41 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 11
@@@ OLD
_SECTION = "mithermo"
@@@ NEW
_SECTION = "XiaomiThermoStat"
@@@ END

@@@ PATCH 12/41 | tests/make_sample_readings.py | change 12
@@@ OLD
(folder mithermo in the NVDA configuration folder) while NVDA is not running, after saving a copy of the real file.
@@@ NEW
(folder XiaomiThermoStat in the NVDA configuration folder) while NVDA is not running, after saving a copy of the real file.
@@@ END

@@@ PATCH 13/41 | tests/stubs.py | change 13
@@@ OLD
	conf["mithermo"] = dict(CONF_DEFAULTS)
@@@ NEW
	conf["XiaomiThermoStat"] = dict(CONF_DEFAULTS)
@@@ END

@@@ PATCH 14/41 | tests/test_alerts_ui.py | change 14
@@@ OLD
def alertsOn(plugin, clock, **changes):
	conf = CONF["conf"]["mithermo"]
@@@ NEW
def alertsOn(plugin, clock, **changes):
	conf = CONF["conf"]["XiaomiThermoStat"]
@@@ END

@@@ PATCH 15/41 | tests/test_alerts_ui.py | change 15
@@@ OLD
	CONF["conf"]["mithermo"].update(alertTempHighOn=True)
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"].update(alertTempHighOn=True)
@@@ END

@@@ PATCH 16/41 | tests/test_alerts_ui.py | change 16
@@@ OLD
	assert UI == [] and played == [str(tmp_path / "mithermo" / "sounds" / "alarm.wav")]
@@@ NEW
	assert UI == [] and played == [str(tmp_path / "XiaomiThermoStat" / "sounds" / "alarm.wav")]
@@@ END

@@@ PATCH 17/41 | tests/test_alerts_ui.py | change 17
@@@ OLD
	assert (tmp_path / "mithermo" / "sounds" / "high.wav").exists()
	alerts.saveSettings(CONF["conf"]["mithermo"], installed)
@@@ NEW
	assert (tmp_path / "XiaomiThermoStat" / "sounds" / "high.wav").exists()
	alerts.saveSettings(CONF["conf"]["XiaomiThermoStat"], installed)
@@@ END

@@@ PATCH 18/41 | tests/test_alerts_ui.py | change 18
@@@ OLD
	assert not (tmp_path / "mithermo" / "sounds" / "high.wav").exists()
@@@ NEW
	assert not (tmp_path / "XiaomiThermoStat" / "sounds" / "high.wav").exists()
@@@ END

@@@ PATCH 19/41 | tests/test_alerts_ui.py | change 19
@@@ OLD
	assert CONF["conf"]["mithermo"]["alertsEnabled"] is False  # nothing is saved before OK or Apply
	panel.onSave()
	conf = CONF["conf"]["mithermo"]
@@@ NEW
	assert CONF["conf"]["XiaomiThermoStat"]["alertsEnabled"] is False  # nothing is saved before OK or Apply
	panel.onSave()
	conf = CONF["conf"]["XiaomiThermoStat"]
@@@ END

@@@ PATCH 20/41 | tests/test_alerts_ui.py | change 20
@@@ OLD
	assert (tmp_path / "mithermo" / "sounds" / "quiet.wav").exists()
@@@ NEW
	assert (tmp_path / "XiaomiThermoStat" / "sounds" / "quiet.wav").exists()
@@@ END

@@@ PATCH 21/41 | tests/test_battery_packets.py | change 21
@@@ OLD
	CONF["conf"]["mithermo"]["template"] = "$battery $mv"  # the battery is part of the template, not a command
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"]["template"] = "$battery $mv"  # the battery is part of the template, not a command
@@@ END

@@@ PATCH 22/41 | tests/test_plugin_smoke.py | change 22
@@@ OLD
	CONF["conf"]["mithermo"].update(CONF_DEFAULTS)
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS)
@@@ END

@@@ PATCH 23/41 | tests/test_plugin_smoke.py | change 23
@@@ OLD
	CONF["conf"]["mithermo"]["template"] = "$device01 $temp01|$device02 $temp02|$device $temp|$temp03"
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"]["template"] = "$device01 $temp01|$device02 $temp02|$device $temp|$temp03"
@@@ END

@@@ PATCH 24/41 | tests/test_plugin_smoke.py | change 24
@@@ OLD
	CONF["conf"]["mithermo"].update(CONF_DEFAULTS, deviceAddress="aa:bb:cc:dd:ee:09")
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS, deviceAddress="aa:bb:cc:dd:ee:09")
@@@ END

@@@ PATCH 25/41 | tests/test_plugin_smoke.py | change 25
@@@ OLD
	conf = CONF["conf"]["mithermo"]
@@@ NEW
	conf = CONF["conf"]["XiaomiThermoStat"]
@@@ END

@@@ PATCH 26/41 | tests/test_plugin_smoke.py | change 26
@@@ OLD
	assert len(OPENED) == 1 and OPENED[0][1].__name__ == "MithermoSettingsPanel"
@@@ NEW
	assert len(OPENED) == 1 and OPENED[0][1].__name__ == "XiaomiThermoStatSettingsPanel"
@@@ END

@@@ PATCH 27/41 | tests/test_plugin_smoke.py | change 27
@@@ OLD
	CONF["conf"]["mithermo"]["storeIntervalSeconds"] = 120
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] = 120
@@@ END

@@@ PATCH 28/41 | tests/test_plugin_smoke.py | change 28
@@@ OLD
	assert "MithermoSettingsPanel" in names()
	plugin.terminate()
	assert "MithermoSettingsPanel" not in names()
@@@ NEW
	assert "XiaomiThermoStatSettingsPanel" in names()
	plugin.terminate()
	assert "XiaomiThermoStatSettingsPanel" not in names()
@@@ END

@@@ PATCH 29/41 | tests/test_settings.py | change 29
@@@ OLD
	CONF["conf"]["mithermo"].update(CONF_DEFAULTS)
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS)
@@@ END

@@@ PATCH 30/41 | tests/test_settings.py | change 30
@@@ OLD
	panel = settings.MithermoSettingsPanel.__new__(settings.MithermoSettingsPanel)
	panel.autoStartCheckBox, panel.intervalEdit, panel.intervalUnitChoice = Box(False), Box(10), Box(1)
	panel.unitChoice = Box(0)
	panel._alertSettings = alerts.loadSettings(CONF["conf"]["mithermo"])
@@@ NEW
	panel = settings.XiaomiThermoStatSettingsPanel.__new__(settings.XiaomiThermoStatSettingsPanel)
	panel.autoStartCheckBox, panel.intervalEdit, panel.intervalUnitChoice = Box(False), Box(10), Box(1)
	panel.unitChoice = Box(0)
	panel._alertSettings = alerts.loadSettings(CONF["conf"]["XiaomiThermoStat"])
@@@ END

@@@ PATCH 31/41 | tests/test_settings.py | change 31
@@@ OLD
	assert settings.MithermoSettingsPanel in NVDASettingsDialog.categoryClasses
	settings.unregister()
	assert settings.MithermoSettingsPanel not in NVDASettingsDialog.categoryClasses
	settings.register(plugin)
	settings.register(plugin)  # twice is harmless
	assert NVDASettingsDialog.categoryClasses.count(settings.MithermoSettingsPanel) == 1
@@@ NEW
	assert settings.XiaomiThermoStatSettingsPanel in NVDASettingsDialog.categoryClasses
	settings.unregister()
	assert settings.XiaomiThermoStatSettingsPanel not in NVDASettingsDialog.categoryClasses
	settings.register(plugin)
	settings.register(plugin)  # twice is harmless
	assert NVDASettingsDialog.categoryClasses.count(settings.XiaomiThermoStatSettingsPanel) == 1
@@@ END

@@@ PATCH 32/41 | tests/test_settings.py | change 32
@@@ OLD
	monkeypatch.setattr(settings.MithermoSettingsPanel, "_updatePreview", lambda self: None)
	panel = settings.MithermoSettingsPanel(None)
@@@ NEW
	monkeypatch.setattr(settings.XiaomiThermoStatSettingsPanel, "_updatePreview", lambda self: None)
	panel = settings.XiaomiThermoStatSettingsPanel(None)
@@@ END

@@@ PATCH 33/41 | tests/test_settings.py | change 33
@@@ OLD
	conf = CONF["conf"]["mithermo"]
@@@ NEW
	conf = CONF["conf"]["XiaomiThermoStat"]
@@@ END

@@@ PATCH 34/41 | tests/test_settings.py | change 34
@@@ OLD
	assert CONF["conf"]["mithermo"]["template"] == ""
	panel.templateEdit = Box("   ")
	panel.onSave()
	assert CONF["conf"]["mithermo"]["template"] == ""
@@@ NEW
	assert CONF["conf"]["XiaomiThermoStat"]["template"] == ""
	panel.templateEdit = Box("   ")
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["template"] == ""
@@@ END

@@@ PATCH 35/41 | tests/test_settings.py | change 35
@@@ OLD
	panel.templateEdit = Box(defaultTemplateText(2))
	panel.onSave()
	assert CONF["conf"]["mithermo"]["template"] == ""

@@@ NEW
	panel.templateEdit = Box(defaultTemplateText(2))
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["template"] == ""

@@@ END

@@@ PATCH 36/41 | tests/test_settings.py | change 36
@@@ OLD
def test_open_settings_opens_the_mithermo_category(plugin):
	OPENED.clear()
	settings.openSettings()
	assert OPENED[0][1] is settings.MithermoSettingsPanel
@@@ NEW
def test_open_settings_opens_the_addon_category(plugin):
	OPENED.clear()
	settings.openSettings()
	assert OPENED[0][1] is settings.XiaomiThermoStatSettingsPanel
@@@ END

@@@ PATCH 37/41 | tests/test_statswindow.py | change 37
@@@ OLD
	CONF["conf"]["mithermo"].update(CONF_DEFAULTS)
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS)
@@@ END

@@@ PATCH 38/41 | tests/test_statswindow.py | change 38
@@@ OLD
	assert d._newestFirst is False and CONF["conf"]["mithermo"]["statsNewestFirst"] is False
	d._setExportOption("statsExportNotes", "_exportNotes")
	assert d._exportNotes is False and CONF["conf"]["mithermo"]["statsExportNotes"] is False
@@@ NEW
	assert d._newestFirst is False and CONF["conf"]["XiaomiThermoStat"]["statsNewestFirst"] is False
	d._setExportOption("statsExportNotes", "_exportNotes")
	assert d._exportNotes is False and CONF["conf"]["XiaomiThermoStat"]["statsExportNotes"] is False
@@@ END

@@@ PATCH 39/41 | tests/test_statswindow.py | change 39
@@@ OLD
	CONF["conf"]["mithermo"]["statsSummaryColumns"] = "sensor,havg,bogus,havg,tavg"
@@@ NEW
	CONF["conf"]["XiaomiThermoStat"]["statsSummaryColumns"] = "sensor,havg,bogus,havg,tavg"
@@@ END

@@@ PATCH 40/41 | tests/test_storage_interval.py | change 40
@@@ OLD
	conf = CONF["conf"]["mithermo"]
@@@ NEW
	conf = CONF["conf"]["XiaomiThermoStat"]
@@@ END

@@@ PATCH 41/41 | tests/test_storage_interval.py | change 41
@@@ OLD
	assert CONF["conf"]["mithermo"]["storeIntervalSeconds"] == 7200 and plugin._storeInterval == 7200.0
	panel.intervalEdit, panel.intervalUnitChoice = Box(5), Box(0)  # less than the least: raised to ten seconds
	panel.onSave()
	assert CONF["conf"]["mithermo"]["storeIntervalSeconds"] == 10
@@@ NEW
	assert CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] == 7200 and plugin._storeInterval == 7200.0
	panel.intervalEdit, panel.intervalUnitChoice = Box(5), Box(0)  # less than the least: raised to ten seconds
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] == 10
@@@ END
