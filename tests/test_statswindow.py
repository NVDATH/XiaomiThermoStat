"""The statistics window, driven against the stub GUI modules of stubs.py."""
import csv
import io
import json
import threading
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

import stubs  # noqa: E402
from stubs import CLIP, CONF, CONF_DEFAULTS, MESSAGES, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder, stats, statswindow  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import Record  # noqa: E402

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


@pytest.fixture
def plugin(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS)
	UI.clear()
	CLIP.clear()
	MESSAGES.clear()
	stubs.LOG.clear()
	return XiaomiThermoStat.GlobalPlugin()


def fill(plugin, count=60, devices=((A1, "Kitchen"), (A2, "Hall"))):
	plugin.setDevices([Device(a, n) for a, n in devices])
	start = datetime.now().astimezone() - timedelta(minutes=10 * count)
	for i in range(count):
		for k, (address, name) in enumerate(devices):
			reading = decoder.Reading(20.0 + k * 5 + (i % 5), 50.0 + i % 10, 90, None)
			plugin.store.append(Record(start + timedelta(minutes=10 * i), address, reading))


def joinThreads():
	for thread in threading.enumerate():
		if thread is not threading.current_thread() and thread.name.startswith("Thread"):
			thread.join(3)


class FakeList:
	def __init__(self, columns, selected=(), focus=0):
		self.columns = columns
		self.visibleIndexes = list(range(len(columns)))
		self.table = None
		self.selected = list(selected)
		self.focus = focus
		self.shown = []
		self.focused = False

	def setTable(self, table):
		self.table = table
		self.shown.append(len(table))

	def focusedRow(self):
		return self.focus if self.table is not None and len(self.table) else -1

	def selectedIndexes(self):
		return self.selected

	def setVisible(self, ids):
		self.visibleIndexes = [i for i, c in enumerate(self.columns) if c[0] in ids]

	def visibleIds(self):
		return [self.columns[i][0] for i in self.visibleIndexes]

	def SetFocus(self):
		self.focused = True


class FakeChoice:
	def __init__(self):
		self.items, self.selection = [], 0

	def Clear(self):
		self.items = []

	def Append(self, text):
		self.items.append(text)

	def SetSelection(self, index):
		self.selection = index


def window(plugin, view="readings"):
	d = statswindow.StatisticsDialog.__new__(statswindow.StatisticsDialog)
	d._plugin, d._closed, d._token, d._firstLoad = plugin, False, 1, False
	d._selected, d._entries, d._sensorAddresses = None, [], [None]
	d._custom, d._customTexts = None, None
	d._exportScope, d._exportDetailed, d._exportNotes = "sensor", True, True
	d._newestFirst, d._period, d._view = True, "7d", view
	d.summaryList = FakeList(stats.summaryColumns())
	d.detailList = FakeList(stats.detailColumns(view))
	d.sensorChoice = FakeChoice()
	d._summaryTable = d._detailTable = None
	return d


def load(d, plugin, selected=None, period="7d", view="readings"):
	devices = [(x.address, x.name or x.address) for x in plugin.devices]
	result = stats.compute(plugin.store.samples(), devices, selected, period, None, view, stats.Fmt(), True, time.time())
	d._onLoaded(d._token, result)
	return result


def test_worker_calculates_in_a_thread_and_the_window_shows_the_result(plugin):
	fill(plugin)
	d = window(plugin)
	d._firstLoad = True
	d._startLoad()  # the stub runs completions at once; the thread is real
	joinThreads()
	assert d.summaryList.shown == [2] and d.detailList.shown == [120]
	assert d.sensorChoice.items == ["All sensors", "Kitchen", "Hall"] and d.summaryList.focused
	assert d._firstLoad is False and UI == []


def test_old_results_and_a_closed_window_are_ignored(plugin):
	fill(plugin)
	d = window(plugin)
	result = stats.compute(plugin.store.samples(), [(A1, "K")], None, "7d", None, "readings", stats.Fmt(), True, 2e9)
	d._onLoaded(d._token - 1, result)
	assert d.summaryList.shown == []
	d._closed = True
	d._onLoaded(d._token, result)
	assert d.summaryList.shown == []
	d._closed = False
	d._onLoaded(d._token, None)
	assert UI == ["The readings could not be read"]


def test_announcements_after_a_load(plugin):
	fill(plugin)
	d = window(plugin)
	load(d, plugin)
	assert UI == ["120 readings"]
	UI.clear()
	load(d, plugin, period="24h", selected=A2)
	assert UI == ["60 readings"] and d.sensorChoice.items == ["All sensors", "Kitchen", "Hall"]
	UI.clear()
	empty = stats.compute([], [(A1, "K")], None, "24h", None, "readings", stats.Fmt(), True, time.time())
	d._onLoaded(d._token, empty)
	assert UI == ["No readings in this period"]


