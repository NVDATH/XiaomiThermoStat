"""Stub NVDA modules so the add-on package can be imported outside NVDA."""
import builtins
import sys
import types
from types import SimpleNamespace

UI, LOG, CONF = [], [], {}
CLIP, OPENED, REPEAT, MESSAGES, ANSWERS = [], [], [0], [], []
BEEPS, WAVES = [], []
CONF_DEFAULTS = {
	"deviceAddress": "", "autoStart": False, "storeIntervalMinutes": 0, "storeIntervalSeconds": 600,
	"compressOldData": False, "scanMode": "active",
	"temperatureUnit": "celsius", "temperatureDecimals": 1, "humidityDecimals": 0, "template": "",
	"statsPeriod": "7d", "statsView": "readings", "statsNewestFirst": True, "statsSummaryColumns": "",
	"statsReadingColumns": "", "statsExportDetailed": True, "statsExportNotes": True,
	"alertsEnabled": False, "alertTempHighOn": False, "alertTempHigh": 30.0, "alertTempLowOn": False,
	"alertTempLow": 18.0, "alertHumHighOn": False, "alertHumHigh": 70.0, "alertHumLowOn": False,
	"alertHumLow": 30.0, "alertSilentOn": False, "alertSilentMinutes": 15, "alertNotifyNormal": False,
	"alertSpeak": True, "alertBeep": True, "alertPlaySounds": False, "alertHoldSeconds": 60,
	"alertTempMargin": 0.5, "alertHumMargin": 3.0, "alertCooldownMinutes": 30, "alertReminderMinutes": 0,
	"alertSoundTempHigh": "", "alertSoundTempLow": "", "alertSoundHumHigh": "", "alertSoundHumLow": "",
	"alertSoundNormal": "", "alertSoundSilent": ""}


def _installGuiStubs(mod):
	"""Permissive stand-ins for wx and NVDA's gui package: enough to import and drive the add-on's panels."""

	class Anything:
		def __init__(self, *args, **kwargs):
			pass

		def __getattr__(self, name):
			return Anything()

		def __call__(self, *args, **kwargs):
			return Anything()

	class Base:
		def __init__(self, parent=None, *args, **kwargs):
			pass

		def scaleSize(self, size):
			return size

		def FindWindowById(self, windowId):
			return None

		def Bind(self, *args, **kwargs):
			pass

	class SettingsPanel(Base):
		title = ""

	class SettingsDialog(Base):
		title = ""

		def onOk(self, evt):
			pass

	class NVDASettingsDialog:
		categoryClasses = []

	class BoxSizerHelper:
		def __init__(self, parent, sizer=None, orientation=None):
			self.sizer = sizer if sizer is not None else Anything()

		def addDialogDismissButtons(self, buttons, separated=False):
			return None

		def addItem(self, item, **kwargs):
			return item

		def addLabeledControl(self, label, ctrlClass, **kwargs):
			return Anything()

	class ButtonHelper:
		def __init__(self, orientation=None):
			pass

		def addButton(self, parent, **kwargs):
			return Anything()

	mod("wx", CheckBox=Anything, TextCtrl=Anything, ListCtrl=Anything, Button=Anything, Choice=Anything,
		Menu=Anything, Timer=Anything, SpinCtrlDouble=Anything, TextEntryDialog=Anything, MessageBox=lambda *a, **k: None, ID_OK=5100, ID_ANY=-1, OK=4,
		ICON_INFORMATION=2048, HORIZONTAL=4, LC_REPORT=32, LC_SINGLE_SEL=4, TE_MULTILINE=32, TE_READONLY=16,
		LIST_STATE_SELECTED=2, LIST_STATE_FOCUSED=1, WXK_UP=315, WXK_DOWN=317, WXK_RETURN=13,
		WXK_NUMPAD_ENTER=370, EVT_BUTTON=object(), EVT_KEY_DOWN=object(), EVT_CHAR_HOOK=object(),
		EVT_CONTEXT_MENU=object(), EVT_TEXT=object(), EVT_CHOICE=object(), EVT_SPINCTRL=object(),
		EVT_MENU=object(), CallAfter=lambda f, *a, **k: f(*a, **k), Dialog=Anything, StaticText=Anything,
		BoxSizer=Anything, FileDialog=Anything, LC_VIRTUAL=1, NOT_FOUND=-1, ID_CLOSE=5101, WXK_F2=341, WXK_F5=344,
		WXK_DELETE=127, YES=2, NO=8, YES_NO=10, NO_DEFAULT=16, ICON_QUESTION=1024, ICON_WARNING=256,
		__getattr__=lambda name: 0)
	guiHelper = mod("gui.guiHelper", BoxSizerHelper=BoxSizerHelper, ButtonHelper=ButtonHelper)
	nvdaControls = mod("gui.nvdaControls", SelectOnFocusSpinCtrl=Anything, CustomCheckListBox=Anything)
	settingsDialogs = mod(
		"gui.settingsDialogs", SettingsPanel=SettingsPanel, SettingsDialog=SettingsDialog,
		NVDASettingsDialog=NVDASettingsDialog)
	mod("gui", guiHelper=guiHelper, nvdaControls=nvdaControls, settingsDialogs=settingsDialogs,
		mainFrame=SimpleNamespace(
			popupSettingsDialog=lambda *a, **k: OPENED.append(a), prePopup=lambda: None, postPopup=lambda: None),
		messageBox=lambda *a, **k: MESSAGES.append(a) or (ANSWERS.pop(0) if ANSWERS else 8))


def _install_stubs():
	def mod(name, **attrs):
		m = types.ModuleType(name)
		m.__dict__.update(attrs)
		sys.modules[name] = m
		return m

	def initTranslation():
		builtins._ = lambda s: s
		builtins.ngettext = lambda s, p, n: s if n == 1 else p

	class Conf(dict):
		spec = {}
		saved = 0

		def save(self):
			Conf.saved += 1

	conf = Conf()
	conf["XiaomiThermoStat"] = dict(CONF_DEFAULTS)
	CONF["conf"] = conf
	mod("addonHandler", initTranslation=initTranslation)
	_installGuiStubs(mod)
	mod("api", copyToClip=lambda text, notify=False: CLIP.append(text) or True)
	mod("config", conf=conf)
	mod("globalPluginHandler", GlobalPlugin=type("GlobalPlugin", (), {
		"__init__": lambda self: None, "terminate": lambda self: None}))
	mod("globalVars", appArgs=SimpleNamespace(configPath=""))
	mod("queueHandler", eventQueue=object(), queueFunction=lambda q, f, *a, **k: f(*a, **k))
	mod("scriptHandler", script=lambda **kw: (lambda f: f), getLastScriptRepeatCount=lambda: REPEAT[0])
	mod("ui", message=lambda text, **kw: UI.append(text))
	mod("tones", beep=lambda *a, **k: BEEPS.append(a))
	mod("nvwave", playWaveFile=lambda path, asynchronous=True, **k: WAVES.append(path))
	mod("logHandler", log=SimpleNamespace(
		info=lambda m, **k: LOG.append(("info", m)), error=lambda m, **k: LOG.append(("error", m)),
		warning=lambda m, **k: LOG.append(("warning", m))))


_install_stubs()
