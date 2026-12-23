"""The dialog of the followed sensors: the list, and what can be done with each sensor (rename, remove, move, storage
interval, alert limits, advanced settings), and the dialogs for adding a sensor and for its storage interval.

The list is changed here and the result is read with chosen(); it is kept and saved when the Settings dialog is saved.
"""

import addonHandler
import gui
import tones
import ui
import wx
from gui import guiHelper
from gui.settingsDialogs import SettingsDialog

from . import advanced, alertsdialogs, alerts, intervals
from .devices import Device

addonHandler.initTranslation()

_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
# How often the list of detected sensors looks for new ones.
_PICKER_REFRESH_MS = 1500


class SensorPickerDialog(SettingsDialog):
	"""Lists the sensors heard since NVDA started and lets the user pick one."""

	# Translators: Title of the dialog that lists the detected thermometer sensors.
	title = _("Detected sensors")

	def __init__(self, parent, exclude=(), plugin=None):
		"""exclude: the addresses of the sensors that are in the list of followed sensors already."""
		self._plugin = plugin
		self.chosenAddress = ""
		self.chosenName = ""
		self._sensors = []
		self._exclude = {address.upper() for address in exclude}
		self._timer = None
		super().__init__(parent)

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		# Translators: Label of the list of detected thermometer sensors.
		self.sensorList = sHelper.addLabeledControl(
			_("&Sensors:"),
			wx.ListCtrl,
			style=wx.LC_REPORT | wx.LC_SINGLE_SEL,
			size=self.scaleSize((760, 150)),
		)
		for column, (title, width) in enumerate((
			# Translators: Column header in the list of detected sensors: the name the sensor advertises.
			(_("Name"), 140),
			# Translators: Column header in the list of detected sensors: the Bluetooth address.
			(_("Address"), 150),
			# Translators: Column header in the list of detected sensors.
			(_("Temperature"), 110),
			# Translators: Column header in the list of detected sensors.
			(_("Humidity"), 90),
			# Translators: Column header in the list of detected sensors: radio signal strength in dBm.
			(_("Signal"), 90),
			# Translators: Column header in the list of detected sensors: how long ago it was last heard.
			(_("Last heard"), 150),
		)):
			self.sensorList.InsertColumn(column, title, width=self.scaleSize(width))
		# Translators: Label of the button that reloads the list of detected sensors.
		self.refreshButton = sHelper.addItem(wx.Button(self, label=_("&Refresh")))
		self.refreshButton.Bind(wx.EVT_BUTTON, self.onRefresh)
		self._fillList()

	def postInit(self):
		self._updateOk()
		# The list looks for new sensors by itself, as the scanning goes on in the background.
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self.onTimer, self._timer)
		self._timer.Start(_PICKER_REFRESH_MS)
		if self._sensors:
			self._focusList()
			return
		plugin = self._plugin
		if plugin is not None and not plugin.isScanning:
			# Translators: Spoken when the sensor list is empty because scanning is switched off.
			text = _("Scanning is not running, so no sensors can be detected. Start scanning first.")
		else:
			# Translators: Spoken when the sensor list is empty although scanning is running. A beep tells when a
			# sensor appears.
			text = _(
				"No new sensors detected yet. Make sure the sensor is not connected to another program. "
				"The list updates by itself, and a beep tells when a sensor appears."
			)
		wx.CallAfter(ui.message, text)

	def _stopTimer(self) -> None:
		if self._timer is not None:
			self._timer.Stop()
			self._timer = None

	def Destroy(self):
		self._stopTimer()
		return super().Destroy()

	def onCancel(self, evt):
		self._stopTimer()
		super().onCancel(evt)

	def onTimer(self, evt):
		try:
			self._addNewSensors()
		except RuntimeError:
			self._stopTimer()  # the dialog is already gone

	def _updateOk(self) -> None:
		okButton = self.FindWindowById(wx.ID_OK)
		if okButton is not None:
			okButton.Enable(bool(self._sensors))

	def _fillList(self) -> None:
		self.sensorList.DeleteAllItems()
		self._sensors = []
		for sensor in self._detected():
			self._addRow(*sensor)

	def _detected(self):
		"""The sensors heard, strongest signal first, without those that are followed already."""
		plugin = self._plugin
		sensors = plugin.detectedSensors() if plugin is not None else []
		return [sensor for sensor in sensors if sensor[0].upper() not in self._exclude]

	def _addRow(self, address, record, rssi, name) -> None:
		from . import _ageOf, _describeAge

		index = self.sensorList.InsertItem(self.sensorList.GetItemCount(), name)
		self.sensorList.SetItem(index, 1, address)
		self.sensorList.SetItem(index, 2, "%.1f" % record.reading.temperature)
		self.sensorList.SetItem(index, 3, "%.0f%%" % record.reading.humidity)
		self.sensorList.SetItem(index, 4, "" if rssi is None else "%d dBm" % rssi)
		self.sensorList.SetItem(index, 5, _describeAge(_ageOf(record)))
		self._sensors.append((address, name))

	def _addNewSensors(self) -> None:
		"""Adds the sensors that were heard since the list was made, at its end, so that the list does not move under
		the user. A beep tells that there is something new."""
		known = {address for address, name in self._sensors}
		new = [sensor for sensor in self._detected() if sensor[0] not in known]
		if not new:
			return
		wasEmpty = not self._sensors
		for sensor in new:
			self._addRow(*sensor)
		if wasEmpty:
			self.sensorList.SetItemState(0, _SELECTED, _SELECTED)  # so that OK can use it; the focus is not moved
		self._updateOk()
		tones.beep(1000, 80)

	def _focusList(self) -> None:
		self.sensorList.SetFocus()
		self.sensorList.SetItemState(0, _SELECTED, _SELECTED)

	def onRefresh(self, evt):
		self._fillList()
		self._updateOk()
		if self._sensors:
			self._focusList()
		else:
			self.refreshButton.SetFocus()
			# Translators: Spoken when refreshing the sensor list finds no sensor.
			ui.message(_("No sensors detected"))

	def onOk(self, evt):
		self._stopTimer()
		index = self.sensorList.GetFirstSelected()
		if 0 <= index < len(self._sensors):
			self.chosenAddress, self.chosenName = self._sensors[index]
		super().onOk(evt)


