"""The storage interval: the default one, one for each sensor, the migration from minutes."""
from types import SimpleNamespace

from datetime import datetime, timedelta

import pytest

from stubs import ANSWERS, CONF, CONF_DEFAULTS, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import devices, intervals, sensorsdialog, settings  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402

from test_settings import Box, FakeList, SD, fakePanel, fakeSensors, keepSensors, plugin  # noqa: E402,F401
from test_plugin_smoke import OTHER  # noqa: E402

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


def rows(plugin):
	return len(plugin._store.lines())


def test_split_join_and_describe():
	assert intervals.split(600) == (10, 1) and intervals.split(7200) == (2, 2) and intervals.split(90) == (90, 0)
	assert intervals.split(3600 * 24) == (24, 2) and intervals.split(10) == (10, 0)
	assert intervals.join(10, 1) == 600 and intervals.join(2, 2) == 7200
	assert intervals.join(3, 0) == intervals.MIN_SECONDS  # never shorter than the least interval
	assert intervals.minimumNumber(0) == 10 and intervals.minimumNumber(1) == 1
	assert [intervals.describe(s) for s in (10, 1, 600, 60, 3600, 7200)] == [
		"10 seconds", "1 second", "10 minutes", "1 minute", "1 hour", "2 hours"]
	for seconds in (10, 45, 600, 5400, 86400, 123456):
		number, unit = intervals.split(seconds)
		assert intervals.join(number, unit) == seconds


def test_the_interval_of_a_sensor_is_saved_and_loaded(tmp_path):
	path = str(tmp_path / "d.json")
	items = [Device(A1, "Kitchen", "ATC_1", 30), Device(A2)]
	devices.save(path, items)
	assert devices.load(path) == items
	import json
	data = json.load(open(path, encoding="utf-8"))
	data["devices"][0]["interval"] = "junk"
	data["devices"][1]["interval"] = -5
	json.dump(data, open(path, "w", encoding="utf-8"))
	assert [d.interval for d in devices.load(path)] == [0, 0]


def test_each_sensor_stores_at_its_own_interval(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen", "", 30), Device(A2, "Hall")])
	clock = [0.0]
	start = datetime(2026, 12, 20, 10, 0, 0).astimezone()  # a time that is a multiple of ten minutes
	monkeypatch.setattr(plugin, "_now", lambda: start + timedelta(seconds=clock[0]))
	for second in (0, 10, 20, 29, 30, 45, 60):
		clock[0] = second
		plugin._onAdvertisement(A1, SD, -60)
		plugin._onAdvertisement(A2, SD, -60)
	stored = [line.split(",")[1] for line in plugin._store.lines()]
	assert stored.count(A1) == 3  # the first value of the intervals at 0, 30 and 60 seconds
	assert stored.count(A2) == 1  # the default is ten minutes
	clock[0] = 600
	plugin._onAdvertisement(A2, SD, -60)
	assert rows(plugin) == 5


def test_the_interval_of_a_sensor_survives_setdevices_and_a_restart(plugin):
	plugin.setDevices([Device(A1.lower(), "Kitchen", "", 120)])
	assert plugin.devices == [Device(A1, "Kitchen", "", 120)]
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device(A1, "Kitchen", "", 120)]


def test_an_interval_in_minutes_from_an_earlier_version_is_moved_to_seconds(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	conf = CONF["conf"]["XiaomiThermoStat"]
	conf.update(CONF_DEFAULTS, storeIntervalMinutes=30, storeIntervalSeconds=600)
	p = XiaomiThermoStat.GlobalPlugin()
	assert conf["storeIntervalSeconds"] == 1800 and conf["storeIntervalMinutes"] == 0 and p._storeInterval == 1800.0
	conf.update(CONF_DEFAULTS)
	assert XiaomiThermoStat.GlobalPlugin()._storeInterval == 600.0


def test_the_panel_saves_a_number_and_a_unit(plugin):
	panel = fakePanel(plugin)
	panel.intervalEdit, panel.intervalUnitChoice = Box(2), Box(2)  # 2 hours
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] == 7200 and plugin._storeInterval == 7200.0
	panel.intervalEdit, panel.intervalUnitChoice = Box(5), Box(0)  # less than the least: raised to ten seconds
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] == 10


