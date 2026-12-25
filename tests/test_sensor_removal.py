"""Removing a sensor: the questions, the deletion of its readings and what happens when none is left."""
from datetime import datetime, timedelta, timezone

from stubs import ANSWERS, CONF, MESSAGES, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder  # noqa: E402
from XiaomiThermoStat.decoder import Reading  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import ReadingStore, Record  # noqa: E402

from test_settings import SD, fakePanel, fakeSensors, keepSensors, plugin  # noqa: E402,F401

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
YES, NO = 2, 8
TZ = timezone(timedelta(hours=7))


def rec(minute, device, t=22.5):
	return Record(datetime(2026, 12, 12, 10, 0, 0, tzinfo=TZ) + timedelta(minutes=minute), device, Reading(t, 50.0, 90, None))


def test_store_deletes_the_rows_of_one_sensor_only(tmp_path):
	s = ReadingStore(str(tmp_path))
	for i in range(4):
		s.append(rec(i, A1))
		s.append(rec(i, A2.lower() if i == 0 else A2, t=30.0))
	assert len(s.samples()) == 8
	assert s.deleteDevice(A1.lower()) == 4
	assert {x.device.upper() for x in s.samples()} == {A2} and len(s.samples()) == 4
	assert s.last(A1) is None and s.last(A2).reading.temperature == 30.0
	assert s.files(A1) == [] and not (tmp_path / "readings" / "AA-BB-CC-DD-EE-01").exists()  # its folder is gone
	assert s.files(A2) and s.lines(A2)  # the other sensor is untouched
	assert s.deleteDevice(A1) == 0 and s.deleteDevice("AA:BB:CC:DD:EE:99") == 0
	s.append(rec(9, A1))  # appending still works after the folder was deleted
	assert len(s.samples()) == 5


def test_store_delete_without_a_file(tmp_path):
	assert ReadingStore(str(tmp_path / "none.csv")).deleteDevice(A1) == 0


def test_remove_asks_first_and_keeps_the_sensor_on_no(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	MESSAGES.clear()
	ANSWERS[:] = [NO]
	sensors._removeSelected()
	assert [d.address for d in sensors._pending] == [A1, A2] and len(MESSAGES) == 1
	assert "Kitchen" in MESSAGES[0][0] and sensors._purge == set()


def test_remove_without_stored_readings_asks_once(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	MESSAGES.clear()
	ANSWERS[:] = [YES]
	sensors._removeSelected()
	assert [d.address for d in sensors._pending] == [A2] and len(MESSAGES) == 1 and sensors._purge == set()


def test_remove_with_readings_asks_about_them_and_deletes_them_only_on_save(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin._onAdvertisement(A2, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	MESSAGES.clear()
	ANSWERS[:] = [YES, YES]
	sensors._removeSelected()
	assert len(MESSAGES) == 2 and "cannot be undone" in MESSAGES[1][0] and sensors._purge == {A1}
	assert plugin.store.last(A1) is not None  # nothing is deleted before OK
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices == [Device(A2, "Hall")] and plugin.store.last(A1) is None
	assert plugin.store.last(A2) is not None and panel._purge == set()


def test_answering_no_to_the_second_question_keeps_the_readings(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	ANSWERS[:] = [YES, NO]
	sensors._removeSelected()
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices == [] and plugin.store.last(A1) is not None


def test_adding_the_sensor_again_before_saving_keeps_its_readings(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	ANSWERS[:] = [YES, YES]
	sensors._removeSelected()
	sensors._addDevice(A1, "")
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.store.last(A1) is not None and plugin.devices[0].address == A1


def test_cancelling_the_settings_deletes_nothing(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	ANSWERS[:] = [YES, YES]
	sensors._removeSelected()
	del sensors  # the dialog was cancelled: nothing was kept
	assert plugin.store.last(A1) is not None and plugin.devices == [Device(A1, "Kitchen")]


def test_a_followed_sensor_cannot_have_its_readings_deleted(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	assert plugin.hasReadings(A1) and not plugin.hasReadings(A2)
	assert plugin.deleteReadings(A1) == 0 and plugin.store.last(A1) is not None


def test_no_sensor_is_chosen_again_after_the_user_removed_every_sensor(plugin):
	plugin._onAdvertisement(A1, SD, -60, "ATC_1")
	assert plugin.devices == [Device(A1, "ATC_1", "ATC_1")]
	plugin.setDevices([])
	UI.clear()
	plugin._onAdvertisement(A1, SD, -60, "ATC_1")
	assert plugin.devices == [] and UI == []
	assert [s[0] for s in plugin.detectedSensors()] == [A1]  # it can still be picked in the list of detected sensors
	again = XiaomiThermoStat.GlobalPlugin()
	again._onAdvertisement(A1, SD, -60)
	assert again.devices == []
