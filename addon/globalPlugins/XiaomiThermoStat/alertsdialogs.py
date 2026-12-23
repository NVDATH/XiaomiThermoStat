"""The dialogs of the alerts: the settings, the timing, the sound files, and the limits of one sensor."""

import os

import addonHandler
import gui
import ui
import wx
from gui import guiHelper, nvdaControls

from . import alertsounds, alerts
from .decimaledit import DecimalEdit
from .devices import MODE_OWN, Limits

addonHandler.initTranslation()

_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
# The order of the alert methods in the check list.
_SPEAK, _BEEP, _SOUNDS = 0, 1, 2


def _limitSpecs(unit):
	"""(key, label of the check box, label of the number, is a temperature) of the four limits."""
	return (
		(
			"tempHigh",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the temperature is above a limit.
			_("Alert when the temperature is a&bove a limit"),
			# Translators: Label of the number of the high temperature limit. {unit} is C or F.
			_("High temperature limit (degrees {unit}):").format(unit=unit),
			True,
		),
		(
			"tempLow",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the temperature is below a limit.
			_("Alert when the temperature is be&low a limit"),
			# Translators: Label of the number of the low temperature limit. {unit} is C or F.
			_("Low temperature limit (degrees {unit}):").format(unit=unit),
			True,
		),
		(
			"humHigh",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the humidity is above a limit.
			_("Alert when the &humidity is above a limit"),
			# Translators: Label of the number of the high humidity limit.
			_("High humidity limit (percent):"),
			False,
		),
		(
			"humLow",
			# Translators: Label of a check box in the dialogs of the alerts: an alert when the humidity is below a limit.
			_("Alert when the h&umidity is below a limit"),
			# Translators: Label of the number of the low humidity limit.
			_("Low humidity limit (percent):"),
			False,
		),
	)


class LimitRows:
	"""The four limits as a check box and a number each. The numbers are in the display unit of the temperature."""

	def __init__(self, dialog, helper, active, values, fahrenheit):
		self._fahrenheit = fahrenheit
		self._enabled = True
		self._rows = []
		for key, checkLabel, numberLabel, isTemperature in _limitSpecs("F" if fahrenheit else "C"):
			check = helper.addItem(wx.CheckBox(dialog, label=checkLabel))
			check.SetValue(getattr(active, key) is not None)
			value = getattr(values, key)
			if isTemperature:
				low = alerts.toDisplay(alerts.MIN_TEMPERATURE, fahrenheit)
				high = alerts.toDisplay(alerts.MAX_TEMPERATURE, fahrenheit)
				shown, digits, step = alerts.toDisplay(value, fahrenheit), 1, 0.5
			else:
				low, high, shown, digits, step = 0.0, 100.0, value, 0, 1.0
			number = _addSpin(
				dialog, helper, numberLabel, min=low, max=high, initial=min(max(shown, low), high), inc=step
			)
			number.SetDigits(digits)
			check.Bind(wx.EVT_CHECKBOX, self.onCheck)
			self._rows.append((key, check, number, isTemperature))
		self.update()

	def onCheck(self, evt):
		self.update()

	def setEnabled(self, enabled):
		self._enabled = enabled
		self.update()

	def update(self):
		for key, check, number, isTemperature in self._rows:
			check.Enable(self._enabled)
			number.Enable(self._enabled and check.GetValue())

	def get(self):
		"""(the limits that are on, the numbers of all four limits), the temperatures in degrees Celsius."""
		active, values = {}, {}
		for key, check, number, isTemperature in self._rows:
			raw = number.GetValue()
			value = alerts.fromDisplay(raw, self._fahrenheit) if isTemperature else round(float(raw), 1)
			values[key] = value
			active[key] = value if check.GetValue() else None
		return Limits(**active), Limits(**values)

	def problem(self):
		"""What is wrong with the limits, or None. The control to go back to comes with it."""
		limits = self.get()[0]
		controls = {row[0]: row[2] for row in self._rows}
		if None not in (limits.tempHigh, limits.tempLow) and limits.tempHigh <= limits.tempLow:
			# Translators: Error in the dialogs of the alerts.
			return _("The high temperature limit must be above the low one."), controls["tempHigh"]
		if None not in (limits.humHigh, limits.humLow) and limits.humHigh <= limits.humLow:
			# Translators: Error in the dialogs of the alerts.
			return _("The high humidity limit must be above the low one."), controls["humHigh"]
		return None


