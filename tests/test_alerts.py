"""The rules of the alerts, their settings and messages, and the sound files."""
import wave

import pytest

from stubs import BEEPS, CONF_DEFAULTS, LOG, WAVES  # noqa: E402
from XiaomiThermoStat import alerts, alertsounds  # noqa: E402
from XiaomiThermoStat.alerts import AlertEngine, AlertSettings, Event  # noqa: E402
from XiaomiThermoStat.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
HIGH = Limits(tempHigh=30.0)
RULES = AlertSettings(enabled=True, holdSeconds=60, cooldownMinutes=30, notifyNormal=True, silentMinutes=15)


def feed(engine, now, temperature, humidity=50.0, limits=HIGH, settings=RULES, address=A1):
	return engine.evaluate(address, now, temperature, humidity, limits, settings)


def test_units_and_conversions():
	assert alerts.toDisplay(25.0, True) == 77.0 and alerts.toDisplay(25.0, False) == 25.0
	assert alerts.fromDisplay(86.0, True) == 30.0 and alerts.fromDisplay(77.5, True) == 25.28
	assert alerts.deltaToDisplay(1.0, True) == 1.8 and alerts.deltaFromDisplay(1.8, True) == 1.0
	for celsius in (-40.0, 0.0, 18.5, 30.0, 100.0):
		assert alerts.fromDisplay(alerts.toDisplay(celsius, True), True) == pytest.approx(celsius, abs=0.01)


def test_settings_are_saved_and_loaded_with_the_numbers_of_the_limits_that_are_off():
	section = dict(CONF_DEFAULTS)
	assert alerts.loadSettings(section) == AlertSettings()
	settings = AlertSettings(
		enabled=True, limits=Limits(30.0, None, 70.0, None), values=Limits(30.0, 19.5, 70.0, 35.0), silentOn=True,
		silentMinutes=20, notifyNormal=True, speak=False, beep=True, sounds=True, holdSeconds=90, tempMargin=1.0,
		humMargin=5.0, cooldownMinutes=10, reminderMinutes=15,
		soundFiles=(("tempHigh", "a.wav"), ("normal", "b.wav")))
	alerts.saveSettings(section, settings)
	assert alerts.loadSettings(section) == settings
	assert section["alertTempLowOn"] is False and section["alertTempLow"] == 19.5
	assert section["alertSoundTempLow"] == "" and section["alertSoundNormal"] == "b.wav"
	assert settings.soundFile("normal") == "b.wav" and settings.soundFile("silent") == ""
	assert set(alerts.CONFIG_SPEC) == {key for key in CONF_DEFAULTS if key.startswith("alert")}


def test_limits_of_a_sensor_and_the_rule_for_a_value_beyond_them():
	defaults = AlertSettings(limits=Limits(tempHigh=30.0))
	own = Limits(humLow=25.0)
	assert alerts.limitsOf(Device(A1), defaults) == Limits(tempHigh=30.0)
	assert alerts.limitsOf(Device(A1, alertMode=MODE_OWN, limits=own), defaults) == own
	assert alerts.limitsOf(Device(A1, alertMode=MODE_OFF, limits=own), defaults) == Limits()
	assert Limits().active() is False and own.active() is True
	assert alerts.isOutside(31.0, 50.0, HIGH) and not alerts.isOutside(30.0, 99.0, HIGH)
	assert alerts.isOutside(20.0, 24.0, own) and not alerts.isOutside(20.0, 25.0, own)
	assert not alerts.isOutside(99.0, 99.0, Limits())


def test_an_alert_comes_after_the_hold_time_and_is_not_repeated():
	engine = AlertEngine()
	assert feed(engine, 0, 31.0) == [] and feed(engine, 59, 31.0) == []
	assert feed(engine, 60, 31.5) == [Event(A1, "tempHigh", "alert", 31.5)]
	assert feed(engine, 61, 32.0) == [] and feed(engine, 5000, 32.0) == []


def test_a_short_peak_gives_no_alert_and_the_hold_time_starts_again():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	assert feed(engine, 30, 29.0) == []
	assert feed(engine, 40, 31.0) == [] and feed(engine, 99, 31.0) == []
	assert [e.kind for e in feed(engine, 100, 31.0)] == ["alert"]


