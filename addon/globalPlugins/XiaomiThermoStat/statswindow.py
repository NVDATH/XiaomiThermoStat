"""The statistics window: a summary for each sensor, and a list of the readings, days, hours or months.

Both lists are virtual lists. The numbers are calculated in a background thread (stats.compute); the window
only shows the tables that come back. The columns of the summary and of the readings can be chosen.
"""

import functools
import os
import tempfile
import threading
import time
from datetime import date, timedelta

import addonHandler
import api
import config
import gui
import ui
import wx
from logHandler import log

from . import exporter, stats
from .dialogs import ColumnsDialog, CustomRangeDialog

addonHandler.initTranslation()

_SECTION = "XiaomiThermoStat"
# Only one calculation at a time; a request that was replaced meanwhile is dropped before it starts.
_loadLock = threading.Lock()
_dialog = None
# More rows than this are not copied to the clipboard: they are saved to a file.
_MAX_CLIPBOARD_ROWS = 20000


def _periodChoices():
	return (
		# Translators: Choices of the period in the statistics window.
		("24h", _("Last 24 hours")),
		# Translators: Choice of the period in the statistics window.
		("7d", _("Last 7 days")),
		# Translators: Choice of the period in the statistics window.
		("30d", _("Last 30 days")),
		# Translators: Choice of the period in the statistics window.
		("month", _("This month")),
		# Translators: Choice of the period in the statistics window.
		("year", _("This year")),
		# Translators: Choice of the period in the statistics window.
		("all", _("All data")),
		# Translators: Choice of the period: opens a dialog in which the first and the last day are written.
		("custom", _("Custom period...")),
	)


def _viewChoices():
	return (
		# Translators: Choices of what the second list of the statistics window shows.
		("readings", _("Readings")),
		# Translators: Choice of what the second list shows: the days.
		("day", _("Days")),
		# Translators: Choice of what the second list shows: the hours of the day.
		("hour", _("Hours of the day")),
		# Translators: Choice of what the second list shows: the months.
		("month", _("Months")),
		# Translators: Choice of what the second list shows: the pauses in the readings of each sensor.
		("gaps", _("Gaps")),
	)


def _ignoreDeleted(method):
	"""A completion that arrives after the window was closed does nothing (the widgets are gone)."""

	@functools.wraps(method)
	def wrapper(self, *args, **kwargs):
		if self._closed:
			return None
		try:
			return method(self, *args, **kwargs)
		except RuntimeError as e:
			if "deleted" not in str(e):
				raise
			return None

	return wrapper


def _visibleIds(configKey, columns, hidden):
	"""The ids of the columns to show, in order: the saved choice, or every column that is not hidden at first."""
	saved = [part for part in config.conf[_SECTION][configKey].split(",") if part]
	ids = [column[0] for column in columns]
	if not saved:
		return [columnId for columnId in ids if columnId not in hidden]
	chosen = []
	for columnId in saved:
		if columnId in ids and columnId not in chosen:
			chosen.append(columnId)
	return chosen


def _rowText(headers, values):
	"""A row as "Header: value" pairs. Empty values are left out."""
	return "; ".join("%s: %s" % (header, value) for header, value in zip(headers, values) if value)