def test_keys(plugin):
	fill(plugin)
	d = window(plugin)
	load(d, plugin)
	calls = []
	d._copyCurrent = lambda lst, whole: calls.append(("copy", whole))
	d._popupExportMenu = lambda lst, scope: calls.append(("export", scope))
	d._startLoad = lambda: calls.append("reload")
	d._renameSensor = lambda lst: calls.append("rename")
	skipped = []

	def key(code, ctrl=False, shift=False, alt=False):
		evt = SimpleNamespace(
			GetEventObject=lambda: d.summaryList, GetKeyCode=lambda: code, ControlDown=lambda: ctrl,
			ShiftDown=lambda: shift, AltDown=lambda: alt, HasAnyModifiers=lambda: ctrl or shift or alt,
			Skip=lambda: skipped.append(code))
		d._onKeyDown(evt)

	key(ord("C"), ctrl=True)
	key(ord("C"), ctrl=True, shift=True)
	key(ord("E"), ctrl=True)
	key(ord("E"), ctrl=True, shift=True)
	key(344)
	key(341)
	key(344, ctrl=True)
	key(ord("X"))
	assert calls == [("copy", False), ("copy", True), ("export", "sensor"), ("export", "all"), "reload", "rename"]
	assert skipped == [344, ord("X")]


def test_copy_row_and_sensor_summary(plugin):
	fill(plugin)
	d = window(plugin)
	load(d, plugin)
	d.summaryList.visibleIndexes = [0, 1]
	d._copyCurrent(d.summaryList, False)
	assert CLIP[-1] == "Sensor: Kitchen; Readings: 60" and UI[-1] == "Row copied"
	d.detailList.focus = 3
	d._copyCurrent(d.detailList, True)  # the summary of the sensor of the current reading, every column
	assert CLIP[-1].startswith("Sensor: ") and "Temperature average" in CLIP[-1]
	assert UI[-1] == "Sensor summary copied"
	d.detailList.selected = [0, 1]
	d._copyCurrent(d.detailList, False)
	assert CLIP[-1].count("\n") == 1


def test_export_scopes_and_detail(plugin):
	fill(plugin)
	d = window(plugin)
	load(d, plugin)
	d.detailList.focus = 0
	d._exportScope, d._exportDetailed = "sensor", False
	title, headers, rows, name, kind = d._exportTable(d.detailList)
	assert (title, name, kind) == ("Readings", "readings", "readings") and len(rows) == 60
	assert headers == ["Sensor", "Time", "Temperature", "Humidity", "Dew point", "Battery", "Millivolts"]
	assert {r[0] for r in rows} == {rows[0][0]}
	d._exportScope = "all"
	assert len(d._exportTable(d.detailList)[2]) == 120
	d._exportScope = "selected"
	d.detailList.selected = [0, 5, 7]
	assert len(d._exportTable(d.detailList)[2]) == 3
	d._exportDetailed = True
	headers, rows = d._exportTable(d.detailList)[1:3]
	assert headers[-8] == "Address" and len(rows[0]) == len(headers)
	d._exportScope = "sensor"
	summary = d._exportTable(d.summaryList)
	assert summary[0] == "Summary per sensor" and summary[4] == "summary" and len(summary[2]) == 1


def test_export_to_the_clipboard_in_each_format(plugin):
	fill(plugin)
	d = window(plugin)
	load(d, plugin)
	d._exportScope, d._exportDetailed = "all", True
	d._export(d.summaryList, "csv", "csv", False)
	rows = list(csv.reader(io.StringIO(CLIP[-1])))
	assert rows[0][0] == "Sensor" and rows[1][0] == "Kitchen" and ["Notes"] in rows and ["Ideas for analysis"] in rows
	assert UI[-1] == "Copied 2 rows"
	d._exportNotes = False
	d._export(d.summaryList, "json", "json", False)
	data = json.loads(CLIP[-1])
	assert [r["Address"] for r in data["rows"]] == [A1, A2] and "Notes" not in data
	d._export(d.detailList, "html", "html", False)
	assert CLIP[-1].startswith("<!DOCTYPE html>") and "XiaomiThermoStat statistics" in CLIP[-1]


def test_nothing_to_export_and_too_many_rows(plugin, monkeypatch):
	fill(plugin)
	d = window(plugin)
	load(d, plugin)
	d._exportScope = "selected"
	d.detailList.selected = []
	d._export(d.detailList, "csv", "csv", False)
	assert UI[-1] == "Nothing to export"
	monkeypatch.setattr(statswindow, "_MAX_CLIPBOARD_ROWS", 10)
	d._exportScope = "all"
	n = len(CLIP)
	d._export(d.detailList, "csv", "csv", False)
	assert UI[-1].startswith("120 rows are too many") and len(CLIP) == n


def test_save_to_a_file(plugin, tmp_path):
	d = window(plugin)
	path = tmp_path / "out.csv"
	assert d._writeFile(str(path), "csv", "a,b\r\n")
	assert path.read_bytes().startswith(b"\xef\xbb\xbf")  # the byte order mark for Excel
	assert not d._writeFile(str(tmp_path / "no" / "x.txt"), "text", "x") and UI[-1] == "Could not save the file"