class SensorIntervalDialog(wx.Dialog):
	"""The time between two stored readings of one sensor: the default one, or one of its own."""

	def __init__(self, parent, name, current, default):
		# Translators: Title of the dialog in which the storage interval of a sensor is chosen. {name} is the
		# name of the sensor.
		super().__init__(parent, title=_("Storage interval: {name}").format(name=name))
		self._default = default
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: Label of the choice between the default storage interval and an interval of its own.
		mainSizer.Add(wx.StaticText(self, label=_("&Interval:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.modeChoice = wx.Choice(
			self,
			choices=[
				# Translators: A choice of the storage interval of a sensor. {interval} is the interval of the
				# settings, for example "10 minutes".
				_("Use the default ({interval})").format(interval=intervals.describe(default)),
				# Translators: A choice of the storage interval of a sensor.
				_("Use an interval of my own"),
			],
		)
		self.modeChoice.SetSelection(1 if current else 0)
		mainSizer.Add(self.modeChoice, 0, wx.EXPAND | wx.ALL, 8)
		number, unit = intervals.split(current or default)
		# Translators: Label of the number of the storage interval of a sensor.
		mainSizer.Add(wx.StaticText(self, label=_("&Number:")), 0, wx.LEFT | wx.RIGHT, 8)
		self.numberEdit = wx.SpinCtrl(self, min=intervals.minimumNumber(unit), max=intervals.MAX_VALUE)
		self.numberEdit.SetValue(number)
		mainSizer.Add(self.numberEdit, 0, wx.EXPAND | wx.ALL, 8)
		# Translators: Label of the unit of the storage interval of a sensor (seconds, minutes, hours).
		mainSizer.Add(wx.StaticText(self, label=_("&Unit:")), 0, wx.LEFT | wx.RIGHT, 8)
		self.unitChoice = wx.Choice(self, choices=list(intervals.unitNames()))
		self.unitChoice.SetSelection(unit)
		mainSizer.Add(self.unitChoice, 0, wx.EXPAND | wx.ALL, 8)
		mainSizer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.modeChoice.Bind(wx.EVT_CHOICE, self.onChange)
		self.unitChoice.Bind(wx.EVT_CHOICE, self.onUnit)
		self._update()
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.modeChoice.SetFocus()

	def _update(self) -> None:
		own = self.modeChoice.GetSelection() == 1
		self.numberEdit.Enable(own)
		self.unitChoice.Enable(own)

	def onChange(self, evt):
		self._update()

	def onUnit(self, evt):
		# Seconds cannot be shorter than the least interval; the other units start at one.
		self.numberEdit.SetRange(intervals.minimumNumber(self.unitChoice.GetSelection()), intervals.MAX_VALUE)

	def chosen(self) -> int:
		"""The interval in seconds, or 0 for the default one."""
		if self.modeChoice.GetSelection() != 1:
			return 0
		return intervals.join(self.numberEdit.GetValue(), self.unitChoice.GetSelection())


class SensorsDialog(wx.Dialog):
	"""The followed sensors. The list that is shown is a copy: chosen() gives (the sensors, the sensors whose stored
	readings are to be deleted) when the dialog was closed with OK."""

	def __init__(self, parent, plugin, devices, purge, defaultInterval, alertSettings, fahrenheit):
		# Translators: Title of the dialog of the followed sensors.
		super().__init__(parent, title=_("Sensors"))
		self._plugin = plugin
		self._pending = list(devices)
		# Sensors whose stored readings are deleted when the Settings dialog is saved.
		self._purge = set(purge)
		self._defaultInterval = defaultInterval  # seconds: the storage interval of a sensor that has none of its own
		self._alertSettings = alertSettings
		self._fahrenheit = fahrenheit
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		sHelper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		# Translators: Label of the list of followed sensors.
		self.deviceList = sHelper.addLabeledControl(
			_("S&ensors:"), wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=self.FromDIP((760, 160))
		)
		for column, (title, width) in enumerate((
			# Translators: Column header in the list of followed sensors: the position in the list.
			(_("Position"), 80),
			# Translators: Column header in the list of followed sensors: the name that is spoken.
			(_("Name"), 200),
			# Translators: Column header in the list of followed sensors: the Bluetooth address.
			(_("Address"), 170),
			# Translators: Column header in the list of followed sensors: the time between two stored readings.
			(_("Storage interval"), 140),
			# Translators: Column header in the list of followed sensors: whether the sensor has alerts of its own.
			(_("Alerts"), 110),
			# Translators: Column header in the list of followed sensors: the offsets of temperature and humidity that were read from the sensor.
			(_("Offsets"), 200),
		)):
			self.deviceList.InsertColumn(column, title, width=self.FromDIP(width))
		self.deviceList.Bind(wx.EVT_KEY_DOWN, self.onDeviceKey)
		self.deviceList.Bind(wx.EVT_CONTEXT_MENU, self.onDeviceContextMenu)
		for index in range(len(self._pending)):
			self.deviceList.InsertItem(index, "")
			self._setRow(index)
		if self._pending:
			self.deviceList.SetItemState(0, _SELECTED, _SELECTED)  # else the list has no current item
		# Translators: Label of a check box in the dialog of the sensors; it belongs to the selected sensor.
		self.importCheck = sHelper.addItem(wx.CheckBox(self, label=_("&Fill gaps from its memory at start and after a break")))
		self.importCheck.Bind(wx.EVT_CHECKBOX, self.onImportCheck)
		self.deviceList.Bind(wx.EVT_LIST_ITEM_FOCUSED, self.onDeviceFocused)
		if self._pending:
			self.importCheck.SetValue(self._pending[0].importMemory)
		else:
			self.importCheck.Disable()
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the dialog of the sensors that opens the list of detected sensors.
		self.addButton = bHelper.addButton(self, label=_("&Detect and add..."))
		self.addButton.Bind(wx.EVT_BUTTON, self.onAdd)
		# Translators: Label of a button in the dialog of the sensors that renames the selected sensor.
		self.renameButton = bHelper.addButton(self, label=_("&Rename..."))
		self.renameButton.Bind(wx.EVT_BUTTON, self.onRename)
		# Translators: Label of a button in the dialog of the sensors that removes the selected sensor.
		self.removeButton = bHelper.addButton(self, label=_("Remo&ve"))
		self.removeButton.Bind(wx.EVT_BUTTON, self.onRemove)
		# Translators: Label of a button in the dialog of the sensors that sets the storage interval of the selected sensor.
		self.intervalButton = bHelper.addButton(self, label=_("Stora&ge interval..."))
		self.intervalButton.Bind(wx.EVT_BUTTON, self.onSensorInterval)
		# Translators: Label of a button in the dialog of the sensors that sets the alert limits of the selected sensor.
		self.sensorAlertsButton = bHelper.addButton(self, label=_("Alert li&mits..."))
		self.sensorAlertsButton.Bind(wx.EVT_BUTTON, self.onSensorAlerts)
		# Translators: Label of a button in the dialog of the sensors that opens the advanced settings of the selected sensor.
		self.hardwareButton = bHelper.addButton(self, label=_("Advanced &BLE settings..."))
		self.hardwareButton.Bind(wx.EVT_BUTTON, self.onSensorHardware)
		# Translators: Label of a button that fills gaps of the selected sensor from its memory at once.
		self.importButton = bHelper.addButton(self, label=_("Import memory no&w"))
		self.importButton.Bind(wx.EVT_BUTTON, self.onImportNow)
		sHelper.addDialogDismissButtons(self.CreateButtonSizer(wx.OK | wx.CANCEL))
		mainSizer.Add(sHelper.sizer, 1, wx.EXPAND | wx.ALL, 8)
		self.SetSizerAndFit(mainSizer)
		self.CentreOnScreen()
		self.deviceList.SetFocus()

	def chosen(self):
		"""(the sensors, the addresses of the sensors whose stored readings are to be deleted)."""
		return list(self._pending), set(self._purge)

	# The list of sensors ----------------------------------------------------------------

	def _setRow(self, index: int) -> None:
		from . import deviceLabel

		device = self._pending[index]
		self.deviceList.SetItem(index, 0, str(index + 1))
		self.deviceList.SetItem(index, 1, deviceLabel(device, index))
		self.deviceList.SetItem(index, 2, device.address)
		# Translators: In the list of followed sensors, the storage interval of a sensor that uses the default one.
		self.deviceList.SetItem(index, 3, intervals.describe(device.interval) if device.interval else _("Default"))
		self.deviceList.SetItem(index, 4, alerts.modeColumn(device.alertMode))
		self.deviceList.SetItem(index, 5, advanced.offsetsText(device.info))

	def _selectDevice(self, index: int) -> None:
		count = self.deviceList.GetItemCount()
		if not count:
			return
		index = max(0, min(index, count - 1))
		self.deviceList.SetFocus()
		self.deviceList.SetItemState(index, _SELECTED, _SELECTED)
		self.deviceList.EnsureVisible(index)

	def _addDevice(self, address: str, bleName: str) -> None:
		for index, device in enumerate(self._pending):
			if device.address == address:
				self._selectDevice(index)
				return
		self._pending.append(Device(address, bleName, bleName))  # the name that the sensor advertises is the first name
		self._purge.discard(address)
		index = self.deviceList.InsertItem(self.deviceList.GetItemCount(), "")
		self._setRow(index)
		self._selectDevice(index)

	def _renameDevice(self, index: int, name: str) -> None:
		self._pending[index] = self._pending[index]._replace(name=name.strip())
		self._setRow(index)

	def _removeDevice(self, index: int) -> None:
		del self._pending[index]
		self.deviceList.DeleteItem(index)
		for row in range(index, len(self._pending)):
			self._setRow(row)
		if self._pending:
			self._selectDevice(index)
		else:
			self.addButton.SetFocus()

	def _moveDevice(self, index: int, step: int) -> bool:
		target = index + step
		if not 0 <= target < len(self._pending):
			return False
		self._pending[index], self._pending[target] = self._pending[target], self._pending[index]
		self._setRow(index)
		self._setRow(target)
		self.deviceList.SetItemState(index, 0, _SELECTED)
		self.deviceList.SetItemState(target, _SELECTED, _SELECTED)
		self.deviceList.EnsureVisible(target)
		return True

	def onDeviceFocused(self, evt):
		index = evt.GetIndex()
		if 0 <= index < len(self._pending):
			self.importCheck.Enable(True)
			self.importCheck.SetValue(self._pending[index].importMemory)
		evt.Skip()

	def onImportCheck(self, evt):
		index = self.deviceList.GetFirstSelected()
		if 0 <= index < len(self._pending):
			self._pending[index] = self._pending[index]._replace(importMemory=bool(self.importCheck.GetValue()))

	def onImportNow(self, evt):
		index = self.deviceList.GetFirstSelected()
		if self._plugin is None or not 0 <= index < len(self._pending):
			return
		# Translators: Spoken when an import from the memory of a sensor starts.
		ui.message(_("Importing in the background"))
		self._plugin.importMemory([self._pending[index]], manual=True)

	def onDeviceKey(self, evt):
		keyCode = evt.GetKeyCode()
		if evt.ControlDown() and keyCode in (wx.WXK_UP, wx.WXK_DOWN):
			self._moveSelected(-1 if keyCode == wx.WXK_UP else 1)
			return
		if keyCode == wx.WXK_F2 and not evt.HasAnyModifiers():
			self._renameSelected()
			return
		if keyCode == wx.WXK_DELETE and not evt.HasAnyModifiers():
			self._removeSelected()
			return
		evt.Skip()

	def onDeviceContextMenu(self, evt):
		if self.deviceList.GetFirstSelected() < 0:
			return
		menu = wx.Menu()
		for label, handler in (
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("&Rename...\tF2"), self._renameSelected),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Remo&ve\tDelete"), self._removeSelected),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Move &up\tCtrl+Up"), lambda: self._moveSelected(-1)),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Move &down\tCtrl+Down"), lambda: self._moveSelected(1)),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Storage &interval..."), self._intervalSelected),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Alert &limits..."), self._alertSelected),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Advanced &BLE settings..."), self._hardwareSelected),
		):
			item = menu.Append(wx.ID_ANY, label)
			self.Bind(wx.EVT_MENU, lambda e, handler=handler: handler(), item)
		self.deviceList.PopupMenu(menu)
		menu.Destroy()

	def _moveSelected(self, step: int) -> None:
		index = self.deviceList.GetFirstSelected()
		if index >= 0:
			self._moveDevice(index, step)

	def _removeSelected(self) -> None:
		from . import deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		name = deviceLabel(device, index)
		answer = gui.messageBox(
			# Translators: Question before a sensor is removed from the list of followed sensors. {name} is its name.
			_("Remove the sensor {name} from the list?").format(name=name),
			# Translators: Title of the questions before a sensor is removed from the list.
			_("Remove sensor"),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		)
		if answer != wx.YES:
			return
		plugin = self._plugin
		if plugin is not None and plugin.hasReadings(device.address):
			answer = gui.messageBox(
				# Translators: Second question before a sensor is removed. {name} is its name.
				_(
					"Also delete all the readings that are stored for {name}? This cannot be undone. "
					"They are deleted when you press OK or Apply, and kept if you cancel."
				).format(name=name),
				# Translators: Title of the second question before a sensor is removed.
				_("Delete stored readings"),
				wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
				self,
			)
			if answer == wx.YES:
				self._purge.add(device.address)
		self._removeDevice(index)

	def onAdd(self, evt):
		dialog = SensorPickerDialog(self, [device.address for device in self._pending], self._plugin)
		if dialog.ShowModal() == wx.ID_OK and dialog.chosenAddress:
			self._addDevice(dialog.chosenAddress, dialog.chosenName)

	def onRename(self, evt):
		self._renameSelected()

	def _renameSelected(self) -> None:
		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		dialog = wx.TextEntryDialog(
			self,
			# Translators: Message of the dialog that renames a sensor.
			_("Name of this sensor, for example the room it is in. Leave it empty for the default name."),
			# Translators: Title of the dialog that renames a sensor.
			_("Rename sensor"),
			value=self._pending[index].name,
		)
		if dialog.ShowModal() == wx.ID_OK:
			self._renameDevice(index, dialog.GetValue())
		dialog.Destroy()
		self._selectDevice(index)

	def onRemove(self, evt):
		self._removeSelected()

	def onSensorInterval(self, evt):
		self._intervalSelected()

	def _intervalSelected(self) -> None:
		from . import deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = SensorIntervalDialog(self, deviceLabel(device, index), device.interval, self._defaultInterval)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._pending[index] = device._replace(interval=dialog.chosen())
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)

	def onSensorAlerts(self, evt):
		self._alertSelected()

	def _alertSelected(self) -> None:
		from . import deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = alertsdialogs.SensorAlertsDialog(
			self,
			deviceLabel(device, index),
			device,
			self._alertSettings,
			self._fahrenheit,
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				mode, limits = dialog.chosen()
				self._pending[index] = device._replace(alertMode=mode, limits=limits)
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)

	def onSensorHardware(self, evt):
		self._hardwareSelected()

	def _hardwareSelected(self) -> None:
		from . import advdialog, deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = advdialog.SensorAdvancedDialog(
			self, deviceLabel(device, index), device.address, self._plugin, self._pending
		)
		try:
			dialog.ShowModal()
			if dialog.info:  # what was read is kept with the sensor (saved with OK or Apply)
				self._pending[index] = self._pending[index]._replace(info=dialog.info)
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)
