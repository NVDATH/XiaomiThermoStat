"""Imports the real plugin module against stub NVDA modules and drives it without BLE."""
import json
from datetime import datetime, timedelta

import pytest

from stubs import CLIP, CONF, CONF_DEFAULTS, LOG, OPENED, REPEAT, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402

BTHOME = bytes.fromhex("40 00 05 01 5f 02 ca 08 03 bf 13 0c 0b 0c")
SD = {decoder.BTHOME_UUID: BTHOME}  # 22.5 C, 50.55 %, battery 95 %, 3083 mV
OTHER = {decoder.BTHOME_UUID: bytes.fromhex("40 02 d0 07 03 10 27")}  # 20.0 C, 100 %
A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
DEFAULT_TEXT = "temperature: 22.5 degrees C\nhumidity 51%\njust now"


@pytest.fixture
def plugin(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS)
	UI.clear()
	LOG.clear()
	CLIP.clear()
	OPENED.clear()
	REPEAT[0] = 0
	return XiaomiThermoStat.GlobalPlugin()


def rows(plugin):
	return len(plugin._store.lines())


def test_nothing_yet(plugin):
	plugin.script_speakLatest(None)
	assert UI == ["No reading available"]
	assert not hasattr(plugin, "script_speakBattery")  # the battery is a variable of the template


def test_first_sensor_is_added_saved_stored_and_spoken(plugin, monkeypatch):
	plugin._onAdvertisement("aa:bb:cc:dd:ee:01", SD, -60, "ATC_DDEE01")
	assert plugin.devices == [Device(A1, "ATC_DDEE01", "ATC_DDEE01")]
	assert UI == ["Thermometer sensor selected"]
	assert json.load(open(plugin._devicesPath, encoding="utf-8"))["devices"][0]["address"] == A1
	plugin.script_speakLatest(None)
	assert UI[1] == DEFAULT_TEXT
	assert rows(plugin) == 1
	# a second advertisement inside the interval updates the latest value but writes nothing
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 1
	# after the interval it writes again
	monkeypatch.setattr(plugin, "_now", lambda: datetime.now().astimezone() + timedelta(seconds=601))
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 2


def test_unlisted_sensors_are_not_followed_but_are_detected(plugin):
	plugin._onAdvertisement(A1, SD, -70, "ATC_1")
	plugin._onAdvertisement(A2, OTHER, -40, "ATC_2")
	plugin._onAdvertisement("AA:BB:CC:DD:EE:03", OTHER, None)
	assert A2 not in plugin._latest and rows(plugin) == 1
	assert [s[0] for s in plugin.detectedSensors()] == [A2, A1, "AA:BB:CC:DD:EE:03"]
	assert plugin.detectedSensors()[0][3] == "ATC_2"


def test_garbage_and_empty_service_data_are_ignored(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:04", {}, -70)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:04", {"0000fe9f-0000-1000-8000-00805f9b34fb": b"1"}, -70)
	assert plugin.devices == [] and not any(lvl == "error" for lvl, _ in LOG)


def test_several_sensors_are_followed_and_stored_independently(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2.lower())])
	plugin._onAdvertisement(A1, SD, -60)
	plugin._onAdvertisement(A2, OTHER, -50)
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 2 and UI == []
	plugin.script_speakLatest(None)
	assert UI[-1] == (
		"Kitchen: temperature 22.5 degrees C, humidity 51%, just now\n"
		"Sensor 2: temperature 20.0 degrees C, humidity 100%, just now")


