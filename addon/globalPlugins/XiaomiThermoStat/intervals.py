"""The time between two stored readings: a number and a unit (seconds, minutes, hours).

Pure Python apart from the translation hook. The interval is kept in seconds everywhere else.
"""

import addonHandler

addonHandler.initTranslation()

# A sensor measures about every 10 seconds, so a shorter interval would only store the same reading again, and
# the file would grow without telling anything new.
MIN_SECONDS = 10
# The largest number the field accepts. There is no limit of the interval itself.
MAX_VALUE = 999999
_UNIT_SECONDS = (1, 60, 3600)


def unitNames():
	return (
		# Translators: A unit of time in the choice of the storage interval.
		_("seconds"),
		# Translators: A unit of time in the choice of the storage interval.
		_("minutes"),
		# Translators: A unit of time in the choice of the storage interval.
		_("hours"),
	)


def split(seconds: int):
	"""(number, index of the unit) that show an interval: the largest unit that divides it exactly."""
	seconds = max(int(seconds), 1)
	for index in (2, 1):
		if seconds % _UNIT_SECONDS[index] == 0:
			return seconds // _UNIT_SECONDS[index], index
	return seconds, 0


def join(number: int, unitIndex: int) -> int:
	"""The interval in seconds, never shorter than MIN_SECONDS."""
	return max(MIN_SECONDS, int(number) * _UNIT_SECONDS[unitIndex])


def minimumNumber(unitIndex: int) -> int:
	"""The smallest number that the field accepts for a unit."""
	return MIN_SECONDS if unitIndex == 0 else 1


def describe(seconds: int) -> str:
	number, unitIndex = split(seconds)
	if unitIndex == 2:
		# Translators: An interval in hours. {count} is a number.
		return ngettext("{count} hour", "{count} hours", number).format(count=number)
	if unitIndex == 1:
		# Translators: An interval in minutes. {count} is a number.
		return ngettext("{count} minute", "{count} minutes", number).format(count=number)
	# Translators: An interval in seconds. {count} is a number.
	return ngettext("{count} second", "{count} seconds", number).format(count=number)