def test_rename_a_followed_sensor(plugin, monkeypatch):
	fill(plugin)
	d = window(plugin)
	load(d, plugin)

	class Entry:
		def __init__(self, *a, **k):
			pass

		def __enter__(self):
			return self

		def __exit__(self, *a):
			return False

		def ShowModal(self):
			return 5100

		def GetValue(self):
			return "  Study "

	monkeypatch.setattr(statswindow.wx, "TextEntryDialog", Entry, raising=False)
	started = []
	d._startLoad = lambda: started.append(1)
	d._renameSensor(d.summaryList)
	assert plugin.devices[0] == Device(A1, "Study") and started and UI[-1] == "Renamed to Study"
	d.summaryList.focus = 1
	d._renameSensor(d.summaryList)
	assert plugin.devices[1].name == "Study"
	# a sensor that is only in the readings cannot be renamed
	plugin.setDevices([Device(A1, "Study")])
	d._detailTable = stats.compute(plugin.store.samples(), [(A1, "S")], A2, "7d", None, "readings", stats.Fmt(), True, time.time()).detail
	d.detailList.table = d._detailTable
	d.detailList.focus = 0
	d._renameSensor(d.detailList)
	assert UI[-1] == "Only the sensors that are followed can be renamed"


def test_choosing_the_order_and_the_export_options_updates_the_settings(plugin):
	d = window(plugin)
	d._startLoad = lambda: None
	d._setNewestFirst(False)
	assert d._newestFirst is False and CONF["conf"]["XiaomiThermoStat"]["statsNewestFirst"] is False
	d._setExportOption("statsExportNotes", "_exportNotes")
	assert d._exportNotes is False and CONF["conf"]["XiaomiThermoStat"]["statsExportNotes"] is False


def test_visible_columns_default_and_saved(plugin):
	columns = stats.summaryColumns()
	default = statswindow._visibleIds("statsSummaryColumns", columns, stats.SUMMARY_HIDDEN)
	assert "sensor" in default and "tminat" not in default and "tavg" in default
	CONF["conf"]["XiaomiThermoStat"]["statsSummaryColumns"] = "sensor,havg,bogus,havg,tavg"
	assert statswindow._visibleIds("statsSummaryColumns", columns, ()) == ["sensor", "havg", "tavg"]


def test_list_cells_come_from_the_table_through_the_visible_columns():
	cells = {}

	class Table:
		def __len__(self):
			return 3

		def cells(self, index):
			cells[index] = cells.get(index, 0) + 1
			return ("a%d" % index, "b%d" % index, "c%d" % index)

	lst = statswindow._StatsListCtrl.__new__(statswindow._StatsListCtrl)
	lst.table, lst._cached, lst.visibleIndexes = Table(), (None, ()), [2, 0]
	assert [lst.OnGetItemText(1, c) for c in (0, 1)] == ["c1", "a1"]
	assert cells == {1: 1}  # the cells of a row are asked for once, not for every column
	assert lst.OnGetItemText(9, 0) == "" and lst.OnGetItemText(0, 5) == ""
	lst.table = None
	assert lst.OnGetItemText(0, 0) == ""


class FakeListCtrl(FakeList):
	"""Stands in for the real list class when the whole window is built against the stub widgets."""

	def __init__(self, parent, height):
		FakeList.__init__(self, [])

	def setColumns(self, columns, visibleIds):
		self.columns = columns
		self.visibleIndexes = list(range(len(columns)))

	def Bind(self, *args, **kwargs):
		pass


def test_the_script_and_the_window_open(plugin, monkeypatch):
	monkeypatch.setattr(statswindow, "_StatsListCtrl", FakeListCtrl)
	plugin.script_openStatistics(None)
	assert MESSAGES and MESSAGES[-1][0] == "No readings have been stored yet."
	fill(plugin, count=3)
	MESSAGES.clear()
	plugin.script_openStatistics(None)  # builds the window against the stub widgets and closes it again
	joinThreads()
	assert not MESSAGES and statswindow._dialog is None
	assert not any(level == "error" for level, text in stubs.LOG), stubs.LOG


def test_the_statistics_show_two_decimals_whatever_the_spoken_report_uses(plugin):
	fill(plugin)
	CONF["conf"]["XiaomiThermoStat"].update(temperatureDecimals=0, humidityDecimals=0)
	d = window(plugin)
	d._startLoad()
	joinThreads()
	ids = [c[0] for c in stats.summaryColumns()]
	cells = d.summaryList.table.cells(0)
	assert cells[ids.index("tlast")].count(".") == 1 and len(cells[ids.index("tlast")].split(".")[1]) == 2
	assert len(cells[ids.index("hlast")].split(".")[1]) == 2
	assert len(d.detailList.table.cells(0)[2].split(".")[1]) == 2