def test_no_hold_time_means_at_once_and_a_value_exactly_at_the_limit_is_fine():
	engine = AlertEngine()
	immediate = RULES._replace(holdSeconds=0)
	assert feed(engine, 0, 30.0, settings=immediate) == []
	assert [e.kind for e in feed(engine, 1, 30.1, settings=immediate)] == ["alert"]


def test_back_to_normal_needs_the_margin_and_is_announced_only_if_wanted():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	feed(engine, 60, 31.0)
	assert feed(engine, 70, 29.8) == []  # below the limit but inside the margin of 0.5
	assert feed(engine, 80, 30.5) == []  # still active, nothing new
	assert feed(engine, 90, 29.5) == [Event(A1, "tempHigh", "normal", 29.5)]
	quiet = AlertEngine()
	silent = RULES._replace(notifyNormal=False)
	feed(quiet, 0, 31.0, settings=silent)
	feed(quiet, 60, 31.0, settings=silent)
	assert feed(quiet, 90, 29.0, settings=silent) == []


def test_the_low_limits_work_the_other_way_round():
	engine = AlertEngine()
	low = Limits(humLow=30.0)
	feed(engine, 0, 20.0, 25.0, low)
	assert feed(engine, 60, 20.0, 24.0, low) == [Event(A1, "humLow", "alert", 24.0)]
	assert feed(engine, 70, 20.0, 32.0, low) == []  # inside the margin of 3 percent
	assert feed(engine, 80, 20.0, 33.0, low) == [Event(A1, "humLow", "normal", 33.0)]


def test_the_quiet_time_holds_back_an_alert_that_comes_again_and_its_back_to_normal():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	assert [e.kind for e in feed(engine, 60, 31.0)] == ["alert"]
	assert [e.kind for e in feed(engine, 100, 29.0)] == ["normal"]
	feed(engine, 200, 31.0)
	assert feed(engine, 260, 31.0) == []  # 200 seconds after the last alert: quiet time
	assert feed(engine, 300, 29.0) == []  # it was not announced, so its end is not either
	feed(engine, 2000, 31.0)
	assert [e.kind for e in feed(engine, 2060, 31.0)] == ["alert"]  # the quiet time is over


def test_a_reminder_comes_while_the_value_stays_beyond_the_limit():
	engine = AlertEngine()
	remind = RULES._replace(reminderMinutes=10)
	feed(engine, 0, 31.0, settings=remind)
	assert [e.kind for e in feed(engine, 60, 31.0, settings=remind)] == ["alert"]
	assert feed(engine, 659, 31.0, settings=remind) == []
	assert feed(engine, 660, 32.0, settings=remind) == [Event(A1, "tempHigh", "reminder", 32.0)]
	assert feed(engine, 700, 32.0, settings=remind) == [] and feed(engine, 1260, 32.0, settings=remind)
	assert Event(A1, "tempHigh", "reminder").soundKey == "tempHigh" and Event(A1, "tempHigh", "normal").soundKey == "normal"


def test_a_sensor_that_is_already_out_of_range_gives_one_alert_after_the_start():
	engine = AlertEngine()
	engine.reset(1000.0)
	assert feed(engine, 1000.0, 35.0) == [] and [e.kind for e in feed(engine, 1060.0, 35.0)] == ["alert"]


def test_each_sensor_and_each_limit_has_its_own_state():
	engine = AlertEngine()
	both = Limits(tempHigh=30.0, humHigh=60.0)
	feed(engine, 0, 31.0, 70.0, both)
	feed(engine, 0, 20.0, 70.0, both, address=A2)
	events = feed(engine, 60, 31.0, 70.0, both)
	assert [e.condition for e in events] == ["tempHigh", "humHigh"]
	assert [e.condition for e in feed(engine, 60, 20.0, 70.0, both, address=A2)] == ["humHigh"]


