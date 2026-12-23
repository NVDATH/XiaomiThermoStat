"""Formats the rows of a statistics list for export: text, Markdown, CSV, TSV, JSON and HTML.

Only the standard library is used. The values can be numbers or None (an empty cell): JSON keeps the numbers.
After the table come notes: how the values were calculated, and ideas for analysing them, which are written for
people and AI assistants that the exported table is given to.
"""

import csv
import html
import io
import json
from datetime import datetime
from typing import List, Optional, Sequence, Tuple

import addonHandler

from . import stats

addonHandler.initTranslation()

# A list of sections: (heading, lines).
Sections = Sequence[Tuple[str, Sequence[str]]]


def exportFormats():
	return (
		# Translators: Items of the Export menu of the statistics window, file formats: the letter after & is
		# the shortcut key. The last value is the extension of the file.
		("text", _("&Plain text"), "txt"),
		# Translators: Item of the Export menu: the Markdown table format. The letter after & is the shortcut key.
		("markdown", _("&Markdown table"), "md"),
		# Translators: Item of the Export menu: the CSV format. The letter after & is the shortcut key.
		("csv", _("&CSV"), "csv"),
		# Translators: Item of the Export menu: tab-separated values. The letter after & is the shortcut key.
		("tsv", _("&Tab-separated values (for spreadsheets)"), "tsv"),
		# Translators: Item of the Export menu: the JSON format. The letter after & is the shortcut key.
		("json", _("&JSON"), "json"),
		# Translators: Item of the Export menu: the HTML table format. The letter after & is the shortcut key.
		("html", _("&HTML table"), "html"),
	)


def valueNotes(kind: str) -> List[str]:
	"""How the values were calculated. kind: summary, readings or periods."""
	notes = [
		# Translators: Note at the end of an export of the statistics.
		_("Times are the local time of this computer. A reading is stored for each sensor every few minutes."),
		# Translators: Note at the end of an export. Temperatures in the detailed columns are in Celsius.
		_("The columns with detailed values always use degrees Celsius, percent and ISO 8601 times."),
	]
	if kind != "readings":
		notes += [
			# Translators: Note at the end of an export. {factor} is a number.
			_(
				"Averages are weighted by time: a reading counts until the next one, but for at most {factor} times "
				"the usual spacing between readings, so periods without data are not counted."
			).format(factor=stats.GAP_FACTOR),
			# Translators: Note at the end of an export. {factor} is a number.
			_(
				"Coverage is the share of the period in which readings exist. A gap is a pause between two readings "
				"longer than {factor} times the usual spacing, for example while the computer was off or the sensor "
				"was out of range."
			).format(factor=stats.GAP_FACTOR),
		]
	if kind == "summary":
		notes += [
			# Translators: Note at the end of an export of the summary.
			_("The trend compares the average temperature with the period of the same length right before it."),
			# Translators: Note at the end of an export of the summary.
			_(
				"Lowest and highest are those of the stored readings, so a short peak between two readings is not seen."
			),
			# Translators: Note at the end of an export of the summary.
			_(
				"Dew point and absolute humidity are calculated from temperature and relative humidity "
				"(Magnus formula). The daily range is the average of highest minus lowest temperature of each day, "
				"leaving out days with fewer than half of their readings (usually the first and the last day)."
			),
			# Translators: Note at the end of an export. The numbers are percentages of relative humidity.
			_("The shares of time are the time with relative humidity from 30 to 50 percent, and above 70 percent."),
			# Translators: Note at the end of an export of the summary.
			_(
				"The time outside the limits is the share of the period in which the temperature or the humidity was "
				"above a high limit or below a low limit of the alerts of the sensor. It is empty for a sensor that has "
				"no limit. The limits are those that are set now, also for earlier readings."
			),
			# Translators: Note at the end of an export. {rise}, {days} and {points} are numbers.
			_(
				"The battery estimate is a straight line through the battery percent since the last battery "
				"replacement (a rise of {rise} points or more), starting where the level was last at its highest "
				"because the percent often stays at 100 for months. It needs at least {days} days and a fall of "
				"{points} points, so it is empty for a long time after a new battery. The percent is a coarse value "
				"that the sensor calculates from the voltage."
			).format(rise=stats.BATTERY_REPLACED_RISE, days=int(stats.BATTERY_MIN_DAYS), points=stats.BATTERY_MIN_DROP),
		]
	if kind == "periods":
		notes.append(
			# Translators: Note at the end of an export of days, months or hours of the day.
			_(
				"For the hours of the day, every row holds the values of all the days of the period together, so "
				"it shows when it is usually warm or humid."
			)
		)
	# Translators: Note at the end of an export. Accuracy of the sensor.
	notes.append(_("The accuracy of the sensor is limited, so differences and trends are more reliable than single values."))
	return notes