def test_numbered_variables_and_plain_ones_for_the_first_sensor(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin._onAdvertisement(A2, OTHER, -50)
	CONF["conf"]["XiaomiThermoStat"]["template"] = "$device01 $temp01|$device02 $temp02|$device $temp|$temp03"
	plugin.script_speakLatest(None)
	assert UI[-1] == "Kitchen 22.5|Hall 20.0|Kitchen 22.5|$temp03"


def test_a_listed_sensor_without_reading_says_so(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin.script_speakLatest(None)
	assert UI[-1].splitlines()[1] == "Hall: temperature  degrees C, humidity %, no reading yet"


def test_set_devices_reorders_removes_and_persists(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin.setDevices([Device(A2, "Hall")])
	assert A1 not in plugin._latest and A1 not in plugin._lastBucket
	again = XiaomiThermoStat.GlobalPlugin()
	assert again.devices == [Device(A2, "Hall")]


def test_devices_and_latest_are_loaded_at_startup(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	again = XiaomiThermoStat.GlobalPlugin()
	assert again.devices == [Device(A1, "Kitchen")] and again._latest[A1].reading.temperature == 22.5


def test_a_sensor_chosen_by_an_earlier_version_is_migrated(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS, deviceAddress="aa:bb:cc:dd:ee:09")
	plugin = XiaomiThermoStat.GlobalPlugin()
	assert plugin.devices == [Device("AA:BB:CC:DD:EE:09")]
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device("AA:BB:CC:DD:EE:09")]


def test_the_value_heard_last_is_spoken_with_its_own_age(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\njust now")
	plugin._latest[A1] = plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5))
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\n5 minutes ago")


def test_after_a_start_the_last_stored_row_is_spoken_until_the_sensor_is_heard(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin._store.append(plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5)))
	again = XiaomiThermoStat.GlobalPlugin()
	again.script_speakLatest(None)
	assert UI[-1].endswith("\njust now") is False and UI[-1].endswith("\n5 minutes ago")
	again._onAdvertisement(A1, SD, -60)
	again.script_speakLatest(None)
	assert UI[-1].endswith("\njust now")


def test_formatting_options_and_template(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	conf = CONF["conf"]["XiaomiThermoStat"]
	conf.update(temperatureUnit="fahrenheit", temperatureDecimals=2, humidityDecimals=2)
	conf["template"] = "$temp $unit|$hum|$battery|$mv|$device"
	plugin.script_speakLatest(None)
	assert UI[-1] == "72.50 F|50.55|95|3083|Sensor 1"
	conf["template"] = "t $temp\\n$hum%\\n$when"
	conf.update(temperatureUnit="celsius", temperatureDecimals=1, humidityDecimals=0)
	plugin.script_speakLatest(None)
	assert UI[-1] == "t 22.5\n51%\njust now"


def test_pressing_twice_copies_and_three_times_opens_the_settings(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	UI.clear()
	REPEAT[0] = 1
	plugin.script_speakLatest(None)
	assert CLIP == [DEFAULT_TEXT] and UI == []
	REPEAT[0] = 2
	plugin.script_speakLatest(None)
	assert len(OPENED) == 1 and OPENED[0][1].__name__ == "XiaomiThermoStatSettingsPanel"


def test_preview_always_uses_invented_values_for_the_sensors_it_is_given(plugin):
	assert plugin.previewReport("", False, 1, 0) == "temperature: 22.5 degrees C\nhumidity 55%\njust now"
	plugin._onAdvertisement(A1, OTHER, -60)  # a real reading does not change the preview
	assert plugin.previewReport("$temp$unit $hum", True, 0, 0) == "72F 55"
	assert plugin.previewReport("$device01 $temp01|$device02 $temp02|$temp03", False, 1, 0, ["Kitchen", "Hall"]) == (
		"Kitchen 22.5|Hall 24.0|$temp03")
	default = plugin.previewReport("", False, 1, 0, ["Kitchen", "Hall"])
	assert default.splitlines()[0].startswith("Kitchen: temperature 22.5") and "Hall: temperature 24.0" in default


def test_reload_settings_changes_the_store_interval(plugin):
	CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] = 120
	plugin.reloadSettings()
	assert plugin._storeInterval == 120.0


def test_default_templates():
	assert XiaomiThermoStat.defaultTemplateText(1) == "temperature: $temp degrees $unit\nhumidity $hum%\n$when"
	assert XiaomiThermoStat.defaultTemplateText(2).splitlines()[1].startswith("$device02: temperature $temp02")


def test_settings_panel_is_registered_and_removed_by_the_plugin(plugin):
	from gui.settingsDialogs import NVDASettingsDialog
	names = lambda: [c.__name__ for c in NVDASettingsDialog.categoryClasses]  # noqa: E731
	assert "XiaomiThermoStatSettingsPanel" in names()
	plugin.terminate()
	assert "XiaomiThermoStatSettingsPanel" not in names()


@pytest.mark.parametrize("seconds,text", [
	(5, "just now"), (60, "1 minute ago"), (125, "2 minutes ago"), (3600, "1 hour ago"),
	(7200, "2 hours ago"), (47 * 3600, "47 hours ago"), (50 * 3600, "2 days ago"),
])
def test_age_text(seconds, text):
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


def test_changing_the_scanning_mode_restarts_a_running_scan_with_the_new_mode(plugin, monkeypatch):
	events = []
	scanner = plugin._scanner
	running = [False]
	monkeypatch.setattr(type(scanner), "running", property(lambda self: running[0]))
	monkeypatch.setattr(type(scanner), "start", lambda self: (events.append(("start", self.mode)), running.__setitem__(0, True)))
	monkeypatch.setattr(type(scanner), "stop", lambda self, timeout=2.0: (events.append(("stop", self.mode)), running.__setitem__(0, False)))
	assert scanner.mode == "active"
	CONF["conf"]["XiaomiThermoStat"]["scanMode"] = "passive"
	plugin.reloadSettings()  # not scanning: only the mode is kept for the next start
	assert scanner.mode == "passive" and not any(kind == "start" for kind, mode in events)
	plugin._startScanning()
	events.clear()
	CONF["conf"]["XiaomiThermoStat"]["scanMode"] = "active"
	plugin.reloadSettings()
	assert events == [("stop", "passive"), ("start", "active")] and plugin._scanner.mode == "active"
	events.clear()
	plugin.reloadSettings()  # nothing changed: the scan is not touched
	assert events == []
