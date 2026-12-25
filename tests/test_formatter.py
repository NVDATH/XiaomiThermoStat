from datetime import datetime, timedelta, timezone

from XiaomiThermoStat import formatter
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import Record

TZ = timezone(timedelta(hours=7))
RECORD = Record(datetime(2026, 12, 13, 9, 5, 0, tzinfo=TZ), "AA:BB", Reading(22.5, 50.55, 95, 3083))


def values(record=RECORD, name="Kitchen", **kwargs):
	args = dict(ageText="just now", fahrenheit=False, temperatureDecimals=1, humidityDecimals=0)
	args.update(kwargs)
	return formatter.buildValues(record, name, **args)


def test_format_number():
	assert formatter.formatNumber(22.5, 1) == "22.5"
	assert formatter.formatNumber(22.5, 0) == "22"
	assert formatter.formatNumber(50.55, 2) == "50.55"
	assert formatter.formatNumber(-0.04, 1) == "0.0"
	assert formatter.formatNumber(-1.25, 2) == "-1.25"


def test_build_values_celsius_and_fahrenheit():
	v = values()
	assert (v["device"], v["temp"], v["unit"], v["hum"], v["when"]) == ("Kitchen", "22.5", "C", "51", "just now")
	assert (v["time"], v["date"], v["battery"], v["mv"]) == ("09:05", "2026-12-13", "95", "3083")
	f = values(fahrenheit=True, temperatureDecimals=2)
	assert (f["temp"], f["unit"]) == ("72.50", "F")


def test_missing_battery_and_missing_record():
	v = values(Record(RECORD.when, "X", Reading(20.0, 40.0)))
	assert v["battery"] == "" and v["mv"] == ""
	none = values(None, "Hall", ageText="no reading yet")
	assert none["device"] == "Hall" and none["temp"] == "" and none["when"] == "no reading yet" and none["unit"] == "C"


def test_merge_gives_numbered_variables_and_plain_ones_for_the_first_sensor():
	merged = formatter.mergeValues([values(name="Kitchen"), values(None, "Hall", ageText="x")])
	assert merged["device"] == "Kitchen" and merged["device01"] == "Kitchen" and merged["device02"] == "Hall"
	assert merged["temp"] == merged["temp01"] == "22.5" and merged["temp02"] == "" and merged["unit"] == "C"
	assert formatter.mergeValues([]) == {}


def test_suffix_variables():
	line = "$device: temperature $temp degrees $unit, humidity $hum%, $when"
	assert formatter.suffixVariables(line, 2) == "$device02: temperature $temp02 degrees $unit, humidity $hum02%, $when02"
	assert formatter.suffixVariables("$mv $date $time $battery $other", 10) == "$mv10 $date10 $time10 $battery10 $other"


def test_render_replaces_known_variables_and_keeps_unknown_ones():
	assert formatter.render("t: $temp$unit\nh $hum%\n$when", formatter.mergeValues([values()])) == "t: 22.5C\nh 51%\njust now"
	assert formatter.render("$temp and $nothing and $", values()) == "22.5 and $nothing and $"
	assert formatter.render("  $hum  ", values()) == "51"


def test_template_encoding_roundtrip():
	text = "temperature: $temp\nhumidity $hum%\n$when\\n"
	encoded = formatter.encodeTemplate(text)
	assert "\n" not in encoded and encoded.startswith("temperature: $temp\\nhumidity")
	assert formatter.decodeTemplate(encoded) == text
	assert formatter.encodeTemplate("a\r\nb") == "a\\nb"
	assert formatter.decodeTemplate("a\\nb\\\\c") == "a\nb\\c"
	assert formatter.decodeTemplate("") == ""
