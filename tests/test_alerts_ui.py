"""The alerts inside the plugin, the dialogs of the alerts, the settings panel and the statistics column."""
import json
import threading
import time
from types import SimpleNamespace

import pytest

from stubs import ANSWERS, CONF, MESSAGES, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import alerts, alertsdialogs, decoder, stats  # noqa: E402
from XiaomiThermoStat.alerts import AlertSettings  # noqa: E402
from XiaomiThermoStat.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402
from XiaomiThermoStat.store import Sample  # noqa: E402

from test_alerts import makeWave  # noqa: E402
from test_plugin_smoke import A1, A2, OTHER, SD, plugin  # noqa: E402,F401
from test_settings import Box, FakeList, fakePanel, fakeSensors, keepSensors  # noqa: E402

HOT = {decoder.BTHOME_UUID: bytes.fromhex("40 00 05 02 f4 0c 03 bf 13")}  # 33.16 C, 50.55 %
YES = 2


@pytest.fixture
def clock(monkeypatch):
	now = [1000.0]
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: now[0])
	return now


@pytest.fixture
def played(plugin):
	"""The sounds that the plugin asks for, instead of playing them in a thread."""
	calls = []
	plugin._player.play = lambda path=None: calls.append(path)
	return calls


def alertsOn(plugin, clock, **changes):
	conf = CONF["conf"]["XiaomiThermoStat"]
	conf.update(alertsEnabled=True, alertTempHighOn=True, alertTempHigh=30.0, alertHoldSeconds=60, **changes)
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin.reloadSettings()


def hear(plugin, clock, seconds, data=HOT, address=A1):
	clock[0] += seconds
	plugin._onAdvertisement(address, data, -60)


# The plugin -----------------------------------------------------------------------------------------------

def test_nothing_happens_while_the_alerts_are_off(plugin, clock, played):
	CONF["conf"]["XiaomiThermoStat"].update(alertTempHighOn=True)
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin.reloadSettings()
	for step in (0, 60, 60):
		hear(plugin, clock, step)
	assert UI == [] and played == []


def test_an_alert_is_spoken_and_beeped_after_the_hold_time(plugin, clock, played):
	alertsOn(plugin, clock)
	hear(plugin, clock, 0)
	hear(plugin, clock, 59)
	assert UI == [] and played == []
	hear(plugin, clock, 1)
	assert UI == ["Kitchen: temperature high, 33.2 degrees C"] and played == [None]
	hear(plugin, clock, 10)
	assert len(UI) == 1  # not repeated
	hear(plugin, clock, 10, OTHER, A2)  # another sensor, 20 C: nothing
	assert len(UI) == 1


def test_the_methods_are_used_as_chosen(plugin, clock, played, tmp_path):
	alertsOn(plugin, clock, alertSpeak=False, alertBeep=False, alertPlaySounds=True, alertSoundTempHigh="alarm.wav")
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert UI == [] and played == [str(tmp_path / "XiaomiThermoStat" / "sounds" / "alarm.wav")]
	alertsOn(plugin, clock, alertSpeak=True, alertBeep=False, alertPlaySounds=False)
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert len(UI) == 1 and len(played) == 1  # speech only
	alertsOn(plugin, clock, alertBeep=False, alertPlaySounds=True, alertSoundTempHigh="")
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert played[-1] is None  # no file for the event: the double beep


def test_back_to_normal_is_spoken_when_wanted_and_the_unit_is_the_display_unit(plugin, clock, played):
	alertsOn(plugin, clock, alertNotifyNormal=True, temperatureUnit="fahrenheit")
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert UI[-1] == "Kitchen: temperature high, 91.7 degrees F"
	hear(plugin, clock, 5, OTHER)  # 20 C
	assert UI[-1] == "Kitchen: temperature back to normal, 68.0 degrees F"


def test_a_sensor_with_alerts_off_or_limits_of_its_own(plugin, clock, played):
	alertsOn(plugin, clock)
	plugin.setDevices([Device(A1, "Kitchen", alertMode=MODE_OFF), Device(A2, "Hall", alertMode=MODE_OWN, limits=Limits(tempLow=25.0))])
	hear(plugin, clock, 0)
	hear(plugin, clock, 120)
	assert UI == []  # off
	hear(plugin, clock, 0, OTHER, A2)
	hear(plugin, clock, 60, OTHER, A2)  # 20 C is below its own low limit; the default high limit does not count
	assert UI == ["Hall: temperature low, 20.0 degrees C"]