def test_a_limit_that_is_taken_away_and_forgotten_sensors_start_again():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	assert feed(engine, 60, 31.0, limits=Limits()) == []  # no limit: the pending alert is dropped
	assert feed(engine, 61, 31.0) == [] and [e.kind for e in feed(engine, 121, 31.0)] == ["alert"]
	engine.keep([A2])
	assert feed(engine, 122, 31.0) == []  # forgotten: it waits for the hold time again
	engine.forget(A1)
	engine.reset(0)
	assert feed(engine, 0, 31.0) == []


def test_a_silent_sensor_is_reported_once_and_heard_again_is_announced():
	engine = AlertEngine()
	engine.reset(0.0)
	assert engine.checkSilent(899.0, [A1], RULES) == []
	assert engine.checkSilent(900.0, [A1], RULES) == [Event(A1, "silent", "alert", 900.0)]
	assert engine.checkSilent(2000.0, [A1], RULES) == []
	assert feed(engine, 2100.0, 20.0) == [Event(A1, "silent", "normal")]
	assert engine.checkSilent(2100.0 + 899, [A1], RULES) == []  # counted from the last value heard
	assert [e.condition for e in engine.checkSilent(2100.0 + 3000, [A1], RULES)] == ["silent"]


def test_a_sensor_that_comes_and_goes_does_not_repeat_the_silent_alert_within_the_quiet_time():
	engine = AlertEngine()
	engine.reset(0.0)
	assert len(engine.checkSilent(900.0, [A1], RULES)) == 1
	assert feed(engine, 1000.0, 20.0) == [Event(A1, "silent", "normal")]
	assert engine.checkSilent(1900.0, [A1], RULES) == []  # silent again after 900 seconds, quiet time not over
	assert feed(engine, 2000.0, 20.0) == []  # it was not announced, so "heard again" is not either


def test_messages():
	def say(event, fahrenheit=False):
		return alerts.alertMessage(event, "Kitchen", fahrenheit, 1, 0)

	assert say(Event(A1, "tempHigh", "alert", 31.54)) == "Kitchen: temperature high, 31.5 degrees C"
	assert say(Event(A1, "tempLow", "reminder", 10.0), True) == "Kitchen: temperature low, 50.0 degrees F"
	assert say(Event(A1, "tempHigh", "normal", 29.0)) == "Kitchen: temperature back to normal, 29.0 degrees C"
	assert say(Event(A1, "humHigh", "alert", 75.4)) == "Kitchen: humidity high, 75%"
	assert say(Event(A1, "humLow", "alert", 20.0)) == "Kitchen: humidity low, 20%"
	assert say(Event(A1, "humLow", "normal", 40.0)) == "Kitchen: humidity back to normal, 40%"
	assert say(Event(A1, "silent", "alert", 900.0)) == "Kitchen: no reading for 15 minutes"
	assert say(Event(A1, "silent", "alert", 20.0)) == "Kitchen: no reading for 1 minute"
	assert say(Event(A1, "silent", "normal")) == "Kitchen: heard again"
	assert [key for key, label in alerts.soundEventLabels()] == list(alerts.SOUND_EVENTS)
	assert len(alerts.modeChoices()) == 3 and [alerts.modeColumn(m) for m in (0, 1, 2)] == ["Default", "Own limits", "Off"]


# The sound files ---------------------------------------------------------------------------------------

def makeWave(path, seconds=0.1, rate=8000, content=0):
	with wave.open(str(path), "wb") as sound:
		sound.setnchannels(1)
		sound.setsampwidth(2)
		sound.setframerate(rate)
		sound.writeframes(bytes([content, 0]) * int(rate * seconds))
	return str(path)


def test_a_sound_file_is_checked(tmp_path):
	assert alertsounds.check(makeWave(tmp_path / "ok.wav")) is None
	(tmp_path / "bad.wav").write_bytes(b"not a sound")
	assert "not a WAV" in alertsounds.check(str(tmp_path / "bad.wav"))
	assert "not a WAV" in alertsounds.check(str(tmp_path / "missing.wav"))
	assert "longer than 30" in alertsounds.check(makeWave(tmp_path / "long.wav", seconds=31, rate=100))


