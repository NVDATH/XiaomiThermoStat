# Mithermo patch set 3: read the last stored row, decimals, unit, message template, repeated presses

@@@ PATCH 1/27 | __init__.py | Import api for the clipboard
@@@ OLD
import addonHandler
import config
@@@ NEW
import addonHandler
import api
import config
@@@ END

@@@ PATCH 2/27 | __init__.py | Import the formatter
@@@ OLD
from . import decoder
@@@ NEW
from . import decoder, formatter
@@@ END

@@@ PATCH 3/27 | __init__.py | New configuration keys
@@@ OLD
	"storeIntervalMinutes": "integer(default=10, min=1, max=1440)",
}
@@@ NEW
	"storeIntervalMinutes": "integer(default=10, min=1, max=1440)",
	# Speak the latest value heard (True) or the last stored row (False).
	"useLatestHeard": "boolean(default=False)",
	"temperatureUnit": "option('celsius', 'fahrenheit', default='celsius')",
	"temperatureDecimals": "integer(default=1, min=0, max=2)",
	"humidityDecimals": "integer(default=0, min=0, max=2)",
	# Message template, one line; a new line is written as \n. Empty: the default template.
	"template": "string(default='')",
}
@@@ END

@@@ PATCH 4/27 | __init__.py | Default template function
@@@ OLD
def _ageOf(record: Record) -> float:
@@@ NEW
def defaultTemplate() -> str:
	# Translators: Default template of the spoken reading. Keep the words that start with a dollar sign
	# ($temp, $unit, $hum, $when) as they are and translate the rest. \n starts a new line.
	return _("temperature: $temp degrees $unit\nhumidity $hum%\n$when")


def _ageOf(record: Record) -> float:
@@@ END

@@@ PATCH 5/27 | __init__.py | Report record, formatting and opening the settings
@@@ OLD
	def _registerSettings(self) -> None:
@@@ NEW
	def _reportRecord(self) -> Optional[Record]:
		"""The record to report: the last stored row, or the latest value heard if the user prefers that."""
		if config.conf[_SECTION]["useLatestHeard"]:
			return self._latest
		record = None
		try:
			record = self._store.last(self._deviceAddress or None)
		except Exception:
			log.error("Mithermo: could not read the stored readings", exc_info=True)
		return record if record is not None else self._latest

	def _formatRecord(self, record: Record) -> str:
		section = config.conf[_SECTION]
		values = formatter.buildValues(
			record,
			_describeAge(_ageOf(record)),
			section["temperatureUnit"] == "fahrenheit",
			section["temperatureDecimals"],
			section["humidityDecimals"],
		)
		template = formatter.decodeTemplate(section["template"]).strip() or defaultTemplate()
		return formatter.render(template, values)

	def _openSettings(self) -> None:
		try:
			from . import settings
			settings.openSettings()
		except Exception:
			log.error("Mithermo: could not open the settings", exc_info=True)

	def _registerSettings(self) -> None:
@@@ END

@@@ PATCH 6/27 | __init__.py | Speak the latest reading with the template; twice copies, three times opens the settings
@@@ OLD
		description=_("Speaks the latest temperature and humidity"),
	)
	def script_speakLatest(self, gesture):
		record = self._latest
		if record is None:
			# Translators: Spoken when there is no stored thermometer reading yet.
			ui.message(_("No reading available"))
			return
		ui.message(
			# Translators: Spoken latest reading, one item per line. {temperature} is a number in degrees
			# Celsius, {humidity} is a number in percent and {age} is a phrase such as "3 minutes ago".
			_("temperature: {temperature} degrees C\nhumidity {humidity}%\n{age}").format(
				temperature="%.1f" % record.reading.temperature,
				humidity="%.0f" % record.reading.humidity,
				age=_describeAge(_ageOf(record)),
			)
		)