def test_rows_show_the_interval_of_each_sensor(plugin):
	plugin.setDevices([Device(A1, "Kitchen", "", 90), Device(A2)])
	sensors = fakeSensors(plugin)
	assert [row[3] for row in sensors.deviceList.rows] == ["90 seconds", "Default"]


def test_choosing_the_interval_of_the_selected_sensor(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin, defaultInterval=900)  # the default shown in the dialog: 15 minutes
	sensors._selectDevice = lambda index: None
	sensors.deviceList.states[1] = True
	seen = []

	class Dialog:
		def __init__(self, parent, name, current, default):
			seen.append((name, current, default))

		def ShowModal(self):
			return 5100

		def chosen(self):
			return 45

		def Destroy(self):
			pass

	monkeypatch.setattr(sensorsdialog, "SensorIntervalDialog", Dialog)
	sensors._intervalSelected()
	assert seen == [("Hall", 0, 900)]
	assert sensors._pending[1].interval == 45 and sensors.deviceList.rows[1][3] == "45 seconds"
	assert sensors._pending[0].interval == 0
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices[1].interval == 45


def test_the_dialog_returns_the_default_or_an_own_interval():
	d = sensorsdialog.SensorIntervalDialog.__new__(sensorsdialog.SensorIntervalDialog)
	d.modeChoice, d.numberEdit, d.unitChoice = Box(0), Box(20), Box(1)
	assert d.chosen() == 0
	d.modeChoice = Box(1)
	assert d.chosen() == 1200
	d.numberEdit, d.unitChoice = Box(4), Box(0)
	assert d.chosen() == intervals.MIN_SECONDS


def test_the_sensors_store_in_the_same_minutes_whatever_the_moment_they_are_heard(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] = 60
	plugin.reloadSettings()
	clock = [0.0]
	start = datetime(2026, 12, 20, 10, 0, 0).astimezone()
	monkeypatch.setattr(plugin, "_now", lambda: start + timedelta(seconds=clock[0]))
	# the first sensor is heard every 2.5 seconds, the second only every 7 seconds and from another moment
	for step in range(0, 240):
		clock[0] = step * 2.5
		plugin._onAdvertisement(A1, SD, -60)
		if step % 3 == 1:
			clock[0] = step * 2.5 + 0.7
			plugin._onAdvertisement(A2, SD, -60)
	times = {address: [line.split(",")[0] for line in plugin._store.lines(address)] for address in (A1, A2)}
	assert len(times[A1]) == len(times[A2]) == 10  # one row for each minute of the ten minutes, for both
	minutes = {address: [t[:16] for t in rows_] for address, rows_ in times.items()}
	assert minutes[A1] == minutes[A2]
	assert all(t[17:19] == "00" for t in times[A1])  # the first value of a minute is heard at its start
	assert all(t[17:19] == "03" for t in times[A2])  # for the second sensor three seconds later: the same minutes


def test_a_minute_without_any_value_is_a_gap_and_the_next_value_is_stored_at_once(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen")])
	CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] = 60
	plugin.reloadSettings()
	clock = [0.0]
	start = datetime(2026, 12, 20, 10, 0, 0).astimezone()
	monkeypatch.setattr(plugin, "_now", lambda: start + timedelta(seconds=clock[0]))
	for second in (5, 30, 190, 200):
		clock[0] = second
		plugin._onAdvertisement(A1, SD, -60)
	assert [line.split(",")[0][14:19] for line in plugin._store.lines()] == ["00:05", "03:10"]
