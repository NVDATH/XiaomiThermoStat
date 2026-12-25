import csv
import io
import json

from XiaomiThermoStat import exporter

HEADERS = ["Sensor", "Temperature"]
ROWS = [("Kitchen", 22.5), ("Hall | 2", None)]
SECTIONS = [("Notes", ["first", "second"])]


def test_text_and_markdown():
	text = exporter.formatExport("text", "Title", HEADERS, ROWS, SECTIONS)
	assert text.splitlines()[:3] == ["Title", "Sensor: Kitchen; Temperature: 22.5", "Sensor: Hall | 2"]
	assert "Notes:" in text and "- first" in text
	md = exporter.formatExport("markdown", "Title", HEADERS, ROWS, SECTIONS)
	assert "| Hall \\| 2 |  |" in md and "## Notes" in md and "- second" in md


def test_csv_tsv_and_json():
	rows = list(csv.reader(io.StringIO(exporter.formatExport("csv", "T", HEADERS, ROWS, SECTIONS))))
	assert rows[0] == HEADERS and rows[1] == ["Kitchen", "22.5"] and ["Notes"] in rows
	tsv = exporter.formatExport("tsv", "T", HEADERS, [("a\tb", 1)])
	assert tsv.split("\r\n")[1] == "a b\t1"
	data = json.loads(exporter.formatExport("json", "T", HEADERS, ROWS, SECTIONS))
	assert data["rows"][0] == {"Sensor": "Kitchen", "Temperature": 22.5} and data["rows"][1]["Temperature"] is None
	assert data["Notes"] == ["first", "second"] and data["title"] == "T"


def test_html_escapes():
	page = exporter.formatExport("html", "T <x>", ["A&B"], [("<b>",)], SECTIONS, "Page")
	assert "<th scope=\"col\">A&amp;B</th>" in page and "<td>&lt;b&gt;</td>" in page and "T &lt;x&gt;" in page
	assert "<li>first</li>" in page and "<title>Page</title>" in page


def test_notes_and_ideas_exist_for_every_kind():
	for kind in ("summary", "readings", "periods"):
		sections = exporter.exportSections(kind)
		assert [len(lines) > 0 for heading, lines in sections] == [True, True]
	assert len(exporter.valueNotes("summary")) > len(exporter.valueNotes("readings"))
	assert [f[0] for f in exporter.exportFormats()] == ["text", "markdown", "csv", "tsv", "json", "html"]