class _StatsListCtrl(wx.ListCtrl):
	"""A virtual list: the text of a cell is asked for only when the cell is drawn. Several rows can be selected."""

	def __init__(self, parent, height):
		super().__init__(parent, style=wx.LC_REPORT | wx.LC_VIRTUAL, size=(1000, height))
		self.columns = []  # (id, header, width) of every column; the cells of a row come in this order
		self.visibleIndexes = []  # positions in columns of the columns that are shown, in order
		self.table = None
		self._cached = (None, ())

	def setColumns(self, columns, visibleIds):
		"""Other columns: the rows are emptied, because their cells belong to the old columns."""
		self.table = None
		self._cached = (None, ())
		self.SetItemCount(0)
		self.columns = columns
		self.setVisible(visibleIds)

	def setVisible(self, ids):
		"""Show only the columns with these ids, in this order."""
		self.DeleteAllColumns()
		positions = {column[0]: index for index, column in enumerate(self.columns)}
		self.visibleIndexes = [positions[columnId] for columnId in ids if columnId in positions]
		for position, index in enumerate(self.visibleIndexes):
			columnId, header, width = self.columns[index]
			self.InsertColumn(position, header, width=width)
		self.Refresh()

	def visibleIds(self):
		return [self.columns[index][0] for index in self.visibleIndexes]

	def focusedRow(self):
		"""The index of the current row, or -1."""
		index = self.GetFocusedItem()
		return index if self.table is not None and 0 <= index < len(self.table) else -1

	def selectedIndexes(self):
		indexes = []
		index = self.GetFirstSelected()
		while index != -1:
			indexes.append(index)
			index = self.GetNextSelected(index)
		return indexes

	def setTable(self, table):
		"""Show a table. The focus stays on the same row number when there is one."""
		previous = max(self.GetFocusedItem(), 0)
		self.SetItemState(-1, 0, wx.LIST_STATE_SELECTED)
		self.table = table
		self._cached = (None, ())
		self.SetItemCount(len(table))
		self.Refresh()
		if not len(table):
			return
		index = min(previous, len(table) - 1)
		self.Focus(index)
		self.SetItemState(index, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED)
		self.EnsureVisible(index)

	def OnGetItemText(self, item, column):
		table = self.table
		if table is None or not 0 <= item < len(table) or column >= len(self.visibleIndexes):
			return ""
		if self._cached[0] != item:
			self._cached = (item, table.cells(item))
		return self._cached[1][self.visibleIndexes[column]]