def test_changing_the_limits_of_a_sensor_starts_its_alerts_again(plugin, clock, played):
	alertsOn(plugin, clock)
	hear(plugin, clock, 0)
	hear(plugin, clock, 30)
	plugin.setDevices([Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=32.0)), Device(A2, "Hall")])
	hear(plugin, clock, 40)  # the hold time of the new limits starts here
	assert UI == []
	hear(plugin, clock, 60)
	assert len(UI) == 1


def test_the_command_pauses_and_resumes_the_alerts(plugin, clock, played):
	plugin.script_toggleAlerts(None)
	assert UI == ["The alerts are switched off in the settings"]
	alertsOn(plugin, clock)
	UI.clear()
	plugin.script_toggleAlerts(None)
	hear(plugin, clock, 0)
	hear(plugin, clock, 120)
	assert UI == ["Alerts paused"]
	plugin.script_toggleAlerts(None)
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert UI == ["Alerts paused", "Alerts resumed", "Kitchen: temperature high, 33.2 degrees C"]


def test_a_silent_sensor_is_found_by_the_timer(plugin, clock, played, monkeypatch):
	alertsOn(plugin, clock, alertSilentOn=True, alertSilentMinutes=15, alertNotifyNormal=True)
	monkeypatch.setattr(type(plugin._scanner), "running", property(lambda self: True))
	hear(plugin, clock, 0, OTHER, A2)
	clock[0] += 14 * 60
	plugin._tickSilent()
	assert UI == []
	clock[0] += 60
	plugin._tickSilent()
	assert sorted(UI) == ["Hall: no reading for 15 minutes", "Kitchen: no reading for 15 minutes"] or len(UI) == 2
	plugin._tickSilent()
	assert len(UI) == 2  # once
	UI.clear()
	hear(plugin, clock, 1, OTHER, A2)
	assert UI == ["Hall: heard again"]
	monkeypatch.setattr(type(plugin._scanner), "running", property(lambda self: False))
	clock[0] += 3600
	plugin._tickSilent()
	assert UI == ["Hall: heard again"]  # not while scanning is stopped


def test_the_timer_thread_starts_with_scanning_and_stops(plugin, clock, monkeypatch):
	monkeypatch.setattr(type(plugin._scanner), "start", lambda self: None)
	plugin._startScanning()
	assert plugin._ticker.is_alive() and plugin._ticker.daemon
	plugin._startScanning()
	assert threading.enumerate().count(plugin._ticker) == 1
	plugin._stopTicker()
	plugin._ticker.join(2)
	assert not plugin._ticker.is_alive()


def test_sound_files_are_installed_when_the_settings_are_saved_and_unused_ones_removed(plugin, tmp_path):
	chosen = makeWave(tmp_path / "high.wav")
	settings = alerts.AlertSettings(sounds=True, soundFiles=(("tempHigh", chosen), ("normal", "kept.wav")))
	installed = plugin.installAlertSounds(settings)
	assert installed.soundFiles == (("tempHigh", "high.wav"), ("normal", "kept.wav"))
	assert (tmp_path / "XiaomiThermoStat" / "sounds" / "high.wav").exists()
	alerts.saveSettings(CONF["conf"]["XiaomiThermoStat"], installed)
	plugin.reloadSettings()
	assert plugin.alertSettings == installed and plugin.limitsOf(Device(A1)) == Limits()
	plugin.installAlertSounds(installed._replace(soundFiles=(("normal", "kept.wav"),)))
	assert not (tmp_path / "XiaomiThermoStat" / "sounds" / "high.wav").exists()


def test_the_alerts_of_a_sensor_are_kept_in_the_list_of_sensors(plugin):
	plugin.setDevices([Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0, humLow=30.0))])
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0, humLow=30.0))]


# The dialogs ----------------------------------------------------------------------------------------------

class Control(Box):
	def __init__(self, value=None):
		Box.__init__(self, value)
		self.enabled = True

	def Enable(self, flag=True):
		self.enabled = flag


def limitRows(fahrenheit=False, checks=(True, False, True, False), numbers=(30.0, 18.0, 70.0, 30.0)):
	rows = alertsdialogs.LimitRows.__new__(alertsdialogs.LimitRows)
	rows._fahrenheit, rows._enabled = fahrenheit, True
	rows._rows = [
		(key, Control(check), Control(number), key.startswith("temp"))
		for key, check, number in zip(Limits._fields, checks, numbers)
	]
	return rows


