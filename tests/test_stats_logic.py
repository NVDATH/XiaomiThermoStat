"""Corner cases of the calculations."""
from datetime import datetime

import pytest

from XiaomiThermoStat import stats
from XiaomiThermoStat.stats import Fmt
from XiaomiThermoStat.store import Sample

A1 = "AA:BB:CC:DD:EE:01"
BASE = datetime(2026, 12, 1, 0, 0, 0).timestamp()
DAY = 86400.0


def series(count, step=600.0, temp=lambda i: 20.0, pct=None, start=BASE):
	return [Sample(start + i * step, A1, temp(i), 50.0, pct(i) if pct else None, None) for i in range(count)]


def test_few_readings_use_the_usual_spacing_of_the_sensor():
	few = [Sample(BASE + 0, A1, 20, 50), Sample(BASE + 3 * 3600, A1, 20, 50), Sample(BASE + 6 * 3600, A1, 20, 50)]
	assert stats.spacingOf(few) == stats.DEFAULT_SPACING  # three readings tell nothing
	assert stats.spacingOf(few, 900.0) == 900.0
	assert stats.spacingOf(series(30), 900.0) == 600.0  # enough readings: their own spacing
	r = stats.summarize(few, BASE, BASE + 12 * 3600, BASE, fallbackSpacing=600.0)
	assert r.gapCount == 2 and r.coverage < 0.1  # without the fallback the 3 hours would look like the usual pause


def test_compute_uses_the_spacing_of_the_whole_sensor():
	data = series(300) + [Sample(BASE + 5 * DAY, A1, 20, 50), Sample(BASE + 5 * DAY + 600, A1, 20, 50)]
	r = stats.compute(data, [(A1, "K")], None, "7d", None, "readings", Fmt(), True, BASE + 6 * DAY)
	assert r.summary.cells(0)[2] != "100%"  # most of the week has no readings
	assert stats.periodRows(data[-2:], "day", BASE, BASE + 6 * DAY, BASE, 600.0)[0].coverage < 0.05


def test_the_daily_range_leaves_out_partial_days():
	# a day that is complete (range 10) and a day with only a few readings (range 1)
	full = series(144, temp=lambda i: 20.0 + (10 if i == 70 else 0))
	part = series(6, temp=lambda i: 20.0 + (1 if i == 3 else 0), start=BASE + DAY)
	r = stats.summarize(full + part, BASE, BASE + 2 * DAY, BASE)
	assert r.dailyRange == 10.0
	assert stats.summarize(part, BASE + DAY, BASE + 2 * DAY, BASE).dailyRange is None


def test_the_battery_line_starts_after_a_long_plateau():
	plateau = series(30 * 144, pct=lambda i: 100)
	fall = series(20 * 144, pct=lambda i: 100 - 1 - i // 144, start=plateau[-1].when + 600)
	level, drain, left = stats.batteryEstimate(plateau + fall)
	assert level == 80 and drain == pytest.approx(1.0, abs=0.15) and left == pytest.approx(80, abs=15)
	assert stats.batteryEstimate(plateau)[1:] == (None, None)
