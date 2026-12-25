from datetime import datetime

import pytest

from XiaomiThermoStat import stats
from XiaomiThermoStat.stats import Fmt
from XiaomiThermoStat.store import Sample

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
BASE = datetime(2026, 12, 1, 0, 0, 0).timestamp()
DAY = 86400.0


def series(count, step=600.0, device=A1, temp=lambda i: 20.0 + (i % 10), hum=lambda i: 50.0, pct=None, start=BASE):
	return [
		Sample(start + i * step, device, temp(i), hum(i), pct(i) if pct else None, None) for i in range(count)
	]


def test_psychrometrics_match_the_reference_table():
	assert stats.dewPoint(30, 70) == pytest.approx(23.9, abs=0.1)
	assert stats.dewPoint(25, 60) == pytest.approx(16.7, abs=0.1)
	assert stats.dewPoint(24, 45) == pytest.approx(11.3, abs=0.1)
	assert stats.absoluteHumidity(30, 70) == pytest.approx(21.2, abs=0.1)
	assert stats.absoluteHumidity(25, 60) == pytest.approx(13.8, abs=0.1)
	assert stats.dewPoint(20, 0) is None


def test_fmt_units_and_decimals():
	f = Fmt(True, 1, 0)
	assert f.temp(25.0) == "77.0" and f.delta(1.0) == "1.8" and f.hum(55.5) == "56" and f.temp(None) == ""
	assert Fmt().temp(-0.04) == "0.0"


def test_spacing_and_weights_cap_gaps():
	s = series(5)
	assert stats.spacingOf(s) == 600.0
	gapped = s[:3] + [Sample(s[2].when + 10 * 600, A1, 20, 50)]
	weights = stats.weightsOf(gapped, 600.0)
	assert weights == [600.0, 600.0, 1800.0, 600.0]  # the gap counts for three spacings at most
	assert stats.weightsOf([], 600.0) == []
	assert stats.spacingOf(s[:1]) == stats.DEFAULT_SPACING


def test_summary_of_a_regular_series():
	s = series(144, temp=lambda i: 20.0 + (i % 10))  # one day
	r = stats.summarize(s, BASE, BASE + DAY, BASE)
	assert r.count == 144 and r.tMin == 20.0 and r.tMax == 29.0 and r.hAvg == 50.0
	assert r.tAvg == pytest.approx(24.5, abs=0.1) and r.coverage == pytest.approx(1.0, abs=0.01)
	assert r.gapCount == 0 and r.longestGap is None and r.dailyRange == 9.0
	assert r.tLast == s[-1].temperature and r.lastAt == s[-1].when
	assert r.humComfort == pytest.approx(1.0) and r.humHigh == 0.0
	assert r.dewAvg is not None and r.ahAvg > 0


def test_summary_counts_gaps_and_coverage():
	first, second = series(72), series(54, start=BASE + 15 * 3600)  # 12 hours, 3 hours without data, 9 hours
	r = stats.summarize(first + second, BASE, BASE + DAY, BASE)
	assert r.gapCount == 1 and r.longestGap == pytest.approx(3 * 3600 + 600)
	assert 0.8 < r.coverage < 0.95


def test_coverage_ignores_the_time_before_the_sensor_was_stored():
	s = series(72, start=BASE + DAY / 2)
	assert stats.summarize(s, BASE, BASE + DAY, BASE + DAY / 2).coverage == pytest.approx(1.0, abs=0.02)
	assert stats.summarize(s, BASE, BASE + DAY, BASE).coverage < 0.6


def test_empty_and_single_samples():
	assert stats.summarize([], BASE, BASE + DAY) == stats.Summary()
	one = stats.summarize(series(1), BASE, BASE + DAY, BASE)
	assert one.count == 1 and one.tAvg == 20.0 and one.dailyRange is None