def test_the_limit_rows_give_the_limits_that_are_on_and_the_numbers_of_all():
	rows = limitRows()
	assert rows.get() == (Limits(30.0, None, 70.0, None), Limits(30.0, 18.0, 70.0, 30.0))
	assert rows.problem() is None
	fahrenheit = limitRows(True, numbers=(86.0, 64.4, 70.0, 30.0))
	assert fahrenheit.get()[1] == Limits(30.0, 18.0, 70.0, 30.0) and fahrenheit.get()[0].tempHigh == 30.0


def test_the_limit_rows_enable_the_numbers_of_the_checked_rows_only():
	rows = limitRows()
	rows.update()
	assert [number.enabled for key, check, number, temp in rows._rows] == [True, False, True, False]
	rows.setEnabled(False)
	assert not any(check.enabled or number.enabled for key, check, number, temp in rows._rows)


def test_the_limit_rows_refuse_a_high_limit_below_the_low_one():
	rows = limitRows(checks=(True, True, False, False), numbers=(15.0, 18.0, 70.0, 30.0))
	message, field = rows.problem()
	assert "temperature" in message and field is rows._rows[0][2]
	rows = limitRows(checks=(False, False, True, True), numbers=(15.0, 18.0, 30.0, 40.0))
	assert "humidity" in rows.problem()[0]


def alertsDialog(settings=AlertSettings(), methods=(True, True, False), rows=None):
	d = alertsdialogs.AlertsDialog.__new__(alertsdialogs.AlertsDialog)
	d._settings, d._fahrenheit, d._plugin = settings, False, None
	d.limitRows = rows or limitRows()
	d.enabledCheck, d.silentCheck, d.normalCheck = Control(True), Control(True), Control(False)
	d.silentMinutesEdit = Control(20)
	d.methodsList = SimpleNamespace(IsChecked=lambda index: methods[index], Check=lambda i, f: None, SetFocus=lambda: None)
	return d


def test_the_alerts_dialog_returns_everything_that_was_set_in_it():
	timing = AlertSettings(holdSeconds=90, soundFiles=(("tempHigh", "a.wav"),))
	chosen = alertsDialog(timing).chosen()
	assert chosen == timing._replace(
		enabled=True, limits=Limits(30.0, None, 70.0, None), values=Limits(30.0, 18.0, 70.0, 30.0), silentOn=True,
		silentMinutes=20, notifyNormal=False, speak=True, beep=True, sounds=False)


def test_the_alerts_dialog_does_not_close_with_a_wrong_limit_or_without_a_method():
	skipped = []
	evt = SimpleNamespace(Skip=lambda: skipped.append(1))
	MESSAGES.clear()
	alertsDialog().onOk(evt)
	assert skipped == [1] and not MESSAGES
	alertsDialog(methods=(False, False, False)).onOk(evt)
	assert skipped == [1] and "at least one" in MESSAGES[-1][0]
	wrong = limitRows(checks=(True, True, False, False), numbers=(15.0, 18.0, 70.0, 30.0))
	alertsDialog(rows=wrong).onOk(evt)
	assert skipped == [1] and len(MESSAGES) == 2


def test_the_timing_dialog_returns_its_fields_in_celsius():
	d = alertsdialogs.AlertTimingDialog.__new__(alertsdialogs.AlertTimingDialog)
	d._fahrenheit = True
	d.holdEdit, d.temperatureMarginEdit, d.humidityMarginEdit = Control(90), Control(1.8), Control(4)
	d.cooldownEdit, d.reminderEdit = Control(10), Control(0)
	assert d.chosen() == dict(holdSeconds=90, tempMargin=1.0, humMargin=4.0, cooldownMinutes=10, reminderMinutes=0)


def soundsDialog(tmp_path, files=None):
	d = alertsdialogs.AlertSoundsDialog.__new__(alertsdialogs.AlertSoundsDialog)
	d._files, d._events = dict(files or {}), alerts.soundEventLabels()
	d._plugin = SimpleNamespace(soundsFolder=str(tmp_path), playAlertSound=lambda path=None: d.played.append(path))
	d.played = []
	d.eventList = FakeList()
	for index, (event, label) in enumerate(d._events):
		d.eventList.InsertItem(index, label)
		d._setRow(index)
	d.eventList.states[1] = True
	d.eventList.SetFocus = lambda: None
	return d