class StatisticsDialog(wx.Dialog):
	"""The summary of each sensor and the list of readings, days, hours of the day or months."""

	def __init__(self, parent, plugin):
		# Translators: Title of the statistics window.
		super().__init__(parent, title=_("XiaomiThermoStat statistics"))
		section = config.conf[_SECTION]
		self._plugin = plugin
		self._closed = False
		self._token = 0
		self._firstLoad = True
		self._selected = None  # the address of the only sensor shown, or None for all of them
		self._entries = []
		self._sensorAddresses = [None]
		self._custom = None  # (start, end) of the custom period
		self._customTexts = None
		self._summaryTable = None
		self._detailTable = None
		self._exportScope = "sensor"
		self._exportDetailed = section["statsExportDetailed"]
		self._exportNotes = section["statsExportNotes"]
		self._newestFirst = section["statsNewestFirst"]
		periods = [item[0] for item in _periodChoices()]
		self._period = section["statsPeriod"] if section["statsPeriod"] in periods[:-1] else "7d"
		views = [item[0] for item in _viewChoices()]
		self._view = section["statsView"] if section["statsView"] in views else "readings"
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		top = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: Label of the choice of the sensor in the statistics window.
		top.Add(wx.StaticText(self, label=_("&Sensor:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 8)
		# Translators: The first choice of the sensors: the statistics of all of them.
		self.sensorChoice = wx.Choice(self, choices=[_("All sensors")] + self._sensorLabels())
		self.sensorChoice.SetSelection(0)
		top.Add(self.sensorChoice, 0, wx.ALL, 8)
		# Translators: Label of the choice of the period in the statistics window.
		top.Add(wx.StaticText(self, label=_("&Period:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 8)
		self.periodChoice = wx.Choice(self, choices=[item[1] for item in _periodChoices()])
		self.periodChoice.SetSelection(periods.index(self._period))
		top.Add(self.periodChoice, 0, wx.ALL, 8)
		# Translators: Label of the choice of what the second list shows (readings, days, hours, months).
		top.Add(wx.StaticText(self, label=_("&View:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 8)
		self.viewChoice = wx.Choice(self, choices=[item[1] for item in _viewChoices()])
		self.viewChoice.SetSelection(views.index(self._view))
		top.Add(self.viewChoice, 0, wx.ALL, 8)
		mainSizer.Add(top, 0, wx.EXPAND)
		# The label of a list is created right before it, so that screen readers use it as the name of the list.
		# Translators: Label of the list with a summary line for each sensor.
		mainSizer.Add(wx.StaticText(self, label=_("S&ummary per sensor:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.summaryList = _StatsListCtrl(self, 120)
		self.summaryList.setColumns(
			stats.summaryColumns(), _visibleIds("statsSummaryColumns", stats.summaryColumns(), stats.SUMMARY_HIDDEN)
		)
		mainSizer.Add(self.summaryList, 1, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of the second list: the readings, days, hours of the day or months.
		mainSizer.Add(wx.StaticText(self, label=_("&Details:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.detailList = _StatsListCtrl(self, 260)
		self._setDetailColumns()
		mainSizer.Add(self.detailList, 1, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of the button that closes the statistics window.
		closeButton = wx.Button(self, wx.ID_CLOSE, label=_("&Close"))
		closeButton.SetDefault()
		closeButton.Bind(wx.EVT_BUTTON, lambda evt: self.EndModal(wx.ID_CLOSE))
		self.SetEscapeId(wx.ID_CLOSE)
		mainSizer.Add(closeButton, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.sensorChoice.Bind(wx.EVT_CHOICE, self._onSensorChoice)
		self.periodChoice.Bind(wx.EVT_CHOICE, self._onPeriodChoice)
		self.viewChoice.Bind(wx.EVT_CHOICE, self._onViewChoice)
		for statsList in (self.summaryList, self.detailList):
			statsList.Bind(wx.EVT_KEY_DOWN, self._onKeyDown)
			statsList.Bind(wx.EVT_CONTEXT_MENU, self._onContextMenu)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.sensorChoice.SetFocus()
		self._startLoad()

	# Choices ----------------------------------------------------------------------------

	def _sensorLabels(self):
		from . import deviceLabel

		return [deviceLabel(device, index) for index, device in enumerate(self._plugin.devices)]

	def _setDetailColumns(self):
		columns = stats.detailColumns(self._view)
		if self._view == "readings":
			visible = _visibleIds("statsReadingColumns", columns, stats.READING_HIDDEN)
		else:
			visible = [column[0] for column in columns]
		self.detailList.setColumns(columns, visible)

	def _syncSensors(self, entries):
		"""The choice of sensors: the followed ones, then those that are only in the stored readings."""
		if entries == self._entries:
			return
		self._entries = list(entries)
		self._sensorAddresses = [None] + [address for address, name in entries]
		self.sensorChoice.Clear()
		# Translators: The first choice of the sensors: the statistics of all of them.
		self.sensorChoice.Append(_("All sensors"))
		for address, name in entries:
			self.sensorChoice.Append(name)
		index = self._sensorAddresses.index(self._selected) if self._selected in self._sensorAddresses else 0
		if index == 0:
			self._selected = None
		self.sensorChoice.SetSelection(index)

	def _onSensorChoice(self, evt):
		index = self.sensorChoice.GetSelection()
		if 0 <= index < len(self._sensorAddresses):
			self._selected = self._sensorAddresses[index]
			self._startLoad()

	def _onPeriodChoice(self, evt):
		ids = [item[0] for item in _periodChoices()]
		chosen = ids[self.periodChoice.GetSelection()]
		if chosen == "custom":
			today = date.today()
			first, last = self._customTexts or ((today - timedelta(days=6)).isoformat(), today.isoformat())
			dialog = CustomRangeDialog(self, first, last)
			try:
				if dialog.ShowModal() != wx.ID_OK:
					self.periodChoice.SetSelection(ids.index(self._period))
					return
				texts = dialog.chosen()
			finally:
				dialog.Destroy()
			self._customTexts = texts
			self._custom = stats.customRange(stats.parseDate(texts[0]), stats.parseDate(texts[1]))
		else:
			config.conf[_SECTION]["statsPeriod"] = chosen
		self._period = chosen
		self._startLoad()

	def _onViewChoice(self, evt):
		self._view = _viewChoices()[self.viewChoice.GetSelection()][0]
		config.conf[_SECTION]["statsView"] = self._view
		self._setDetailColumns()
		self._detailTable = None
		self._startLoad()

	# Loading ----------------------------------------------------------------------------

	def _startLoad(self):
		"""Calculate the tables again, in a background thread."""
		from . import deviceLabel

		self._token += 1
		section = config.conf[_SECTION]
		devices = [(device.address, deviceLabel(device, index)) for index, device in enumerate(self._plugin.devices)]
		# The statistics show the values with the two decimals of the sensor, whatever the spoken report uses.
		fmt = stats.Fmt(section["temperatureUnit"] == "fahrenheit", 2, 2)
		limits = {device.address: self._plugin.limitsOf(device) for device in self._plugin.devices}
		request = (
			devices, self._selected, self._period, self._custom, self._view, fmt, self._newestFirst, time.time(),
			limits,
		)
		threading.Thread(target=self._worker, args=(self._token, request), daemon=True).start()

	def _worker(self, token, request):
		result = None
		with _loadLock:
			if token != self._token or self._closed:
				return
			try:
				result = stats.compute(self._plugin.store.sensors(), *request)
			except Exception:
				log.error("XiaomiThermoStat: could not calculate the statistics", exc_info=True)
		wx.CallAfter(self._onLoaded, token, result)

	@_ignoreDeleted
	def _onLoaded(self, token, result):
		if token != self._token:
			return
		if result is None:
			# Translators: Spoken when the statistics could not be calculated.
			ui.message(_("The readings could not be read"))
			return
		self._syncSensors(result.entries)
		self._summaryTable, self._detailTable = result.summary, result.detail
		self.summaryList.setTable(result.summary)
		self.detailList.setTable(result.detail)
		if self._firstLoad:
			self._firstLoad = False
			self.summaryList.SetFocus()
		elif result.total:
			# Translators: Spoken when the statistics were calculated. {count} is the number of readings.
			ui.message(ngettext("{count} reading", "{count} readings", result.total).format(count=result.total))
		else:
			# Translators: Spoken when there are no readings in the chosen period.
			ui.message(_("No readings in this period"))

	def _tableOf(self, statsList):
		return self._summaryTable if statsList is self.summaryList else self._detailTable

	# Keys and menus ---------------------------------------------------------------------

	def _onKeyDown(self, evt):
		statsList = evt.GetEventObject()
		keyCode = evt.GetKeyCode()
		control = evt.ControlDown() and not evt.AltDown()
		if control and keyCode == ord("C"):
			# Control+C copies the current row, Control+Shift+C the summary of the current sensor.
			self._copyCurrent(statsList, evt.ShiftDown())
		elif control and keyCode == ord("E"):
			# Control+E exports the current sensor, Control+Shift+E all the rows of the list.
			self._popupExportMenu(statsList, "all" if evt.ShiftDown() else "sensor")
		elif keyCode == wx.WXK_F5 and not evt.HasAnyModifiers():
			self._startLoad()
		elif keyCode == wx.WXK_F2 and not evt.HasAnyModifiers():
			self._renameSensor(statsList)
		else:
			evt.Skip()

	def _addItem(self, menu, label, handler):
		item = menu.Append(wx.ID_ANY, label)
		self.Bind(wx.EVT_MENU, lambda evt: handler(), item)
		return item

	def _onContextMenu(self, evt):
		statsList = evt.GetEventObject()
		menu = wx.Menu()
		hasRow = statsList.focusedRow() >= 0
		# Translators: Items of the context menu of the statistics lists, some followed by their keys. The
		# letter after & is the shortcut key.
		self._addItem(menu, _("Choose &columns..."), self._chooseColumns)
		if self._view == "readings":
			orderMenu = wx.Menu()
			# Translators: Items of the Order submenu of the readings: the letter after & is the shortcut key.
			for newest, label in ((True, _("&Newest first")), (False, _("&Oldest first"))):
				item = orderMenu.AppendRadioItem(wx.ID_ANY, label)
				item.Check(self._newestFirst == newest)
				self.Bind(wx.EVT_MENU, lambda e, newest=newest: self._setNewestFirst(newest), item)
			# Translators: Submenu of the context menu of the readings: the order of the rows. The letter after & is the shortcut key.
			menu.AppendSubMenu(orderMenu, _("Reading &order"))
		menu.AppendSeparator()
		if hasRow:
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			self._addItem(menu, _("Rena&me sensor\tF2"), lambda: self._renameSensor(statsList))
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			self._addItem(menu, _("Copy &row\tCtrl+C"), lambda: self._copyCurrent(statsList, False))
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			self._addItem(menu, _("Copy se&nsor summary\tCtrl+Shift+C"), lambda: self._copyCurrent(statsList, True))
			# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
			menu.AppendSubMenu(self._exportMenu(statsList), _("E&xport\tCtrl+E"))
		# Translators: Item of the context menu of the statistics lists, followed by its key. The letter after & is the shortcut key.
		self._addItem(menu, _("Re&fresh\tF5"), self._startLoad)
		statsList.PopupMenu(menu)
		menu.Destroy()

	def _setNewestFirst(self, newest):
		self._newestFirst = newest
		config.conf[_SECTION]["statsNewestFirst"] = newest
		self._startLoad()

	def _chooseColumns(self):
		summaryColumns = stats.summaryColumns()
		readingColumns = stats.readingColumns()
		dialog = ColumnsDialog(
			self,
			[
				# Translators: Label above the list of the columns of the summary that can be shown or hidden.
				(
					# Translators: Label above the list of the columns of the summary that can be shown or hidden.
					_("&Summary columns (Control+Shift+Up or Down moves a column):"),
					summaryColumns,
					self.summaryList.visibleIds(),
					stats.SUMMARY_REQUIRED,
				),
				# Translators: Label above the list of the columns of the readings that can be shown or hidden.
				(
					# Translators: Label above the list of the columns of the readings that can be shown or hidden.
					_("&Reading columns (Control+Shift+Up or Down moves a column):"),
					readingColumns,
					_visibleIds("statsReadingColumns", readingColumns, stats.READING_HIDDEN),
					stats.READING_REQUIRED,
				),
			],
		)
		try:
			if dialog.ShowModal() != wx.ID_OK:
				return
			summaryIds, readingIds = dialog.chosenIds()
		finally:
			dialog.Destroy()
		section = config.conf[_SECTION]
		section["statsSummaryColumns"] = ",".join(summaryIds)
		section["statsReadingColumns"] = ",".join(readingIds)
		self.summaryList.setVisible(summaryIds)
		if self._view == "readings":
			self.detailList.setVisible(readingIds)

	# Copy and rename --------------------------------------------------------------------

	def _visiblePairs(self, statsList, cells):
		headers = [statsList.columns[index][1] for index in statsList.visibleIndexes]
		return headers, [cells[index] for index in statsList.visibleIndexes]

	def _copyCurrent(self, statsList, wholeSensor):
		table = self._tableOf(statsList)
		focused = statsList.focusedRow()
		if table is None or focused < 0:
			return
		if wholeSensor:
			summary = self._summaryTable
			device = table.device(focused)
			rows = [i for i in range(len(summary)) if summary.device(i) == device]
			if not rows:
				return
			headers = [column[1] for column in self.summaryList.columns]
			text = _rowText(headers, summary.cells(rows[0]))
		else:
			indexes = statsList.selectedIndexes() or [focused]
			lines = []
			for index in indexes:
				headers, values = self._visiblePairs(statsList, table.cells(index))
				lines.append(_rowText(headers, values))
			text = "\n".join(lines)
		if not api.copyToClip(text):
			# Translators: Spoken when the text could not be copied to the clipboard.
			ui.message(_("Could not copy to the clipboard"))
		elif wholeSensor:
			# Translators: Spoken after the summary of a sensor was copied from the statistics.
			ui.message(_("Sensor summary copied"))
		else:
			# Translators: Spoken after a row of the statistics was copied.
			ui.message(_("Row copied"))

	def _renameSensor(self, statsList):
		"""Ask for the name of the sensor of the current row. An empty name goes back to the default name."""
		from . import deviceLabel

		table = self._tableOf(statsList)
		focused = statsList.focusedRow()
		if table is None or focused < 0:
			return
		address = table.device(focused)
		devices = list(self._plugin.devices)
		position = next((i for i, device in enumerate(devices) if device.address == address), -1)
		if position < 0:
			# Translators: Spoken when renaming a sensor that is not in the list of followed sensors.
			ui.message(_("Only the sensors that are followed can be renamed"))
			return
		with wx.TextEntryDialog(
			self,
			# Translators: Message of the dialog that renames a sensor.
			_("Name of this sensor, for example the room it is in. Leave it empty for the default name."),
			# Translators: Title of the dialog that renames a sensor.
			_("Rename sensor"),
			value=devices[position].name,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			name = dialog.GetValue().strip()
		devices[position] = devices[position]._replace(name=name)
		self._plugin.setDevices(devices)
		self._startLoad()
		# Translators: Spoken after a sensor was renamed in the statistics. {name} is the new name.
		ui.message(_("Renamed to {name}").format(name=deviceLabel(devices[position], position)))

	# Export -----------------------------------------------------------------------------

	def _popupExportMenu(self, statsList, scope=None):
		if scope is not None:
			self._exportScope = scope
		menu = self._exportMenu(statsList)
		statsList.PopupMenu(menu)
		menu.Destroy()

	def _chooseExportScope(self, statsList, scope):
		"""Another scope was chosen: show the menu again, so that a format can be chosen."""
		self._exportScope = scope
		wx.CallAfter(self._popupExportMenu, statsList)

	def _exportMenu(self, statsList):
		menu = wx.Menu()
		scopes = (
			# Translators: What the Export menu exports; one choice is checked. The letter after & is the shortcut.
			("selected", _("&Selected rows ({count})").format(count=len(statsList.selectedIndexes()))),
			# Translators: Choice of what the Export menu exports: the current sensor. The letter after & is the shortcut key.
			("sensor", _("Current s&ensor")),
			# Translators: Choice of what the Export menu exports: all the rows. The letter after & is the shortcut key.
			("all", _("&All rows")),
		)
		for scope, label in scopes:
			item = menu.AppendRadioItem(wx.ID_ANY, label)
			item.Check(self._exportScope == scope)
			self.Bind(wx.EVT_MENU, lambda e, scope=scope: self._chooseExportScope(statsList, scope), item)
		menu.AppendSeparator()
		# Translators: A check item of the Export menu. When checked, an export has extra columns with exact
		# values (seconds, Celsius, ISO dates) and the address of the sensor.
		detailedItem = menu.AppendCheckItem(wx.ID_ANY, _("Include &detailed values"))
		detailedItem.Check(self._exportDetailed)
		self.Bind(wx.EVT_MENU, lambda e: self._setExportOption("statsExportDetailed", "_exportDetailed"), detailedItem)
		# Translators: A check item of the Export menu. When checked, an export ends with notes about how the
		# values were calculated and with ideas for analysing them.
		notesItem = menu.AppendCheckItem(wx.ID_ANY, _("Include &notes about the values"))
		notesItem.Check(self._exportNotes)
		self.Bind(wx.EVT_MENU, lambda e: self._setExportOption("statsExportNotes", "_exportNotes"), notesItem)
		menu.AppendSeparator()
		# Translators: Items of the Export menu: send the rows to the clipboard or to a file.
		for toFile, groupLabel in ((False, _("&Copy to clipboard as")), (True, _("Sa&ve to a file as"))):
			subMenu = wx.Menu()
			for fmt, label, extension in exporter.exportFormats():
				item = subMenu.Append(wx.ID_ANY, label)
				self.Bind(
					wx.EVT_MENU,
					lambda e, fmt=fmt, extension=extension, toFile=toFile: self._export(statsList, fmt, extension, toFile),
					item,
				)
			menu.AppendSubMenu(subMenu, groupLabel)
		# Translators: An item of the Export menu: make an HTML report and open it in the web browser.
		self._addItem(menu, _("&Open as an HTML report in the browser"), lambda: self._openReport(statsList))
		return menu

	def _setExportOption(self, configKey, attribute):
		value = not getattr(self, attribute)
		setattr(self, attribute, value)
		config.conf[_SECTION][configKey] = value

	def _exportTable(self, statsList):
		"""(title, headers, rows, name, kind) of the rows chosen by the export scope."""
		table = self._tableOf(statsList)
		summary = statsList is self.summaryList
		if table is None:
			return "", [], [], "", ""
		if self._exportScope == "selected":
			indexes = statsList.selectedIndexes()
		elif self._exportScope == "sensor" and statsList.focusedRow() >= 0:
			device = table.device(statsList.focusedRow())
			indexes = [i for i in range(len(table)) if table.device(i) == device]
		else:
			indexes = range(len(table))
		columns = statsList.columns
		if self._exportDetailed:
			headers = [column[1] for column in columns] + list(table.detailHeaders)
			rows = [table.cells(i) + table.detail(i) for i in indexes]
		else:
			headers = [columns[index][1] for index in statsList.visibleIndexes]
			rows = [tuple(table.cells(i)[index] for index in statsList.visibleIndexes) for i in indexes]
		if summary:
			# Translators: Title of an export of the summary list.
			title, name, kind = _("Summary per sensor"), "summary", "summary"
		else:
			titles = {
				# Translators: Titles of an export of the second list of the statistics window.
				"readings": _("Readings"),
				# Translators: Title of an export of the list of days.
				"day": _("Days"),
				# Translators: Title of an export of the list of hours of the day.
				"hour": _("Hours of the day"),
				# Translators: Title of an export of the list of months.
				"month": _("Months"),
				# Translators: Title of an export of the list of gaps.
				"gaps": _("Gaps"),
			}
			title, name = titles.get(self._view, ""), self._view
			kind = {"readings": "readings", "gaps": "gaps"}.get(self._view, "periods")
		return title, headers, rows, name, kind

	def _text(self, statsList, fmt):
		"""The export as text, the number of rows and the name for the file."""
		title, headers, rows, name, kind = self._exportTable(statsList)
		sections = exporter.exportSections(kind) if self._exportNotes else []
		# Translators: Title of the HTML report of the statistics.
		text = exporter.formatExport(fmt, title, headers, rows, sections, _("XiaomiThermoStat statistics"))
		return text, len(rows), name

	def _export(self, statsList, fmt, extension, toFile):
		"""Copy or save the rows chosen by the export scope, in a format."""
		text, count, name = self._text(statsList, fmt)
		if not count:
			# Translators: Spoken when there is nothing to export.
			ui.message(_("Nothing to export"))
			return
		if not toFile:
			if count > _MAX_CLIPBOARD_ROWS:
				# Translators: Spoken when too many rows were chosen for the clipboard. {count} is a number.
				ui.message(_("{count} rows are too many for the clipboard. Save them to a file instead.").format(count=count))
			elif api.copyToClip(text):
				# Translators: Spoken after rows of the statistics were copied to the clipboard.
				ui.message(ngettext("Copied {count} row", "Copied {count} rows", count).format(count=count))
			else:
				# Translators: Spoken when the text could not be copied to the clipboard.
				ui.message(_("Could not copy to the clipboard"))
			return
		with wx.FileDialog(
			self,
			# Translators: Title of the dialog in which the file of an export is chosen.
			_("Save statistics"),
			defaultFile="XiaomiThermoStat-%s.%s" % (name, extension),
			wildcard="*.%s|*.%s" % (extension, extension),
			style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			path = dialog.GetPath()
		if self._writeFile(path, fmt, text):
			# Translators: Spoken after the statistics were saved to a file.
			ui.message(ngettext("Saved {count} row", "Saved {count} rows", count).format(count=count))

	def _writeFile(self, path, fmt, text):
		try:
			# A byte order mark lets Excel read the letters of a CSV file correctly.
			with open(path, "w", encoding="utf-8-sig" if fmt == "csv" else "utf-8", newline="") as f:
				f.write(text)
		except OSError:
			log.error("XiaomiThermoStat: could not save the statistics", exc_info=True)
			# Translators: Spoken when saving the statistics to a file failed.
			ui.message(_("Could not save the file"))
			return False
		return True

	def _openReport(self, statsList):
		"""Make an HTML report of the rows chosen by the export scope and open it in the web browser."""
		text, count, name = self._text(statsList, "html")
		if not count:
			# Translators: Spoken when there is nothing to export.
			ui.message(_("Nothing to export"))
			return
		path = os.path.join(tempfile.gettempdir(), "XiaomiThermoStat-%s.html" % name)
		if not self._writeFile(path, "html", text):
			return
		try:
			os.startfile(path)
		except OSError:
			log.error("XiaomiThermoStat: could not open the report", exc_info=True)
			# Translators: Spoken when the HTML report could not be opened in the browser.
			ui.message(_("Could not open the report"))


def showStatistics(plugin, parent=None) -> None:
	"""Shows the statistics window, or says that nothing has been stored yet."""
	global _dialog
	if _dialog is not None:
		_dialog.Raise()  # already open: bring it forward instead of opening another one
		return
	if not plugin.store.hasData():
		gui.messageBox(
			# Translators: Message when the statistics window is opened and no reading has been stored yet.
			_("No readings have been stored yet."),
			# Translators: Title of the message box and of the HTML report of the statistics.
			_("XiaomiThermoStat statistics"),
			wx.OK | wx.ICON_INFORMATION,
			parent,
		)
		return
	dialog = _dialog = StatisticsDialog(parent, plugin)
	try:
		if parent is None:
			gui.mainFrame.prePopup()
		dialog.ShowModal()
	finally:
		if parent is None:
			gui.mainFrame.postPopup()
		dialog._closed = True
		dialog.Destroy()
		_dialog = None
		plugin.store.release()  # the readings that the window read are let go


def openStatistics(plugin) -> None:
	"""Opens the statistics window from a script. A modal window is not opened inside the script itself."""
	wx.CallAfter(showStatistics, plugin)
