# XiaomiThermoStat: the settings panel.

import addonHandler
import config
import gui
import wx
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import NVDASettingsDialog, SettingsPanel

from . import alertsdialogs, alerts, formatter, intervals

addonHandler.initTranslation()

_SECTION = "XiaomiThermoStat"
_plugin = None  # the running GlobalPlugin, set by register()
# The shortcut key of each template variable in the Insert variable menu: a letter of its name.
_VARIABLE_KEYS = {
	"device": "d", "temp": "t", "hum": "h", "when": "w", "time": "i", "date": "a", "battery": "b", "mv": "m",
	"unit": "u",
}


def register(plugin) -> None:
	"""Adds the XiaomiThermoStat category to NVDA's Settings dialog."""
	global _plugin
	_plugin = plugin
	if XiaomiThermoStatSettingsPanel not in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.append(XiaomiThermoStatSettingsPanel)


def unregister() -> None:
	"""Removes the XiaomiThermoStat category again (plugin termination)."""
	global _plugin
	_plugin = None
	if XiaomiThermoStatSettingsPanel in NVDASettingsDialog.categoryClasses:
		NVDASettingsDialog.categoryClasses.remove(XiaomiThermoStatSettingsPanel)


def openSettings() -> None:
	"""Opens NVDA's Settings dialog on the XiaomiThermoStat category."""
	wx.CallAfter(gui.mainFrame.popupSettingsDialog, NVDASettingsDialog, XiaomiThermoStatSettingsPanel)


def _variables():
	"""The template variables: (name, description) of the per-sensor ones, then the others."""
	return [
		# Translators: Description of a template variable: the name of the sensor.
		("device", _("sensor name")),
		# Translators: Description of a template variable.
		("temp", _("temperature")),
		# Translators: Description of a template variable.
		("hum", _("humidity")),
		# Translators: Description of a template variable: how long ago the reading was made.
		("when", _("how long ago the reading was made")),
		# Translators: Description of a template variable.
		("time", _("time of the reading (hh:mm)")),
		# Translators: Description of a template variable.
		("date", _("date of the reading")),
		# Translators: Description of a template variable.
		("battery", _("battery percent")),
		# Translators: Description of a template variable.
		("mv", _("battery millivolts")),
	]