def test_the_sound_list_shows_the_file_of_each_event_or_a_double_beep(tmp_path):
	d = soundsDialog(tmp_path, {"tempHigh": "alarm.wav", "normal": str(tmp_path / "x" / "new.wav")})
	assert [row[1] for row in d.eventList.rows] == ["alarm.wav", "Double beep", "Double beep", "Double beep", "new.wav", "Double beep"]


def test_choosing_playing_and_clearing_a_sound(tmp_path, monkeypatch):
	d = soundsDialog(tmp_path)

	class Chooser:
		path = ""

		def __init__(self, *a, **k):
			pass

		def __enter__(self):
			return self

		def __exit__(self, *a):
			return False

		def ShowModal(self):
			return 5100

		def GetPath(self):
			return Chooser.path

	monkeypatch.setattr(alertsdialogs.wx, "FileDialog", Chooser, raising=False)
	Chooser.path = str(tmp_path / "text.wav")
	(tmp_path / "text.wav").write_bytes(b"nothing")
	MESSAGES.clear()
	d.onBrowse(None)  # the second event is selected; the file is not a sound
	assert d._files == {} and "not a WAV" in MESSAGES[-1][0]
	Chooser.path = makeWave(tmp_path / "low.wav")
	d.onBrowse(None)
	assert d._files == {"tempLow": Chooser.path} and d.eventList.rows[1][1] == "low.wav"
	d.onPlay(None)
	assert d.played == [Chooser.path]
	d._files["tempLow"] = "kept.wav"
	d.onPlay(None)
	assert d.played[-1] == str(tmp_path / "kept.wav")
	d.onClear(None)
	assert d.chosen() == {} and d.eventList.rows[1][1] == "Double beep"
	d.onPlay(None)
	assert d.played[-1] is None  # a double beep is what that event does


def test_the_sound_list_keys(tmp_path):
	d = soundsDialog(tmp_path, {"tempLow": "kept.wav"})
	skipped = []
	key = lambda code, mod=False: SimpleNamespace(  # noqa: E731
		GetKeyCode=lambda: code, HasAnyModifiers=lambda: mod, Skip=lambda: skipped.append(code))
	d.onKey(key(341))  # F2 plays
	assert d.played == [str(tmp_path / "kept.wav")]
	d.onKey(key(127))  # Delete clears
	assert d.chosen() == {}
	d.onKey(key(65))
	assert skipped == [65]


def test_the_alerts_dialog_checks_the_sound_method_when_files_were_chosen(tmp_path, monkeypatch):
	d = alertsDialog()
	checked = []
	d.methodsList = SimpleNamespace(IsChecked=lambda index: False, Check=lambda i, f: checked.append((i, f)), SetFocus=lambda: None)
	d.soundsButton = Control()

	class Fake:
		def __init__(self, parent, files, plugin):
			pass

		def ShowModal(self):
			return 5100

		def chosen(self):
			return {"normal": "b.wav", "tempHigh": "a.wav"}

		def Destroy(self):
			pass

	monkeypatch.setattr(alertsdialogs, "AlertSoundsDialog", Fake)
	d.onSounds(None)
	assert d._settings.soundFiles == (("tempHigh", "a.wav"), ("normal", "b.wav")) and checked == [(2, True)]


def test_the_sensor_dialog_returns_the_mode_and_keeps_limits_only_for_own_limits():
	d = alertsdialogs.SensorAlertsDialog.__new__(alertsdialogs.SensorAlertsDialog)
	d.limitRows = limitRows()
	d.modeChoice = Control(MODE_OWN)
	assert d.chosen() == (MODE_OWN, Limits(30.0, None, 70.0, None))
	d.modeChoice = Control(MODE_OFF)
	assert d.chosen() == (MODE_OFF, Limits())
	d.modeChoice = Control(MODE_DEFAULT)
	d.onMode(None)
	assert not any(check.enabled for key, check, number, temp in d.limitRows._rows)
	d.modeChoice = Control(MODE_OWN)
	d.onMode(None)
	assert all(check.enabled for key, check, number, temp in d.limitRows._rows)


# The settings panel ---------------------------------------------------------------------------------------

