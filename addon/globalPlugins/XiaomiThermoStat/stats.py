"""Statistics of the stored readings: summaries, periods and the tables that the statistics window shows.

Pure Python apart from the translation hook: no wx and no NVDA modules, so everything here can be tested
anywhere. Times are epoch seconds; days, months and hours are those of the local time of this computer.

Averages are weighted by time: a reading counts until the next one, but for at most GAP_FACTOR times the usual
spacing of the readings, so a period without data (the computer was off, the sensor was out of range) does not
count. The same weights give the coverage and the shares of time.
"""

import heapq
import math
import operator
import statistics
from array import array
from bisect import bisect_left
from itertools import repeat
from datetime import date, datetime, time, timedelta
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import addonHandler

from . import formatter
from .alerts import isOutside
from .devices import Limits
from .store import Sample, Series

addonHandler.initTranslation()

DAY = 86400.0
DEFAULT_SPACING = 600.0  # seconds between two readings when there are too few to tell
GAP_FACTOR = 3  # a gap longer than this many usual spacings is a period without data
COMFORT_LOW, COMFORT_HIGH = 30.0, 50.0  # relative humidity (percent) that is usually called healthy
HIGH_HUMIDITY = 70.0
BATTERY_REPLACED_RISE = 22  # points above the lowest level: the battery was replaced
BATTERY_MIN_DAYS = 3.0
BATTERY_MIN_DROP = 5  # points
STABLE_RANGE = 0.3  # degrees Celsius: a smaller change of the average is "stable"
LISTED_GAP_SECONDS = 600.0  # the list of gaps leaves out shorter pauses

PERIODS = ("24h", "7d", "30d", "month", "year", "all", "custom")
VIEWS = ("readings", "day", "hour", "month", "gaps")

_when = operator.attrgetter("when")


# Psychrometrics ----------------------------------------------------------------------------

def saturationPressure(celsius: float) -> float:
	"""Saturation vapour pressure in hPa (Magnus). Every derived value uses this one function."""
	return 6.112 * math.exp(17.62 * celsius / (243.12 + celsius))


def dewPoint(celsius: float, humidity: float) -> Optional[float]:
	if humidity <= 0:
		return None
	g = math.log(humidity / 100.0) + 17.62 * celsius / (243.12 + celsius)
	return 243.12 * g / (17.62 - g)


def absoluteHumidity(celsius: float, humidity: float) -> float:
	"""Grams of water vapour per cubic metre of air."""
	return 216.7 * saturationPressure(celsius) * humidity / 100.0 / (273.15 + celsius)


# Display ------------------------------------------------------------------------------------

class Fmt(NamedTuple):
	"""How numbers are shown: the unit and the decimals of the settings."""

	fahrenheit: bool = False
	temperatureDecimals: int = 1
	humidityDecimals: int = 0

	def temp(self, celsius: Optional[float]) -> str:
		if celsius is None:
			return ""
		value = celsius * 9 / 5 + 32 if self.fahrenheit else celsius
		return formatter.formatNumber(value, self.temperatureDecimals)

	def delta(self, celsius: Optional[float]) -> str:
		"""A difference of temperatures: no offset in Fahrenheit."""
		if celsius is None:
			return ""
		value = celsius * 9 / 5 if self.fahrenheit else celsius
		return formatter.formatNumber(value, self.temperatureDecimals)

	def hum(self, value: Optional[float]) -> str:
		return "" if value is None else formatter.formatNumber(value, self.humidityDecimals)


def _clock(epoch: Optional[float]) -> str:
	return "" if epoch is None else datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M")


def _clockSeconds(epoch: float) -> str:
	return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")


def _iso(epoch: Optional[float]) -> Optional[str]:
	return None if epoch is None else datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def _percent(share: Optional[float]) -> str:
	return "" if share is None else "%d%%" % round(share * 100)


def _round(value, digits: int = 2):
	return None if value is None else round(value, digits)


def _percentValue(share: Optional[float]):
	return None if share is None else round(share * 100, 1)


