"""Suggests offsets for sensors that stood side by side: each sensor is compared with the others.

The sensors have to be in the same place (three or more, so that the one that differs can be told from the others)
while the readings are made. At each moment the readings of all the sensors are compared with a reference: the median
of the sensors (robust: one sensor that is far off does not move it) or their average. The mean difference of a sensor
over the period is how much it reads above or below the others, and the change of its offset that would remove that is
the opposite of it.

This makes the sensors agree with each other. It does not tell which of them is right: for that a reference
thermometer or hygrometer is needed. A temperature that is too high or too low also changes the relative humidity, so
the temperature should be adjusted first and the humidity looked at again afterwards.

Pure Python apart from the translation hook: no NVDA, no wx and no BLE modules.
"""

import statistics
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import addonHandler

addonHandler.initTranslation()

MIN_SENSORS = 3
MIN_BUCKETS = 10  # comparisons (moments at which all the sensors have a reading)
# A change smaller than this is not worth making (the sensors are not more exact than that).
MIN_TEMP_CHANGE, MIN_HUM_CHANGE = 0.05, 0.3
# A period in which the temperature of the group changed more than this is a poor one: sensors that react at
# different speeds differ while it changes.
MAX_GROUP_RANGE = 3.0
REFERENCES = ("median", "average")


class SensorFit(NamedTuple):
	address: str
	count: int
	tempDiff: float  # how much it reads above the reference, degrees (mean)
	humDiff: float
	tempSpread: float  # standard deviation of the differences
	humSpread: float
	tempChange: float  # the change of the offset that is suggested: the opposite of the difference, or 0
	humChange: float


class Result(NamedTuple):
	fits: List[SensorFit]
	buckets: int
	bucketSeconds: float
	groupTempRange: float
	problem: str = ""  # "", "sensors" (fewer than MIN_SENSORS with readings) or "buckets" (too few comparisons)
	reference: str = "median"


def _arrays(data):
	if hasattr(data, "whens"):
		return list(data.whens()), list(data.temps()), list(data.hums())
	return [s.when for s in data], [s.temperature for s in data], [s.humidity for s in data]


def _spacing(whens: Sequence[float]) -> Optional[float]:
	diffs = [b - a for a, b in zip(whens[:300], whens[1:300]) if b > a]
	return statistics.median(diffs) if len(diffs) >= 5 else None


def _reference(values: Sequence[float], kind: str) -> float:
	return statistics.median(values) if kind == "median" else statistics.fmean(values)


def _change(difference: float, spread: float, count: int, minimum: float) -> float:
	"""The change of the offset to suggest: none when it is too small, or not clearly different from the noise."""
	if abs(difference) < minimum or abs(difference) < 2 * spread / max(count, 1) ** 0.5:
		return 0.0
	return round(-difference, 2)