def test_the_alerts_of_a_sensor_are_chosen_in_the_dialog_of_the_sensors(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin, fahrenheit=True)
	sensors._selectDevice = lambda index: None
	sensors.deviceList.states[1] = True
	seen = []

	class Fake:
		def __init__(self, parent, name, device, settings, fahrenheit):
			seen.append((name, device.alertMode, fahrenheit))

		def ShowModal(self):
			return 5100

		def chosen(self):
			return MODE_OWN, Limits(tempHigh=28.0)

		def Destroy(self):
			pass

	monkeypatch.setattr(alertsdialogs, "SensorAlertsDialog", Fake)
	sensors._alertSelected()
	assert seen == [("Hall", MODE_DEFAULT, True)]
	assert sensors._pending[1] == Device(A2, "Hall", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0))
	assert sensors.deviceList.rows[1][4] == "Own limits" and sensors.deviceList.rows[0][4] == "Default"
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices[1].alertMode == MODE_OWN and plugin.limitsOf(plugin.devices[1]).tempHigh == 28.0


def test_the_alerts_dialog_of_the_panel_is_saved_with_the_panel(plugin, monkeypatch, tmp_path):
	panel = fakePanel(plugin)
	panel.alertsButton = Box()
	panel.unitChoice = Box(0)
	chosen = alerts.AlertSettings(
		enabled=True, limits=Limits(tempHigh=29.0), values=Limits(29.0, 18.0, 70.0, 30.0), speak=False, sounds=True,
		soundFiles=(("silent", makeWave(tmp_path / "quiet.wav")),))
	opened = []

	class Fake:
		def __init__(self, parent, settings, fahrenheit, owner):
			opened.append((settings, fahrenheit, owner))

		def ShowModal(self):
			return 5100

		def chosen(self):
			return chosen

		def Destroy(self):
			pass

	monkeypatch.setattr(alertsdialogs, "AlertsDialog", Fake)
	panel.onAlerts(None)
	assert opened[0][0] == AlertSettings() and opened[0][2] is plugin and panel.alertsButton.focused
	assert CONF["conf"]["XiaomiThermoStat"]["alertsEnabled"] is False  # nothing is saved before OK or Apply
	panel.onSave()
	conf = CONF["conf"]["XiaomiThermoStat"]
	assert conf["alertsEnabled"] is True and conf["alertTempHighOn"] is True and conf["alertTempHigh"] == 29.0
	assert conf["alertSpeak"] is False and conf["alertSoundSilent"] == "quiet.wav"
	assert plugin.alertSettings.limits == Limits(tempHigh=29.0)
	assert (tmp_path / "XiaomiThermoStat" / "sounds" / "quiet.wav").exists()


def test_the_preview_follows_the_sensors_of_the_panel_with_invented_values(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	panel = fakePanel(plugin, template="$device01 $temp01|$device02 $temp02")
	sensors = fakeSensors(plugin)
	sensors._addDevice(A2, "")  # added in the dialog, not saved yet, and no reading at all
	keepSensors(panel, sensors)
	assert panel.previewEdit.value == "Kitchen 22.5|Sensor 2 24.0"
	sensors._renameDevice(1, "Hall")
	keepSensors(panel, sensors)
	assert panel.previewEdit.value == "Kitchen 22.5|Hall 24.0"


# The statistics -------------------------------------------------------------------------------------------

def test_the_statistics_show_the_time_outside_the_limits_of_each_sensor():
	base = 1.8e9
	samples = [Sample(base + i * 600, A1, 20.0 if i < 50 else 31.0, 50.0) for i in range(100)]
	samples += [Sample(base + i * 600, A2, 20.0, 50.0) for i in range(100)]
	samples.sort(key=lambda s: s.when)
	limits = {A1: Limits(tempHigh=30.0), A2: Limits()}
	r = stats.compute(
		samples, [(A1, "K"), (A2, "H")], None, "all", None, "readings", stats.Fmt(), True, base + 100 * 600, limits)
	ids = [c[0] for c in stats.summaryColumns()]
	assert r.summary.cells(0)[ids.index("outside")] in ("50%", "51%", "49%")
	assert r.summary.cells(1)[ids.index("outside")] == ""  # no limit: nothing to say
	assert r.summary.detail(1)[stats.summaryDetailHeaders().index("Time outside the limits (%)")] is None
	assert len(r.summary.cells(0)) == len(ids) and len(r.summary.detail(0)) == len(stats.summaryDetailHeaders())
	none = stats.compute(samples, [(A1, "K")], None, "all", None, "readings", stats.Fmt(), True, base + 70000)
	assert none.summary.cells(0)[ids.index("outside")] == ""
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