def formatDuration(seconds: Optional[float]) -> str:
	if seconds is None:
		return ""
	if seconds >= 2 * DAY:
		days = round(seconds / DAY, 1)
		# Translators: A duration in days, for example "2.5 days".
		return _("{days} days").format(days=int(days) if days == int(days) else days)
	totalMinutes = int(seconds // 60)
	hours, minutes = divmod(totalMinutes, 60)
	if hours == 0:
		# Translators: A duration in minutes only, for example "45 min".
		return _("{minutes} min").format(minutes=minutes)
	if minutes == 0:
		# Translators: A duration in whole hours only, for example "2 hr".
		return _("{hours} hr").format(hours=hours)
	# Translators: A duration in hours and minutes, for example "1 hr 25 min".
	return _("{hours} hr {minutes} min").format(hours=hours, minutes=minutes)


# Periods ------------------------------------------------------------------------------------

def parseDate(text: str) -> Optional[date]:
	"""A date written as YYYY-MM-DD, or None."""
	try:
		return date.fromisoformat(text.strip())
	except ValueError:
		return None


def dayStart(day: date) -> float:
	return datetime.combine(day, time.min).timestamp()


def customRange(first: date, last: date) -> Tuple[float, float]:
	"""From the start of the first day to the end of the last day."""
	return dayStart(first), dayStart(last + timedelta(days=1))


def periodRange(
	period: str,
	now: float,
	custom: Optional[Tuple[float, float]] = None,
	firstTime: Optional[float] = None,
) -> Tuple[float, float]:
	"""(start, end) of a period. The end is never later than now."""
	today = datetime.fromtimestamp(now).date()
	if period == "custom" and custom is not None:
		start, end = custom
	elif period == "24h":
		start, end = now - DAY, now
	elif period == "30d":
		start, end = now - 30 * DAY, now
	elif period == "month":
		start, end = dayStart(today.replace(day=1)), now
	elif period == "year":
		start, end = dayStart(date(today.year, 1, 1)), now
	elif period == "all":
		start, end = (firstTime if firstTime is not None else now - DAY), now
	else:
		start, end = now - 7 * DAY, now
	end = min(end, now)
	return min(start, end), end


def previousRange(period: str, start: float, end: float) -> Optional[Tuple[float, float]]:
	"""The period of the same length right before; none for all the data."""
	if period == "all" or end <= start:
		return None
	return start - (end - start), start


def _between(samples: Sequence[Sample], start: float, end: float) -> Sequence[Sample]:
	"""The samples of [start, end) from a list (or Series) sorted by time."""
	return samples[bisect_left(samples, start, key=_when):bisect_left(samples, end, key=_when)]


# A Series (the readings as they are stored) gives its columns at once; a list of Sample is read one by one.

def _whens(samples) -> Sequence[float]:
	return samples.whens() if isinstance(samples, Series) else [s.when for s in samples]


def _temps(samples) -> List[float]:
	return samples.temps() if isinstance(samples, Series) else [s.temperature for s in samples]


def _hums(samples) -> List[float]:
	return samples.hums() if isinstance(samples, Series) else [s.humidity for s in samples]


def _mvs(samples) -> List[Optional[int]]:
	return samples.mvs() if isinstance(samples, Series) else [s.batteryMv for s in samples]


class ListData:
	"""A sensor whose readings are in a list: what the statistics ask of a sensor (the stored ones, see
	store.StoredSensor, offer the same without keeping every reading in memory)."""

	def __init__(self, samples: Sequence[Sample]):
		self._samples = samples

	@property
	def first(self) -> Optional[float]:
		return self._samples[0].when if len(self._samples) else None

	def recent(self):
		return self._samples

	def between(self, start: Optional[float], end: Optional[float]):
		return _between(self._samples, start, end)

	def batteryUpTo(self, end: float):
		return self._samples[:bisect_left(self._samples, end, key=_when)]


# Weights ------------------------------------------------------------------------------------

_MIN_DIFFS = 10  # fewer differences than this do not tell the usual spacing


def spacingOf(samples: Sequence[Sample], fallback: float = DEFAULT_SPACING) -> float:
	"""The usual time between two readings (median of the differences).

	With only a few readings, for example in a period in which the sensor was nearly always out of range, the
	spacing is not guessed from them: the fallback (the usual spacing of the whole sensor) is used."""
	whens = _whens(samples)
	diffs = [b - a for a, b in zip(whens, whens[1:]) if b > a]
	return statistics.median(diffs) if len(diffs) >= _MIN_DIFFS else fallback


def weightsOf(samples: Sequence[Sample], spacing: float) -> List[float]:
	"""For each reading the seconds that it stands for: until the next reading, at most GAP_FACTOR spacings."""
	if not samples:
		return []
	cap = spacing * GAP_FACTOR
	whens = _whens(samples)
	weights = [min(max(b - a, 0.0), cap) for a, b in zip(whens, whens[1:])]
	weights.append(spacing)
	return weights


def _mean(values: Sequence[Optional[float]], weights: Sequence[float]) -> Optional[float]:
	pairs = [(v, w) for v, w in zip(values, weights) if v is not None]
	total = sum(w for v, w in pairs)
	return sum(v * w for v, w in pairs) / total if total > 0 else None


def _share(flags: Sequence[bool], weights: Sequence[float]) -> Optional[float]:
	total = sum(weights)
	return sum(w for f, w in zip(flags, weights) if f) / total if total > 0 else None


def temperatureMean(samples: Sequence[Sample]) -> Optional[float]:
	if not samples:
		return None
	return _mean(_temps(samples), weightsOf(samples, spacingOf(samples)))


# Battery ------------------------------------------------------------------------------------

def batteryEstimate(samples: Sequence[Sample]) -> Tuple[Optional[int], Optional[float], Optional[float]]:
	"""(level now, points lost per day, days left) from a straight line through the levels since the last
	replacement of the battery. The last two are None while there is too little to tell."""
	points = [(s.when, s.batteryPct) for s in samples if s.batteryPct is not None]
	if not points:
		return None, None, None
	level = points[-1][1]
	segment, low = 0, points[0][1]
	for index, (when, percent) in enumerate(points):
		if percent >= low + BATTERY_REPLACED_RISE:
			segment, low = index, percent
		elif percent < low:
			low = percent
	points = points[segment:]
	# The percent often stays at 100 for months: the line starts where it was last at the highest level, or the
	# long plateau would make the battery look much better than it is.
	peak = max(p for t, p in points)
	points = points[max(index for index, (t, p) in enumerate(points) if p == peak):]
	span = points[-1][0] - points[0][0]
	levels = [p for t, p in points]
	if span < BATTERY_MIN_DAYS * DAY or max(levels) - min(levels) < BATTERY_MIN_DROP:
		return level, None, None
	days = [(t - points[0][0]) / DAY for t, p in points]
	meanDay, meanLevel = sum(days) / len(days), sum(levels) / len(levels)
	variance = sum((d - meanDay) ** 2 for d in days)
	if variance <= 0:
		return level, None, None
	slope = sum((d - meanDay) * (p - meanLevel) for d, p in zip(days, levels)) / variance
	if slope >= 0:
		return level, None, None
	return level, -slope, level / -slope


# Summary of one sensor ----------------------------------------------------------------------

class Summary(NamedTuple):
	count: int = 0
	lastAt: Optional[float] = None
	coverage: Optional[float] = None
	tLast: Optional[float] = None
	tMin: Optional[float] = None
	tMinAt: Optional[float] = None
	tMax: Optional[float] = None
	tMaxAt: Optional[float] = None
	tAvg: Optional[float] = None
	tMedian: Optional[float] = None
	hLast: Optional[float] = None
	hMin: Optional[float] = None
	hMax: Optional[float] = None
	hAvg: Optional[float] = None
	dewAvg: Optional[float] = None
	dewMax: Optional[float] = None
	ahAvg: Optional[float] = None
	dailyRange: Optional[float] = None
	trend: Optional[float] = None
	humComfort: Optional[float] = None
	humHigh: Optional[float] = None
	gapCount: int = 0
	longestGap: Optional[float] = None
	battery: Optional[int] = None
	batteryMv: Optional[int] = None
	drain: Optional[float] = None
	daysLeft: Optional[float] = None
	outside: Optional[float] = None


def summarize(
	samples: Sequence[Sample],
	start: float,
	end: float,
	firstEver: Optional[float] = None,
	previous: Sequence[Sample] = (),
	batterySamples: Optional[Sequence[Sample]] = None,
	fallbackSpacing: float = DEFAULT_SPACING,
	limits: Optional[Limits] = None,
) -> Summary:
	"""The statistics of the samples of one sensor in [start, end), sorted by time.

	firstEver: when the sensor was first stored (the time before that is not missing data).
	previous: the samples of the period of the same length before, for the trend.
	batterySamples: all the samples of the sensor up to the end, for the battery estimate.
	limits: the limits of the alerts of the sensor, for the share of time outside them.
	"""
	if not samples:
		return Summary()
	spacing = spacingOf(samples, fallbackSpacing)
	weights = weightsOf(samples, spacing)
	cap = spacing * GAP_FACTOR
	whens = _whens(samples)
	temps = _temps(samples)
	hums = _hums(samples)
	dews = [dewPoint(t, h) for t, h in zip(temps, hums)]
	validDews = [d for d in dews if d is not None]
	tMin, tMax = min(temps), max(temps)
	byDay: Dict[date, List[float]] = {}
	for when, t in zip(whens, temps):
		bounds = byDay.setdefault(datetime.fromtimestamp(when).date(), [t, t, 0])
		bounds[0] = min(bounds[0], t)
		bounds[1] = max(bounds[1], t)
		bounds[2] += 1
	# The first and the last day of a period are usually partial: their range would be too small.
	ranges = [hi - lo for lo, hi, count in byDay.values() if count >= 0.5 * DAY / spacing]
	gaps = [b - a for a, b in zip(whens, whens[1:]) if b - a > cap]
	effectiveStart = max(start, firstEver) if firstEver is not None else start
	length = end - effectiveStart
	coverage = min(1.0, sum(weights) / length) if length > 0 else None
	previousMean = temperatureMean(previous)
	tAvg = _mean(temps, weights)
	battery, drain, daysLeft = batteryEstimate(samples if batterySamples is None else batterySamples)
	voltages = [value for value in _mvs(samples) if value is not None]
	return Summary(
		count=len(samples),
		lastAt=whens[-1],
		coverage=coverage,
		tLast=temps[-1],
		tMin=tMin,
		tMinAt=whens[temps.index(tMin)],
		tMax=tMax,
		tMaxAt=whens[temps.index(tMax)],
		tAvg=tAvg,
		tMedian=statistics.median(temps),
		hLast=hums[-1],
		hMin=min(hums),
		hMax=max(hums),
		hAvg=_mean(hums, weights),
		dewAvg=_mean(dews, weights),
		dewMax=max(validDews) if validDews else None,
		ahAvg=_mean([absoluteHumidity(t, h) for t, h in zip(temps, hums)], weights),
		dailyRange=sum(ranges) / len(ranges) if ranges else None,
		trend=tAvg - previousMean if tAvg is not None and previousMean is not None else None,
		humComfort=_share([COMFORT_LOW <= h <= COMFORT_HIGH for h in hums], weights),
		humHigh=_share([h > HIGH_HUMIDITY for h in hums], weights),
		outside=_share([isOutside(t, h, limits) for t, h in zip(temps, hums)], weights)
		if limits is not None and limits.active()
		else None,
		gapCount=len(gaps),
		longestGap=max(gaps) if gaps else None,
		battery=battery,
		batteryMv=voltages[-1] if voltages else None,
		drain=drain,
		daysLeft=daysLeft,
	)


# Days, months and hours of the day ----------------------------------------------------------

class PeriodRow(NamedTuple):
	label: str
	count: int
	tMin: float
	tAvg: Optional[float]
	tMax: float
	hMin: float
	hAvg: Optional[float]
	hMax: float
	coverage: Optional[float]


def _bucketKey(when: float, mode: str):
	moment = datetime.fromtimestamp(when)
	if mode == "hour":
		return moment.hour
	if mode == "month":
		return (moment.year, moment.month)
	return (moment.year, moment.month, moment.day)


def _bucketLabel(key, mode: str) -> str:
	if mode == "hour":
		return "%02d:00" % key
	if mode == "month":
		return "%04d-%02d" % key
	return "%04d-%02d-%02d" % key


def _bucketBounds(key, mode: str) -> Tuple[float, float]:
	if mode == "month":
		first = date(key[0], key[1], 1)
		following = date(key[0] + (key[1] == 12), key[1] % 12 + 1, 1)
		return dayStart(first), dayStart(following)
	day = date(*key)
	return dayStart(day), dayStart(day + timedelta(days=1))


def periodRows(
	samples: Sequence[Sample],
	mode: str,
	start: float,
	end: float,
	firstEver: Optional[float] = None,
	fallbackSpacing: float = DEFAULT_SPACING,
) -> List[PeriodRow]:
	"""One row per day, month or hour of the day for the samples of one sensor (sorted by time).

	The days and months come newest first, the hours of the day from 00:00. The values of an hour are those of
	all the days together, so the row says when it is usually warm."""
	if not samples:
		return []
	weights = weightsOf(samples, spacingOf(samples, fallbackSpacing))
	buckets: Dict[object, list] = {}
	for when, t, h, w in zip(_whens(samples), _temps(samples), _hums(samples), weights):
		b = buckets.setdefault(_bucketKey(when, mode), [0, 0.0, 0.0, 0.0, t, t, h, h])
		b[0] += 1
		b[1] += t * w
		b[2] += h * w
		b[3] += w
		b[4] = min(b[4], t)
		b[5] = max(b[5], t)
		b[6] = min(b[6], h)
		b[7] = max(b[7], h)
	rows = []
	for key in sorted(buckets, reverse=(mode != "hour")):
		count, sumT, sumH, sumW, tMin, tMax, hMin, hMax = buckets[key]
		coverage = None
		if mode != "hour":
			bucketStart, bucketEnd = _bucketBounds(key, mode)
			lower = max(bucketStart, start, firstEver if firstEver is not None else start)
			length = min(bucketEnd, end) - lower
			coverage = min(1.0, sumW / length) if length > 0 else None
		rows.append(PeriodRow(
			_bucketLabel(key, mode), count, tMin, sumT / sumW if sumW > 0 else None, tMax,
			hMin, sumH / sumW if sumW > 0 else None, hMax, coverage,
		))
	return rows


def gapRows(samples: Sequence[Sample], spacing: float, others: Sequence[object]) -> List[Tuple[float, float, int, int]]:
	"""The gaps of one sensor, newest first: (last reading before, heard again at, other sensors silent in it, other
	sensors that existed then). Listed are pauses longer than GAP_FACTOR usual spacings and than LISTED_GAP_SECONDS:
	short losses of reception, and records of the memory 5 or 10 minutes apart, would fill the list. The others
	are sensors as the statistics get them (first, between)."""
	whens = _whens(samples)
	cap = max(spacingOf(samples, spacing) * GAP_FACTOR, LISTED_GAP_SECONDS)
	rows = []
	for a, b in zip(whens, whens[1:]):
		if b - a <= cap:
			continue
		total = silent = 0
		for other in others:
			first = other.first
			if first is None or first > a:
				continue
			total += 1
			if not len(other.between(a + 0.001, b)):
				silent += 1
		rows.append((a, b, silent, total))
	rows.reverse()
	return rows


def _alsoText(silent: int, total: int) -> str:
	if not total:
		return ""
	if silent == total:
		# Translators: In the list of gaps: no other sensor was heard in the gap either (the computer was off or the
		# radio was blocked).
		return _("All other sensors were silent too")
	if not silent:
		# Translators: In the list of gaps: the other sensors were heard in the gap (a problem of this sensor).
		return _("This sensor only")
	# Translators: In the list of gaps. {silent} and {total} are numbers of sensors.
	return _("{silent} of {total} other sensors were silent").format(silent=silent, total=total)


# Columns ------------------------------------------------------------------------------------
# A column is (id, header, width). The cells of a row come in the order of the columns of its list.

SUMMARY_REQUIRED = ("sensor",)
READING_REQUIRED = ("sensor", "time")
# Columns that are not shown until the user chooses them.
SUMMARY_HIDDEN = (
	"tminat", "tmaxat", "tmedian", "dewavg", "dewmax", "ah", "dailyrange", "humcomfort", "humhigh",
	"gaps", "longestgap", "drain", "daysleft",
)
READING_HIDDEN = ()


def summaryColumns():
	return (
		# Translators: Column headers of the summary list of the statistics window.
		("sensor", _("Sensor"), 150),
		# Translators: Column header of the summary list of the statistics window.
		("count", _("Readings"), 80),
		# Translators: Column header of the summary list of the statistics window.
		("coverage", _("Coverage"), 90),
		# Translators: Column header of the summary list of the statistics window.
		("tlast", _("Temperature now"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("tmin", _("Temperature lowest"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("tminat", _("Lowest at"), 140),
		# Translators: Column header of the summary list of the statistics window.
		("tmax", _("Temperature highest"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("tmaxat", _("Highest at"), 140),
		# Translators: Column header of the summary list of the statistics window.
		("tavg", _("Temperature average"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("tmedian", _("Temperature median"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("dailyrange", _("Daily range"), 100),
		# Translators: Column header of the summary list of the statistics window.
		("trend", _("Trend"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("hlast", _("Humidity now"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("hmin", _("Humidity lowest"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("hmax", _("Humidity highest"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("havg", _("Humidity average"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("humcomfort", _("Humidity 30 to 50"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("humhigh", _("Humidity above 70"), 120),
		# Translators: Column header of the summary list of the statistics window: the share of the time in which a
		# value was beyond a limit of the alerts.
		("outside", _("Time outside limits"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("dewavg", _("Dew point average"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("dewmax", _("Dew point highest"), 120),
		# Translators: Column header of the summary list of the statistics window.
		("ah", _("Absolute humidity average"), 150),
		# Translators: Column header of the summary list of the statistics window.
		("gaps", _("Gaps"), 70),
		# Translators: Column header of the summary list of the statistics window.
		("longestgap", _("Longest gap"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("battery", _("Battery"), 80),
		# Translators: Column header of the summary list of the statistics window.
		("voltage", _("Battery voltage"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("drain", _("Battery use"), 100),
		# Translators: Column header of the summary list of the statistics window.
		("daysleft", _("Battery left (est.)"), 130),
		# Translators: Column header of the summary list of the statistics window.
		("lastheard", _("Last reading"), 140),
	)


def readingColumns():
	return (
		# Translators: Column headers of the list of readings in the statistics window.
		("sensor", _("Sensor"), 150),
		# Translators: Column header of the list of readings in the statistics window.
		("time", _("Time"), 160),
		# Translators: Column header of the list of readings in the statistics window.
		("temperature", _("Temperature"), 110),
		# Translators: Column header of the list of readings in the statistics window.
		("humidity", _("Humidity"), 90),
		# Translators: Column header of the list of readings in the statistics window.
		("dew", _("Dew point"), 100),
		# Translators: Column header of the list of readings in the statistics window.
		("battery", _("Battery"), 80),
		# Translators: Column header of the list of readings in the statistics window.
		("mv", _("Millivolts"), 90),
	)


def periodColumns(mode: str):
	labels = {
		# Translators: Column header of the list of days in the statistics window.
		"day": _("Day"),
		# Translators: Column header of the list of months in the statistics window.
		"month": _("Month"),
		# Translators: Column header of the list of hours of the day in the statistics window.
		"hour": _("Hour of the day"),
	}
	return (
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("sensor", _("Sensor"), 150),
		("label", labels.get(mode, ""), 120),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("count", _("Readings"), 80),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("tmin", _("Temperature lowest"), 130),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("tavg", _("Temperature average"), 130),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("tmax", _("Temperature highest"), 130),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("hmin", _("Humidity lowest"), 110),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("havg", _("Humidity average"), 110),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("hmax", _("Humidity highest"), 110),
		# Translators: Column header of the list of days, months or hours of the day in the statistics window.
		("coverage", _("Coverage"), 90),
	)


def gapColumns():
	return (
		# Translators: Column header of the list of gaps in the statistics window.
		("sensor", _("Sensor"), 150),
		# Translators: Column header of the list of gaps: when the sensor was last heard before the gap.
		("from", _("Last reading before"), 150),
		# Translators: Column header of the list of gaps: when the sensor was heard again.
		("to", _("Heard again at"), 150),
		# Translators: Column header of the list of gaps: how long it was not heard.
		("length", _("Length"), 110),
		# Translators: Column header of the list of gaps: whether the other sensors were silent too.
		("also", _("Other sensors"), 190),
	)


def gapDetailHeaders():
	return (
		# Translators: Extra column header of the exports of the gaps.
		_("Address"),
		# Translators: Extra column header of the exports of the gaps.
		_("Last reading before (ISO 8601)"),
		# Translators: Extra column header of the exports of the gaps.
		_("Heard again at (ISO 8601)"),
		# Translators: Extra column header of the exports of the gaps.
		_("Length (s)"),
		# Translators: Extra column header of the exports of the gaps: how many of the other sensors had no readings.
		_("Other sensors silent (number)"),
		# Translators: Extra column header of the exports of the gaps: how many other sensors there were then.
		_("Other sensors (number)"),
	)


def detailColumns(view: str):
	if view == "gaps":
		return gapColumns()
	return readingColumns() if view == "readings" else periodColumns(view)


def summaryDetailHeaders():
	# Translators: Extra column headers of the exports with detailed values. Temperatures are in degrees Celsius.
	return (
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Address"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Readings (number)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Coverage (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature now (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature lowest (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Lowest at (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature highest (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Highest at (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature average (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Temperature median (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Daily range (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Trend (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity now (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity lowest (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity highest (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Humidity average (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Time with humidity 30 to 50 (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Time with humidity above 70 (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Time outside the limits (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Dew point average (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Dew point highest (C)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Absolute humidity average (g/m3)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Gaps (number)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Longest gap (s)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery voltage (mV)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery use (points/day)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery left (days)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Last reading (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Period start (ISO 8601)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Period end (ISO 8601)"),
	)


def readingDetailHeaders():
	# Translators: Extra column headers of the exports of the readings with detailed values.
	return (
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Address"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Time (ISO 8601)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Temperature (C)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Humidity (%)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Dew point (C)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Absolute humidity (g/m3)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Battery (%)"),
		# Translators: Extra column header of the exports of the readings with detailed values. C is degrees Celsius.
		_("Battery (mV)"),
	)


def periodDetailHeaders():
	# Translators: Extra column headers of the exports of days, months and hours with detailed values.
	return (
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Address"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Temperature lowest (C)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Temperature average (C)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Temperature highest (C)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Humidity lowest (%)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Humidity average (%)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Humidity highest (%)"),
		# Translators: Extra column header of the exports of days, months or hours with detailed values. C is degrees Celsius.
		_("Coverage (%)"),
	)


# Tables -------------------------------------------------------------------------------------

class ListTable:
	"""Rows that were calculated: the cells to show, the exact values for the exports, the sensor of each row."""

	def __init__(self, rows, details, devices, detailHeaders):
		self._rows = rows
		self._details = details
		self._devices = devices
		self.detailHeaders = tuple(detailHeaders)

	def __len__(self) -> int:
		return len(self._rows)

	def cells(self, index: int) -> tuple:
		return self._rows[index]

	def detail(self, index: int) -> tuple:
		return self._details[index]

	def device(self, index: int) -> str:
		return self._devices[index]


def _mergeOrder(parts: Sequence[Sequence[Sample]]):
	"""For the rows of several sorted parts together in time order: (the part of each row, its place in the part)."""
	partOf, place = array("H"), array("I")
	if len(parts) == 1:
		partOf.extend(repeat(0, len(parts[0])))
		place.extend(range(len(parts[0])))
	else:
		streams = [zip(_whens(part), repeat(number), range(len(part))) for number, part in enumerate(parts)]
		for when, number, position in heapq.merge(*streams):
			partOf.append(number)
			place.append(position)
	return partOf, place


class ReadingsTable:
	"""The readings as rows. The cells are made when they are asked for: there can be a hundred thousand."""

	def __init__(self, parts: Sequence[Sequence[Sample]], names: Dict[str, str], fmt: Fmt, newestFirst: bool = True):
		"""parts: the readings of each sensor in the period, each sorted by time. The rows of all of them come
		together in time order; only two numbers are kept for each row: the part and the place in it."""
		self._parts = parts
		self._partOf, self._place = _mergeOrder(parts)
		self._names = names
		self._fmt = fmt
		self._newestFirst = newestFirst
		self.detailHeaders = readingDetailHeaders()

	def __len__(self) -> int:
		return len(self._partOf)

	def _sample(self, index: int) -> Sample:
		row = len(self._partOf) - 1 - index if self._newestFirst else index
		return self._parts[self._partOf[row]][self._place[row]]

	def cells(self, index: int) -> tuple:
		s = self._sample(index)
		fmt = self._fmt
		return (
			self._names.get(s.device, s.device),
			_clockSeconds(s.when),
			fmt.temp(s.temperature),
			fmt.hum(s.humidity),
			fmt.temp(dewPoint(s.temperature, s.humidity)),
			"" if s.batteryPct is None else "%d%%" % s.batteryPct,
			"" if s.batteryMv is None else str(s.batteryMv),
		)

	def detail(self, index: int) -> tuple:
		s = self._sample(index)
		return (
			s.device,
			_iso(s.when),
			_round(s.temperature),
			_round(s.humidity),
			_round(dewPoint(s.temperature, s.humidity)),
			_round(absoluteHumidity(s.temperature, s.humidity)),
			s.batteryPct,
			s.batteryMv,
		)

	def device(self, index: int) -> str:
		return self._sample(index).device


def _summaryCells(label: str, s: Summary, fmt: Fmt) -> tuple:
	if s.trend is None:
		trend = ""
	elif abs(s.trend) < STABLE_RANGE:
		# Translators: Trend of the temperature: the average is about the same as in the period before.
		trend = _("stable")
	elif s.trend > 0:
		# Translators: Trend of the temperature, for example "1.2 warmer" than in the period before.
		trend = _("{value} warmer").format(value=fmt.delta(s.trend))
	else:
		# Translators: Trend of the temperature, for example "1.2 cooler" than in the period before.
		trend = _("{value} cooler").format(value=fmt.delta(-s.trend))
	values = {
		"sensor": label,
		"count": str(s.count),
		"coverage": _percent(s.coverage),
		"tlast": fmt.temp(s.tLast),
		"tmin": fmt.temp(s.tMin),
		"tminat": _clock(s.tMinAt),
		"tmax": fmt.temp(s.tMax),
		"tmaxat": _clock(s.tMaxAt),
		"tavg": fmt.temp(s.tAvg),
		"tmedian": fmt.temp(s.tMedian),
		"dailyrange": fmt.delta(s.dailyRange),
		"trend": trend,
		"hlast": fmt.hum(s.hLast),
		"hmin": fmt.hum(s.hMin),
		"hmax": fmt.hum(s.hMax),
		"havg": fmt.hum(s.hAvg),
		"humcomfort": _percent(s.humComfort),
		"humhigh": _percent(s.humHigh),
		"outside": _percent(s.outside),
		"dewavg": fmt.temp(s.dewAvg),
		"dewmax": fmt.temp(s.dewMax),
		"ah": "" if s.ahAvg is None else "%.1f" % s.ahAvg,
		"gaps": str(s.gapCount) if s.count else "",
		"longestgap": formatDuration(s.longestGap),
		"battery": "" if s.battery is None else "%d%%" % s.battery,
		"voltage": "" if s.batteryMv is None else "%d mV" % s.batteryMv,
		# Translators: Battery points lost per day, for example "0.4%/day".
		"drain": "" if s.drain is None else _("{rate}%/day").format(rate="%.1f" % s.drain),
		"daysleft": "" if s.daysLeft is None else formatDuration(s.daysLeft * DAY),
		"lastheard": _clock(s.lastAt),
	}
	return tuple(values[column[0]] for column in summaryColumns())


def _summaryDetail(address: str, s: Summary, start: float, end: float) -> tuple:
	return (
		address,
		s.count,
		_percentValue(s.coverage),
		_round(s.tLast),
		_round(s.tMin),
		_iso(s.tMinAt),
		_round(s.tMax),
		_iso(s.tMaxAt),
		_round(s.tAvg),
		_round(s.tMedian),
		_round(s.dailyRange),
		_round(s.trend),
		_round(s.hLast),
		_round(s.hMin),
		_round(s.hMax),
		_round(s.hAvg),
		_percentValue(s.humComfort),
		_percentValue(s.humHigh),
		_percentValue(s.outside),
		_round(s.dewAvg),
		_round(s.dewMax),
		_round(s.ahAvg),
		s.gapCount,
		None if s.longestGap is None else int(round(s.longestGap)),
		s.battery,
		s.batteryMv,
		_round(s.drain),
		_round(s.daysLeft, 1),
		_iso(s.lastAt),
		_iso(start),
		_iso(end),
	)


def _periodCells(label: str, row: PeriodRow, fmt: Fmt) -> tuple:
	return (
		label, row.label, str(row.count), fmt.temp(row.tMin), fmt.temp(row.tAvg), fmt.temp(row.tMax),
		fmt.hum(row.hMin), fmt.hum(row.hAvg), fmt.hum(row.hMax), _percent(row.coverage),
	)


def _periodDetail(address: str, row: PeriodRow) -> tuple:
	return (
		address, _round(row.tMin), _round(row.tAvg), _round(row.tMax), _round(row.hMin), _round(row.hAvg),
		_round(row.hMax), _percentValue(row.coverage),
	)


# Everything the window shows ----------------------------------------------------------------

class Result(NamedTuple):
	summary: ListTable
	detail: object  # ListTable or ReadingsTable
	total: int  # readings of the chosen sensors in the period
	entries: List[Tuple[str, str]]  # (address, name) of every sensor: the followed ones, then those only in the data
	start: float
	end: float


def compute(
	samples: Sequence[Sample],
	devices: Sequence[Tuple[str, str]],
	selected: Optional[str],
	period: str,
	custom: Optional[Tuple[float, float]],
	view: str,
	fmt: Fmt,
	newestFirst: bool,
	now: float,
	limits: Optional[Dict[str, Limits]] = None,
) -> Result:
	"""Both tables of the statistics window.

	samples: the stored sensors (ReadingStore.sensors(): address -> StoredSensor), or every stored reading as a
	list sorted by time. devices: (address, name) of the followed sensors, in order.
	selected: the address of the only sensor to show, or None for all of them.
	limits: the limits of the alerts of each sensor (by address), for the share of time outside them."""
	if hasattr(samples, "items"):
		data = dict(samples)
	else:
		groups: Dict[str, List[Sample]] = {}
		for s in samples:
			groups.setdefault(s.device, []).append(s)
		data = {address: ListData(group) for address, group in groups.items()}
	followed = [(address.upper(), name) for address, name in devices]
	known = {address for address, name in followed}
	entries = followed + [(address, address) for address in sorted(data) if address not in known]
	names = dict(entries)
	chosen = [entry for entry in entries if selected is None or entry[0] == selected.upper()]
	firstTime = min((d.first for d in data.values() if d.first is not None), default=None)
	start, end = periodRange(period, now, custom, firstTime)
	previous = previousRange(period, start, end)
	summaryRows, summaryDetails, summaryDevices = [], [], []
	perDevice = []
	total = 0
	for address, name in chosen:
		sensor = data.get(address)
		if sensor is None:
			sensor = ListData([])
		first, spacing = sensor.first, spacingOf(sensor.recent())
		inRange = sensor.between(start, end)
		summary = summarize(
			inRange,
			start,
			end,
			first,
			sensor.between(*previous) if previous else (),
			sensor.batteryUpTo(end),
			spacing,
			limits.get(address) if limits else None,
		)
		total += summary.count
		perDevice.append((address, name, inRange, first, spacing))
		summaryRows.append(_summaryCells(name, summary, fmt))
		summaryDetails.append(_summaryDetail(address, summary, start, end))
		summaryDevices.append(address)
	summaryTable = ListTable(summaryRows, summaryDetails, summaryDevices, summaryDetailHeaders())
	if view == "readings":
		detail = ReadingsTable([item[2] for item in perDevice], names, fmt, newestFirst)
	elif view == "gaps":
		rows, details, devicesOfRows = [], [], []
		for address, name, inRange, first, spacing in perDevice:
			others = [data[a] for a, n in followed if a != address and a in data]
			for start, stop, silent, total in gapRows(inRange, spacing, others):
				rows.append((name, _clock(start), _clock(stop), formatDuration(stop - start), _alsoText(silent, total)))
				details.append((address, _iso(start), _iso(stop), int(round(stop - start)), silent, total))
				devicesOfRows.append(address)
		detail = ListTable(rows, details, devicesOfRows, gapDetailHeaders())
	else:
		rows, details, devicesOfRows = [], [], []
		for address, name, inRange, first, spacing in perDevice:
			for row in periodRows(inRange, view, start, end, first, spacing):
				rows.append(_periodCells(name, row, fmt))
				details.append(_periodDetail(address, row))
				devicesOfRows.append(address)
		detail = ListTable(rows, details, devicesOfRows, periodDetailHeaders())
	return Result(summaryTable, detail, total, entries, start, end)
