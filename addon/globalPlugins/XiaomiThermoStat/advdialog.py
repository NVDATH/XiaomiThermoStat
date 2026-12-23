"""The advanced settings of one sensor: a form with the values that were read from the sensor.

The clock is first, then the values in the order in which they are likely to be changed, the most often first. "Write to the sensor" writes what
was changed: the old settings are saved to a file first and the new ones are read back. "Set the clock" sets the clock
of the sensor. The button that resets the sensor does not work yet.

Next to each offset there is a button that suggests a value from the readings of the sensors that stood side by side
(three or more, each with its settings read once). Without them the two buttons are hidden and disabled.
"""

import os
import time

import addonHandler
import gui
import wx
from gui import guiHelper, nvdaControls

from . import advanced, calibration, devicecfg, hwdialog
from .alertsdialogs import _addSpin

addonHandler.initTranslation()

# The periods of the readings that are compared, in hours: the first one that has enough comparisons is used.
_PERIODS = (24, 72, 168)
# The settings before each write, in the data folder.
_BACKUP_FILE = "config-backups.txt"
# How many of the newest records of the memory are read.
_RECORDS = 50


def _readOnly(dialog, helper, label, size=None):
	return helper.addLabeledControl(label, wx.TextCtrl, style=wx.TE_READONLY, size=dialog.FromDIP(size or (260, -1)))


def _seconds(value: float) -> str:
	# Translators: A time in seconds. {seconds} is a number.
	return _("{seconds} s").format(seconds=devicecfg._seconds(value))