@@@ NEW
		description=_(
			"Speaks the latest temperature and humidity. "
			"Press twice to copy it to the clipboard and three times to open the settings"
		),
	)
	def script_speakLatest(self, gesture):
		count = scriptHandler.getLastScriptRepeatCount()
		if count >= 2:
			self._openSettings()
			return
		record = self._reportRecord()
		if record is None:
			# Translators: Spoken when there is no stored thermometer reading yet.
			ui.message(_("No reading available"))
			return
		text = self._formatRecord(record)
		if count == 1:
			if not api.copyToClip(text, notify=True):
				# Translators: Spoken when the reading could not be copied to the clipboard.
				ui.message(_("Could not copy to the clipboard"))
			return
		ui.message(text)
@@@ END

@@@ PATCH 7/27 | __init__.py | Battery script follows the same source
@@@ OLD
	def script_speakBattery(self, gesture):
		record = self._latest
@@@ NEW
	def script_speakBattery(self, gesture):
		record = self._reportRecord()
@@@ END

@@@ PATCH 8/27 | settings.py | Imports
@@@ OLD
import addonHandler
import config
import ui
import wx
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import NVDASettingsDialog, SettingsDialog, SettingsPanel
@@@ NEW
import addonHandler
import config
import gui
import ui
import wx
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import NVDASettingsDialog, SettingsDialog, SettingsPanel

from . import formatter
@@@ END

@@@ PATCH 9/27 | settings.py | Function that opens the Mithermo settings
@@@ OLD
class SensorPickerDialog(SettingsDialog):
@@@ NEW
def openSettings() -> None:
	"""Opens NVDA's Settings dialog on the Mithermo category."""
	wx.CallAfter(gui.mainFrame.popupSettingsDialog, NVDASettingsDialog, MithermoSettingsPanel)


class SensorPickerDialog(SettingsDialog):
@@@ END

@@@ PATCH 10/27 | settings.py | Controls for source, unit, decimals and template
@@@ OLD
		# Translators: Label of a read-only field in the Mithermo settings: the thermometer sensor in use.
