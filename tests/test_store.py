import gzip
from datetime import datetime, timedelta, timezone

from XiaomiThermoStat import store
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import HEADER, Record, ReadingStore

TZ = timezone(timedelta(hours=7))
A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


def rec(minute, device=A1, t=22.5, h=50.0, pct=90, mv=3000, month=12):
	return Record(datetime(2026, month, 12, 10, minute, 0, tzinfo=TZ), device, Reading(t, h, pct, mv))


def test_missing_folder(tmp_path):
	s = ReadingStore(str(tmp_path / "none"))
	assert s.last() is None and s.last(A1) is None and not s.hasData() and s.sensors() == {} and s.files() == []


def test_append_makes_the_folders_and_the_header_and_last_roundtrips(tmp_path):
	s = ReadingStore(str(tmp_path / "sub"))
	s.append(rec(1))
	s.append(rec(11, t=23.0))
	[path] = s.files()
	assert path.endswith("readings" + __import__("os").sep + "AA-BB-CC-DD-EE-01" + __import__("os").sep + "2026-12.csv")
	lines = open(path, encoding="utf-8").read().splitlines()
	assert lines[0] == ",".join(HEADER) and len(lines) == 3
	assert lines[1].startswith("2026-12-12T10:01:00+07:00,AA:BB:CC:DD:EE:01,22.50,50.00,90,3000")
	assert s.lines() == lines[1:] and s.hasData()
	last = s.last()
	assert last.reading.temperature == 23.0 and last.when == rec(11).when


def test_each_sensor_and_each_month_has_a_file_of_its_own(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1))
	s.append(rec(2, month=11))
	s.append(rec(3, device=A2))
	assert [f.split(__import__("os").sep)[-2:] for f in s.files()] == [
		["AA-BB-CC-DD-EE-01", "2026-11.csv"], ["AA-BB-CC-DD-EE-01", "2026-12.csv"], ["AA-BB-CC-DD-EE-02", "2026-12.csv"]]
	assert s.files(A2.lower()) == [f for f in s.files() if "EE-02" in f]
	assert s.last(A1).when == rec(1).when and s.last(A2).when == rec(3).when and s.last().when == rec(3).when
	assert sorted(s.sensors()) == [A1, A2]
	assert store.addressOf("AA-BB-CC-DD-EE-01") == A1 and store.addressOf("some-id") == "SOME-ID"


def test_optional_battery_fields(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(Record(rec(1).when, "X", Reading(20.0, 40.0)))
	last = s.last()
	assert last.reading.batteryPct is None and last.reading.batteryMv is None


def test_partial_last_line_is_skipped_and_next_append_starts_a_new_line(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1))
	with open(s.files()[0], "a", encoding="utf-8") as f:
		f.write("2026-12-12T10:11:00+07:00,AA:BB")
	assert s.last().when == rec(1).when
	s.append(rec(21))
	assert s.last().when == rec(21).when


def test_last_of_a_device_looks_beyond_the_first_window_and_into_earlier_months(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1, device="AA:AA:AA:AA:AA:01", t=11.0, month=11))
	for i in range(2000):
		s.append(rec(i % 60, device="AA:AA:AA:AA:AA:01", month=12))
	s.append(rec(5, device="AA:AA:AA:AA:AA:02"))
	assert s.last("aa:aa:aa:aa:aa:01").when.month == 12
	assert s.last("AA:AA:AA:AA:AA:99") is None
	first = ReadingStore(str(tmp_path / "other"))
	first.append(rec(1, month=11, t=11.0))
	first.append(Record(rec(2).when, "BB", Reading(1.0, 1.0)))
	assert first.last(A1).reading.temperature == 11.0


def test_header_only_file(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1))
	open(s.files()[0], "w", encoding="utf-8").write(",".join(HEADER) + "\n")
	assert s.last() is None and not s.hasData()


def test_a_month_that_is_over_is_compressed_and_still_read(tmp_path):
	s = ReadingStore(str(tmp_path))
	for i in range(5):
		s.append(rec(i, month=11))
	s.append(rec(0, month=12))
	assert s.archive(datetime(2026, 12, 20)) == 1  # November only: December is the month that is being written
	assert [f.split(__import__("os").sep)[-1] for f in s.files()] == ["2026-11.csv.gz", "2026-12.csv"]
	assert s.archive(datetime(2026, 12, 20)) == 0
	assert len(s.lines()) == 6 and s.last().when == rec(0).when
	assert len(s.samples()) == 6 and s.hasData()
	assert gzip.open(s.files()[0], "rt", encoding="utf-8").read().startswith(",".join(HEADER))
	assert s.last(A1).when.month == 12


def test_a_late_reading_for_a_compressed_month_opens_the_month_again(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1, month=11))
	s.archive(datetime(2026, 12, 20))
	s.append(rec(2, month=11))
	assert [f.split(__import__("os").sep)[-1] for f in s.files()] == ["2026-11.csv"] and len(s.lines()) == 2


def test_the_battery_gets_one_point_for_each_hour(tmp_path):
	s = ReadingStore(str(tmp_path))
	for minute in (1, 20, 40):
		s.append(rec(minute, pct=90))
	s.append(Record(rec(1).when + timedelta(hours=1), A1, Reading(22.5, 50.0, 89, 2990)))
	s.append(Record(rec(1).when + timedelta(hours=2), A1, Reading(22.5, 50.0)))  # no battery value: no point
	points = s.sensors()[A1].batteryUpTo(1e12)
	assert [(p.batteryPct, p.batteryMv) for p in points] == [(90, 3000), (89, 2990)] and points[0].device == A1
	assert s.sensors()[A1].batteryUpTo(rec(1).when.timestamp() + 1)[0].batteryPct == 90 and len(s.sensors()[A1].batteryUpTo(rec(1).when.timestamp() + 1)) == 1
	again = ReadingStore(str(tmp_path))  # after a restart the same hour is not written twice
	again.append(rec(50, pct=90))
	assert len(again.sensors()[A1].batteryUpTo(1e12)) == 2


def test_a_deleted_battery_file_is_made_again_from_the_readings(tmp_path):
	s = ReadingStore(str(tmp_path))
	for minute in (1, 2):
		s.append(rec(minute, pct=77))
	import os
	os.remove(os.path.join(str(tmp_path), "readings", "AA-BB-CC-DD-EE-01", "battery.csv"))
	assert [p.batteryPct for p in s.sensors()[A1].batteryUpTo(1e12)] == [77]