class SensorAdvancedDialog(hwdialog.ReadingDialog):
	"""Reads one sensor and shows its settings in a form. self.info holds the numbers to keep in the table of the
	sensors once a reading has worked."""

	def __init__(self, parent, name, address, plugin=None, devices=()):
		# Translators: Title of the window with the advanced settings of a sensor. {name} is its name.
		super().__init__(parent, _("Advanced settings: {name}").format(name=name), address, plugin)
		self._name = name
		self._wanted = None
		self._devices = list(devices)
		self._snapshot = None
		self._txRaw = []
		self.info = ()
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# The letters A and C are not used as mnemonics: in the Settings dialog of NVDA they belong to its Apply
		# button and its list of categories.
		# Translators: Label of the field that shows what the window is doing and the values that were read.
		self.statusEdit = sHelper.addLabeledControl(
			_("&Status and raw values:"), wx.TextCtrl, style=wx.TE_MULTILINE | wx.TE_READONLY,
			size=self.FromDIP((620, 130)),
		)
		# The clock comes first: it drifts, so it is the value that is looked at most often.
		# Translators: Label of a read-only field in the advanced settings of a sensor: how far its clock is from this computer.
		self.clockEdit = _readOnly(self, sHelper, _("Clock of the sensor compared with this computer:"), (360, -1))
		# Translators: Label of a button that would set the clock of the sensor to the time of this computer.
		self.clockButton = sHelper.addItem(wx.Button(self, label=_("Set the c&lock to the time of this computer")))
		self.clockButton.Bind(wx.EVT_BUTTON, self.onSetClock)
		self.clockCorrectionEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: how many seconds a day are added
			# to its clock (negative: the clock is slowed down).
			_("Cloc&k correction, seconds per day:"), min=-170.0, max=170.0, initial=0.0, inc=0.1,
		)
		self.clockCorrectionEdit.SetDigits(2)
		# Translators: Label of a button that suggests the clock correction from how far the clock went wrong.
		self.suggestClockButton = sHelper.addItem(wx.Button(self, label=_("Suggest the clock correction...")))
		self.suggestClockButton.Bind(wx.EVT_BUTTON, self.onSuggestClock)
		# The other controls are in the order in which they are likely to be changed, the most often first.
		self.advertisingEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: the time between two advertisements.
			_("Ad&vertising interval (ms):"),
			min=advanced.MIN_ADVERTISING_MS, max=advanced.MAX_ADVERTISING_MS, initial=5000.0, inc=advanced.ADVERTISING_STEP,
		)
		self.advertisingEdit.SetDigits(1)
		self.factorEdit = sHelper.addLabeledControl(
			# Translators: Label of a number field in the advanced settings of a sensor: how many advertising intervals
			# make the time between two measurements.
			_("&Measure interval factor (advertising intervals, 2 to 25):"),
			nvdaControls.SelectOnFocusSpinCtrl, min=advanced.MIN_FACTOR, max=advanced.MAX_FACTOR, initial=5,
		)
		# Translators: Label of a read-only field in the advanced settings: the time between two measurements.
		self.measureEdit = _readOnly(self, sHelper, _("Measure interval (calculated):"))
		self.averagingEdit = sHelper.addLabeledControl(
			# Translators: Label of a number field in the advanced settings of a sensor: how many measurements make one
			# record of its memory; zero means that nothing is recorded.
			_("Memory &recording: measurements per record (0 for none):"),
			nvdaControls.SelectOnFocusSpinCtrl, min=0, max=255, initial=0,
		)
		# Translators: Label of a read-only field in the advanced settings: the time between two records of the memory.
		self.recordEdit = _readOnly(self, sHelper, _("Time between two records (calculated):"))
		self.tempOffsetEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: a correction of the temperature.
			_("&Temperature offset (degrees):"), min=-10.0, max=10.0, initial=0.0, inc=0.05,
		)
		self.tempOffsetEdit.SetDigits(2)
		# Translators: Label of a button that suggests the temperature offset from the readings of the sensors.
		self.suggestTempButton = sHelper.addItem(wx.Button(self, label=_("S&uggest the temperature offset...")))
		self.suggestTempButton.Bind(wx.EVT_BUTTON, self.onSuggestTemperature)
		self.humOffsetEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: a correction of the humidity.
			_("&Humidity offset (percent):"), min=-20.0, max=20.0, initial=0.0, inc=0.1,
		)
		self.humOffsetEdit.SetDigits(2)
		# Translators: Label of a button that suggests the humidity offset from the readings of the sensors.
		self.suggestHumButton = sHelper.addItem(wx.Button(self, label=_("Suggest the humidit&y offset...")))
		self.suggestHumButton.Bind(wx.EVT_BUTTON, self.onSuggestHumidity)
		# Translators: Label of a check box in the advanced settings of a sensor: its screen is switched off.
		self.screenOffCheck = sHelper.addItem(wx.CheckBox(self, label=_("Screen o&ff")))
		# Translators: Label of a choice in the advanced settings of a sensor: the power of its radio.
		self.txChoice = sHelper.addLabeledControl(_("Transmit &power:"), wx.Choice, choices=[])
		# Translators: Label of a check box in the advanced settings of a sensor: Bluetooth 5 physical layers.
		self.bt5Check = sHelper.addItem(wx.CheckBox(self, label=_("&BT5.0 PHY")))
		# Translators: Label of a text field in the advanced settings of a sensor: its name (up to 11 characters).
		self.nameEdit = sHelper.addLabeledControl(_("&Name (up to 11 characters):"), wx.TextCtrl)
		self.nameEdit.SetMaxLength(advanced.MAX_NAME)
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button that shows what would be changed and the bytes that would be sent.
		self.previewButton = bHelper.addButton(self, label=_("Pr&eview the changes"))
		self.previewButton.Bind(wx.EVT_BUTTON, self.onPreview)
		# Translators: Label of a button that would write the changes to the sensor.
		self.writeButton = bHelper.addButton(self, label=_("&Write to the sensor"))
		self.writeButton.Bind(wx.EVT_BUTTON, self.onWrite)
		# Translators: Label of a button that would reset the sensor to the settings of the firmware.
		self.resetButton = bHelper.addButton(self, label=_("Reset to f&irmware defaults"))
		self.resetButton.Bind(wx.EVT_BUTTON, self.onReset)
		bHelper2 = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button that reads the sensor again.
		self.readButton = bHelper2.addButton(self, label=_("Read a&gain"))
		self.readButton.Bind(wx.EVT_BUTTON, self.onRead)
		# Translators: Label of a button that reads the newest records of the memory of the sensor.
		self.recordsButton = bHelper2.addButton(self, label=_("Read memory recor&ds"))
		self.recordsButton.Bind(wx.EVT_BUTTON, self.onRecords)
		# Translators: Label of a button that closes the window.
		self.closeButton = bHelper2.addButton(self, id=wx.ID_CLOSE, label=_("Cl&ose"))
		self.closeButton.Bind(wx.EVT_BUTTON, self.onClose)
		self.SetEscapeId(wx.ID_CLOSE)
		self._controls = [
			self.advertisingEdit, self.factorEdit, self.averagingEdit, self.tempOffsetEdit, self.humOffsetEdit,
			self.suggestTempButton, self.suggestHumButton, self.screenOffCheck, self.txChoice, self.bt5Check,
			self.nameEdit, self.clockButton, self.clockCorrectionEdit, self.suggestClockButton, self.previewButton, self.writeButton, self.resetButton, self.recordsButton,
		]
		for edit in (self.advertisingEdit, self.factorEdit, self.averagingEdit):
			edit.Bind(wx.EVT_SPINCTRL, self.onCalculated)
			edit.Bind(wx.EVT_TEXT, self.onCalculated)
		mainSizer.Add(sHelper.sizer, 1, wx.EXPAND | wx.ALL, 8)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self._enable(False)
		self._showSuggestions(False)
		self.statusEdit.SetFocus()
		self._start()

	# Reading ----------------------------------------------------------------------------

	def _enable(self, flag: bool) -> None:
		for control in self._controls:
			control.Enable(flag)
		if flag and self._snapshot is not None and self._snapshot.clockDelta is None:
			self.clockCorrectionEdit.Enable(False)
			self.suggestClockButton.Enable(False)

	def _show(self, text: str) -> None:
		self.statusEdit.SetValue(text)
		self.statusEdit.SetInsertionPoint(0)

	def setStatus(self, text: str) -> None:
		self._enable(False)
		self.statusEdit.SetValue(text)

	def showError(self, text: str) -> None:
		self._show(text)
		if self._written:  # what the sensor holds is not known any more
			self._snapshot = None
		if self._snapshot is not None:  # an earlier reading is still in the form
			self._enable(True)
			self._updateSuggestions()
		self.statusEdit.SetFocus()

	def showResult(self, result) -> None:
		if self._records:
			offset = time.localtime().tm_gmtoff or 0
			self._show("\n".join(devicecfg.describeRecords(result.records, result.replies, time.time(), offset, self._records)))
			if self._snapshot is not None:
				self._enable(True)
				self._updateSuggestions()
			self.statusEdit.SetFocus()
			return
		snapshot = advanced.snapshotFrom(result.replies)
		codes = [devicecfg.READ_BACK.get(command[0], command[0]) for command in result.written]
		if codes and (snapshot is None or any(code not in result.replies for code in codes)):
			# Translators: Shown when a value was sent to a sensor but could not be read back.
			text = _("The value was sent but could not be read back. Read again to see what the sensor holds.")
			self._snapshot = None
			self.showError(text)
			return text
		now = result.clockAt or time.time()
		offset = time.localtime().tm_gmtoff or 0
		if codes == [devicecfg.CMD_TIME]:
			return self._showClockSet(snapshot, result, now, offset)
		if snapshot is None:
			# Translators: Shown when a sensor answered but did not send its configuration.
			self.showError(_("The sensor did not send its configuration. Read again."))
			return
		self._snapshot = snapshot
		self.info = advanced.makeInfo(snapshot, time.time())
		self._fill(snapshot, now)
		lines = devicecfg.describeReplies(result.replies, now, offset, result.others)
		spoken = None
		if codes:
			wrong = advanced.changeLines(snapshot, self._wanted) if self._wanted is not None else []
			if self._wanted is None:
				# Translators: Shown after the sensor was reset to the defaults of the firmware.
				spoken = _("Reset done. The sensor now holds these values:")
				lines[0:0] = [spoken, ""]
			elif wrong:
				# Translators: Shown after a write; a list follows. Each line has what the sensor holds, then what was wanted.
				spoken = _("The sensor did not take these values (what it holds, then what was wanted):")
				lines[0:0] = [spoken] + wrong + [""]
			else:
				# Translators: Shown after a write.
				spoken = _("Written and checked")
				lines[0:0] = [spoken, ""]
		self._show("\n".join(lines))
		self._enable(True)
		self._updateSuggestions()
		(self.statusEdit if codes else self.clockEdit).SetFocus()
		return spoken

	def _showClockSet(self, snapshot, result, now, offset) -> str:
		"""Only the clock was written: the other fields keep what the person has in them."""
		after = advanced.clockDifference(result.replies, now, offset)
		if snapshot is not None and self._snapshot is not None:
			self._snapshot = self._snapshot._replace(clock=snapshot.clock, clockSetAt=snapshot.clockSetAt)
			self._readAt = now
			self._clockText(self._snapshot, now)
		# Translators: A clock of a sensor that was not set.
		before = _("not set") if self._clockBefore is None else "%+d s" % self._clockBefore
		# Translators: Shown after the clock of a sensor was set. {after} and {before} are how far its clock is from
		# this computer now and was before, for example "+0 s".
		spoken = _("Clock set. Difference now {after}, before {before}").format(
			after=_("not set") if after is None else "%+d s" % after, before=before)
		self._show(spoken + "\n\n" + "\n".join(devicecfg.describeReplies(result.replies, now, offset, result.others)))
		self._enable(True)
		self._updateSuggestions()
		self.statusEdit.SetFocus()
		return spoken

	def _fill(self, snapshot, now=None) -> None:
		values = advanced.editsOf(snapshot)
		self.advertisingEdit.SetRange(
			min(advanced.MIN_ADVERTISING_MS, values.advertisingMs), max(advanced.MAX_ADVERTISING_MS, values.advertisingMs)
		)
		self.advertisingEdit.SetValue(values.advertisingMs)
		self.factorEdit.SetValue(values.measureFactor)
		self.averagingEdit.SetValue(values.averaging)
		self.tempOffsetEdit.SetValue(values.tempOffset)
		self.humOffsetEdit.SetValue(values.humOffset)
		self.screenOffCheck.SetValue(values.screenOff)
		choices = advanced.txChoices(values.txPower)
		self._txRaw = [code for code, text in choices]
		self.txChoice.Set([text for code, text in choices])
		self.txChoice.SetSelection(self._txRaw.index(values.txPower))
		self.bt5Check.SetValue(values.bt5phy)
		self.nameEdit.SetValue(values.name)
		self._clockText(snapshot, now)
		self.clockCorrectionEdit.SetValue(values.clockCorrection)
		self._readAt = now or time.time()
		self.onCalculated(None)

	def _clockText(self, snapshot, now=None) -> None:
		if snapshot.clock is None:
			# Translators: Shown in the advanced settings when the clock of the sensor was never set.
			self.clockEdit.SetValue(_("not set"))
			return
		seconds = int(round(snapshot.clock - (now or time.time()) - (time.localtime().tm_gmtoff or 0)))
		# Translators: Shown in the advanced settings: the clock of the sensor is this many seconds ahead of (positive)
		# or behind (negative) the clock of this computer. {seconds} is a number with its sign.
		self.clockEdit.SetValue(_("{seconds} s").format(seconds="%+d" % seconds))

	def onCalculated(self, evt):
		factor, advertising = self.factorEdit.GetValue(), float(self.advertisingEdit.GetValue())
		measure = advertising * factor / 1000.0
		self.measureEdit.SetValue(_seconds(measure))
		averaging = self.averagingEdit.GetValue()
		if averaging:
			# Translators: The time between two records of the memory of a sensor, in minutes. {minutes} is a number.
			self.recordEdit.SetValue(_("{minutes} minutes").format(minutes="%.1f" % (measure * averaging / 60.0)))
		else:
			# Translators: Shown when the memory of a sensor records nothing.
			self.recordEdit.SetValue(_("no recording"))
		if evt is not None:
			evt.Skip()

	def edits(self) -> advanced.Edits:
		"""The values as they are now in the form."""
		return advanced.Edits(
			advertisingMs=float(self.advertisingEdit.GetValue()),
			measureFactor=int(self.factorEdit.GetValue()),
			averaging=int(self.averagingEdit.GetValue()),
			tempOffset=round(float(self.tempOffsetEdit.GetValue()), 2),
			humOffset=round(float(self.humOffsetEdit.GetValue()), 2),
			screenOff=bool(self.screenOffCheck.GetValue()),
			txPower=self._txRaw[self.txChoice.GetSelection()],
			bt5phy=bool(self.bt5Check.GetValue()),
			name=self.nameEdit.GetValue(),
			clockCorrection=round(float(self.clockCorrectionEdit.GetValue()), 2),
		)

	# Suggested offsets ------------------------------------------------------------------

	def _eligible(self):
		"""The sensors that can be compared: this one (it was just read) and those whose settings were read before."""
		return [
			device for device in self._devices
			if device.address == self._address or device.infoValue("tempOffset") is not None
		]

	def _showSuggestions(self, flag: bool) -> None:
		"""Both buttons are shown and enabled together, or hidden and disabled together."""
		for button in (self.suggestTempButton, self.suggestHumButton):
			button.Show(flag)
			button.Enable(flag)
		self.Layout()

	def _updateSuggestions(self) -> None:
		eligible = self._eligible()
		self._showSuggestions(len(eligible) >= calibration.MIN_SENSORS and self._snapshot is not None)

	def _compare(self):
		"""(the result, the period in hours): the first period in which enough comparisons were found."""
		store = self._plugin.store.sensors() if self._plugin is not None else {}
		result, hours = None, _PERIODS[0]
		for hours in _PERIODS:
			start = time.time() - hours * 3600
			series = {}
			for device in self._eligible():
				sensor = store.get(device.address)
				if sensor is not None:
					readings = sensor.between(start, None)
					if len(readings):
						series[device.address] = readings
			result = calibration.compare(series)
			if not result.problem:
				break
		return result, hours

	def _suggest(self, humidity: bool) -> None:
		if self._snapshot is None:
			return
		result, hours = self._compare()
		current = advanced.editsOf(self._snapshot)
		text, new = calibration.suggest(result, self._address, humidity, current.humOffset if humidity else current.tempOffset, hours)
		# Translators: Title of the message that suggests an offset of a sensor.
		title = _("Suggested humidity offset") if humidity else _("Suggested temperature offset")
		edit = self.humOffsetEdit if humidity else self.tempOffsetEdit
		if new is None:
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
		elif gui.messageBox(text, title, wx.YES_NO | wx.ICON_QUESTION, self) == wx.YES:
			edit.SetValue(new)
		edit.SetFocus()

	def onSuggestTemperature(self, evt):
		self._suggest(False)

	def onSuggestHumidity(self, evt):
		self._suggest(True)

	# Buttons ----------------------------------------------------------------------------

	def onPreview(self, evt):
		if self._snapshot is None:
			return
		try:
			lines = advanced.previewLines(self._snapshot, self.edits())
		except ValueError as e:
			lines = [str(e)]
		# Translators: Title of the message that shows what would be changed in a sensor.
		gui.messageBox("\n".join(lines), _("Preview the changes"), wx.OK | wx.ICON_INFORMATION, self)

	def onWrite(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the messages about writing to a sensor.
		title = _("Write to the sensor")
		shown, edits = self._snapshot, self.edits()
		if not shown.writable or shown.sensor is None or self._plugin is None:
			# Translators: Why nothing can be written to a sensor.
			text = _("This sensor cannot be written: its firmware or its settings are not those that were checked.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		wanted = advanced.normalized(edits)
		if not wanted.name:
			wanted = wanted._replace(name=shown.name)
		try:
			commands = advanced.writeCommands(shown, wanted)
		except ValueError as e:
			gui.messageBox(str(e), title, wx.OK | wx.ICON_ERROR, self)
			return
		if not commands:
			# Translators: Message when the write button is used and nothing was changed.
			gui.messageBox(_("Nothing was changed."), title, wx.OK | wx.ICON_INFORMATION, self)
			return
		# Translators: Question before a write; {name} is the sensor. The list of changes follows.
		text = _("Write these changes to {name}?").format(name=self._name)
		text += "\n\n" + "\n".join(advanced.changeLines(shown, wanted))
		old = advanced.editsOf(shown)
		if wanted.name != old.name or wanted.bt5phy != old.bt5phy:
			# Translators: Part of the question before a write.
			text += "\n\n" + _("The sensor restarts after this. Check its clock afterwards.")
		if gui.messageBox(text, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self) != wx.YES:
			return
		self._wanted = wanted
		setClock = any(command[0] == devicecfg.CMD_TADJUST for command in commands)
		path = os.path.join(self._plugin.store.folder, _BACKUP_FILE)
		address, name = self._address, self._name

		def plan(replies):
			"""Runs in the thread of the connection: no window may be touched here."""
			advanced.checkFresh(shown, commands, replies)
			try:
				advanced.appendBackup(path, address, name, replies, commands)
			except OSError as e:
				# Translators: Why a value was not written to a sensor. {detail} is the technical reason.
				raise devicecfg.WriteRefused(
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			if setClock:  # the drift is measured from here with the new correction
				now = time.time()
				return commands + [advanced.clockCommand(now, time.localtime().tm_gmtoff or 0)]
			return commands

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onSetClock(self, evt):
		if self._snapshot is None:
			return
		self._clockBefore = None

		def plan(replies):
			"""Runs in the thread of the connection, so the time is that of the moment of sending."""
			offset = time.localtime().tm_gmtoff or 0
			now = time.time()
			self._clockBefore = advanced.clockDifference(replies, now, offset)
			return [advanced.clockCommand(now, offset)]

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onSuggestClock(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the message that suggests the clock correction.
		title = _("Suggested clock correction")
		new = advanced.suggestCorrection(self._snapshot, self._readAt, time.localtime().tm_gmtoff or 0)
		if new is None:
			# Translators: Message when no clock correction can be suggested yet.
			text = _(
				"Set the clock, wait at least 12 hours (a few days is more exact), read the sensor again, then ask again."
			)
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
		else:
			# Translators: Question of the suggestion of the clock correction. {now} and {new} are seconds per day.
			text = _("Change the clock correction from {now} to {new} seconds per day?").format(
				now="%+.2f" % advanced.editsOf(self._snapshot).clockCorrection, new="%+.2f" % new)
			if gui.messageBox(text, title, wx.YES_NO | wx.ICON_QUESTION, self) == wx.YES:
				self.clockCorrectionEdit.SetValue(new)
		self.clockCorrectionEdit.SetFocus()

	def onReset(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the messages about resetting a sensor.
		title = _("Reset to firmware defaults")
		if not self._snapshot.writable or self._plugin is None:
			# Translators: Why nothing can be written to a sensor.
			text = _("This sensor cannot be written: its firmware or its settings are not those that were checked.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		# Translators: Question before a sensor is reset. {name} is the sensor.
		text = _(
			"Reset {name} to the defaults of its firmware? The device configuration (intervals, memory recording, "
			"transmit power, screen and the other options) and the offsets of the temperature and the humidity go back "
			"to their defaults. Its name, its clock, the clock correction and the records of its memory stay. The old "
			"settings are saved to a file first."
		).format(name=self._name)
		if gui.messageBox(text, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING, self) != wx.YES:
			return
		self._wanted = None
		commands = [bytes([devicecfg.CMD_CFG_DEFAULT]), bytes([devicecfg.CMD_SENSOR_DEFAULT])]
		path = os.path.join(self._plugin.store.folder, _BACKUP_FILE)
		address, name = self._address, self._name

		def plan(replies):
			"""Runs in the thread of the connection: no window may be touched here."""
			try:
				advanced.appendBackup(path, address, name, replies, commands)
			except OSError as e:
				# Translators: Why a value was not written to a sensor. {detail} is the technical reason.
				raise devicecfg.WriteRefused(
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			return commands

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onRead(self, evt):
		self._start()

	def onRecords(self, evt):
		self._start(_RECORDS)

	def onClose(self, evt):
		self.EndModal(wx.ID_CLOSE)