class XiaomiThermoStatSettingsPanel(SettingsPanel):
	# Translators: Title of the add-on's category in NVDA's Settings dialog.
	title = _("XiaomiThermoStat")

	def makeSettings(self, settingsSizer):
		from . import defaultTemplateText

		section = config.conf[_SECTION]
		plugin = _plugin
		self._pending = list(plugin.devices) if plugin is not None else []
		# Sensors whose stored readings are deleted when OK or Apply is pressed.
		self._purge = set()
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		# Translators: Label of a check box in the XiaomiThermoStat settings.
		self.autoStartCheckBox = sHelper.addItem(wx.CheckBox(self, label=_("&Start scanning when NVDA starts")))
		self.autoStartCheckBox.SetValue(section["autoStart"])
		# Translators: Label of a check box in the XiaomiThermoStat settings: the readings of months that are over are compressed.
		self.compressCheckBox = sHelper.addItem(
			wx.CheckBox(self, label=_("Compress the readings of past months to &free disk space"))
		)
		self.compressCheckBox.SetValue(section["compressOldData"])
		# Translators: Label of a choice in the XiaomiThermoStat settings: how the computer listens for the sensors.
		self.scanModeChoice = sHelper.addLabeledControl(
			_("Bluetooth scanning mode:"),
			wx.Choice,
			# Translators: Choices of the scanning mode: the default one, and the one that only listens.
			choices=[_("Active (default)"), _("Passive (listens only)")],
		)
		self.scanModeChoice.SetSelection(1 if section["scanMode"] == "passive" else 0)
		self._alertSettings = alerts.loadSettings(section)
		number, unit = intervals.split(section["storeIntervalSeconds"])
		# Translators: Label of a number field in the XiaomiThermoStat settings: the time between two stored readings
		# (the unit is chosen in the next field).
		self.intervalEdit = sHelper.addLabeledControl(
			_("Store a reading every (&number):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=intervals.minimumNumber(unit),
			max=intervals.MAX_VALUE,
			initial=number,
		)
		# Translators: Label of a choice in the XiaomiThermoStat settings: the unit of the time between two stored readings.
		self.intervalUnitChoice = sHelper.addLabeledControl(_("Interval unit:"), wx.Choice, choices=list(intervals.unitNames()))
		self.intervalUnitChoice.SetSelection(unit)
		self.intervalUnitChoice.Bind(wx.EVT_CHOICE, self.onIntervalUnit)
		# Translators: Label of a choice in the XiaomiThermoStat settings: Celsius or Fahrenheit.
		self.unitChoice = sHelper.addLabeledControl(
			_("Temperature &unit:"),
			wx.Choice,
			# Translators: A temperature unit choice.
			choices=[_("Celsius"), _("Fahrenheit")],
		)
		self.unitChoice.SetSelection(1 if section["temperatureUnit"] == "fahrenheit" else 0)
		# Translators: Label of a number field in the XiaomiThermoStat settings: digits after the decimal point.
		self.temperatureDecimalsEdit = sHelper.addLabeledControl(
			_("Temperature decimal &places:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=2,
			initial=section["temperatureDecimals"],
		)
		# Translators: Label of a number field in the XiaomiThermoStat settings: digits after the decimal point.
		self.humidityDecimalsEdit = sHelper.addLabeledControl(
			_("&Humidity decimal places:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=2,
			initial=section["humidityDecimals"],
		)
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the dialog of the sensors.
		self.sensorsButton = sHelper.addItem(wx.Button(self, label=_("S&ensors...")))
		self.sensorsButton.Bind(wx.EVT_BUTTON, self.onSensors)
		# Translators: Label of a multi-line field in the XiaomiThermoStat settings: the template of the spoken reading.
		self.templateEdit = sHelper.addLabeledControl(
			_("Message &template:"),
			wx.TextCtrl,
			style=wx.TE_MULTILINE,
			size=self.scaleSize((560, 90)),
		)
		template = formatter.decodeTemplate(section["template"]).strip()
		self.templateEdit.SetValue(template or defaultTemplateText(len(self._pending)))
		self.templateEdit.Bind(wx.EVT_CHAR_HOOK, self.onTemplateCharHook)
		self.templateEdit.Bind(wx.EVT_CONTEXT_MENU, self.onTemplateContextMenu)
		self.templateEdit.Bind(wx.EVT_TEXT, self.onPreviewChange)
		# Translators: Label of a button in the XiaomiThermoStat settings that inserts a template variable.
		self.insertButton = sHelper.addItem(wx.Button(self, label=_("&Insert variable...")))
		self.insertButton.Bind(wx.EVT_BUTTON, self.onInsertVariable)
		# Translators: Label of a read-only field in the XiaomiThermoStat settings: how the spoken message will sound.
		self.previewEdit = sHelper.addLabeledControl(
			_("Previe&w:"),
			wx.TextCtrl,
			style=wx.TE_MULTILINE | wx.TE_READONLY,
			size=self.scaleSize((560, 90)),
		)
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the dialog of the alerts.
		self.alertsButton = sHelper.addItem(wx.Button(self, label=_("A&lerts...")))
		self.alertsButton.Bind(wx.EVT_BUTTON, self.onAlerts)
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the statistics window.
		self.statsButton = sHelper.addItem(wx.Button(self, label=_("&Open statistics...")))
		self.statsButton.Bind(wx.EVT_BUTTON, self.onOpenStatistics)
		self.unitChoice.Bind(wx.EVT_CHOICE, self.onPreviewChange)
		for edit in (self.temperatureDecimalsEdit, self.humidityDecimalsEdit):
			edit.Bind(wx.EVT_SPINCTRL, self.onPreviewChange)
			edit.Bind(wx.EVT_TEXT, self.onPreviewChange)
		self._updatePreview()

	# The sensors -------------------------------------------------------------------------

	def onSensors(self, evt):
		from . import sensorsdialog

		dialog = sensorsdialog.SensorsDialog(
			self,
			_plugin,
			self._pending,
			self._purge,
			intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection()),
			self._alertSettings,
			self.unitChoice.GetSelection() == 1,
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._setSensors(*dialog.chosen())
		finally:
			dialog.Destroy()
		self.sensorsButton.SetFocus()

	def _setSensors(self, devices, purge) -> None:
		"""The sensors as the dialog of the sensors left them; they are saved with the settings."""
		self._pending = list(devices)
		self._purge = set(purge)
		self._updatePreview()

	def onAlerts(self, evt):
		dialog = alertsdialogs.AlertsDialog(
			self, self._alertSettings, self.unitChoice.GetSelection() == 1, _plugin
		)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._alertSettings = dialog.chosen()
		finally:
			dialog.Destroy()
		self.alertsButton.SetFocus()

	def onIntervalUnit(self, evt):
		# Seconds cannot be shorter than the least interval; the other units start at one.
		self.intervalEdit.SetRange(intervals.minimumNumber(self.intervalUnitChoice.GetSelection()), intervals.MAX_VALUE)

	def onOpenStatistics(self, evt):
		from . import statswindow

		plugin = _plugin
		if plugin is not None:
			statswindow.showStatistics(plugin, self)

	# The template -----------------------------------------------------------------------

	def onTemplateCharHook(self, evt):
		if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			evt.DoAllowNextEvent()  # a new line in the template, not "OK" of the whole dialog
		else:
			evt.Skip()

	def _insertText(self, text: str) -> None:
		self.templateEdit.WriteText(text)
		self.templateEdit.SetFocus()

	def _addInsertItem(self, menu, text: str, description: str, key: str = "") -> None:
		label = text
		at = text.find(key, 1) if key else -1
		if at > 0:  # the letter of the variable name that is the shortcut key of the item
			label = text[:at] + "&" + text[at:]
		item = menu.Append(wx.ID_ANY, "%s: %s" % (label, description))
		self.Bind(wx.EVT_MENU, lambda evt, text=text: self._insertText(text), item)

	def _buildVariableMenu(self):
		from . import deviceLabel

		menu = wx.Menu()
		variables = _variables()
		for name, description in variables:
			self._addInsertItem(menu, "$" + name, description, _VARIABLE_KEYS.get(name, ""))
		# Translators: Description of the template variable that holds the temperature unit, C or F.
		self._addInsertItem(menu, "$unit", _("C or F"), _VARIABLE_KEYS["unit"])
		for index, device in enumerate(self._pending):
			submenu = wx.Menu()
			for name, description in variables:
				self._addInsertItem(
					submenu, "$%s%02d" % (name, index + 1), description, _VARIABLE_KEYS.get(name, "")
				)
			# Translators: Name of a submenu of the template variables of one sensor. {number} is the position
			# of the sensor and {name} its name.
			title = _("Sensor {number}: {name}").format(
				number=index + 1, name=deviceLabel(device, index).replace("&", "&&")
			)
			# The digit of the position is the shortcut key of the submenu (for the first nine sensors).
			menu.AppendSubMenu(submenu, "&%d. %s" % (index + 1, title) if index < 9 else title)
		return menu

	def onInsertVariable(self, evt):
		menu = self._buildVariableMenu()
		self.insertButton.PopupMenu(menu, (0, self.insertButton.GetSize().height))
		menu.Destroy()

	def onTemplateContextMenu(self, evt):
		menu = self._buildVariableMenu()
		self.templateEdit.PopupMenu(menu)
		menu.Destroy()

	def onPreviewChange(self, evt):
		self._updatePreview()
		evt.Skip()

	def _updatePreview(self) -> None:
		from . import deviceLabel

		plugin = _plugin
		if plugin is None:
			return
		self.previewEdit.SetValue(
			plugin.previewReport(
				self.templateEdit.GetValue(),
				self.unitChoice.GetSelection() == 1,
				self.temperatureDecimalsEdit.GetValue(),
				self.humidityDecimalsEdit.GetValue(),
				[deviceLabel(device, index) for index, device in enumerate(self._pending)],
			)
		)

	# Saving -----------------------------------------------------------------------------

	def onSave(self):
		from . import defaultTemplateText

		section = config.conf[_SECTION]
		section["autoStart"] = self.autoStartCheckBox.GetValue()
		section["compressOldData"] = self.compressCheckBox.GetValue()
		section["scanMode"] = "passive" if self.scanModeChoice.GetSelection() == 1 else "active"
		section["storeIntervalSeconds"] = intervals.join(self.intervalEdit.GetValue(), self.intervalUnitChoice.GetSelection())
		section["temperatureUnit"] = "fahrenheit" if self.unitChoice.GetSelection() == 1 else "celsius"
		section["temperatureDecimals"] = self.temperatureDecimalsEdit.GetValue()
		section["humidityDecimals"] = self.humidityDecimalsEdit.GetValue()
		plugin = _plugin
		counts = {len(self._pending)}
		if plugin is not None:
			counts.add(len(plugin.devices))
		text = self.templateEdit.GetValue()
		if not text.strip() or text.strip() in {defaultTemplateText(count) for count in counts}:
			section["template"] = ""
		else:
			section["template"] = formatter.encodeTemplate(text)
		if plugin is None:
			alerts.saveSettings(section, self._alertSettings)
			return
		alerts.saveSettings(section, plugin.installAlertSounds(self._alertSettings))
		plugin.reloadSettings()
		if self._pending != plugin.devices:
			plugin.setDevices(self._pending)
		for address in sorted(self._purge):
			if all(device.address != address for device in self._pending):
				plugin.deleteReadings(address)
		self._purge.clear()