def test_trend_compares_with_the_period_before():
	now = series(50, temp=lambda i: 25.0)
	before = series(50, temp=lambda i: 23.0, start=BASE - 50 * 600)
	assert stats.summarize(now, BASE, BASE + 3e4, BASE, before).trend == pytest.approx(2.0)
	assert stats.summarize(now, BASE, BASE + 3e4, BASE).trend is None


def test_humidity_shares_of_time():
	s = series(100, hum=lambda i: 40.0 if i < 50 else 80.0)
	r = stats.summarize(s, BASE, BASE + 6e4, BASE)
	assert r.humComfort == pytest.approx(0.5, abs=0.02) and r.humHigh == pytest.approx(0.5, abs=0.02)


def test_battery_estimate_and_replacement():
	days = 10
	s = series(days * 144, pct=lambda i: 100 - (i // 144) * 2)  # two points a day
	level, drain, left = stats.batteryEstimate(s)
	assert level == 82 and drain == pytest.approx(2.0, abs=0.2) and left == pytest.approx(41, abs=4)
	# a new battery: the fall before it is left out
	new = s + series(5 * 144, pct=lambda i: 100, start=s[-1].when + 600)
	assert stats.batteryEstimate(new)[1] is None  # too little change since the replacement
	flat = series(10 * 144, pct=lambda i: 100)
	assert stats.batteryEstimate(flat) == (100, None, None)
	assert stats.batteryEstimate(series(5)) == (None, None, None)


def test_period_range():
	now = datetime(2026, 12, 14, 15, 30).timestamp()
	assert stats.periodRange("24h", now) == (now - DAY, now)
	assert stats.periodRange("7d", now)[0] == now - 7 * DAY
	assert stats.periodRange("month", now)[0] == datetime(2026, 12, 1).timestamp()
	assert stats.periodRange("year", now)[0] == datetime(2026, 1, 1).timestamp()
	assert stats.periodRange("all", now, firstTime=now - 5 * DAY) == (now - 5 * DAY, now)
	start, end = stats.customRange(stats.parseDate("2026-12-01"), stats.parseDate("2026-12-03"))
	assert end - start == 3 * DAY
	assert stats.periodRange("custom", now, (start, now + 10 * DAY)) == (start, now)  # never later than now
	assert stats.previousRange("7d", now - 7 * DAY, now) == (now - 14 * DAY, now - 7 * DAY)
	assert stats.previousRange("all", 0, 10) is None
	assert stats.parseDate("2026-13-01") is None and stats.parseDate("x") is None


def test_period_rows_by_day_month_and_hour():
	s = series(3 * 144, temp=lambda i: 20.0 + (i // 6) % 24 * 0.5)  # three days, warmest in the evening
	days = stats.periodRows(s, "day", BASE, BASE + 3 * DAY, BASE)
	assert [r.label for r in days] == ["2026-12-03", "2026-12-02", "2026-12-01"]
	assert days[0].count == 144 and days[0].coverage == pytest.approx(1.0, abs=0.01)
	hours = stats.periodRows(s, "hour", BASE, BASE + 3 * DAY, BASE)
	assert [r.label for r in hours][:2] == ["00:00", "01:00"] and len(hours) == 24
	assert hours[0].count == 18 and hours[0].coverage is None and hours[23].tAvg > hours[0].tAvg
	months = stats.periodRows(s, "month", BASE, BASE + 3 * DAY, BASE)
	assert [r.label for r in months] == ["2026-12"] and months[0].count == 432
	assert stats.periodRows([], "day", 0, 1) == []


def test_compute_with_three_sensors_and_a_sensor_only_in_the_data():
	a, b = series(144), series(144, device=A2, temp=lambda i: 30.0)
	c = series(10, device="AA:BB:CC:DD:EE:09")
	samples = sorted(a + b + c, key=lambda s: s.when)
	now = BASE + DAY
	devices = [(A1, "Kitchen"), (A2, "Hall"), ("AA:BB:CC:DD:EE:03", "Silent")]
	r = stats.compute(samples, devices, None, "24h", None, "readings", Fmt(), True, now)
	assert [e[1] for e in r.entries] == ["Kitchen", "Hall", "Silent", "AA:BB:CC:DD:EE:09"]
	assert len(r.summary) == 4 and r.total == 298 and len(r.detail) == 298
	names = [r.summary.cells(i)[0] for i in range(4)]
	assert names[:3] == ["Kitchen", "Hall", "Silent"]
	silent = r.summary.cells(2)
	assert silent[1] == "0" and silent[3] == ""
	assert r.detail.cells(0)[1] >= r.detail.cells(5)[1] > r.detail.cells(200)[1]  # newest first
	only = stats.compute(samples, devices, A2.lower(), "24h", None, "day", Fmt(), True, now)
	assert len(only.summary) == 1 and only.summary.device(0) == A2 and only.total == 144
	assert only.detail.cells(0)[0] == "Hall" and len(only.detail) == 1
	oldest = stats.compute(samples, devices, None, "24h", None, "readings", Fmt(), False, now)
	assert oldest.detail.cells(0)[1] < oldest.detail.cells(200)[1]


def test_columns_and_cells_have_the_same_length():
	r = stats.compute(series(144), [(A1, "Kitchen")], None, "24h", None, "readings", Fmt(), True, BASE + DAY)
	assert len(r.summary.cells(0)) == len(stats.summaryColumns())
	assert len(r.summary.detail(0)) == len(stats.summaryDetailHeaders()) == len(r.summary.detailHeaders)
	assert len(r.detail.cells(0)) == len(stats.readingColumns())
	assert len(r.detail.detail(0)) == len(stats.readingDetailHeaders())
	for view in ("day", "hour", "month"):
		t = stats.compute(series(144), [(A1, "K")], None, "24h", None, view, Fmt(), True, BASE + DAY).detail
		assert len(t.cells(0)) == len(stats.periodColumns(view))
		assert len(t.detail(0)) == len(stats.periodDetailHeaders())
	ids = [c[0] for c in stats.summaryColumns()]
	assert len(ids) == len(set(ids)) and set(stats.SUMMARY_HIDDEN) <= set(ids)


def test_the_gaps_say_whether_the_other_sensors_were_silent_too():
	a = series(30) + series(30, start=BASE + 30 * 600 + 3 * 3600)  # a pause of three hours in the first sensor
	b = series(30, device=A2) + series(30, device=A2, start=BASE + 30 * 600 + 3 * 3600)  # and in the second
	c = series(80, device="AA:BB:CC:DD:EE:03")  # heard all the time
	samples = sorted(a + b + c, key=lambda s: s.when)
	devices = [(A1, "K"), (A2, "H"), ("AA:BB:CC:DD:EE:03", "C")]
	r = stats.compute(samples, devices, A1, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert len(r.detail) == 1 and r.detail.cells(0)[0] == "K" and r.detail.cells(0)[3] == "3 hr 10 min"
	assert r.detail.cells(0)[4] == "1 of 2 other sensors were silent" and len(r.detail.cells(0)) == len(stats.gapColumns())
	assert r.detail.detail(0)[3:] == (11400, 1, 2) and len(r.detail.detail(0)) == len(stats.gapDetailHeaders())
	only = stats.compute(a, [(A1, "K")], None, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert only.detail.cells(0)[4] == ""  # no other sensor: nothing to compare
	whole = stats.compute(samples, devices, None, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert [row for row in range(len(whole.detail))] == [0, 1] and whole.detail.device(1) == A2


def test_fahrenheit_display_and_celsius_detail():
	r = stats.compute(series(10, temp=lambda i: 25.0), [(A1, "K")], None, "24h", None, "readings", Fmt(True, 1, 0), True, BASE + DAY)
	assert r.detail.cells(0)[2] == "77.0" and r.detail.detail(0)[2] == 25.0
	assert r.summary.cells(0)[3] == "77.0"
