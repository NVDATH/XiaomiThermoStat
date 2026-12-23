"""The small dialogs of the statistics window: the choice of columns and the custom period."""

import addonHandler
import gui
import tones
import ui
import wx

from . import stats

addonHandler.initTranslation()


def orderColumns(columns, visible, required):
	"""The ids of the columns that can be chosen: the shown ones in their order, then the hidden ones.

	Returns (ids, number of shown columns). The required columns are not in the list."""
	names = {column[0] for column in columns}
	shown = []
	for columnId in visible:
		if columnId in names and columnId not in required and columnId not in shown:
			shown.append(columnId)
	hidden = [column[0] for column in columns if column[0] not in required and column[0] not in shown]
	return shown + hidden, len(shown)


def chosenColumns(columns, ids, checked, required):
	"""The ids to show: the required ones, then the checked ones in the order of the list."""
	return [column[0] for column in columns if column[0] in required] + [
		columnId for index, columnId in enumerate(ids) if index in checked
	]


class ColumnsDialog(wx.Dialog):
	"""Choose and order the columns of the lists: a check box for each column of each list.

	Control+Shift+Up and Control+Shift+Down move the current column in its list.
	groups: a list of (label, columns, visible ids, required ids)."""

	def __init__(self, parent, groups):
		# Translators: Title of the dialog in which the columns of the statistics lists are chosen.
		super().__init__(parent, title=_("Choose columns"))
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		self._lists = []
		for label, columns, visible, required in groups:
			names = {column[0]: column[1] for column in columns}
			ids, shownCount = orderColumns(columns, visible, required)
			mainSizer.Add(wx.StaticText(self, label=label), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
			checkList = gui.nvdaControls.CustomCheckListBox(self, choices=[names[columnId] for columnId in ids])
			checkList.CheckedItems = list(range(shownCount))
			if ids:
				checkList.SetSelection(0)
			mainSizer.Add(checkList, 1, wx.EXPAND | wx.ALL, 8)
			self._lists.append((columns, required, ids, checkList))
		mainSizer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		# The hook sees Control+Shift+Up and Down before the list does.
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self._lists[0][3].SetFocus()

	def _onCharHook(self, evt):
		keyCode = evt.GetKeyCode()
		focus = self.FindFocus()
		if (
			keyCode in (wx.WXK_UP, wx.WXK_DOWN)
			and evt.ControlDown()
			and evt.ShiftDown()
			and not evt.AltDown()
			and any(focus == item[3] for item in self._lists)
		):
			self._moveColumn(focus, -1 if keyCode == wx.WXK_UP else 1)
			return
		evt.Skip()

	def _moveColumn(self, checkList, step):
		"""Move the current column of a list up (step -1) or down (step 1). Its check box moves with it."""
		ids = next(item[2] for item in self._lists if item[3] == checkList)
		index = checkList.GetSelection()
		if index == wx.NOT_FOUND:
			return
		target = index + step
		if not 0 <= target < len(ids):
			tones.beep(220, 60)  # the column is already at the end of the list
			return
		labels = (checkList.GetString(index), checkList.GetString(target))
		checked = (checkList.IsChecked(index), checkList.IsChecked(target))
		checkList.SetString(index, labels[1])
		checkList.SetString(target, labels[0])
		checkList.Check(index, checked[1])
		checkList.Check(target, checked[0])
		ids[index], ids[target] = ids[target], ids[index]
		checkList.SetSelection(target)
		# Translators: Spoken after a column was moved in the list of columns. {number} is its new position
		# and {total} how many columns there are.
		ui.message(_("{number} of {total}").format(number=target + 1, total=len(ids)))

	def chosenIds(self):
		"""For each list, the ids of the columns to show, in order."""
		return [
			chosenColumns(columns, ids, set(checkList.CheckedItems), required)
			for columns, required, ids, checkList in self._lists
		]


class CustomRangeDialog(wx.Dialog):
	"""Two dates, written as YYYY-MM-DD: the first and the last day of the period."""

	def __init__(self, parent, firstText, lastText):
		# Translators: Title of the dialog in which the first and the last day of a period are written.
		super().__init__(parent, title=_("Custom period"))
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: Label of a field: the first day of the period, written as year-month-day.
		mainSizer.Add(wx.StaticText(self, label=_("&From (YYYY-MM-DD):")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.firstEdit = wx.TextCtrl(self, value=firstText)
		mainSizer.Add(self.firstEdit, 0, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of a field: the last day of the period, written as year-month-day.
		mainSizer.Add(wx.StaticText(self, label=_("&To (YYYY-MM-DD):")), 0, wx.LEFT | wx.RIGHT, 8)
		self.lastEdit = wx.TextCtrl(self, value=lastText)
		mainSizer.Add(self.lastEdit, 0, wx.EXPAND | wx.ALL, 8)
		mainSizer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.Bind(wx.EVT_BUTTON, self._onOk, id=wx.ID_OK)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.firstEdit.SetFocus()

	def problem(self):
		"""What is wrong with the two dates, or None. The field to go back to comes with it."""
		first = stats.parseDate(self.firstEdit.GetValue())
		last = stats.parseDate(self.lastEdit.GetValue())
		if first is None:
			# Translators: Error in the custom period dialog.
			return _("The first day is not a date in the form YYYY-MM-DD."), self.firstEdit
		if last is None:
			# Translators: Error in the custom period dialog.
			return _("The last day is not a date in the form YYYY-MM-DD."), self.lastEdit
		if last < first:
			# Translators: Error in the custom period dialog.
			return _("The last day is before the first day."), self.lastEdit
		return None

	def _onOk(self, evt):
		problem = self.problem()
		if problem is not None:
			message, field = problem
			# Translators: Title of an error message in the custom period dialog.
			gui.messageBox(message, _("Custom period"), wx.OK | wx.ICON_ERROR, self)
			field.SetFocus()
			return
		evt.Skip()

	def chosen(self):
		"""The two texts: the first and the last day."""
		return self.firstEdit.GetValue().strip(), self.lastEdit.GetValue().strip()