def compare(series: Dict[str, object], reference: str = "median", bucketSeconds: Optional[float] = None) -> Result:
	"""series: address -> the readings of the sensor in the period (a store.Series, or a list of store.Sample)."""
	data = {}
	for address, readings in series.items():
		whens, temps, hums = _arrays(readings)
		if whens:
			data[address] = (whens, temps, hums)
	if len(data) < MIN_SENSORS:
		return Result([], 0, 60.0, 0.0, "sensors", reference)
	if bucketSeconds is None:
		spacings = [s for s in (_spacing(whens) for whens, t, h in data.values()) if s is not None]
		bucketSeconds = max(60.0, statistics.median(spacings)) if spacings else 60.0
	moments: Dict[int, Dict[str, tuple]] = {}
	for address, (whens, temps, hums) in data.items():
		for when, t, h in zip(whens, temps, hums):
			moments.setdefault(int(when // bucketSeconds), {}).setdefault(address, (t, h))
	complete = [row for row in moments.values() if len(row) == len(data)]
	if len(complete) < MIN_BUCKETS:
		return Result([], len(complete), bucketSeconds, 0.0, "buckets", reference)
	diffs = {address: ([], []) for address in data}
	groupTemps = []
	for row in complete:
		refT = _reference([v[0] for v in row.values()], reference)
		refH = _reference([v[1] for v in row.values()], reference)
		groupTemps.append(refT)
		for address, (t, h) in row.items():
			diffs[address][0].append(t - refT)
			diffs[address][1].append(h - refH)
	fits = []
	for address, (dt, dh) in diffs.items():
		meanT, meanH = statistics.fmean(dt), statistics.fmean(dh)
		spreadT = statistics.stdev(dt) if len(dt) > 1 else 0.0
		spreadH = statistics.stdev(dh) if len(dh) > 1 else 0.0
		fits.append(SensorFit(
			address, len(dt), round(meanT, 3), round(meanH, 3), round(spreadT, 3), round(spreadH, 3),
			_change(meanT, spreadT, len(dt), MIN_TEMP_CHANGE), _change(meanH, spreadH, len(dh), MIN_HUM_CHANGE),
		))
	return Result(fits, len(complete), bucketSeconds, round(max(groupTemps) - min(groupTemps), 2), "", reference)


def _period(hours: int) -> str:
	if hours % 24 == 0:
		days = hours // 24
		# Translators: A period of time in days, in the suggestion of an offset. {days} is a number.
		return ngettext("{days} day", "{days} days", days).format(days=days)
	# Translators: A period of time in hours, in the suggestion of an offset. {hours} is a number.
	return ngettext("{hours} hour", "{hours} hours", hours).format(hours=hours)


def suggest(result: Result, address: str, humidity: bool, current: float, hours: int) -> Tuple[str, Optional[float]]:
	"""The question to put to the person about the offset of one sensor, and the offset that would be set if the
	answer is yes (None: there is nothing to ask). humidity: the humidity offset, otherwise the temperature offset.
	current is the offset that the sensor has now, hours the period that was compared."""
	if result.problem == "sensors":
		# Translators: A message of the suggestion of an offset.
		return _(
			"At least three sensors with readings in this period are needed: with two it cannot be told which of "
			"them is the one that differs. Put the sensors side by side, let them read for some hours, then try again."
		), None
	if result.problem == "buckets":
		# Translators: A message of the suggestion of an offset. {count} and {minimum} are numbers.
		return _(
			"Only {count} moments were found at which all the sensors have a reading; at least {minimum} are needed. "
			"Let the sensors read side by side for longer, then try again."
		).format(count=result.buckets, minimum=MIN_BUCKETS), None
	fit = next((fit for fit in result.fits if fit.address == address), None)
	if fit is None:
		# Translators: A message of the suggestion of an offset.
		return _("This sensor has no readings in the period."), None
	# Translators: What the sensors are compared with in the suggestion of an offset (two choices).
	reference = _("median of the sensors") if result.reference == "median" else _("average of the sensors")
	difference, change = (fit.humDiff, fit.humChange) if humidity else (fit.tempDiff, fit.tempChange)
	# Translators: Part of the suggestion of an offset. {difference} is how much the sensor reads above (positive) or
	# below (negative) the others, with its unit (degrees or percent), {reference} what it is compared with, {count}
	# a number of comparisons and {period} the period, for example "1 day".
	text = _("In the last {period} this sensor read {difference} compared with the {reference} ({count} comparisons).").format(
		period=_period(hours), difference=_signed(difference, humidity), reference=reference, count=result.buckets)
	if result.groupTempRange > MAX_GROUP_RANGE:
		# Translators: Part of the suggestion of an offset. {range} is a number of degrees.
		text += " " + _(
			"The temperature changed by {range} degrees in that time: sensors that react at different speeds differ "
			"while it changes, so a quiet period gives a better suggestion."
		).format(range="%.1f" % result.groupTempRange)
	if not change:
		# Translators: Part of the suggestion of an offset: nothing to change.
		return text + " " + _("No change of the offset is worth making."), None
	new = round(current + change, 2)
	if humidity:
		# Translators: The question of the suggestion of the humidity offset. {now} and {new} are numbers (percent).
		question = _("Change the humidity offset from {now} to {new}? Adjust the temperature first: a temperature that is off also moves the humidity.")
	else:
		# Translators: The question of the suggestion of the temperature offset. {now} and {new} are numbers (degrees).
		question = _("Change the temperature offset from {now} to {new}?")
	return text + "\n\n" + question.format(now="%+.2f" % current, new="%+.2f" % new), new


def _signed(value: float, humidity: bool) -> str:
	if humidity:
		# Translators: A difference of humidity, for example "+0.67 percent".
		return _("{value} percent").format(value="%+.2f" % value)
	# Translators: A difference of temperature, for example "+0.09 degrees".
	return _("{value} degrees").format(value="%+.2f" % value)