@@@ NEW
		# Translators: Label of a check box in the Mithermo settings.
		self.latestHeardCheckBox = sHelper.addItem(
			wx.CheckBox(self, label=_("Speak the &latest value heard (otherwise the last stored row)"))
		)
		self.latestHeardCheckBox.SetValue(section["useLatestHeard"])
		# Translators: Label of a choice in the Mithermo settings: Celsius or Fahrenheit.
		self.unitChoice = sHelper.addLabeledControl(
			_("Temperature &unit:"),
			wx.Choice,
			# Translators: A temperature unit choice.
			choices=[_("Celsius"), _("Fahrenheit")],
		)
		self.unitChoice.SetSelection(1 if section["temperatureUnit"] == "fahrenheit" else 0)
		# Translators: Label of a number field in the Mithermo settings: digits after the decimal point.
		self.temperatureDecimalsEdit = sHelper.addLabeledControl(
			_("Temperature decimal &places:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=2,
			initial=section["temperatureDecimals"],
		)
		# Translators: Label of a number field in the Mithermo settings: digits after the decimal point.
		self.humidityDecimalsEdit = sHelper.addLabeledControl(
			_("&Humidity decimal places:"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=2,
			initial=section["humidityDecimals"],
		)
		# Translators: Label of a multi-line field in the Mithermo settings: the template of the spoken reading.
		self.templateEdit = sHelper.addLabeledControl(
			_("Message &template:"),
			wx.TextCtrl,
			style=wx.TE_MULTILINE,
			size=self.scaleSize((320, 80)),
		)
		from . import defaultTemplate

		self.templateEdit.SetValue(formatter.decodeTemplate(section["template"]).strip() or defaultTemplate())
		# Translators: Label of a button in the Mithermo settings that explains the message template.
		self.templateHelpButton = sHelper.addItem(wx.Button(self, label=_("Template h&elp...")))
		self.templateHelpButton.Bind(wx.EVT_BUTTON, self.onTemplateHelp)
		# Translators: Label of a read-only field in the Mithermo settings: the thermometer sensor in use.
@@@ END

@@@ PATCH 11/27 | settings.py | Template help and saving the new options
@@@ OLD
	def onSave(self):
		section = config.conf[_SECTION]
		section["autoStart"] = self.autoStartCheckBox.GetValue()
		section["storeIntervalMinutes"] = self.intervalEdit.GetValue()
@@@ NEW
	def onTemplateHelp(self, evt):
		wx.MessageBox(
			# Translators: Help text of the message template. Keep the words that start with a dollar sign
			# ($temp, $unit, ...) as they are and translate what follows each of them.
			_(
				"The spoken message is built from the template. These variables are replaced:\n\n"
				"$temp: temperature\n"
				"$unit: C or F\n"
				"$hum: humidity\n"
				"$when: how long ago the reading was made, such as 5 minutes ago\n"
				"$time: time of the reading (hh:mm)\n"
				"$date: date of the reading\n"
				"$battery: battery percent\n"
				"$mv: battery millivolts\n"
				"$device: sensor address\n\n"
				"If the template is empty, the default template is used."
			),
			# Translators: Title of the message template help dialog.
			_("Template help"),
			wx.OK | wx.ICON_INFORMATION,
			self,
		)

	def onSave(self):
		section = config.conf[_SECTION]
		section["autoStart"] = self.autoStartCheckBox.GetValue()
		section["storeIntervalMinutes"] = self.intervalEdit.GetValue()
		section["useLatestHeard"] = self.latestHeardCheckBox.GetValue()
		section["temperatureUnit"] = "fahrenheit" if self.unitChoice.GetSelection() == 1 else "celsius"
		section["temperatureDecimals"] = self.temperatureDecimalsEdit.GetValue()
		section["humidityDecimals"] = self.humidityDecimalsEdit.GetValue()
		from . import defaultTemplate

		text = self.templateEdit.GetValue()
		if not text.strip() or text.strip() == defaultTemplate():
			section["template"] = ""
		else:
			section["template"] = formatter.encodeTemplate(text)
@@@ END

@@@ PATCH 12/27 | stubs.py | Shared test state
@@@ OLD
UI, LOG, CONF = [], [], {}
@@@ NEW
UI, LOG, CONF = [], [], {}
CLIP, OPENED, REPEAT = [], [], [0]
CONF_DEFAULTS = {
	"deviceAddress": "", "autoStart": False, "storeIntervalMinutes": 10, "useLatestHeard": False,
	"temperatureUnit": "celsius", "temperatureDecimals": 1, "humidityDecimals": 0, "template": ""}
@@@ END

@@@ PATCH 13/27 | stubs.py | More wx names
@@@ OLD
	mod("wx", CheckBox=Anything, TextCtrl=Anything, ListCtrl=Anything, Button=Anything, ID_OK=5100,
@@@ NEW
	mod("wx", CheckBox=Anything, TextCtrl=Anything, ListCtrl=Anything, Button=Anything, ID_OK=5100,
		Choice=Anything, MessageBox=lambda *a, **k: None, OK=4, ICON_INFORMATION=2048,
@@@ END

@@@ PATCH 14/27 | stubs.py | Main frame stub
@@@ OLD
	mod("gui", guiHelper=guiHelper, nvdaControls=nvdaControls, settingsDialogs=settingsDialogs)
@@@ NEW
	mod("gui", guiHelper=guiHelper, nvdaControls=nvdaControls, settingsDialogs=settingsDialogs,
		mainFrame=SimpleNamespace(popupSettingsDialog=lambda *a, **k: OPENED.append(a)))
@@@ END

@@@ PATCH 15/27 | stubs.py | Defaults for the configuration stub
@@@ OLD
	conf["mithermo"] = {"deviceAddress": "", "autoStart": False, "storeIntervalMinutes": 10}
@@@ NEW
	conf["mithermo"] = dict(CONF_DEFAULTS)
@@@ END

@@@ PATCH 16/27 | stubs.py | scriptHandler repeat count
@@@ OLD
	mod("scriptHandler", script=lambda **kw: (lambda f: f))
@@@ NEW
	mod("scriptHandler", script=lambda **kw: (lambda f: f), getLastScriptRepeatCount=lambda: REPEAT[0])
@@@ END

@@@ PATCH 17/27 | stubs.py | api stub
@@@ OLD
	_installGuiStubs(mod)
@@@ NEW
	_installGuiStubs(mod)
	mod("api", copyToClip=lambda text, notify=False: CLIP.append(text) or True)
@@@ END

@@@ PATCH 18/27 | test_plugin_smoke.py | Imports
@@@ OLD
from stubs import CONF, LOG, UI  # noqa: E402
@@@ NEW
from stubs import CLIP, CONF, CONF_DEFAULTS, LOG, OPENED, REPEAT, UI  # noqa: E402
@@@ END

@@@ PATCH 19/27 | test_plugin_smoke.py | Fixture resets all test state
@@@ OLD
	CONF["conf"]["mithermo"].update(deviceAddress="", autoStart=False)
	UI.clear()
	LOG.clear()
@@@ NEW
	CONF["conf"]["mithermo"].update(CONF_DEFAULTS)
	UI.clear()
	LOG.clear()
	CLIP.clear()
	OPENED.clear()
	REPEAT[0] = 0
@@@ END

@@@ PATCH 20/27 | test_plugin_smoke.py | Tests for the reading source, formatting and repeated presses
@@@ OLD
def test_speak_latest_reports_the_age_of_an_old_reading(plugin):
	from datetime import timedelta
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	plugin._latest = plugin._latest._replace(when=plugin._latest.when - timedelta(minutes=5))
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\n5 minutes ago")
@@@ NEW
def test_latest_heard_value_reports_its_own_age(plugin):
	from datetime import timedelta
	CONF["conf"]["mithermo"]["useLatestHeard"] = True
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	plugin._latest = plugin._latest._replace(when=plugin._latest.when - timedelta(minutes=5))
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\n5 minutes ago")


def test_last_stored_row_is_the_default_source_and_its_age_is_used(plugin):
	from datetime import timedelta
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	old = plugin._latest._replace(when=plugin._latest.when - timedelta(minutes=5))
	plugin._store.append(old)
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\n5 minutes ago")
	CONF["conf"]["mithermo"]["useLatestHeard"] = True
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\njust now")


def test_formatting_options_and_template(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	conf = CONF["conf"]["mithermo"]
	conf.update(temperatureUnit="fahrenheit", temperatureDecimals=2, humidityDecimals=2)
	conf["template"] = "$temp $unit|$hum|$battery|$mv|$device"
	plugin.script_speakLatest(None)
	assert UI[-1] == "72.50 F|50.55|95|3083|AA:BB:CC:DD:EE:01"
	conf["template"] = "t $temp\\n$hum%\\n$when"
	conf.update(temperatureUnit="celsius", temperatureDecimals=1, humidityDecimals=0)
	plugin.script_speakLatest(None)
	assert UI[-1] == "t 22.5\n51%\njust now"


def test_pressing_twice_copies_and_three_times_opens_the_settings(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	UI.clear()
	REPEAT[0] = 1
	plugin.script_speakLatest(None)
	assert CLIP == ["temperature: 22.5 degrees C\nhumidity 51%\njust now"] and UI == []
	REPEAT[0] = 2
	plugin.script_speakLatest(None)
	assert len(OPENED) == 1 and OPENED[0][1].__name__ == "MithermoSettingsPanel"
@@@ END

@@@ PATCH 21/27 | test_settings.py | Imports
@@@ OLD
from stubs import CONF, UI  # noqa: E402
@@@ NEW
from stubs import CONF, CONF_DEFAULTS, UI  # noqa: E402
@@@ END

@@@ PATCH 22/27 | test_settings.py | Fixture defaults
@@@ OLD
	CONF["conf"]["mithermo"].update(deviceAddress="", autoStart=False, storeIntervalMinutes=10)
@@@ NEW
	CONF["conf"]["mithermo"].update(CONF_DEFAULTS)
@@@ END

@@@ PATCH 23/27 | test_settings.py | Box helper and fake panel
@@@ OLD
	def SetFocus(self):
		self.focused = True
@@@ NEW
	def SetFocus(self):
		self.focused = True

	def GetSelection(self):
		return self.value


def fakePanel(auto=False, interval=10, template=""):
	panel = settings.MithermoSettingsPanel.__new__(settings.MithermoSettingsPanel)
	panel.autoStartCheckBox, panel.intervalEdit, panel.sensorEdit = Box(auto), Box(interval), Box()
	panel.latestHeardCheckBox, panel.unitChoice = Box(False), Box(0)
	panel.temperatureDecimalsEdit, panel.humidityDecimalsEdit, panel.templateEdit = Box(1), Box(0), Box(template)
	return panel
@@@ END

@@@ PATCH 24/27 | test_settings.py | Names of the controls
@@@ OLD
for name in ("autoStartCheckBox", "intervalEdit", "sensorEdit", "detectButton", "forgetButton"):
@@@ NEW
for name in (
		"autoStartCheckBox", "intervalEdit", "sensorEdit", "detectButton", "forgetButton", "latestHeardCheckBox",
		"unitChoice", "temperatureDecimalsEdit", "humidityDecimalsEdit", "templateEdit", "templateHelpButton",
	):
@@@ END

@@@ PATCH 25/27 | test_settings.py | Use the fake panel (1)
@@@ OLD
	panel = settings.MithermoSettingsPanel.__new__(settings.MithermoSettingsPanel)
	panel.autoStartCheckBox, panel.intervalEdit, panel.sensorEdit = Box(True), Box(30), Box()
@@@ NEW
	panel = fakePanel(True, 30)
@@@ END

@@@ PATCH 26/27 | test_settings.py | Use the fake panel (2)
@@@ OLD
	panel = settings.MithermoSettingsPanel.__new__(settings.MithermoSettingsPanel)
	panel.autoStartCheckBox, panel.intervalEdit, panel.sensorEdit = Box(False), Box(10), Box()
@@@ NEW
	panel = fakePanel()
@@@ END

@@@ PATCH 27/27 | test_settings.py | Tests for the formatting options
@@@ OLD
	assert dialog.chosenAddress == ""
@@@ NEW
	assert dialog.chosenAddress == ""


def test_panel_saves_formatting_options_and_keeps_the_default_template_empty(plugin):
	from mithermo import defaultTemplate
	panel = fakePanel(template="t $temp\n$hum")
	panel.latestHeardCheckBox, panel.unitChoice = Box(True), Box(1)
	panel.temperatureDecimalsEdit, panel.humidityDecimalsEdit = Box(2), Box(1)
	panel._pendingAddress = plugin.deviceAddress
	panel.onSave()
	conf = CONF["conf"]["mithermo"]
	assert conf["useLatestHeard"] is True and conf["temperatureUnit"] == "fahrenheit"
	assert conf["temperatureDecimals"] == 2 and conf["humidityDecimals"] == 1
	assert conf["template"] == "t $temp\\n$hum"
	panel.templateEdit = Box(defaultTemplate())
	panel.onSave()
	assert conf["template"] == ""
	panel.templateEdit = Box("   ")
	panel.onSave()
	assert conf["template"] == ""


def test_open_settings_opens_the_mithermo_category(plugin):
	from stubs import OPENED
	OPENED.clear()
	settings.openSettings()
	assert OPENED[0][1] is settings.MithermoSettingsPanel
@@@ END