def _addSpin(dialog, helper, label, **kwargs):
	"""A number field with decimals and its label. It is a text field (see decimaledit): NVDA does not find the label of
	a wx.SpinCtrlDouble. The label is made here, right before the field, which is how a screen reader finds the name."""
	row = wx.BoxSizer(wx.HORIZONTAL)
	text = wx.StaticText(dialog, label=label)
	spin = DecimalEdit(dialog, **kwargs)
	row.Add(text, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
	row.Add(spin, 0)
	helper.addItem(row)
	return spin


def _error(dialog, message, field):
	# Translators: Title of an error message in the dialogs of the alerts.
	gui.messageBox(message, _("Alerts"), wx.OK | wx.ICON_ERROR, dialog)
	field.SetFocus()


def _layout(dialog, mainSizer, helper):
	helper.addDialogDismissButtons(dialog.CreateButtonSizer(wx.OK | wx.CANCEL))
	mainSizer.Add(helper.sizer, 1, wx.EXPAND | wx.ALL, 8)
	dialog.SetSizerAndFit(mainSizer)
	dialog.CentreOnScreen()


class AlertsDialog(wx.Dialog):
	"""The alerts: the limits, the silent sensors, the messages and the methods. The timing and the sound files
	have dialogs of their own. The result is read with chosen() and applies when the Settings dialog is saved."""

	def __init__(self, parent, settings, fahrenheit, plugin):
		# Translators: Title of the dialog in which the alerts are set.
		super().__init__(parent, title=_("Alerts"))
		self._settings = settings  # also holds the timing and the sound files, which other dialogs change
		self._fahrenheit = fahrenheit
		self._plugin = plugin
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of a check box in the alerts dialog: the alerts are on or off.
		self.enabledCheck = sHelper.addItem(wx.CheckBox(self, label=_("&Enable alerts")))
		self.enabledCheck.SetValue(settings.enabled)
		self.limitRows = LimitRows(self, sHelper, settings.limits, settings.values, fahrenheit)
		# Translators: Label of a check box in the alerts dialog: an alert when a sensor is not heard for a while.
		self.silentCheck = sHelper.addItem(wx.CheckBox(self, label=_("Alert when a sensor is s&ilent for a long time")))
		self.silentCheck.SetValue(settings.silentOn)
		# Translators: Label of a number field in the alerts dialog: the minutes without a reading of a silent sensor.
		self.silentMinutesEdit = sHelper.addLabeledControl(
			_("Minutes without a reading:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=1,
			max=1440,
			initial=settings.silentMinutes,
		)
		# Translators: Label of a check box in the alerts dialog: say when a value is inside its limits again.
		self.normalCheck = sHelper.addItem(wx.CheckBox(self, label=_("Announce when a value is back to &normal")))
		self.normalCheck.SetValue(settings.notifyNormal)
		# Translators: Label of the list of the alert methods in the alerts dialog.
		self.methodsList = sHelper.addLabeledControl(
			_("Alert &methods:"),
			nvdaControls.CustomCheckListBox,
			choices=[
				# Translators: An alert method: a message is spoken.
				_("Speak a message"),
				# Translators: An alert method: two beeps.
				_("Play a double beep"),
				# Translators: An alert method: the sound files chosen for the alerts are played.
				_("Play sound files"),
			],
		)
		for index, checked in enumerate((settings.speak, settings.beep, settings.sounds)):
			self.methodsList.Check(index, checked)
		self.methodsList.SetSelection(0)
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the alerts dialog that opens the dialog of the sound files.
		self.soundsButton = bHelper.addButton(self, label=_("&Sounds..."))
		self.soundsButton.Bind(wx.EVT_BUTTON, self.onSounds)
		# Translators: Label of a button in the alerts dialog that opens the dialog of the timing.
		self.timingButton = bHelper.addButton(self, label=_("&Timing..."))
		self.timingButton.Bind(wx.EVT_BUTTON, self.onTiming)
		self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)
		_layout(self, mainSizer, sHelper)
		self.enabledCheck.SetFocus()

	def onSounds(self, evt):
		dialog = AlertSoundsDialog(self, dict(self._settings.soundFiles), self._plugin)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				files = dialog.chosen()
				self._settings = self._settings._replace(
					soundFiles=tuple((event, files[event]) for event in alerts.SOUND_EVENTS if files.get(event))
				)
				if files and not self.methodsList.IsChecked(_SOUNDS):
					self.methodsList.Check(_SOUNDS, True)  # the files are of no use if they are not played
		finally:
			dialog.Destroy()
		self.soundsButton.SetFocus()

	def onTiming(self, evt):
		dialog = AlertTimingDialog(self, self._settings, self._fahrenheit)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._settings = self._settings._replace(**dialog.chosen())
		finally:
			dialog.Destroy()
		self.timingButton.SetFocus()

	def onOk(self, evt):
		problem = self.limitRows.problem()
		if problem is not None:
			_error(self, *problem)
			return
		if not any(self.methodsList.IsChecked(index) for index in (_SPEAK, _BEEP, _SOUNDS)):
			# Translators: Error in the alerts dialog when no alert method is checked.
			_error(self, _("Choose at least one alert method."), self.methodsList)
			return
		evt.Skip()

	def chosen(self):
		"""The settings as they are now in the dialog."""
		limits, values = self.limitRows.get()
		return self._settings._replace(
			enabled=self.enabledCheck.GetValue(),
			limits=limits,
			values=values,
			silentOn=self.silentCheck.GetValue(),
			silentMinutes=self.silentMinutesEdit.GetValue(),
			notifyNormal=self.normalCheck.GetValue(),
			speak=self.methodsList.IsChecked(_SPEAK),
			beep=self.methodsList.IsChecked(_BEEP),
			sounds=self.methodsList.IsChecked(_SOUNDS),
		)


class AlertTimingDialog(wx.Dialog):
	"""How long a value must be beyond a limit before an alert, how far inside it must be to be normal again, and
	how often an alert is repeated."""

	def __init__(self, parent, settings, fahrenheit):
		# Translators: Title of the dialog in which the timing of the alerts is set.
		super().__init__(parent, title=_("Timing of the alerts"))
		self._fahrenheit = fahrenheit
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of a number field in the timing dialog: seconds that a value must be beyond a limit.
		self.holdEdit = sHelper.addLabeledControl(
			_("&Hold time before an alert (seconds):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=3600,
			initial=settings.holdSeconds,
		)
		unit = "F" if fahrenheit else "C"
		# Translators: Label of a number field in the timing dialog. {unit} is C or F. A value is back to normal when
		# it is this many degrees inside its limit.
		self.temperatureMarginEdit = _addSpin(
			self,
			sHelper,
			_("Temperature &margin to be back to normal (degrees {unit}):").format(unit=unit),
			min=0.0,
			max=alerts.deltaToDisplay(20.0, fahrenheit),
			initial=alerts.deltaToDisplay(settings.tempMargin, fahrenheit),
			inc=0.1,
		)
		self.temperatureMarginEdit.SetDigits(1)
		# Translators: Label of a number field in the timing dialog. A value is back to normal when it is this many
		# percent inside its limit.
		self.humidityMarginEdit = _addSpin(
			self,
			sHelper,
			_("Humidity margin to be back to normal (&percent):"),
			min=0.0,
			max=50.0,
			initial=settings.humMargin,
			inc=1.0,
		)
		self.humidityMarginEdit.SetDigits(0)
		# Translators: Label of a number field in the timing dialog: the same alert is not repeated within this time.
		self.cooldownEdit = sHelper.addLabeledControl(
			_("&Quiet time between two alerts of the same kind (minutes):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=1440,
			initial=settings.cooldownMinutes,
		)
		# Translators: Label of a number field in the timing dialog: an alert that is still true is repeated this
		# often; zero means never.
		self.reminderEdit = sHelper.addLabeledControl(
			_("&Repeat an alert that is still true every (minutes, 0 for never):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=1440,
			initial=settings.reminderMinutes,
		)
		_layout(self, mainSizer, sHelper)
		self.holdEdit.SetFocus()

	def chosen(self):
		"""The fields of the settings that this dialog changes."""
		return dict(
			holdSeconds=self.holdEdit.GetValue(),
			tempMargin=alerts.deltaFromDisplay(self.temperatureMarginEdit.GetValue(), self._fahrenheit),
			humMargin=round(float(self.humidityMarginEdit.GetValue()), 1),
			cooldownMinutes=self.cooldownEdit.GetValue(),
			reminderMinutes=self.reminderEdit.GetValue(),
		)


class AlertSoundsDialog(wx.Dialog):
	"""A sound file for each event. An event without a file gets a double beep. A file that was just chosen is a
	path until the Settings dialog is saved, when it is copied into the data folder (alertsounds.install)."""

	def __init__(self, parent, files, plugin):
		# Translators: Title of the dialog in which the sound files of the alerts are chosen.
		super().__init__(parent, title=_("Alert sounds"))
		self._files = dict(files)
		self._plugin = plugin
		self._events = alerts.soundEventLabels()
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of the list of events in the dialog of the alert sounds.
		self.eventList = sHelper.addLabeledControl(
			_("&Events:"), wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=self.FromDIP((460, 170))
		)
		# Translators: Column header in the list of the alert sounds: the event.
		self.eventList.InsertColumn(0, _("Event"), width=self.FromDIP(180))
		# Translators: Column header in the list of the alert sounds: the sound file of the event.
		self.eventList.InsertColumn(1, _("File"), width=self.FromDIP(250))
		for index, (event, label) in enumerate(self._events):
			self.eventList.InsertItem(index, label)
			self._setRow(index)
		self.eventList.SetItemState(0, _SELECTED, _SELECTED)
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the dialog of the alert sounds: choose a file for the selected event.
		self.browseButton = bHelper.addButton(self, label=_("&Browse..."))
		self.browseButton.Bind(wx.EVT_BUTTON, self.onBrowse)
		# Translators: Label of a button in the dialog of the alert sounds: play the sound of the selected event.
		self.playButton = bHelper.addButton(self, label=_("&Play"))
		self.playButton.Bind(wx.EVT_BUTTON, self.onPlay)
		# Translators: Label of a button in the dialog of the alert sounds: remove the file of the selected event.
		self.clearButton = bHelper.addButton(self, label=_("&Clear"))
		self.clearButton.Bind(wx.EVT_BUTTON, self.onClear)
		self.eventList.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.onBrowse)
		self.eventList.Bind(wx.EVT_KEY_DOWN, self.onKey)
		self.eventList.Bind(wx.EVT_CONTEXT_MENU, self.onContextMenu)
		_layout(self, mainSizer, sHelper)
		self.eventList.SetFocus()

	def _setRow(self, index):
		value = self._files.get(self._events[index][0], "")
		# Translators: In the list of the alert sounds, the file of an event that has none: it gets a double beep.
		self.eventList.SetItem(index, 1, os.path.basename(value) if value else _("Double beep"))

	def _selected(self):
		index = self.eventList.GetFirstSelected()
		return index if 0 <= index < len(self._events) else -1

	def _path(self, value):
		"""The path of the file of an event: a file just chosen is a path, a copied one is in the sounds folder."""
		if not value:
			return None
		if alertsounds.isStored(value):
			return alertsounds.soundPath(self._plugin.soundsFolder, value) if self._plugin is not None else None
		return value

	def onBrowse(self, evt):
		index = self._selected()
		if index < 0:
			return
		with wx.FileDialog(
			self,
			# Translators: Title of the dialog in which the sound file of an alert is chosen.
			_("Choose a sound file"),
			# Translators: Name of the file type in the dialog that chooses a sound file. Keep the part after the bar.
			wildcard=_("WAV sound files (*.wav)") + "|*.wav",
			style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			path = dialog.GetPath()
		problem = alertsounds.check(path)
		if problem is not None:
			_error(self, problem, self.eventList)
			return
		self._files[self._events[index][0]] = path
		self._setRow(index)

	def onPlay(self, evt):
		index = self._selected()
		if index < 0 or self._plugin is None:
			return
		self._plugin.playAlertSound(self._path(self._files.get(self._events[index][0], "")))

	def onClear(self, evt):
		index = self._selected()
		if index < 0:
			return
		self._files.pop(self._events[index][0], None)
		self._setRow(index)
		self.eventList.SetFocus()

	def onKey(self, evt):
		keyCode = evt.GetKeyCode()
		if keyCode == wx.WXK_DELETE and not evt.HasAnyModifiers():
			self.onClear(evt)
		elif keyCode == wx.WXK_F2 and not evt.HasAnyModifiers():
			self.onPlay(evt)
		else:
			evt.Skip()

	def onContextMenu(self, evt):
		if self._selected() < 0:
			return
		menu = wx.Menu()
		for label, handler in (
			# Translators: Item of the context menu of the list of alert sounds. The letter after & is the shortcut key.
			(_("&Browse..."), self.onBrowse),
			# Translators: Item of the context menu of the list of alert sounds, followed by its key. The letter after &
			# is the shortcut key.
			(_("&Play\tF2"), self.onPlay),
			# Translators: Item of the context menu of the list of alert sounds, followed by its key. The letter after &
			# is the shortcut key.
			(_("&Clear\tDelete"), self.onClear),
		):
			item = menu.Append(wx.ID_ANY, label)
			self.Bind(wx.EVT_MENU, lambda e, handler=handler: handler(e), item)
		self.eventList.PopupMenu(menu)
		menu.Destroy()

	def chosen(self):
		"""{event: file}: a name in the sounds folder, or the path of a file that is still to be copied."""
		return dict(self._files)


class SensorAlertsDialog(wx.Dialog):
	"""The alerts of one sensor: the default limits, limits of its own, or no alerts."""

	def __init__(self, parent, name, device, settings, fahrenheit):
		# Translators: Title of the dialog in which the alerts of one sensor are set. {name} is the name of the sensor.
		super().__init__(parent, title=_("Alerts of {name}").format(name=name))
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of the choice between the default limits, limits of its own and no alerts for a sensor.
		self.modeChoice = sHelper.addLabeledControl(_("&Alerts:"), wx.Choice, choices=alerts.modeChoices())
		self.modeChoice.SetSelection(device.alertMode)
		# What is shown first: the limits of the sensor, or the default ones as a start for limits of its own.
		active = device.limits if device.limits.active() else settings.limits
		values = Limits(*(
			own if own is not None else number for own, number in zip(active, settings.values)
		))
		self.limitRows = LimitRows(self, sHelper, active, values, fahrenheit)
		self.modeChoice.Bind(wx.EVT_CHOICE, self.onMode)
		self.onMode(None)
		self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)
		_layout(self, mainSizer, sHelper)
		self.modeChoice.SetFocus()

	def onMode(self, evt):
		self.limitRows.setEnabled(self.modeChoice.GetSelection() == MODE_OWN)

	def onOk(self, evt):
		if self.modeChoice.GetSelection() == MODE_OWN:
			problem = self.limitRows.problem()
			if problem is not None:
				_error(self, *problem)
				return
		evt.Skip()

	def chosen(self):
		"""(mode, the limits of the sensor). The limits are kept only for the mode that uses them."""
		mode = self.modeChoice.GetSelection()
		return mode, self.limitRows.get()[0] if mode == MODE_OWN else Limits()
