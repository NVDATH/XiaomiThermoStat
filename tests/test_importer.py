"""Filling gaps from the memory of a sensor."""
import threading
from datetime import datetime

from XiaomiThermoStat import deviceclient, devicecfg, devices, importer
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.devices import Device
from XiaomiThermoStat.store import ReadingStore, Record

from test_devicecfg import README_CFG, record
from test_plugin_smoke import SD, plugin  # noqa: F401

import XiaomiThermoStat

A1 = "AA:BB:CC:DD:EE:01"
NOW = datetime(2026, 12, 20, 12, 0).timestamp()


def clock(seconds, setAt=0):
	return seconds.to_bytes(4, "little") + setAt.to_bytes(4, "little")


def test_the_number_of_records_covers_the_last_days():
	assert importer.recordCount({0x55: README_CFG}) == 337  # one record each 30 minutes
	assert importer.recordCount({0x55: README_CFG[:11] + b"\x00"}) == 0 and importer.recordCount({}) == 0


def test_the_times_are_corrected_with_the_drift_since_the_clock_was_set():
	offset = 25200
	sensorNow = int(NOW) + offset + 100  # 100 s ahead
	replies = {devicecfg.CMD_TIME: clock(sensorNow, sensorNow - 1000)}
	data = [record(1, sensorNow, 3000, 20.0, 50.0), record(2, sensorNow - 500, 3000, 21.0, 50.0),
		record(3, sensorNow - 2000, 3000, 22.0, 50.0), record(4, 0xFFFFFFFE, 3000, 22.0, 50.0),
		record(5, sensorNow - 8 * 86400, 3000, 22.0, 50.0)]
	got = importer.samplesFrom(data, replies, NOW, offset)
	assert [round(when - NOW) for when, t, h, mv in got] == [0, -450, -1900]
	assert importer.samplesFrom(data, {devicecfg.CMD_TIME: clock(5)}, NOW, offset) is None
	assert importer.samplesFrom(data, {}, NOW, offset) is None


def test_only_empty_intervals_are_filled_and_the_newest_reading_stays_last(tmp_path):
	store = ReadingStore(str(tmp_path))
	at = lambda seconds: datetime.fromtimestamp(NOW + seconds).astimezone()  # noqa: E731
	store.append(Record(at(0), A1, Reading(20.0, 50.0)))
	store.append(Record(at(1800), A1, Reading(23.0, 50.0)))
	assert len(store.sensors()[A1].between(None, None)) == 2  # read into the cache before the file is rewritten
	samples = [(NOW + 60, 99.0, 50.0, 3000), (NOW + 600, 21.0, 51.0, 3000), (NOW + 1200, 22.0, 52.0, 3000)]
	assert store.merge(A1.lower(), samples, 600) == 2
	assert store.sensors()[A1].between(None, None).temps() == [20.0, 21.0, 22.0, 23.0]
	assert store.last(A1).reading.temperature == 23.0
	assert store.merge(A1, samples, 600) == 0  # a second import adds nothing


def test_a_record_imported_again_with_another_time_is_not_added_twice(tmp_path):
	store = ReadingStore(str(tmp_path))
	records = [(NOW, 30.0, 50.0, 3000), (NOW + 4500, 30.1, 51.0, 3000)]
	assert store.merge(A1, records, 60) == 2
	for shift in (15, 911, -911):
		assert store.merge(A1, [(when + shift, t, h, mv) for when, t, h, mv in records], 60) == 0
	assert store.merge(A1, [(NOW + 7200, 30.0, 50.0, 3000)], 60) == 1  # the same values much later are another record


def test_a_compressed_month_can_be_filled(tmp_path):
	store = ReadingStore(str(tmp_path))
	when = datetime(2026, 11, 30, 10, 0).astimezone()
	store.append(Record(when, A1, Reading(20.0, 50.0)))
	store.archive(datetime(2026, 12, 2))
	assert store.merge(A1, [(when.timestamp() + 600, 21.0, 50.0, 3000)], 600) == 1
	assert len(store.lines(A1)) == 2


def test_the_outcome_of_one_sensor(monkeypatch, tmp_path):
	sensorNow = int(NOW) + 25200
	answers = {}

	def read(address, onDone, commands, cancel=None, log=None, device=None, records=0):
		assert records is importer.recordCount
		onDone(answers["result"])

	monkeypatch.setattr(deviceclient, "read", read)
	monkeypatch.setattr(importer.time, "localtime", lambda: type("T", (), {"tm_gmtoff": 25200})())
	store = ReadingStore(str(tmp_path))
	one = lambda: importer.importSensor(store, A1, 600, None, threading.Event())  # noqa: E731
	replies = {devicecfg.CMD_CONFIG: README_CFG, devicecfg.CMD_TIME: clock(sensorNow)}
	answers["result"] = deviceclient.ReadResult(replies, records=(record(1, sensorNow - 600, 3000, 20.0, 50.0),), clockAt=NOW)
	assert one() == (importer.ADDED, 1)
	answers["result"] = deviceclient.ReadResult({devicecfg.CMD_CONFIG: README_CFG}, records=(), clockAt=NOW)
	assert one() == (importer.NO_CLOCK, 0)
	answers["result"] = deviceclient.ReadResult({devicecfg.CMD_CONFIG: README_CFG[:11] + b"\x00"})
	assert one() == (importer.OFF, 0)
	answers["result"] = deviceclient.ReadResult({}, deviceclient.FAILED, "x")
	assert one() == (importer.FAILED, 0)


def test_a_sensor_heard_again_after_a_long_silence_has_its_memory_imported(plugin, monkeypatch):
	asked = []
	plugin.setDevices([Device(A1, "Kitchen", importMemory=True)])
	plugin.importMemory = lambda items, manual=False: asked.append(items[0].address)
	clock = [1e9]
	monkeypatch.setattr(XiaomiThermoStat.time, "time", lambda: clock[0])
	for step, expected in ((0, 0), (60, 0), (1300, 1), (1300, 1), (2000, 2)):
		clock[0] += step
		plugin._onAdvertisement(A1, SD, -60)
		assert len(asked) == expected  # not at the start, not after a short pause, and not twice in the cooldown


def test_imports_come_one_after_the_other_and_a_manual_one_stays_manual(plugin, monkeypatch):
	done = []
	plugin._import = lambda sensors, report, manual=False: done.append((sensors[0][0].address, manual))
	one, two = Device(A1, importMemory=True), Device("AA:BB:CC:DD:EE:02", importMemory=True)
	plugin._importRunning = True  # one is running: the others wait
	plugin.importMemory([one])
	plugin.importMemory([one, two], manual=True)
	plugin.importMemory([one])
	plugin._importRunning = False
	plugin._importLoop()
	assert done == [(A1, True), ("AA:BB:CC:DD:EE:02", True)] and not plugin._importRunning


def test_the_choice_of_a_sensor_is_saved(tmp_path):
	path = str(tmp_path / "d.json")
	items = [Device(A1, importMemory=True), Device("AA:02")]
	devices.save(path, items)
	assert devices.load(path) == items