def analysisIdeas() -> List[str]:
	"""Things that can be calculated from the exported readings, for people and AI assistants."""
	return [
		# Translators: Idea for analysing the exported data.
		_(
			"Dew point and absolute humidity: check whether a cold wall, window or the back of a cupboard can get "
			"wet (its temperature is below the dew point). The sensor measures the air, not the surface."
		),
		# Translators: Idea for analysing the exported data. This is not medical advice.
		_(
			"Mould and dust mites: count the hours with relative humidity above 80 percent over weeks, and the "
			"daily mean humidity (below 50 percent limits dust mites). The share of time with humidity from 30 to "
			"50 percent is a simple weekly score. These are indicators of a trend, not a diagnosis."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Air conditioning: minutes below about 23 to 24 degrees while someone is in the room show overcooling. "
			"Compare weeks with the set point changed by one degree, and use the hours of the day to see when it runs."
		),
		# Translators: Idea for analysing the exported data. T is temperature, tau a time constant.
		_(
			"Cooling time of a room: after the air conditioner has been off for several hours at night, fit "
			"T(t) = Tout + (T0 - Tout) * exp(-t / tau) with the outdoor temperature. The time constant tau compares "
			"rooms, or the room before and after insulation or window film."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Activities: a quick rise of absolute humidity (better than relative humidity) with a slow fall suggests "
			"a shower or cooking, and a quick change toward the outdoor values an open window. The speed of the fall "
			"gives a rough air change rate."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Heat comfort: wet-bulb temperature, Humidex or Heat Index can be calculated from temperature and "
			"humidity. They describe conditions in the shade only."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Equipment rooms and dry cabinets: hours outside the recommended range (for example 18 to 27 degrees for "
			"IT equipment, about 40 to 50 percent humidity for cameras and lenses), and how fast the humidity "
			"returns after the door was opened."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Data quality first: look for gaps, flat lines (a stuck sensor) and impossible values. Humidity "
			"sensors drift, and a salt test (saturated sodium chloride gives about 75 percent at 25 degrees) can "
			"check one."
		),
		# Translators: Idea for analysing the exported data.
		_(
			"Unusual days: compare each day with the same hours of the days before, group days by their 24 hour "
			"profile, or look for a change point after something changed in the room."
		),
		# Translators: Idea for analysing the exported data, for the person who gives the table to an AI assistant.
		_(
			"When this table is given to an AI assistant, also say where the sensor is, the time zone, and what "
			"changed in the room or in the use of the air conditioner."
		),
	]


def exportSections(kind: str) -> List[Tuple[str, List[str]]]:
	return [
		# Translators: Heading of the notes at the end of an export of the statistics.
		(_("Notes"), valueNotes(kind)),
		# Translators: Heading of the ideas at the end of an export of the statistics.
		(_("Ideas for analysis"), analysisIdeas()),
	]


def _cell(value) -> str:
	return "" if value is None else str(value)


def formatExport(
	fmt: str,
	title: str,
	headers: Sequence[str],
	rows: Sequence[Sequence],
	sections: Optional[Sections] = None,
	pageTitle: str = "XiaomiThermoStat",
) -> str:
	"""The rows in one of the export formats. The sections, if any, come at the end."""
	sections = sections or []
	if fmt == "json":
		data = {
			"title": title,
			"exported": datetime.now().isoformat(timespec="seconds"),
			"rows": [dict(zip(headers, row)) for row in rows],
		}
		for heading, lines in sections:
			data[heading] = list(lines)
		return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
	cells = [[_cell(value) for value in row] for row in rows]
	if fmt == "csv":
		buffer = io.StringIO()
		writer = csv.writer(buffer, lineterminator="\r\n")
		writer.writerow(headers)
		writer.writerows(cells)
		for heading, lines in sections:
			writer.writerow([])
			writer.writerow([heading])
			writer.writerows([[line] for line in lines])
		return buffer.getvalue()
	if fmt == "tsv":

		def clean(cell):
			return cell.replace("\t", " ").replace("\r", " ").replace("\n", " ")

		table = [list(headers), *cells]
		for heading, lines in sections:
			table += [[], [heading], *[[line] for line in lines]]
		return "".join("\t".join(clean(cell) for cell in row) + "\r\n" for row in table)
	if fmt == "markdown":

		def escape(cell):
			return cell.replace("|", "\\|").replace("\n", " ")

		out = [
			"# " + title,
			"",
			"| " + " | ".join(escape(h) for h in headers) + " |",
			"| " + " | ".join("---" for h in headers) + " |",
		]
		out += ["| " + " | ".join(escape(cell) for cell in row) + " |" for row in cells]
		for heading, lines in sections:
			out += ["", "## " + heading, "", *["- " + line for line in lines]]
		return "\n".join(out) + "\n"
	if fmt == "html":
		escape = html.escape
		head = "".join('<th scope="col">%s</th>' % escape(h) for h in headers)
		body = "".join(
			"<tr>" + "".join("<td>%s</td>" % escape(cell) for cell in row) + "</tr>\n" for row in cells
		)
		extra = "".join(
			"<h2>%s</h2>\n<ul>\n%s</ul>\n" % (escape(heading), "".join("<li>%s</li>\n" % escape(line) for line in lines))
			for heading, lines in sections
		)
		# Translators: Line below the title of the HTML report of the statistics, with the date and time.
		exported = escape(_("Exported {date}").format(date=datetime.now().strftime("%Y-%m-%d %H:%M")))
		return (
			'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
			"<title>%s</title></head>\n<body>\n<h1>%s</h1>\n<p>%s</p>\n<h2>%s</h2>\n"
			'<table border="1">\n<thead><tr>%s</tr></thead>\n<tbody>\n%s</tbody>\n</table>\n%s</body></html>\n'
		) % (escape(pageTitle), escape(pageTitle), exported, escape(title), head, body, extra)
	# Plain text: one line of "Header: value" pairs for each row.
	out = [title]
	for row in cells:
		out.append("; ".join("%s: %s" % (h, v) for h, v in zip(headers, row) if v))
	for heading, lines in sections:
		out += ["", heading + ":", *["- " + line for line in lines]]
	return "\n".join(out) + "\n"
