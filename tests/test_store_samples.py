import os
from datetime import datetime, timedelta, timezone

import pytest

from XiaomiThermoStat import stats
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import Columns, ReadingStore, Record, Sample, Series

TZ = timezone(timedelta(hours=7))
A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


def rec(minute, device=A1, t=22.5, month=12):
	return Record(datetime(2026, month, 12, 10, 0, 0, tzinfo=TZ) + timedelta(minutes=minute), device, Reading(t, 50.0, 90, None))


def test_samples_read_incrementally_and_skip_damaged_lines(tmp_path):
	s = ReadingStore(str(tmp_path))
	assert s.samples() == [] and not s.hasData()
	s.append(rec(0))
	assert s.hasData()
	s.append(rec(10, t=23.0))
	first = s.samples()
	assert [x.temperature for x in first] == [22.5, 23.0] and first[0].batteryMv is None and first[0].batteryPct == 90
	with open(s.files()[0], "a", encoding="utf-8") as f:
		f.write("2026-12-12T10:20:00+07:00,AA:BB")  # a row that is still being written
	assert len(s.samples()) == 2
	s.append(rec(30))
	assert [x.when for x in s.samples()] == sorted(x.when for x in s.samples()) and len(s.samples()) == 3


def test_samples_are_sorted_when_the_file_is_not(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(30))
	s.append(rec(0))
	s.append(rec(10))
	assert [x.temperature for x in s.samples()] == [22.5] * 3
	whens = [x.when for x in s.samples()]
	assert whens == sorted(whens)
	s.append(rec(5))  # older than the last one that was read
	whens = [x.when for x in s.samples()]
	assert len(whens) == 4 and whens == sorted(whens)


def test_samples_after_the_file_was_replaced_by_a_shorter_one(tmp_path):
	s = ReadingStore(str(tmp_path))
	for i in range(5):
		s.append(rec(i))
	assert len(s.samples()) == 5
	open(s.files()[0], "w", encoding="utf-8").write("")
	assert s.samples() == []
	s.append(rec(0))
	assert len(s.samples()) == 1


def test_a_period_reads_only_its_months_and_a_view_is_made_of_columns(tmp_path):
	s = ReadingStore(str(tmp_path))
	for month in (10, 11, 12):
		for minute in range(3):
			s.append(rec(minute, month=month, t=month))
	sensor = s.sensors()[A1]
	start = datetime(2026, 11, 1).timestamp()
	end = datetime(2026, 12, 1).timestamp()
	view = sensor.between(start, end)
	assert isinstance(view, Series) and len(view) == 3 and view[0].temperature == 11.0 and view[-1].temperature == 11.0
	assert sorted(key[1] for key in s._months) == ["2026-11"]  # the other months were not read
	assert len(sensor.between(None, None)) == 9 and len(sensor.between(start, 1e10)) == 6
	assert sensor.first == rec(0, month=10).when.timestamp()
	assert [x.temperature for x in sensor.between(None, None)[2:5]] == [10.0, 11.0, 11.0]
	assert len(sensor.between(None, None)[:0]) == 0 and not sensor.between(5e9, 6e9)
	assert len(sensor.recent()) == 9
	s.release()
	assert sorted(key[1] for key in s._months) == ["2026-12"]  # the newest month stays


def test_a_series_gives_its_columns_without_making_samples(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(Record(rec(0).when, A1, Reading(-5.25, 99.99, None, 3001)))
	s.append(rec(1, t=22.5))
	view = s.sensors()[A1].between(None, None)
	assert view.temps() == [-5.25, 22.5] and view.hums() == [99.99, 50.0] and view.pcts() == [None, 90]
	assert view.mvs() == [3001, None] and list(view.whens()) == [rec(0).when.timestamp(), rec(1).when.timestamp()]
	assert view[0] == Sample(rec(0).when.timestamp(), A1, -5.25, 99.99, None, 3001)
	assert [x.temperature for x in view] == [-5.25, 22.5] and view[::2][0].temperature == -5.25
	with pytest.raises(IndexError):
		view[2]


def test_columns_refuse_a_value_that_does_not_fit_and_stay_in_step():
	columns = Columns(A1)
	assert columns.add(Sample(1.0, A1, 20.0, 50.0, 90, 3000))
	assert not columns.add(Sample(2.0, A1, 2000.0, 50.0))  # 2000 degrees is not a temperature
	assert not columns.add(Sample(3.0, A1, 20.0, -5.0))
	assert len(columns) == 1 and len(columns.temp) == len(columns.hum) == len(columns.mv) == 1


def test_the_statistics_are_the_same_from_the_files_as_from_a_list(tmp_path):
	s = ReadingStore(str(tmp_path))
	base = datetime(2026, 11, 20, tzinfo=TZ)
	for i in range(900):
		for k, address in enumerate((A1, A2)):
			when = base + timedelta(hours=i)
			s.append(Record(when, address, Reading(20.0 + k * 3 + (i % 24) * 0.25, 40.0 + (i % 17), 100 - i // 300, 3000 - i // 10)))
	now = datetime(2026, 12, 30, tzinfo=TZ).timestamp()
	devices = [(A1, "K"), (A2, "H")]
	for period in ("30d", "all"):
		for view in ("readings", "day", "hour"):
			fromFiles = stats.compute(s.sensors(), devices, None, period, None, view, stats.Fmt(), True, now)
			fromList = stats.compute(s.samples(), devices, None, period, None, view, stats.Fmt(), True, now)
			assert fromFiles.total == fromList.total and len(fromFiles.detail) == len(fromList.detail)
			assert [fromFiles.summary.cells(i) for i in range(2)] == [fromList.summary.cells(i) for i in range(2)]
			assert [fromFiles.summary.detail(i) for i in range(2)] == [fromList.summary.detail(i) for i in range(2)]
			assert fromFiles.detail.cells(0) == fromList.detail.cells(0)
			assert fromFiles.detail.cells(len(fromList.detail) - 1) == fromList.detail.cells(len(fromList.detail) - 1)
			assert fromFiles.entries == fromList.entries