def test_a_chosen_file_is_copied_once_and_a_different_file_with_the_same_name_gets_a_number(tmp_path):
	folder = str(tmp_path / "sounds")
	first = makeWave(tmp_path / "alarm.wav", content=1)
	assert alertsounds.install(first, folder) == "alarm.wav"
	assert alertsounds.install(first, folder) == "alarm.wav"
	other = tmp_path / "elsewhere"
	other.mkdir()
	assert alertsounds.install(makeWave(other / "alarm.wav", content=2), folder) == "alarm-2.wav"
	assert sorted(p.name for p in (tmp_path / "sounds").iterdir()) == ["alarm-2.wav", "alarm.wav"]
	assert alertsounds.isStored("alarm.wav") and not alertsounds.isStored(first) and not alertsounds.isStored("")
	assert alertsounds.soundPath(folder, "../alarm.wav") == str(tmp_path / "sounds" / "alarm.wav")


def test_install_all_copies_paths_keeps_names_and_leaves_out_what_cannot_be_copied(tmp_path):
	folder = str(tmp_path / "sounds")
	chosen = makeWave(tmp_path / "high.wav")
	LOG.clear()
	result = alertsounds.installAll(
		{"tempHigh": chosen, "normal": "kept.wav", "silent": str(tmp_path / "gone.wav")}, folder)
	assert result == {"tempHigh": "high.wav", "normal": "kept.wav"}
	assert any(level == "error" for level, text in LOG)
	alertsounds.removeUnused(folder, ["high.wav", "never-there.wav", str(tmp_path / "x.wav")])
	assert not (tmp_path / "sounds" / "high.wav").exists()


def test_the_player_plays_a_file_or_beeps_twice(tmp_path):
	player = alertsounds.AlertPlayer()
	WAVES.clear()
	BEEPS.clear()
	LOG.clear()
	path = makeWave(tmp_path / "a.wav")
	player._run(path)
	assert WAVES == [path] and BEEPS == []
	player._run(None)
	assert len(BEEPS) == 2
	player._run(str(tmp_path / "missing.wav"))  # the file is gone: a beep, and the log says so once
	player._run(str(tmp_path / "missing.wav"))
	assert len(BEEPS) == 6 and [level for level, text in LOG] == ["warning"]
	player.close()
	player._run(path)
	player.play(path)
	assert WAVES == [path] and len(BEEPS) == 6


def test_the_modules_import_only_the_standard_library_modules_that_are_known_to_exist_in_nvda():
	"""NVDA's Python has a cut-down standard library (filecmp is missing): a module-level import of any other
	module could stop the whole add-on from loading, so it must be added here after it was seen to work."""
	import ast
	import os
	import sys
	allowed = {
		"array", "asyncio", "bisect", "csv", "datetime", "functools", "gzip", "heapq", "html", "io", "itertools",
		"json", "math", "operator", "os", "re", "statistics", "string", "tempfile", "threading", "time", "typing",
	}  # gzip was tried in NVDA's Python console; array and itertools are built into python3xx.dll
	folder = os.path.join(os.path.dirname(__file__), "..", "addon", "globalPlugins", "XiaomiThermoStat")
	for name in sorted(os.listdir(folder)):
		if not name.endswith(".py"):
			continue
		with open(os.path.join(folder, name), encoding="utf-8") as f:
			tree = ast.parse(f.read())
		for node in tree.body:
			modules = [a.name for a in node.names] if isinstance(node, ast.Import) else (
				[node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
			for module in modules:
				root = module.split(".")[0]
				assert root not in sys.stdlib_module_names or root in allowed, (name, module)


def test_the_sound_copy_works_without_filecmp_and_shutil(tmp_path):
	source = tmp_path / "a.wav"
	source.write_bytes(b"x" * 200000)
	other = tmp_path / "b.wav"
	other.write_bytes(b"x" * 199999 + b"y")
	assert alertsounds._sameContent(str(source), str(source)) and not alertsounds._sameContent(str(source), str(other))
	assert not alertsounds._sameContent(str(source), str(tmp_path / "none.wav"))
	target = tmp_path / "copy.wav"
	alertsounds._copy(str(source), str(target))
	assert target.read_bytes() == source.read_bytes()
