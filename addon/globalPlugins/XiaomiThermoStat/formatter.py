"""Builds the spoken report from a template.

Pure Python: no NVDA imports, so everything here can be tested anywhere. A template is plain
text with variables such as $temp and $hum; unknown variables are left as they are. With several
sensors every per-sensor variable also exists with the sensor's two-digit position: $temp01 is
the temperature of the first sensor, $temp02 of the second. Without a number it is the first one.
"""

import re
from string import Template
from typing import Dict, List, Optional

from .store import Record

PER_DEVICE = ("device", "temp", "hum", "when", "time", "date", "battery", "mv")
_NUMBERABLE = re.compile(r"\$(%s)\b" % "|".join(PER_DEVICE))


def formatNumber(value: float, decimals: int) -> str:
	text = "%.*f" % (decimals, value)
	if float(text) == 0:
		text = text.lstrip("-")  # never speak "minus zero"
	return text


def buildValues(
	record: Optional[Record],
	deviceName: str,
	ageText: str,
	fahrenheit: bool,
	temperatureDecimals: int,
	humidityDecimals: int,
) -> Dict[str, str]:
	"""The template variables of one sensor. Values that are not known are empty."""
	values = {"device": deviceName, "when": ageText, "unit": "F" if fahrenheit else "C"}
	if record is None:
		values.update(temp="", hum="", time="", date="", battery="", mv="")
		return values
	reading = record.reading
	temperature = reading.temperature * 9 / 5 + 32 if fahrenheit else reading.temperature
	values.update(
		temp=formatNumber(temperature, temperatureDecimals),
		hum=formatNumber(reading.humidity, humidityDecimals),
		time=record.when.strftime("%H:%M"),
		date=record.when.strftime("%Y-%m-%d"),
		battery="" if reading.batteryPct is None else str(reading.batteryPct),
		mv="" if reading.batteryMv is None else str(reading.batteryMv),
	)
	return values


def mergeValues(perDevice: List[Dict[str, str]]) -> Dict[str, str]:
	"""One dictionary for all sensors: numbered variables for each, plain ones for the first."""
	merged: Dict[str, str] = {}
	if perDevice:
		merged["unit"] = perDevice[0]["unit"]
	for number, values in enumerate(perDevice, 1):
		for name in PER_DEVICE:
			merged["%s%02d" % (name, number)] = values[name]
			if number == 1:
				merged[name] = values[name]
	return merged


def suffixVariables(text: str, number: int) -> str:
	"""Turns $temp into $temp01 (and so on) for the sensor at the given position."""
	return _NUMBERABLE.sub(lambda match: match.group(0) + "%02d" % number, text)


def render(template: str, values: Dict[str, str]) -> str:
	return Template(template).safe_substitute(values).strip()


def encodeTemplate(text: str) -> str:
	"""A template as one line for the configuration file: a new line becomes \\n."""
	text = text.replace("\r\n", "\n").replace("\r", "\n")
	return text.replace("\\", "\\\\").replace("\n", "\\n")


def decodeTemplate(text: str) -> str:
	return re.sub(r"\\(.)", lambda match: "\n" if match.group(1) == "n" else match.group(1), text)
