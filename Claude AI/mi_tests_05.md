## File: conftest.py
`py
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "addon", "globalPlugins"))

import stubs  # noqa: E402,F401  (installs the stub NVDA modules before any test imports the add-on)

``n
## File: make_sample_readings.py
`py
"""Makes a readings.csv with invented data, to try the statistics window with several sensors.

Not part of the add-on. Usage:  python make_sample_readings.py readings-sample.csv [days] [sensors]

The file has the format of the add-on's readings.csv: one row every 10 minutes for each sensor, a daily cycle of
temperature and humidity with some noise, a pause of a few hours now and then (the computer was off), and a
battery that falls slowly and is replaced once. To look at it, copy it over readings.csv in the data folder
(folder XiaomiThermoStat in the NVDA configuration folder) while NVDA is not running, after saving a copy of the real file.
"""
import math
import random
import sys
from datetime import datetime, timedelta

HEADER = "time,device,temperature,humidity,battery_pct,battery_mv"


def make(path, days=120, sensors=3, seed=1):
	rng = random.Random(seed)
	end = datetime.now().astimezone().replace(second=0, microsecond=0)
	start = end - timedelta(days=days)
	rows = []
	for number in range(sensors):
		address = "AA:BB:CC:DD:EE:%02X" % (number + 1)
		base, swing = 24.0 + number * 3, 2.0 + number
		battery = 100.0
		moment = start
		pause = None
		while moment <= end:
			if pause is None and rng.random() < 0.0008:
				pause = moment + timedelta(hours=rng.randint(2, 14))
			if pause is not None and moment >= pause:
				pause = None
			if pause is None:
				hour = moment.hour + moment.minute / 60
				temperature = base + swing * math.sin((hour - 9) / 24 * 2 * math.pi) + rng.gauss(0, 0.2)
				humidity = 55 - 8 * math.sin((hour - 9) / 24 * 2 * math.pi) + number * 4 + rng.gauss(0, 1.5)
				battery -= 0.35 / 144  # about a third of a point a day
				if moment == start + timedelta(days=days * 2 // 3):
					battery = 100.0  # a new battery
				pct = int(round(battery))
				rows.append((moment, "%s,%s,%.2f,%.2f,%d," % (moment.isoformat(timespec="seconds"), address, temperature, min(max(humidity, 5), 95), pct)))
			moment += timedelta(minutes=10)
	rows.sort(key=lambda item: item[0])
	with open(path, "w", encoding="utf-8", newline="") as f:
		f.write(HEADER + "\n")
		for moment, line in rows:
			f.write(line + "\n")
	return len(rows)


if __name__ == "__main__":
	if len(sys.argv) < 2:
		raise SystemExit(__doc__)
	count = make(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 120, int(sys.argv[3]) if len(sys.argv) > 3 else 3)
	print("%d rows written" % count)

``n
## File: stubs.py
`py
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

``n
## File: test_advanced.py
`py
"""The advanced settings of a sensor: the form values, the preview of what would be written, the offsets that are
suggested from the readings, and the windows."""
import json
import math
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from stubs import ANSWERS, BEEPS, LOG, MESSAGES, UI  # noqa: E402
from XiaomiThermoStat import advanced, advdialog, calibration, deviceclient, devicecfg, devices, hwdialog  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import Sample  # noqa: E402

from test_settings import Box, fakeSensors, plugin  # noqa: E402,F401

A1, A2, A3 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02", "AA:BB:CC:DD:EE:03"
# Read from the sensors of the author; the web page showed the same values.
MYTHERMO2 = {
	devicecfg.CMD_CONFIG: bytes.fromhex("59 07 B0 0A 06 51 05 A9 31 C8 0A B4 00"),
	devicecfg.CMD_SENSOR: bytes.fromhex("5C 44 00 00 10 27 00 00 6C EE 48 FE 87 08 C3 00 E0 01"),
	devicecfg.CMD_TIME: bytes.fromhex("2B 68 26 6B 64 4A 26 6B"),
	devicecfg.CMD_NAME: b"MyThermo2",
}
BEDROOM = {
	devicecfg.CMD_CONFIG: bytes.fromhex("59 07 30 0A 06 50 05 A9 31 31 0E B4 00"),
	devicecfg.CMD_SENSOR: bytes.fromhex("5C 44 00 00 10 27 00 00 6C EE 00 00 87 08 C3 00 E0 01"),
	devicecfg.CMD_NAME: b"Bedroom",
}
HEX = lambda data: data.hex(" ").upper()  # noqa: E731


def test_the_values_of_the_form_are_those_that_the_sensor_holds():
	snapshot = advanced.snapshotFrom(MYTHERMO2)
	edits = advanced.editsOf(snapshot)
	assert edits == advanced.Edits(5062.5, 5, 180, 0.0, -4.4, True, 169, True, "MyThermo2")
	assert snapshot.clock == 1797679147 and snapshot.writable
	assert advanced.editsOf(advanced.snapshotFrom(BEDROOM)).screenOff is False
	assert advanced.snapshotFrom({}) is None and advanced.snapshotFrom({devicecfg.CMD_CONFIG: b"\x59"}) is None
	only = advanced.snapshotFrom({devicecfg.CMD_CONFIG_ALT: MYTHERMO2[devicecfg.CMD_CONFIG]})
	assert advanced.editsOf(only).tempOffset == 0.0 and only.name == "" and only.clock is None


def test_a_chip_with_other_numbers_counts_the_zero_offsets_as_read_as_no_change():
	other = dict(MYTHERMO2)
	other[devicecfg.CMD_SENSOR] = bytes.fromhex("10 27 00 00 10 27 00 00 6C EE 48 FE 87 08 C3 00 E0 01")  # slope 100
	assert advanced.editsOf(advanced.snapshotFrom(other)).humOffset == 0.0


def test_without_a_change_the_command_is_what_the_web_page_sent():
	# The log of the web page: Custom config HEX string 5507b00a065105a931c80ab4 (MyThermo2) and
	# 5507300a065005a931310eb4 (Bedroom).
	for replies, page in ((MYTHERMO2, "5507b00a065105a931c80ab4"), (BEDROOM, "5507300a065005a931310eb4")):
		snapshot = advanced.snapshotFrom(replies)
		assert advanced.configCommand(snapshot, advanced.editsOf(snapshot)).hex() == page
		assert advanced.sensorCommand(snapshot, advanced.editsOf(snapshot)) is None
		assert advanced.nameCommand(snapshot, advanced.editsOf(snapshot)) is None
		assert advanced.changeLines(snapshot, advanced.editsOf(snapshot)) == []


def test_each_change_goes_into_its_own_bytes():
	snapshot = advanced.snapshotFrom(BEDROOM)
	edits = advanced.editsOf(snapshot)._replace(advertisingMs=5000.0, measureFactor=4, averaging=24, screenOff=True, txPower=191)
	# flags2 0x30 gets the bit of the screen; 5000 / 62.5 = 80 = 0x50; 4; 191 = 0xBF; 24 = 0x18
	assert advanced.configCommand(snapshot, edits).hex() == "5507b00a065004bf31310e18"
	edits = advanced.editsOf(snapshot)._replace(bt5phy=False)
	assert advanced.configCommand(snapshot, edits).hex() == "5507100a065005a931310eb4"
	edits = advanced.editsOf(snapshot)._replace(humOffset=-4.4, tempOffset=0.25)
	assert advanced.sensorCommand(snapshot, edits) == bytes([0x25]) + bytes.fromhex("5C 44 00 00 10 27 00 00 85 EE 48 FE")
	assert advanced.nameCommand(snapshot, advanced.editsOf(snapshot)._replace(name="  Hall  ")) == b"\x01Hall"
	assert advanced.nameCommand(snapshot, advanced.editsOf(snapshot)._replace(name="A very long name")) == b"\x01A very long name"[:12]
	assert advanced.nameCommand(snapshot, advanced.editsOf(snapshot)._replace(name="   ")) is None


def test_values_that_the_sensor_could_not_take_are_refused():
	snapshot = advanced.snapshotFrom(BEDROOM)
	for changes in (dict(measureFactor=1), dict(measureFactor=26), dict(averaging=256), dict(advertisingMs=0.0), dict(advertisingMs=20000.0)):
		with pytest.raises(ValueError):
			advanced.configCommand(snapshot, advanced.editsOf(snapshot)._replace(**changes))


def test_the_preview_says_what_changes_and_that_nothing_is_sent():
	snapshot = advanced.snapshotFrom(MYTHERMO2)
	assert advanced.previewLines(snapshot, advanced.editsOf(snapshot)) == ["Nothing was changed."]
	edits = advanced.editsOf(snapshot)._replace(advertisingMs=5000.0, humOffset=-4.0, name="Study")
	text = "\n".join(advanced.previewLines(snapshot, edits))
	assert "Advertising interval: 5062.5 ms to 5000 ms" in text and "Humidity offset: -4.40 to -4.00" in text
	assert "Name: MyThermo2 to Study" in text and "nothing is sent now" in text
	assert "Device configuration: 55 07 B0 0A 06 50" in text and "Sensor settings: 25 5C 44 00 00 10 27 00 00 6C EE 70 FE\n" in text
	assert "Name (the sensor restarts after it): 01 53 74 75 64 79" in text
	old = dict(MYTHERMO2)
	old[devicecfg.CMD_CONFIG] = bytes.fromhex("43 85 10 00 00 28 04 A9 31 31 04 B4")
	older = advanced.snapshotFrom(old)
	assert not older.writable
	assert "older than 5" in "\n".join(advanced.previewLines(older, advanced.editsOf(older)._replace(averaging=9)))


def test_the_transmit_powers_are_listed_from_the_strongest():
	choices = advanced.txChoices(169)
	assert choices[0] == (63, "+10.46 dBm") and choices[-1] == (128, "-50 dBm") and (169, "+0.04 dBm") in choices
	assert advanced.txChoices(7)[0] == (7, "? (raw 7)")


def test_what_was_read_is_kept_for_the_table_of_the_sensors(tmp_path):
	info = advanced.makeInfo(advanced.snapshotFrom(MYTHERMO2), 1797679147.9)
	assert dict(info) == {
		"fw": 0x59, "hw": 10, "adv": 81, "factor": 5, "averaging": 180, "tx": 169, "flags2": 0xB0,
		"tempOffset": 0, "humOffset": -440, "readAt": 1797679147}
	assert advanced.offsetsText(info) == "Temperature +0.00, humidity -4.40" and advanced.offsetsText(()) == ""
	path = str(tmp_path / "d.json")
	items = [Device(A1, "Kitchen", info=info), Device(A2)]
	devices.save(path, items)
	assert devices.load(path) == items and "info" not in json.load(open(path))["devices"][1]
	assert items[0].infoValue("humOffset") == -440 and items[1].infoValue("humOffset") is None
	data = json.load(open(path))
	data["devices"][0]["info"] = {"fw": 1, "bad": "x", "flag": True, "two": 2.5}
	json.dump(data, open(path, "w"))
	assert devices.load(path)[0].info == (("fw", 1),)


def test_the_offsets_are_shown_in_the_row_of_the_sensor(plugin):
	plugin.setDevices([Device(A1, "Kitchen", info=advanced.makeInfo(advanced.snapshotFrom(MYTHERMO2), 1.0)), Device(A2)])
	sensors = fakeSensors(plugin)
	assert [row[5] for row in sensors.deviceList.rows] == ["Temperature +0.00, humidity -4.40", ""]


# The offsets suggested from the readings ------------------------------------------------------------------

def readings(address, temperatureBias, humidityBias, count=120, noise=0.02):
	return [
		Sample(1.8e9 + i * 60, address, 24.0 + math.sin(i / 15) + temperatureBias + noise * math.sin(i * 7.3),
			55.0 + 3 * math.sin(i / 20) + humidityBias + noise * math.cos(i * 5.1))
		for i in range(count)
	]


def test_a_sensor_that_reads_higher_gets_the_opposite_change_of_its_offset():
	result = calibration.compare({A1: readings(A1, 0.0, 0.0), A2: readings(A2, 0.4, -1.0), A3: readings(A3, -0.1, 2.0)})
	fits = {fit.address: fit for fit in result.fits}
	assert result.problem == "" and result.buckets == 120 and result.reference == "median"
	assert fits[A1].tempChange == 0.0 and fits[A1].humChange == 0.0  # the sensor in the middle is the reference
	assert fits[A2].tempDiff == pytest.approx(0.4, abs=0.01) and fits[A2].tempChange == pytest.approx(-0.4, abs=0.01)
	assert fits[A2].humChange == pytest.approx(1.0, abs=0.02) and fits[A3].humChange == pytest.approx(-2.0, abs=0.02)
	assert fits[A3].tempChange == pytest.approx(0.1, abs=0.01)
	assert result.groupTempRange > 1.5


def test_the_average_can_be_the_reference_and_small_differences_are_left_alone():
	average = calibration.compare(
		{A1: readings(A1, 0.0, 0.0), A2: readings(A2, 0.3, 0.0), A3: readings(A3, -0.3, 0.0)}, "average")
	assert all(abs(fit.tempChange) < 0.31 for fit in average.fits) and sum(fit.tempDiff for fit in average.fits) == pytest.approx(0, abs=0.01)
	quiet = calibration.compare({A1: readings(A1, 0.0, 0.0), A2: readings(A2, 0.02, 0.1), A3: readings(A3, -0.01, -0.1)})
	assert all(fit.tempChange == 0.0 and fit.humChange == 0.0 for fit in quiet.fits)  # below what is worth changing




# The window ----------------------------------------------------------------------------------------------

class Ctl(Box):
	def __init__(self, value=None):
		Box.__init__(self, value)
		self.enabled = True
		self.range = None
		self.texts = []

	def Enable(self, flag=True):
		self.enabled = flag

	def SetRange(self, low, high):
		self.range = (low, high)

	def SetInsertionPoint(self, position):
		pass

	def Set(self, texts):
		self.texts = list(texts)

	def SetSelection(self, index):
		self.value = index


def advancedDialog(monkeypatch, owner=None, devicesList=()):
	started = []
	monkeypatch.setattr(deviceclient, "read", lambda address, onDone, commands=None, cancel=None, log=None, device=None, records=0: started.append(address))
	d = advdialog.SensorAdvancedDialog(None, "Bedroom", A2, owner, devicesList)
	for name in (
		"statusEdit", "advertisingEdit", "factorEdit", "measureEdit", "averagingEdit", "recordEdit", "tempOffsetEdit",
		"humOffsetEdit", "screenOffCheck", "txChoice", "bt5Check", "nameEdit", "clockEdit", "clockCorrectionEdit",
	):
		setattr(d, name, Ctl(""))
	d.suggestTempButton, d.suggestHumButton, d.recordsButton = Ctl(), Ctl(), Ctl()
	d.Layout = lambda: None
	d._controls = [d.advertisingEdit, d.factorEdit, d.tempOffsetEdit, d.suggestTempButton, d.suggestHumButton]
	d.shown = []
	for button in (d.suggestTempButton, d.suggestHumButton):
		button.Show = lambda flag, button=button: button.__setattr__("visible", flag)
	return d, started


def test_the_form_is_filled_with_what_was_read_and_the_other_values_are_calculated(monkeypatch):
	UI.clear()
	d, started = advancedDialog(monkeypatch)
	assert started == [A2] and d._busy
	d._onResult(d._token, deviceclient.ReadResult(MYTHERMO2))
	assert (d.advertisingEdit.value, d.factorEdit.value, d.averagingEdit.value) == (5062.5, 5, 180)
	assert (d.tempOffsetEdit.value, d.humOffsetEdit.value) == (0.0, -4.4) and d.screenOffCheck.value is True
	assert d.measureEdit.value == "25.312 s" and d.recordEdit.value == "75.9 minutes"
	assert d.txChoice.texts[d.txChoice.value] == "+0.04 dBm" and d.bt5Check.value is True and d.nameEdit.value == "MyThermo2"
	assert dict(d.info)["humOffset"] == -440 and d.advertisingEdit.enabled and d.clockEdit.focused
	assert "Firmware version: 5.9" in d.statusEdit.value and UI[-1] == "Reading finished"
	assert d.edits() == advanced.editsOf(advanced.snapshotFrom(MYTHERMO2))
	d.factorEdit.value = 4
	d.averagingEdit.value = 0
	d.onCalculated(None)
	assert d.measureEdit.value == "20.25 s" and d.recordEdit.value == "no recording"


def test_a_failed_reading_is_shown_in_the_status_and_the_form_stays_off(monkeypatch):
	d, started = advancedDialog(monkeypatch)
	d._onResult(d._token, deviceclient.ReadResult({}, deviceclient.FAILED, "TimeoutError: x"))
	assert "TimeoutError: x" in d.statusEdit.value and d.statusEdit.focused and d.info == ()
	d._busy = False
	d._start()
	assert d.advertisingEdit.enabled is False
	d._onResult(d._token, deviceclient.ReadResult({devicecfg.CMD_NAME: b"x"}))
	assert "did not send its configuration" in d.statusEdit.value and d._snapshot is None


def test_the_preview_shows_the_bytes_and_the_write_buttons_only_say_that_they_do_not_work_yet(monkeypatch):
	d, started = advancedDialog(monkeypatch)
	d.onPreview(None)  # nothing was read yet
	assert not MESSAGES or MESSAGES[-1][1] != "Preview the changes"
	d._onResult(d._token, deviceclient.ReadResult(BEDROOM))
	d.screenOffCheck.value = True
	MESSAGES.clear()
	d.onPreview(None)
	assert "Screen off: off to on" in MESSAGES[-1][0] and "Device configuration: 55 07 B0 0A 06 50" in MESSAGES[-1][0]
	d.factorEdit.value = 99
	d.onPreview(None)
	assert "out of range" in MESSAGES[-1][0]







def test_two_sensors_or_too_few_moments_give_no_suggestion():
	two = calibration.compare({A1: readings(A1, 0, 0), A2: readings(A2, 1, 1)})
	assert two.problem == "sensors" and "At least three sensors" in calibration.suggest(two, A1, False, 0.0, 24)[0]
	few = calibration.compare({A1: readings(A1, 0, 0, 5), A2: readings(A2, 1, 1, 5), A3: readings(A3, 0, 0, 5)})
	text, new = calibration.suggest(few, A1, False, 0.0, 24)
	assert few.problem == "buckets" and "Only 5 moments" in text and new is None
	apart = calibration.compare({A1: readings(A1, 0, 0), A2: readings(A2, 1, 1), A3: [
		s._replace(when=s.when + 86400 * 3) for s in readings(A3, 0, 0)]})
	assert apart.problem == "buckets"  # they were not side by side at the same time


def test_the_question_gives_the_difference_the_period_and_the_new_offset():
	result = calibration.compare({A1: readings(A1, 0.0, 0.0), A2: readings(A2, 0.4, -1.0), A3: readings(A3, -0.1, 2.0)})
	text, new = calibration.suggest(result, A2, False, 0.0, 24)
	assert new == pytest.approx(-0.4, abs=0.01)
	assert "In the last 1 day this sensor read +0.40 degrees compared with the median of the sensors (120 comparisons)." in text
	assert text.endswith("Change the temperature offset from +0.00 to -0.40?")
	text, new = calibration.suggest(result, A2, True, -4.4, 72)
	assert new == pytest.approx(-3.4, abs=0.02) and "last 3 days" in text and "-1.00 percent" in text
	assert "Change the humidity offset from -4.40 to -3.40?" in text and "Adjust the temperature first" in text
	text, new = calibration.suggest(result, A1, False, 0.0, 24)
	assert new is None and text.endswith("No change of the offset is worth making.")
	assert calibration.suggest(result, "AA:00", False, 0.0, 24)[1] is None


def test_the_buttons_that_suggest_offsets_are_shown_only_when_three_sensors_were_read(monkeypatch):
	read = {"info": (("tempOffset", 0), ("humOffset", 0))}
	devicesList = [Device(A1, "Kitchen", **read), Device(A2, "Bedroom"), Device(A3, "Hall")]
	d, started = advancedDialog(monkeypatch, None, devicesList)
	d._onResult(d._token, deviceclient.ReadResult(BEDROOM))
	assert d.suggestTempButton.visible is False and d.suggestHumButton.visible is False  # Hall was never read
	assert d.suggestTempButton.enabled is False and d.suggestHumButton.enabled is False
	d._devices = [Device(A1, "Kitchen", **read), Device(A2, "Bedroom"), Device(A3, "Hall", **read)]
	d._busy = False
	d._start()
	d._onResult(d._token, deviceclient.ReadResult(BEDROOM))
	assert d.suggestTempButton.visible is True and d.suggestHumButton.visible is True
	assert d.suggestTempButton.enabled is True and d.suggestHumButton.enabled is True


def suggestionDialog(monkeypatch, biases):
	import time as _time
	now = _time.time()
	rows = {a: [Sample(now - 7200 + i * 60, a, 24.0 + math.sin(i / 15) + bias[0], 55.0 + bias[1]) for i in range(100)] for a, bias in biases.items()}
	store = SimpleNamespace(sensors=lambda: {
		a: SimpleNamespace(between=lambda start, end, a=a: [s for s in rows[a] if s.when >= start]) for a in rows})
	read = (("tempOffset", 0), ("humOffset", -440))
	devicesList = [Device(a, a, info=read) for a in biases]
	d, started = advancedDialog(monkeypatch, SimpleNamespace(store=store), devicesList)
	d._onResult(d._token, deviceclient.ReadResult(MYTHERMO2))
	return d


def test_the_suggested_temperature_offset_is_put_into_the_form_after_the_question(monkeypatch):
	d = suggestionDialog(monkeypatch, {A1: (0.0, 0.0), A2: (0.4, 0.0), A3: (-0.1, 0.0)})
	assert d.suggestTempButton.visible is True
	MESSAGES.clear()
	ANSWERS[:] = [8]  # no
	d.onSuggestTemperature(None)
	assert "Change the temperature offset from +0.00 to -0.40?" in MESSAGES[-1][0] and d.tempOffsetEdit.value == 0.0
	ANSWERS[:] = [2]  # yes
	d.onSuggestTemperature(None)
	assert d.tempOffsetEdit.value == pytest.approx(-0.4, abs=0.01) and d.tempOffsetEdit.focused


def test_the_suggestion_for_the_humidity_starts_from_the_offset_that_the_sensor_has(monkeypatch):
	d = suggestionDialog(monkeypatch, {A1: (0.0, 0.0), A2: (0.0, -1.0), A3: (0.0, 2.0)})
	ANSWERS[:] = [2]
	d.onSuggestHumidity(None)
	assert d.humOffsetEdit.value == pytest.approx(-3.4, abs=0.02)  # it was -4.40 in the sensor
	MESSAGES.clear()
	d.humOffsetEdit.value = 7.0  # what is typed in the field does not matter: the sensor holds -4.40
	ANSWERS[:] = [2]
	d.onSuggestHumidity(None)
	assert "from -4.40 to -3.40" in MESSAGES[-1][0]


def test_without_a_difference_worth_a_change_there_is_only_a_message(monkeypatch):
	d = suggestionDialog(monkeypatch, {A1: (0.0, 0.0), A2: (0.01, 0.0), A3: (-0.01, 0.0)})
	MESSAGES.clear()
	d.onSuggestTemperature(None)
	assert "No change of the offset is worth making." in MESSAGES[-1][0] and d.tempOffsetEdit.value == 0.0


# The reading windows -------------------------------------------------------------------------------------------

def test_the_texts_of_the_errors():
	assert "Wait a few seconds" in hwdialog.errorText(deviceclient.ReadResult({}, deviceclient.BUSY))
	assert "could not be loaded" in hwdialog.errorText(deviceclient.ReadResult({}, deviceclient.UNAVAILABLE))
	text = hwdialog.errorText(deviceclient.ReadResult({}, deviceclient.FAILED, "TimeoutError: x"))
	assert "TimeoutError: x" in text and "PVVX web page" in text and "Bluetooth audio" in text
	assert "Bluetooth audio" in hwdialog.connectingText()


def test_an_old_result_and_a_result_after_closing_are_ignored(monkeypatch):
	d, started = advancedDialog(monkeypatch)
	d._onResult(d._token - 1, deviceclient.ReadResult(MYTHERMO2))
	assert d._snapshot is None and d._busy
	d._closed = True
	d._onResult(d._token, deviceclient.ReadResult(MYTHERMO2))
	assert d._snapshot is None


def test_an_error_is_logged_with_the_temp_prefix_and_a_second_start_while_reading_is_refused(monkeypatch):
	UI.clear()
	LOG.clear()
	d, started = advancedDialog(monkeypatch)
	d._start()
	assert UI[-1] == "Still reading the sensor" and len(started) == 1
	d._onResult(d._token, deviceclient.ReadResult({}, deviceclient.FAILED, "TimeoutError: not found"))
	assert LOG[-1] == ("info", "XiaomiThermoStat: TEMP sensor read failed: failed TimeoutError: not found")
	assert UI[-1] == "Reading failed" and not d._busy


def test_a_failed_second_reading_leaves_the_form_usable(monkeypatch):
	d, started = advancedDialog(monkeypatch)
	d._onResult(d._token, deviceclient.ReadResult(MYTHERMO2))
	d.onRead(None)
	assert d.advertisingEdit.enabled is False
	d._onResult(d._token, deviceclient.ReadResult({}, deviceclient.FAILED, "x"))
	assert d.advertisingEdit.enabled is True and d.statusEdit.focused


def test_closing_cancels_the_attempts_and_stops_the_beeps_and_a_beep_sounds_while_reading(monkeypatch):
	started = []
	monkeypatch.setattr(deviceclient, "read", lambda address, onDone, commands=None, cancel=None, log=None, device=None, records=0: started.append(cancel))
	d = advdialog.SensorAdvancedDialog(None, "Bedroom", A2)
	BEEPS.clear()
	d.onBeepTimer(None)
	assert len(BEEPS) == 1
	monkeypatch.setattr(advdialog.wx.Dialog, "EndModal", lambda self, code: None, raising=False)
	d.onClose(None)
	assert started[0].is_set() and d._closed
	d.onBeepTimer(None)
	assert len(BEEPS) == 1


def test_the_window_gives_the_device_of_the_scanner_and_the_log_function_to_the_client(monkeypatch):
	seen = []
	monkeypatch.setattr(deviceclient, "read", lambda address, onDone, commands=None, cancel=None, log=None, device=None, records=0: seen.append((commands, device, log, records)))
	owner = SimpleNamespace(bleDevice=lambda address: ("device of", address), diagnostic=lambda text: None)
	d = advdialog.SensorAdvancedDialog(None, "Bedroom", A2, owner)
	assert seen == [(devicecfg.READ_COMMANDS, ("device of", A2), owner.diagnostic, 0)]


def test_the_memory_records_are_shown_in_the_status_field_and_the_form_stays(monkeypatch):
	d, started = advancedDialog(monkeypatch)
	d._onResult(d._token, deviceclient.ReadResult(MYTHERMO2))
	seen = []
	monkeypatch.setattr(deviceclient, "read", lambda address, onDone, commands=None, cancel=None, log=None, device=None, records=0: seen.append((commands, records)))
	d.onRecords(None)
	assert seen == [((devicecfg.CMD_TIME,), 50)] and d.advertisingEdit.enabled is False
	data = bytes.fromhex("01 00 9A 28 27 6B 8B 0C 55 1C E3 0B")
	d._onResult(d._token, deviceclient.ReadResult({devicecfg.CMD_TIME: (1797794970).to_bytes(4, "little")}, records=(data,)))
	assert d.statusEdit.value.startswith("Memory records (command 0x35)\n1 records read of 50 asked for")
	assert "32.11 degrees, 72.53 percent, 3043 mV" in d.statusEdit.value
	assert d.advertisingEdit.enabled is True and d.advertisingEdit.value == 5062.5 and d.statusEdit.focused
	d.onRead(None)
	assert seen[-1] == (devicecfg.READ_COMMANDS, 0)


def writeSensor(monkeypatch, tmp_path, stored=None, ignore=False, drop=False, change=None, clock=False, reset=False):
	"""A fake sensor that keeps what is written, and a window that has read it."""
	state = {"values": {code: bytearray(value) for code, value in MYTHERMO2.items()}, "writes": []}

	class Client:
		def __init__(self, target, timeout=None):
			pass

		async def connect(self):
			pass

		async def disconnect(self):
			pass

		async def start_notify(self, uuid, handler):
			self.handler = handler

		async def stop_notify(self, uuid):
			pass

		async def write_gatt_char(self, uuid, data, response=None):
			code = data[0]
			state.setdefault("sent", []).append(bytes(data))
			if code == devicecfg.CMD_CFG_DEFAULT:
				state["values"][0x55][:] = BEDROOM[devicecfg.CMD_CONFIG]
				self.handler(None, bytearray([0x55]) + state["values"][0x55])
				return
			if code == devicecfg.CMD_SENSOR_DEFAULT:
				state["values"][0x25][:12] = BEDROOM[devicecfg.CMD_SENSOR][:12]
				self.handler(None, bytearray([0x26]) + state["values"][0x25])
				return
			value = state["values"].get(code)
			if len(data) > 1:
				state["writes"].append(bytes(data))
				if drop:
					raise OSError("gone")
				if not ignore:
					if code == devicecfg.CMD_NAME:
						value[:] = data[1:]
					else:
						start = 1 if code == devicecfg.CMD_CONFIG else 0
						value[start:start + len(data) - 1] = data[1:]
			if value is not None:
				self.handler(None, bytearray([code]) + value)

	async def find(address, timeout=None):
		return None

	monkeypatch.setitem(sys.modules, "bleak", SimpleNamespace(
		BleakClient=Client, BleakScanner=SimpleNamespace(find_device_by_address=find)))
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.01)
	real = deviceclient.read
	d, started = advancedDialog(monkeypatch, SimpleNamespace(store=SimpleNamespace(folder=str(tmp_path))))
	d._onResult(d._token, deviceclient.ReadResult(MYTHERMO2))
	done, got = threading.Event(), []

	def read(address, onDone, commands, **kwargs):
		real(address, lambda result: (got.append(result), done.set()), commands, **kwargs)

	monkeypatch.setattr(deviceclient, "read", read)
	if stored is not None:
		state["values"][devicecfg.CMD_SENSOR] = bytearray(stored)
	for name, value in (change or {}).items():
		getattr(d, name).value = value
	MESSAGES.clear()
	ANSWERS[:] = [2]
	(d.onSetClock if clock else d.onReset if reset else d.onWrite)(None)
	if d._busy:
		assert done.wait(10)
		d._onResult(d._token, got[0])
	return d, state


HUM = {"humOffsetEdit": -4.0}


def test_every_kind_of_change_is_backed_up_written_and_read_back(monkeypatch, tmp_path):
	change = {"humOffsetEdit": -4.0, "tempOffsetEdit": 0.25, "factorEdit": 4, "screenOffCheck": False, "nameEdit": "Study"}
	d, state = writeSensor(monkeypatch, tmp_path, change=change)
	assert [w[0] for w in state["writes"]] == [0x25, 0x55, 0x01]
	assert state["writes"][0] == bytes.fromhex("25 5C 44 00 00 10 27 00 00 85 EE 70 FE")
	assert state["writes"][1] == bytes.fromhex("55 07 30 0A 06 51 04 A9 31 C8 0A B4")
	assert state["writes"][2] == b"\x01Study"
	assert d.statusEdit.value.startswith("Written and checked") and UI[-1] == "Written and checked"
	assert d.humOffsetEdit.value == -4.0 and d.nameEdit.value == "Study" and dict(d.info)["factor"] == 4
	backup = (tmp_path / "config-backups.txt").read_text(encoding="utf-8")
	assert "before 0x25: 5C 44" in backup and "before 0x55: 59 07 B0" in backup and "before 0x01" in backup


def test_only_what_changed_is_written_and_an_interval_is_rounded_to_its_steps(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, change={"advertisingEdit": 5010.0})
	assert [w[0] for w in state["writes"]] == [0x55] and state["writes"][0][5] == 80
	assert d.statusEdit.value.startswith("Written and checked") and d.advertisingEdit.value == 5000.0


def test_a_sensor_that_ignores_the_write_is_reported(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, ignore=True, change=HUM)
	assert d.statusEdit.value.startswith("The sensor did not take") and "-4.40 to -4.00" in d.statusEdit.value
	assert d.humOffsetEdit.value == -4.4


def test_nothing_is_written_when_the_sensor_changed_since_it_was_read(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, stored=BEDROOM[devicecfg.CMD_SENSOR], change=HUM)
	assert state["writes"] == [] and "changed since" in d.statusEdit.value and UI[-1] == "Writing failed"
	assert not (tmp_path / "config-backups.txt").exists()


def test_nothing_is_written_when_the_backup_cannot_be_saved(monkeypatch, tmp_path):
	(tmp_path / "file").write_text("x")
	d, state = writeSensor(monkeypatch, tmp_path / "file", change=HUM)
	assert state["writes"] == [] and "could not be saved" in d.statusEdit.value


def test_a_connection_that_drops_while_writing_leaves_the_form_off(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, drop=True, change=HUM)
	assert "may or may not" in d.statusEdit.value and d._snapshot is None and d.advertisingEdit.enabled is False


def test_without_a_change_nothing_is_started(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path)
	assert state["writes"] == [] and "Nothing was changed" in MESSAGES[-1][0] and not d._busy


def test_the_clock_is_set_to_the_local_time_and_the_other_fields_stay(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, change=HUM, clock=True)
	assert [w[0] for w in state["writes"]] == [0x23] and len(state["writes"][0]) == 5
	offset = time.localtime().tm_gmtoff or 0
	assert abs(int.from_bytes(state["writes"][0][1:], "little") - time.time() - offset) < 5
	assert d.statusEdit.value.startswith("Clock set. Difference now +0 s, before ")
	assert d.humOffsetEdit.value == -4.0 and d.clockEdit.value == "+0 s"


def test_the_clock_correction_is_suggested_and_written_as_ticks():
	sensorNow = 1797671524 + 211060
	replies = dict(MYTHERMO2)
	replies[devicecfg.CMD_TIME] = sensorNow.to_bytes(4, "little") + (1797671524).to_bytes(4, "little")
	replies[devicecfg.CMD_TADJUST] = (16000000).to_bytes(4, "little")
	snapshot = advanced.snapshotFrom(replies)
	new = advanced.suggestCorrection(snapshot, sensorNow - 175, 0)
	assert new == pytest.approx(-71.64, abs=0.05)
	wanted = advanced.normalized(advanced.editsOf(snapshot)._replace(clockCorrection=new))
	[command] = advanced.writeCommands(snapshot, wanted)
	assert command[0] == 0x24 and int.from_bytes(command[1:], "little", signed=True) == pytest.approx(13267, abs=10)
	replies[devicecfg.CMD_TADJUST] = (16000000 + int.from_bytes(command[1:], "little")).to_bytes(4, "little")
	assert advanced.changeLines(advanced.snapshotFrom(replies), wanted) == []
	assert advanced.suggestCorrection(snapshot._replace(clockSetAt=sensorNow - 3600), sensorNow, 0) is None


def test_a_reset_gives_the_defaults_and_saves_them_to_the_sensor(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, reset=True)
	assert [s[0] for s in state["sent"] if s[0] in (0x56, 0x26)] == [0x56, 0x26]
	assert [w for w in state["writes"]] == [bytes([0x25]) + BEDROOM[devicecfg.CMD_SENSOR][:12]]  # saved, not only in RAM
	assert d.statusEdit.value.startswith("Reset done") and d.humOffsetEdit.value == 0.0 and d.screenOffCheck.value is False
	assert "before 0x55: 59 07 B0" in (tmp_path / "config-backups.txt").read_text(encoding="utf-8")


def test_the_windows_can_be_built(monkeypatch):
	monkeypatch.setattr(deviceclient, "read", lambda *a, **k: None)
	assert advdialog.SensorAdvancedDialog(None, "Bedroom", A2) is not None

``n
## File: test_alerts.py
`py
"""The rules of the alerts, their settings and messages, and the sound files."""
import wave

import pytest

from stubs import BEEPS, CONF_DEFAULTS, LOG, WAVES  # noqa: E402
from XiaomiThermoStat import alerts, alertsounds  # noqa: E402
from XiaomiThermoStat.alerts import AlertEngine, AlertSettings, Event  # noqa: E402
from XiaomiThermoStat.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
HIGH = Limits(tempHigh=30.0)
RULES = AlertSettings(enabled=True, holdSeconds=60, cooldownMinutes=30, notifyNormal=True, silentMinutes=15)


def feed(engine, now, temperature, humidity=50.0, limits=HIGH, settings=RULES, address=A1):
	return engine.evaluate(address, now, temperature, humidity, limits, settings)


def test_units_and_conversions():
	assert alerts.toDisplay(25.0, True) == 77.0 and alerts.toDisplay(25.0, False) == 25.0
	assert alerts.fromDisplay(86.0, True) == 30.0 and alerts.fromDisplay(77.5, True) == 25.28
	assert alerts.deltaToDisplay(1.0, True) == 1.8 and alerts.deltaFromDisplay(1.8, True) == 1.0
	for celsius in (-40.0, 0.0, 18.5, 30.0, 100.0):
		assert alerts.fromDisplay(alerts.toDisplay(celsius, True), True) == pytest.approx(celsius, abs=0.01)


def test_settings_are_saved_and_loaded_with_the_numbers_of_the_limits_that_are_off():
	section = dict(CONF_DEFAULTS)
	assert alerts.loadSettings(section) == AlertSettings()
	settings = AlertSettings(
		enabled=True, limits=Limits(30.0, None, 70.0, None), values=Limits(30.0, 19.5, 70.0, 35.0), silentOn=True,
		silentMinutes=20, notifyNormal=True, speak=False, beep=True, sounds=True, holdSeconds=90, tempMargin=1.0,
		humMargin=5.0, cooldownMinutes=10, reminderMinutes=15,
		soundFiles=(("tempHigh", "a.wav"), ("normal", "b.wav")))
	alerts.saveSettings(section, settings)
	assert alerts.loadSettings(section) == settings
	assert section["alertTempLowOn"] is False and section["alertTempLow"] == 19.5
	assert section["alertSoundTempLow"] == "" and section["alertSoundNormal"] == "b.wav"
	assert settings.soundFile("normal") == "b.wav" and settings.soundFile("silent") == ""
	assert set(alerts.CONFIG_SPEC) == {key for key in CONF_DEFAULTS if key.startswith("alert")}


def test_limits_of_a_sensor_and_the_rule_for_a_value_beyond_them():
	defaults = AlertSettings(limits=Limits(tempHigh=30.0))
	own = Limits(humLow=25.0)
	assert alerts.limitsOf(Device(A1), defaults) == Limits(tempHigh=30.0)
	assert alerts.limitsOf(Device(A1, alertMode=MODE_OWN, limits=own), defaults) == own
	assert alerts.limitsOf(Device(A1, alertMode=MODE_OFF, limits=own), defaults) == Limits()
	assert Limits().active() is False and own.active() is True
	assert alerts.isOutside(31.0, 50.0, HIGH) and not alerts.isOutside(30.0, 99.0, HIGH)
	assert alerts.isOutside(20.0, 24.0, own) and not alerts.isOutside(20.0, 25.0, own)
	assert not alerts.isOutside(99.0, 99.0, Limits())


def test_an_alert_comes_after_the_hold_time_and_is_not_repeated():
	engine = AlertEngine()
	assert feed(engine, 0, 31.0) == [] and feed(engine, 59, 31.0) == []
	assert feed(engine, 60, 31.5) == [Event(A1, "tempHigh", "alert", 31.5)]
	assert feed(engine, 61, 32.0) == [] and feed(engine, 5000, 32.0) == []


def test_a_short_peak_gives_no_alert_and_the_hold_time_starts_again():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	assert feed(engine, 30, 29.0) == []
	assert feed(engine, 40, 31.0) == [] and feed(engine, 99, 31.0) == []
	assert [e.kind for e in feed(engine, 100, 31.0)] == ["alert"]


def test_no_hold_time_means_at_once_and_a_value_exactly_at_the_limit_is_fine():
	engine = AlertEngine()
	immediate = RULES._replace(holdSeconds=0)
	assert feed(engine, 0, 30.0, settings=immediate) == []
	assert [e.kind for e in feed(engine, 1, 30.1, settings=immediate)] == ["alert"]


def test_back_to_normal_needs_the_margin_and_is_announced_only_if_wanted():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	feed(engine, 60, 31.0)
	assert feed(engine, 70, 29.8) == []  # below the limit but inside the margin of 0.5
	assert feed(engine, 80, 30.5) == []  # still active, nothing new
	assert feed(engine, 90, 29.5) == [Event(A1, "tempHigh", "normal", 29.5)]
	quiet = AlertEngine()
	silent = RULES._replace(notifyNormal=False)
	feed(quiet, 0, 31.0, settings=silent)
	feed(quiet, 60, 31.0, settings=silent)
	assert feed(quiet, 90, 29.0, settings=silent) == []


def test_the_low_limits_work_the_other_way_round():
	engine = AlertEngine()
	low = Limits(humLow=30.0)
	feed(engine, 0, 20.0, 25.0, low)
	assert feed(engine, 60, 20.0, 24.0, low) == [Event(A1, "humLow", "alert", 24.0)]
	assert feed(engine, 70, 20.0, 32.0, low) == []  # inside the margin of 3 percent
	assert feed(engine, 80, 20.0, 33.0, low) == [Event(A1, "humLow", "normal", 33.0)]


def test_the_quiet_time_holds_back_an_alert_that_comes_again_and_its_back_to_normal():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	assert [e.kind for e in feed(engine, 60, 31.0)] == ["alert"]
	assert [e.kind for e in feed(engine, 100, 29.0)] == ["normal"]
	feed(engine, 200, 31.0)
	assert feed(engine, 260, 31.0) == []  # 200 seconds after the last alert: quiet time
	assert feed(engine, 300, 29.0) == []  # it was not announced, so its end is not either
	feed(engine, 2000, 31.0)
	assert [e.kind for e in feed(engine, 2060, 31.0)] == ["alert"]  # the quiet time is over


def test_a_reminder_comes_while_the_value_stays_beyond_the_limit():
	engine = AlertEngine()
	remind = RULES._replace(reminderMinutes=10)
	feed(engine, 0, 31.0, settings=remind)
	assert [e.kind for e in feed(engine, 60, 31.0, settings=remind)] == ["alert"]
	assert feed(engine, 659, 31.0, settings=remind) == []
	assert feed(engine, 660, 32.0, settings=remind) == [Event(A1, "tempHigh", "reminder", 32.0)]
	assert feed(engine, 700, 32.0, settings=remind) == [] and feed(engine, 1260, 32.0, settings=remind)
	assert Event(A1, "tempHigh", "reminder").soundKey == "tempHigh" and Event(A1, "tempHigh", "normal").soundKey == "normal"


def test_a_sensor_that_is_already_out_of_range_gives_one_alert_after_the_start():
	engine = AlertEngine()
	engine.reset(1000.0)
	assert feed(engine, 1000.0, 35.0) == [] and [e.kind for e in feed(engine, 1060.0, 35.0)] == ["alert"]


def test_each_sensor_and_each_limit_has_its_own_state():
	engine = AlertEngine()
	both = Limits(tempHigh=30.0, humHigh=60.0)
	feed(engine, 0, 31.0, 70.0, both)
	feed(engine, 0, 20.0, 70.0, both, address=A2)
	events = feed(engine, 60, 31.0, 70.0, both)
	assert [e.condition for e in events] == ["tempHigh", "humHigh"]
	assert [e.condition for e in feed(engine, 60, 20.0, 70.0, both, address=A2)] == ["humHigh"]


def test_a_limit_that_is_taken_away_and_forgotten_sensors_start_again():
	engine = AlertEngine()
	feed(engine, 0, 31.0)
	assert feed(engine, 60, 31.0, limits=Limits()) == []  # no limit: the pending alert is dropped
	assert feed(engine, 61, 31.0) == [] and [e.kind for e in feed(engine, 121, 31.0)] == ["alert"]
	engine.keep([A2])
	assert feed(engine, 122, 31.0) == []  # forgotten: it waits for the hold time again
	engine.forget(A1)
	engine.reset(0)
	assert feed(engine, 0, 31.0) == []


def test_a_silent_sensor_is_reported_once_and_heard_again_is_announced():
	engine = AlertEngine()
	engine.reset(0.0)
	assert engine.checkSilent(899.0, [A1], RULES) == []
	assert engine.checkSilent(900.0, [A1], RULES) == [Event(A1, "silent", "alert", 900.0)]
	assert engine.checkSilent(2000.0, [A1], RULES) == []
	assert feed(engine, 2100.0, 20.0) == [Event(A1, "silent", "normal")]
	assert engine.checkSilent(2100.0 + 899, [A1], RULES) == []  # counted from the last value heard
	assert [e.condition for e in engine.checkSilent(2100.0 + 3000, [A1], RULES)] == ["silent"]


def test_a_sensor_that_comes_and_goes_does_not_repeat_the_silent_alert_within_the_quiet_time():
	engine = AlertEngine()
	engine.reset(0.0)
	assert len(engine.checkSilent(900.0, [A1], RULES)) == 1
	assert feed(engine, 1000.0, 20.0) == [Event(A1, "silent", "normal")]
	assert engine.checkSilent(1900.0, [A1], RULES) == []  # silent again after 900 seconds, quiet time not over
	assert feed(engine, 2000.0, 20.0) == []  # it was not announced, so "heard again" is not either


def test_messages():
	def say(event, fahrenheit=False):
		return alerts.alertMessage(event, "Kitchen", fahrenheit, 1, 0)

	assert say(Event(A1, "tempHigh", "alert", 31.54)) == "Kitchen: temperature high, 31.5 degrees C"
	assert say(Event(A1, "tempLow", "reminder", 10.0), True) == "Kitchen: temperature low, 50.0 degrees F"
	assert say(Event(A1, "tempHigh", "normal", 29.0)) == "Kitchen: temperature back to normal, 29.0 degrees C"
	assert say(Event(A1, "humHigh", "alert", 75.4)) == "Kitchen: humidity high, 75%"
	assert say(Event(A1, "humLow", "alert", 20.0)) == "Kitchen: humidity low, 20%"
	assert say(Event(A1, "humLow", "normal", 40.0)) == "Kitchen: humidity back to normal, 40%"
	assert say(Event(A1, "silent", "alert", 900.0)) == "Kitchen: no reading for 15 minutes"
	assert say(Event(A1, "silent", "alert", 20.0)) == "Kitchen: no reading for 1 minute"
	assert say(Event(A1, "silent", "normal")) == "Kitchen: heard again"
	assert [key for key, label in alerts.soundEventLabels()] == list(alerts.SOUND_EVENTS)
	assert len(alerts.modeChoices()) == 3 and [alerts.modeColumn(m) for m in (0, 1, 2)] == ["Default", "Own limits", "Off"]


# The sound files ---------------------------------------------------------------------------------------

def makeWave(path, seconds=0.1, rate=8000, content=0):
	with wave.open(str(path), "wb") as sound:
		sound.setnchannels(1)
		sound.setsampwidth(2)
		sound.setframerate(rate)
		sound.writeframes(bytes([content, 0]) * int(rate * seconds))
	return str(path)


def test_a_sound_file_is_checked(tmp_path):
	assert alertsounds.check(makeWave(tmp_path / "ok.wav")) is None
	(tmp_path / "bad.wav").write_bytes(b"not a sound")
	assert "not a WAV" in alertsounds.check(str(tmp_path / "bad.wav"))
	assert "not a WAV" in alertsounds.check(str(tmp_path / "missing.wav"))
	assert "longer than 30" in alertsounds.check(makeWave(tmp_path / "long.wav", seconds=31, rate=100))


def test_a_chosen_file_is_copied_once_and_a_different_file_with_the_same_name_gets_a_number(tmp_path):
	folder = str(tmp_path / "sounds")
	first = makeWave(tmp_path / "alarm.wav", content=1)
	assert alertsounds.install(first, folder) == "alarm.wav"
	assert alertsounds.install(first, folder) == "alarm.wav"
	other = tmp_path / "elsewhere"
	other.mkdir()
	assert alertsounds.install(makeWave(other / "alarm.wav", content=2), folder) == "alarm-2.wav"
	assert sorted(p.name for p in (tmp_path / "sounds").iterdir()) == ["alarm-2.wav", "alarm.wav"]
	assert alertsounds.isStored("alarm.wav") and not alertsounds.isStored(first) and not alertsounds.isStored("")
	assert alertsounds.soundPath(folder, "../alarm.wav") == str(tmp_path / "sounds" / "alarm.wav")


def test_install_all_copies_paths_keeps_names_and_leaves_out_what_cannot_be_copied(tmp_path):
	folder = str(tmp_path / "sounds")
	chosen = makeWave(tmp_path / "high.wav")
	LOG.clear()
	result = alertsounds.installAll(
		{"tempHigh": chosen, "normal": "kept.wav", "silent": str(tmp_path / "gone.wav")}, folder)
	assert result == {"tempHigh": "high.wav", "normal": "kept.wav"}
	assert any(level == "error" for level, text in LOG)
	alertsounds.removeUnused(folder, ["high.wav", "never-there.wav", str(tmp_path / "x.wav")])
	assert not (tmp_path / "sounds" / "high.wav").exists()


def test_the_player_plays_a_file_or_beeps_twice(tmp_path):
	player = alertsounds.AlertPlayer()
	WAVES.clear()
	BEEPS.clear()
	LOG.clear()
	path = makeWave(tmp_path / "a.wav")
	player._run(path)
	assert WAVES == [path] and BEEPS == []
	player._run(None)
	assert len(BEEPS) == 2
	player._run(str(tmp_path / "missing.wav"))  # the file is gone: a beep, and the log says so once
	player._run(str(tmp_path / "missing.wav"))
	assert len(BEEPS) == 6 and [level for level, text in LOG] == ["warning"]
	player.close()
	player._run(path)
	player.play(path)
	assert WAVES == [path] and len(BEEPS) == 6


def test_the_modules_import_only_the_standard_library_modules_that_are_known_to_exist_in_nvda():
	"""NVDA's Python has a cut-down standard library (filecmp is missing): a module-level import of any other
	module could stop the whole add-on from loading, so it must be added here after it was seen to work."""
	import ast
	import os
	import sys
	allowed = {
		"array", "asyncio", "bisect", "csv", "datetime", "functools", "gzip", "heapq", "html", "io", "itertools",
		"json", "math", "operator", "os", "re", "statistics", "string", "tempfile", "threading", "time", "typing",
	}  # gzip was tried in NVDA's Python console; array and itertools are built into python3xx.dll
	folder = os.path.join(os.path.dirname(__file__), "..", "addon", "globalPlugins", "XiaomiThermoStat")
	for name in sorted(os.listdir(folder)):
		if not name.endswith(".py"):
			continue
		with open(os.path.join(folder, name), encoding="utf-8") as f:
			tree = ast.parse(f.read())
		for node in tree.body:
			modules = [a.name for a in node.names] if isinstance(node, ast.Import) else (
				[node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
			for module in modules:
				root = module.split(".")[0]
				assert root not in sys.stdlib_module_names or root in allowed, (name, module)


def test_the_sound_copy_works_without_filecmp_and_shutil(tmp_path):
	source = tmp_path / "a.wav"
	source.write_bytes(b"x" * 200000)
	other = tmp_path / "b.wav"
	other.write_bytes(b"x" * 199999 + b"y")
	assert alertsounds._sameContent(str(source), str(source)) and not alertsounds._sameContent(str(source), str(other))
	assert not alertsounds._sameContent(str(source), str(tmp_path / "none.wav"))
	target = tmp_path / "copy.wav"
	alertsounds._copy(str(source), str(target))
	assert target.read_bytes() == source.read_bytes()

``n
## File: test_alerts_ui.py
`py
"""The alerts inside the plugin, the dialogs of the alerts, the settings panel and the statistics column."""
import json
import threading
import time
from types import SimpleNamespace

import pytest

from stubs import ANSWERS, CONF, MESSAGES, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import alerts, alertsdialogs, decoder, stats  # noqa: E402
from XiaomiThermoStat.alerts import AlertSettings  # noqa: E402
from XiaomiThermoStat.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402
from XiaomiThermoStat.store import Sample  # noqa: E402

from test_alerts import makeWave  # noqa: E402
from test_plugin_smoke import A1, A2, OTHER, SD, plugin  # noqa: E402,F401
from test_settings import Box, FakeList, fakePanel, fakeSensors, keepSensors  # noqa: E402

HOT = {decoder.BTHOME_UUID: bytes.fromhex("40 00 05 02 f4 0c 03 bf 13")}  # 33.16 C, 50.55 %
YES = 2


@pytest.fixture
def clock(monkeypatch):
	now = [1000.0]
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: now[0])
	return now


@pytest.fixture
def played(plugin):
	"""The sounds that the plugin asks for, instead of playing them in a thread."""
	calls = []
	plugin._player.play = lambda path=None: calls.append(path)
	return calls


def alertsOn(plugin, clock, **changes):
	conf = CONF["conf"]["XiaomiThermoStat"]
	conf.update(alertsEnabled=True, alertTempHighOn=True, alertTempHigh=30.0, alertHoldSeconds=60, **changes)
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin.reloadSettings()


def hear(plugin, clock, seconds, data=HOT, address=A1):
	clock[0] += seconds
	plugin._onAdvertisement(address, data, -60)


# The plugin -----------------------------------------------------------------------------------------------

def test_nothing_happens_while_the_alerts_are_off(plugin, clock, played):
	CONF["conf"]["XiaomiThermoStat"].update(alertTempHighOn=True)
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin.reloadSettings()
	for step in (0, 60, 60):
		hear(plugin, clock, step)
	assert UI == [] and played == []


def test_an_alert_is_spoken_and_beeped_after_the_hold_time(plugin, clock, played):
	alertsOn(plugin, clock)
	hear(plugin, clock, 0)
	hear(plugin, clock, 59)
	assert UI == [] and played == []
	hear(plugin, clock, 1)
	assert UI == ["Kitchen: temperature high, 33.2 degrees C"] and played == [None]
	hear(plugin, clock, 10)
	assert len(UI) == 1  # not repeated
	hear(plugin, clock, 10, OTHER, A2)  # another sensor, 20 C: nothing
	assert len(UI) == 1


def test_the_methods_are_used_as_chosen(plugin, clock, played, tmp_path):
	alertsOn(plugin, clock, alertSpeak=False, alertBeep=False, alertPlaySounds=True, alertSoundTempHigh="alarm.wav")
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert UI == [] and played == [str(tmp_path / "XiaomiThermoStat" / "sounds" / "alarm.wav")]
	alertsOn(plugin, clock, alertSpeak=True, alertBeep=False, alertPlaySounds=False)
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert len(UI) == 1 and len(played) == 1  # speech only
	alertsOn(plugin, clock, alertBeep=False, alertPlaySounds=True, alertSoundTempHigh="")
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert played[-1] is None  # no file for the event: the double beep


def test_back_to_normal_is_spoken_when_wanted_and_the_unit_is_the_display_unit(plugin, clock, played):
	alertsOn(plugin, clock, alertNotifyNormal=True, temperatureUnit="fahrenheit")
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert UI[-1] == "Kitchen: temperature high, 91.7 degrees F"
	hear(plugin, clock, 5, OTHER)  # 20 C
	assert UI[-1] == "Kitchen: temperature back to normal, 68.0 degrees F"


def test_a_sensor_with_alerts_off_or_limits_of_its_own(plugin, clock, played):
	alertsOn(plugin, clock)
	plugin.setDevices([Device(A1, "Kitchen", alertMode=MODE_OFF), Device(A2, "Hall", alertMode=MODE_OWN, limits=Limits(tempLow=25.0))])
	hear(plugin, clock, 0)
	hear(plugin, clock, 120)
	assert UI == []  # off
	hear(plugin, clock, 0, OTHER, A2)
	hear(plugin, clock, 60, OTHER, A2)  # 20 C is below its own low limit; the default high limit does not count
	assert UI == ["Hall: temperature low, 20.0 degrees C"]


def test_changing_the_limits_of_a_sensor_starts_its_alerts_again(plugin, clock, played):
	alertsOn(plugin, clock)
	hear(plugin, clock, 0)
	hear(plugin, clock, 30)
	plugin.setDevices([Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=32.0)), Device(A2, "Hall")])
	hear(plugin, clock, 40)  # the hold time of the new limits starts here
	assert UI == []
	hear(plugin, clock, 60)
	assert len(UI) == 1


def test_the_command_pauses_and_resumes_the_alerts(plugin, clock, played):
	plugin.script_toggleAlerts(None)
	assert UI == ["The alerts are switched off in the settings"]
	alertsOn(plugin, clock)
	UI.clear()
	plugin.script_toggleAlerts(None)
	hear(plugin, clock, 0)
	hear(plugin, clock, 120)
	assert UI == ["Alerts paused"]
	plugin.script_toggleAlerts(None)
	hear(plugin, clock, 0)
	hear(plugin, clock, 60)
	assert UI == ["Alerts paused", "Alerts resumed", "Kitchen: temperature high, 33.2 degrees C"]


def test_a_silent_sensor_is_found_by_the_timer(plugin, clock, played, monkeypatch):
	alertsOn(plugin, clock, alertSilentOn=True, alertSilentMinutes=15, alertNotifyNormal=True)
	monkeypatch.setattr(type(plugin._scanner), "running", property(lambda self: True))
	hear(plugin, clock, 0, OTHER, A2)
	clock[0] += 14 * 60
	plugin._tickSilent()
	assert UI == []
	clock[0] += 60
	plugin._tickSilent()
	assert sorted(UI) == ["Hall: no reading for 15 minutes", "Kitchen: no reading for 15 minutes"] or len(UI) == 2
	plugin._tickSilent()
	assert len(UI) == 2  # once
	UI.clear()
	hear(plugin, clock, 1, OTHER, A2)
	assert UI == ["Hall: heard again"]
	monkeypatch.setattr(type(plugin._scanner), "running", property(lambda self: False))
	clock[0] += 3600
	plugin._tickSilent()
	assert UI == ["Hall: heard again"]  # not while scanning is stopped


def test_the_timer_thread_starts_with_scanning_and_stops(plugin, clock, monkeypatch):
	monkeypatch.setattr(type(plugin._scanner), "start", lambda self: None)
	plugin._startScanning()
	assert plugin._ticker.is_alive() and plugin._ticker.daemon
	plugin._startScanning()
	assert threading.enumerate().count(plugin._ticker) == 1
	plugin._stopTicker()
	plugin._ticker.join(2)
	assert not plugin._ticker.is_alive()


def test_sound_files_are_installed_when_the_settings_are_saved_and_unused_ones_removed(plugin, tmp_path):
	chosen = makeWave(tmp_path / "high.wav")
	settings = alerts.AlertSettings(sounds=True, soundFiles=(("tempHigh", chosen), ("normal", "kept.wav")))
	installed = plugin.installAlertSounds(settings)
	assert installed.soundFiles == (("tempHigh", "high.wav"), ("normal", "kept.wav"))
	assert (tmp_path / "XiaomiThermoStat" / "sounds" / "high.wav").exists()
	alerts.saveSettings(CONF["conf"]["XiaomiThermoStat"], installed)
	plugin.reloadSettings()
	assert plugin.alertSettings == installed and plugin.limitsOf(Device(A1)) == Limits()
	plugin.installAlertSounds(installed._replace(soundFiles=(("normal", "kept.wav"),)))
	assert not (tmp_path / "XiaomiThermoStat" / "sounds" / "high.wav").exists()


def test_the_alerts_of_a_sensor_are_kept_in_the_list_of_sensors(plugin):
	plugin.setDevices([Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0, humLow=30.0))])
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0, humLow=30.0))]


# The dialogs ----------------------------------------------------------------------------------------------

class Control(Box):
	def __init__(self, value=None):
		Box.__init__(self, value)
		self.enabled = True

	def Enable(self, flag=True):
		self.enabled = flag


def limitRows(fahrenheit=False, checks=(True, False, True, False), numbers=(30.0, 18.0, 70.0, 30.0)):
	rows = alertsdialogs.LimitRows.__new__(alertsdialogs.LimitRows)
	rows._fahrenheit, rows._enabled = fahrenheit, True
	rows._rows = [
		(key, Control(check), Control(number), key.startswith("temp"))
		for key, check, number in zip(Limits._fields, checks, numbers)
	]
	return rows


def test_the_limit_rows_give_the_limits_that_are_on_and_the_numbers_of_all():
	rows = limitRows()
	assert rows.get() == (Limits(30.0, None, 70.0, None), Limits(30.0, 18.0, 70.0, 30.0))
	assert rows.problem() is None
	fahrenheit = limitRows(True, numbers=(86.0, 64.4, 70.0, 30.0))
	assert fahrenheit.get()[1] == Limits(30.0, 18.0, 70.0, 30.0) and fahrenheit.get()[0].tempHigh == 30.0


def test_the_limit_rows_enable_the_numbers_of_the_checked_rows_only():
	rows = limitRows()
	rows.update()
	assert [number.enabled for key, check, number, temp in rows._rows] == [True, False, True, False]
	rows.setEnabled(False)
	assert not any(check.enabled or number.enabled for key, check, number, temp in rows._rows)


def test_the_limit_rows_refuse_a_high_limit_below_the_low_one():
	rows = limitRows(checks=(True, True, False, False), numbers=(15.0, 18.0, 70.0, 30.0))
	message, field = rows.problem()
	assert "temperature" in message and field is rows._rows[0][2]
	rows = limitRows(checks=(False, False, True, True), numbers=(15.0, 18.0, 30.0, 40.0))
	assert "humidity" in rows.problem()[0]


def alertsDialog(settings=AlertSettings(), methods=(True, True, False), rows=None):
	d = alertsdialogs.AlertsDialog.__new__(alertsdialogs.AlertsDialog)
	d._settings, d._fahrenheit, d._plugin = settings, False, None
	d.limitRows = rows or limitRows()
	d.enabledCheck, d.silentCheck, d.normalCheck = Control(True), Control(True), Control(False)
	d.silentMinutesEdit = Control(20)
	d.methodsList = SimpleNamespace(IsChecked=lambda index: methods[index], Check=lambda i, f: None, SetFocus=lambda: None)
	return d


def test_the_alerts_dialog_returns_everything_that_was_set_in_it():
	timing = AlertSettings(holdSeconds=90, soundFiles=(("tempHigh", "a.wav"),))
	chosen = alertsDialog(timing).chosen()
	assert chosen == timing._replace(
		enabled=True, limits=Limits(30.0, None, 70.0, None), values=Limits(30.0, 18.0, 70.0, 30.0), silentOn=True,
		silentMinutes=20, notifyNormal=False, speak=True, beep=True, sounds=False)


def test_the_alerts_dialog_does_not_close_with_a_wrong_limit_or_without_a_method():
	skipped = []
	evt = SimpleNamespace(Skip=lambda: skipped.append(1))
	MESSAGES.clear()
	alertsDialog().onOk(evt)
	assert skipped == [1] and not MESSAGES
	alertsDialog(methods=(False, False, False)).onOk(evt)
	assert skipped == [1] and "at least one" in MESSAGES[-1][0]
	wrong = limitRows(checks=(True, True, False, False), numbers=(15.0, 18.0, 70.0, 30.0))
	alertsDialog(rows=wrong).onOk(evt)
	assert skipped == [1] and len(MESSAGES) == 2


def test_the_timing_dialog_returns_its_fields_in_celsius():
	d = alertsdialogs.AlertTimingDialog.__new__(alertsdialogs.AlertTimingDialog)
	d._fahrenheit = True
	d.holdEdit, d.temperatureMarginEdit, d.humidityMarginEdit = Control(90), Control(1.8), Control(4)
	d.cooldownEdit, d.reminderEdit = Control(10), Control(0)
	assert d.chosen() == dict(holdSeconds=90, tempMargin=1.0, humMargin=4.0, cooldownMinutes=10, reminderMinutes=0)


def soundsDialog(tmp_path, files=None):
	d = alertsdialogs.AlertSoundsDialog.__new__(alertsdialogs.AlertSoundsDialog)
	d._files, d._events = dict(files or {}), alerts.soundEventLabels()
	d._plugin = SimpleNamespace(soundsFolder=str(tmp_path), playAlertSound=lambda path=None: d.played.append(path))
	d.played = []
	d.eventList = FakeList()
	for index, (event, label) in enumerate(d._events):
		d.eventList.InsertItem(index, label)
		d._setRow(index)
	d.eventList.states[1] = True
	d.eventList.SetFocus = lambda: None
	return d


def test_the_sound_list_shows_the_file_of_each_event_or_a_double_beep(tmp_path):
	d = soundsDialog(tmp_path, {"tempHigh": "alarm.wav", "normal": str(tmp_path / "x" / "new.wav")})
	assert [row[1] for row in d.eventList.rows] == ["alarm.wav", "Double beep", "Double beep", "Double beep", "new.wav", "Double beep"]


def test_choosing_playing_and_clearing_a_sound(tmp_path, monkeypatch):
	d = soundsDialog(tmp_path)

	class Chooser:
		path = ""

		def __init__(self, *a, **k):
			pass

		def __enter__(self):
			return self

		def __exit__(self, *a):
			return False

		def ShowModal(self):
			return 5100

		def GetPath(self):
			return Chooser.path

	monkeypatch.setattr(alertsdialogs.wx, "FileDialog", Chooser, raising=False)
	Chooser.path = str(tmp_path / "text.wav")
	(tmp_path / "text.wav").write_bytes(b"nothing")
	MESSAGES.clear()
	d.onBrowse(None)  # the second event is selected; the file is not a sound
	assert d._files == {} and "not a WAV" in MESSAGES[-1][0]
	Chooser.path = makeWave(tmp_path / "low.wav")
	d.onBrowse(None)
	assert d._files == {"tempLow": Chooser.path} and d.eventList.rows[1][1] == "low.wav"
	d.onPlay(None)
	assert d.played == [Chooser.path]
	d._files["tempLow"] = "kept.wav"
	d.onPlay(None)
	assert d.played[-1] == str(tmp_path / "kept.wav")
	d.onClear(None)
	assert d.chosen() == {} and d.eventList.rows[1][1] == "Double beep"
	d.onPlay(None)
	assert d.played[-1] is None  # a double beep is what that event does


def test_the_sound_list_keys(tmp_path):
	d = soundsDialog(tmp_path, {"tempLow": "kept.wav"})
	skipped = []
	key = lambda code, mod=False: SimpleNamespace(  # noqa: E731
		GetKeyCode=lambda: code, HasAnyModifiers=lambda: mod, Skip=lambda: skipped.append(code))
	d.onKey(key(341))  # F2 plays
	assert d.played == [str(tmp_path / "kept.wav")]
	d.onKey(key(127))  # Delete clears
	assert d.chosen() == {}
	d.onKey(key(65))
	assert skipped == [65]


def test_the_alerts_dialog_checks_the_sound_method_when_files_were_chosen(tmp_path, monkeypatch):
	d = alertsDialog()
	checked = []
	d.methodsList = SimpleNamespace(IsChecked=lambda index: False, Check=lambda i, f: checked.append((i, f)), SetFocus=lambda: None)
	d.soundsButton = Control()

	class Fake:
		def __init__(self, parent, files, plugin):
			pass

		def ShowModal(self):
			return 5100

		def chosen(self):
			return {"normal": "b.wav", "tempHigh": "a.wav"}

		def Destroy(self):
			pass

	monkeypatch.setattr(alertsdialogs, "AlertSoundsDialog", Fake)
	d.onSounds(None)
	assert d._settings.soundFiles == (("tempHigh", "a.wav"), ("normal", "b.wav")) and checked == [(2, True)]


def test_the_sensor_dialog_returns_the_mode_and_keeps_limits_only_for_own_limits():
	d = alertsdialogs.SensorAlertsDialog.__new__(alertsdialogs.SensorAlertsDialog)
	d.limitRows = limitRows()
	d.modeChoice = Control(MODE_OWN)
	assert d.chosen() == (MODE_OWN, Limits(30.0, None, 70.0, None))
	d.modeChoice = Control(MODE_OFF)
	assert d.chosen() == (MODE_OFF, Limits())
	d.modeChoice = Control(MODE_DEFAULT)
	d.onMode(None)
	assert not any(check.enabled for key, check, number, temp in d.limitRows._rows)
	d.modeChoice = Control(MODE_OWN)
	d.onMode(None)
	assert all(check.enabled for key, check, number, temp in d.limitRows._rows)


# The settings panel ---------------------------------------------------------------------------------------

def test_the_alerts_of_a_sensor_are_chosen_in_the_dialog_of_the_sensors(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin, fahrenheit=True)
	sensors._selectDevice = lambda index: None
	sensors.deviceList.states[1] = True
	seen = []

	class Fake:
		def __init__(self, parent, name, device, settings, fahrenheit):
			seen.append((name, device.alertMode, fahrenheit))

		def ShowModal(self):
			return 5100

		def chosen(self):
			return MODE_OWN, Limits(tempHigh=28.0)

		def Destroy(self):
			pass

	monkeypatch.setattr(alertsdialogs, "SensorAlertsDialog", Fake)
	sensors._alertSelected()
	assert seen == [("Hall", MODE_DEFAULT, True)]
	assert sensors._pending[1] == Device(A2, "Hall", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0))
	assert sensors.deviceList.rows[1][4] == "Own limits" and sensors.deviceList.rows[0][4] == "Default"
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices[1].alertMode == MODE_OWN and plugin.limitsOf(plugin.devices[1]).tempHigh == 28.0


def test_the_alerts_dialog_of_the_panel_is_saved_with_the_panel(plugin, monkeypatch, tmp_path):
	panel = fakePanel(plugin)
	panel.alertsButton = Box()
	panel.unitChoice = Box(0)
	chosen = alerts.AlertSettings(
		enabled=True, limits=Limits(tempHigh=29.0), values=Limits(29.0, 18.0, 70.0, 30.0), speak=False, sounds=True,
		soundFiles=(("silent", makeWave(tmp_path / "quiet.wav")),))
	opened = []

	class Fake:
		def __init__(self, parent, settings, fahrenheit, owner):
			opened.append((settings, fahrenheit, owner))

		def ShowModal(self):
			return 5100

		def chosen(self):
			return chosen

		def Destroy(self):
			pass

	monkeypatch.setattr(alertsdialogs, "AlertsDialog", Fake)
	panel.onAlerts(None)
	assert opened[0][0] == AlertSettings() and opened[0][2] is plugin and panel.alertsButton.focused
	assert CONF["conf"]["XiaomiThermoStat"]["alertsEnabled"] is False  # nothing is saved before OK or Apply
	panel.onSave()
	conf = CONF["conf"]["XiaomiThermoStat"]
	assert conf["alertsEnabled"] is True and conf["alertTempHighOn"] is True and conf["alertTempHigh"] == 29.0
	assert conf["alertSpeak"] is False and conf["alertSoundSilent"] == "quiet.wav"
	assert plugin.alertSettings.limits == Limits(tempHigh=29.0)
	assert (tmp_path / "XiaomiThermoStat" / "sounds" / "quiet.wav").exists()


def test_the_preview_follows_the_sensors_of_the_panel_with_invented_values(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	panel = fakePanel(plugin, template="$device01 $temp01|$device02 $temp02")
	sensors = fakeSensors(plugin)
	sensors._addDevice(A2, "")  # added in the dialog, not saved yet, and no reading at all
	keepSensors(panel, sensors)
	assert panel.previewEdit.value == "Kitchen 22.5|Sensor 2 24.0"
	sensors._renameDevice(1, "Hall")
	keepSensors(panel, sensors)
	assert panel.previewEdit.value == "Kitchen 22.5|Hall 24.0"


# The statistics -------------------------------------------------------------------------------------------

def test_the_statistics_show_the_time_outside_the_limits_of_each_sensor():
	base = 1.8e9
	samples = [Sample(base + i * 600, A1, 20.0 if i < 50 else 31.0, 50.0) for i in range(100)]
	samples += [Sample(base + i * 600, A2, 20.0, 50.0) for i in range(100)]
	samples.sort(key=lambda s: s.when)
	limits = {A1: Limits(tempHigh=30.0), A2: Limits()}
	r = stats.compute(
		samples, [(A1, "K"), (A2, "H")], None, "all", None, "readings", stats.Fmt(), True, base + 100 * 600, limits)
	ids = [c[0] for c in stats.summaryColumns()]
	assert r.summary.cells(0)[ids.index("outside")] in ("50%", "51%", "49%")
	assert r.summary.cells(1)[ids.index("outside")] == ""  # no limit: nothing to say
	assert r.summary.detail(1)[stats.summaryDetailHeaders().index("Time outside the limits (%)")] is None
	assert len(r.summary.cells(0)) == len(ids) and len(r.summary.detail(0)) == len(stats.summaryDetailHeaders())
	none = stats.compute(samples, [(A1, "K")], None, "all", None, "readings", stats.Fmt(), True, base + 70000)
	assert none.summary.cells(0)[ids.index("outside")] == ""
	assert "outside" not in stats.SUMMARY_HIDDEN


def test_no_dialog_gives_a_spin_control_with_decimals_to_addlabeledcontrol():
	"""NVDA's addLabeledControl does not know wx.SpinCtrlDouble and fails with it (the alerts dialog did not open)."""
	import os
	with open(os.path.join(os.path.dirname(alertsdialogs.__file__), "alertsdialogs.py"), encoding="utf-8") as f:
		source = f.read()
	position = 0
	calls = 0
	while True:
		position = source.find("addLabeledControl(", position)
		if position < 0:
			break
		depth, end = 0, position + len("addLabeledControl")
		while True:
			depth += {"(": 1, ")": -1}.get(source[end], 0)
			end += 1
			if depth == 0:
				break
		assert "SpinCtrlDouble" not in source[position:end]
		calls += 1
		position = end
	assert calls >= 5


def test_every_dialog_of_the_alerts_can_be_built():
	settings = AlertSettings(limits=Limits(tempHigh=30.0), soundFiles=(("normal", "a.wav"),))
	for fahrenheit in (False, True):
		assert alertsdialogs.AlertsDialog(None, settings, fahrenheit, None) is not None
		assert alertsdialogs.AlertTimingDialog(None, settings, fahrenheit) is not None
		assert alertsdialogs.SensorAlertsDialog(None, "Kitchen", Device(A1, alertMode=MODE_OWN), settings, fahrenheit)
	assert alertsdialogs.AlertSoundsDialog(None, {"normal": "a.wav"}, None) is not None

``n
## File: test_battery_packets.py
`py
"""The battery voltage that a sensor in BTHome mode sends in a packet of its own."""
from stubs import CONF, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder, stats  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import Sample  # noqa: E402

from test_plugin_smoke import A1, A2, plugin  # noqa: E402,F401

# Captured from a LYWSD03MMC with pvvx firmware 5.9 in BTHome v2 mode.
DATA = {decoder.BTHOME_UUID: bytes.fromhex("40 00 97 01 61 02 32 0c 03 be 1e")}  # 97 %, 31.22 C, 78.70 %
BATTERY = {decoder.BTHOME_UUID: bytes.fromhex("40 00 9a 0c a4 0b 10 00 11 01")}  # 2980 mV, then two flags


def rows(plugin):
	return plugin._store.lines()


def test_decoding_of_the_two_packets():
	reading = decoder.decodeServiceData(DATA)
	assert (reading.temperature, reading.humidity, reading.batteryPct, reading.batteryMv) == (31.22, 78.7, 97, None)
	assert decoder.decodeServiceData(BATTERY) is None  # no temperature: not a reading
	assert decoder.decodeBatteryVoltage(BATTERY) == 2980
	assert decoder.decodeBatteryVoltage(DATA) is None


def test_other_packets_have_no_battery_voltage():
	assert decoder.decodeBatteryVoltage({}) is None
	assert decoder.decodeBatteryVoltage({decoder.ATC_UUID: b"x" * 13}) is None
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("41 00 9a 0c a4 0b")}) is None  # encrypted
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("40 00 9a 0c 10 00")}) is None  # 16 mV
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("40 00 9a 0c ff ff")}) is None  # 65 V
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("40 0c a4 0b")}) == 2980


def test_the_voltage_of_the_battery_packet_goes_into_the_next_rows(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, BATTERY, -60)
	assert rows(plugin) == [] if plugin.store.hasData() else True  # a battery packet alone stores nothing
	plugin._onAdvertisement(A1, DATA, -60)
	assert rows(plugin)[0].endswith(",97,2980")
	UI.clear()
	CONF["conf"]["XiaomiThermoStat"]["template"] = "$battery $mv"  # the battery is part of the template, not a command
	plugin.script_speakLatest(None)
	assert UI == ["97 2980"]


def test_an_old_voltage_is_not_used(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen")])
	clock = [1000.0]
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: clock[0])
	plugin._onAdvertisement(A1, BATTERY, -60)
	clock[0] += XiaomiThermoStat._BATTERY_MAX_AGE + 1
	plugin._onAdvertisement(A1, DATA, -60)
	assert rows(plugin)[0].endswith(",97,")


def test_a_battery_packet_does_not_choose_or_follow_a_sensor(plugin):
	plugin._onAdvertisement(A1, BATTERY, -60)
	assert plugin.devices == [] and plugin.detectedSensors() == []
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A2, BATTERY, -60)  # another sensor, not followed
	plugin._onAdvertisement(A2, DATA, -60)
	assert not plugin.store.hasData()


def test_the_voltages_are_kept_for_each_sensor(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, BATTERY, -60)
	plugin._onAdvertisement(A2, {decoder.BTHOME_UUID: bytes.fromhex("40 00 01 0c 90 0b")}, -60)  # 2960 mV
	plugin._onAdvertisement(A2, DATA, -60)
	plugin._onAdvertisement(A1, DATA, -60)
	assert sorted(row.split(",")[1] + row.split(",")[-1] for row in rows(plugin)) == [A1 + "2980", A2 + "2960"]


def test_the_statistics_show_the_latest_voltage():
	base = 1.8e9
	samples = [Sample(base + i * 600, A1, 20.0, 50.0, 97, 2980 - i) for i in range(30)]
	r = stats.compute(samples, [(A1, "K")], None, "24h", None, "readings", stats.Fmt(), True, base + 30 * 600)
	ids = [c[0] for c in stats.summaryColumns()]
	assert r.summary.cells(0)[ids.index("voltage")] == "2951 mV"
	assert r.summary.detail(0)[stats.summaryDetailHeaders().index("Battery voltage (mV)")] == 2951
	assert "mv" not in stats.READING_HIDDEN

``n
## File: test_decimaledit.py
`py
"""The field for a number with decimals, and the rules that keep the Settings dialog readable by NVDA."""
import os
import re

import pytest

import XiaomiThermoStat
from XiaomiThermoStat.decimaledit import DecimalModel

FOLDER = os.path.dirname(XiaomiThermoStat.__file__)


def test_a_text_is_read_as_a_number_within_the_limits():
	m = DecimalModel(-10.0, 10.0, 0.0, 0.05, 2)
	assert m.read("1.5") == 1.5 and m.read(" -2,25 ") == -2.25 and m.read("\u22123.5") == -3.5
	assert m.read("99") == 10.0 and m.read("-99") == -10.0
	assert m.read("") == -10.0 and m.read("-") == -10.0 and m.read("abc") == -10.0 and m.read("nan") == -10.0  # the last number stays
	assert m.parse("inf") is None and m.parse("4.") == 4.0


def test_a_number_is_written_with_the_decimals_of_the_field():
	m = DecimalModel(0.0, 100.0, 12.3456, 1.0, 1)
	assert m.format() == "12.3" and m.format(5) == "5.0"
	m.digits = 0
	assert m.format() == "12"


def test_the_keys_move_the_number_by_one_step_or_by_ten_within_the_limits():
	m = DecimalModel(-0.2, 0.2, 0.0, 0.05, 2)
	assert m.moved(1) == 0.05 and m.moved(1) == 0.1 and m.moved(-1) == 0.05
	assert m.moved(1, True) == 0.2 and m.moved(-1, True) == -0.2  # ten steps: stopped by the limits
	assert DecimalModel(0.0, 10.0, 1.0, 0.1, 1).moved(1) == 1.1  # no 1.1000000000000001


def test_the_initial_number_is_kept_within_the_limits():
	assert DecimalModel(0.0, 10.0, 50.0).value == 10.0 and DecimalModel(1.0, 10.0, -5.0).value == 1.0


def test_no_window_of_the_add_on_uses_a_spin_field_with_decimals():
	"""NVDA does not find the label before a wx.SpinCtrlDouble (the offset fields were read without their names)."""
	for name in sorted(os.listdir(FOLDER)):
		if name.endswith(".py"):
			with open(os.path.join(FOLDER, name), encoding="utf-8") as f:
				code = [line for line in f.read().splitlines() if not line.strip().startswith(("#", '"""')) and "SpinCtrlDouble" in line]
			assert not [line for line in code if "wx.SpinCtrlDouble(" in line or "SpinCtrlDouble," in line], name


def test_the_panel_does_not_use_the_letters_that_the_settings_dialog_keeps():
	"""In the Settings dialog of NVDA the letter C belongs to the list of categories and A to the Apply button."""
	with open(os.path.join(FOLDER, "settings.py"), encoding="utf-8") as f:
		source = f.read()
	panel = source[source.index("class XiaomiThermoStatSettingsPanel"):]
	keys = [match.group(1).lower() for match in re.finditer(r'_\("[^"\n]*&([A-Za-z])', panel)]
	assert keys and "a" not in keys and "c" not in keys
	assert len(set(keys)) == len(keys)  # one shortcut key for each control of the panel
	assert 'label=_("S&ensors...")' in panel

``n
## File: test_decoder.py
`py
from XiaomiThermoStat import decoder
from XiaomiThermoStat.decoder import ATC_UUID, BTHOME_UUID, Reading

# info 0x40 (BTHome v2, plain), packet id 5, battery 95 %, 22.50 C, 50.55 %, 3083 mV
BTHOME_FULL = bytes.fromhex("40 00 05 01 5f 02 ca 08 03 bf 13 0c 0b 0c")
# ATC1441: mac, 21.0 C, 42 %, 88 %, 2900 mV, counter
ATC_FRAME = bytes.fromhex("a4c1388c4193 00d2 2a 58 0b54 07")


def test_bthome_full():
	r = decoder.decodeBtHome(BTHOME_FULL)
	assert r == Reading(22.5, 50.55, 95, 3083, "BTHome v2")


def test_bthome_real_pvvx_packet_has_no_voltage():
	# Captured from a LYWSD03MMC with pvvx firmware 5.9: packet id, battery, temperature, humidity.
	r = decoder.decodeBtHome(bytes.fromhex("40 00 bc 01 64 02 1d 0c 03 b0 1e"))
	assert r == Reading(31.01, 78.56, 100, None, "BTHome v2")


def test_bthome_without_voltage_and_negative_temperature():
	r = decoder.decodeBtHome(bytes.fromhex("40 01 64 02 9c ff 03 10 27"))
	assert r.temperature == -1.0 and r.humidity == 100.0 and r.batteryPct == 100 and r.batteryMv is None


def test_bthome_short_humidity_object():
	r = decoder.decodeBtHome(bytes.fromhex("40 02 c4 09 2e 37"))
	assert r.temperature == 25.0 and r.humidity == 55.0


def test_bthome_stops_at_unknown_object_and_keeps_earlier_values():
	r = decoder.decodeBtHome(bytes.fromhex("40 02 ca 08 03 bf 13 ee 01 02 03"))
	assert r.temperature == 22.5 and r.humidity == 50.55


def test_bthome_rejects_encrypted_wrong_version_truncated_empty():
	assert decoder.decodeBtHome(b"") is None
	assert decoder.decodeBtHome(bytes.fromhex("41 02 ca 08 03 bf 13")) is None
	assert decoder.decodeBtHome(bytes.fromhex("20 02 ca 08 03 bf 13")) is None
	assert decoder.decodeBtHome(bytes.fromhex("40 02 ca 08 03 bf")) is None
	assert decoder.decodeBtHome(bytes.fromhex("40 02 ca 08")) is None


def test_bthome_skips_embedded_mac():
	r = decoder.decodeBtHome(bytes.fromhex("42 112233445566 02 ca 08 03 bf 13"))
	assert r.temperature == 22.5


def test_bthome_rejects_implausible_values():
	assert decoder.decodeBtHome(bytes.fromhex("40 02 ff 7f 03 bf 13")) is None  # 327.67 C


def test_atc1441():
	assert decoder.decodeAtc1441(ATC_FRAME) == Reading(21.0, 42.0, 88, 2900, "ATC1441")


def test_atc1441_negative_and_bad_length():
	frame = bytearray(ATC_FRAME)
	frame[6:8] = (-55 & 0xFFFF).to_bytes(2, "big")
	assert decoder.decodeAtc1441(bytes(frame)).temperature == -5.5
	assert decoder.decodeAtc1441(ATC_FRAME[:12]) is None
	assert decoder.decodeAtc1441(ATC_FRAME + b"\x00\x00") is None


def test_service_data_prefers_bthome_and_falls_back():
	assert decoder.decodeServiceData({BTHOME_UUID: BTHOME_FULL, ATC_UUID: ATC_FRAME}).fmt == "BTHome v2"
	assert decoder.decodeServiceData({ATC_UUID: ATC_FRAME}).fmt == "ATC1441"
	assert decoder.decodeServiceData({BTHOME_UUID: b"\x41", ATC_UUID: ATC_FRAME}).fmt == "ATC1441"
	assert decoder.decodeServiceData({"0000fe9f-0000-1000-8000-00805f9b34fb": b"x"}) is None
	assert decoder.decodeServiceData({}) is None

``n
## File: test_devicecfg.py
`py
"""Reading the configuration of a sensor: the decoding, the connection (against a fake bleak) and the window."""
import sys
import threading
import types
from types import SimpleNamespace

import pytest

from stubs import CLIP, LOG, UI  # noqa: E402
from XiaomiThermoStat import deviceclient, devicecfg, sensorsdialog  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402

from test_settings import Box, fakePanel, fakeSensors, keepSensors, plugin  # noqa: E402,F401

# The example of the python-interface of the pvvx repository: firmware 4.3, advertising 2.5 s, measure x4.
README_CFG = bytes.fromhex("43 85 10 00 00 28 04 A9 31 31 04 B4")
A1 = "AA:BB:CC:DD:EE:01"


def cfg(**changes):
	data = bytearray(README_CFG)
	for index, value in changes.items():
		data[int(index[1:])] = value
	return bytes(data)


def test_the_example_of_the_pvvx_repository_is_decoded():
	c = devicecfg.parseConfig(README_CFG)
	assert (c.major, c.minor) == (4, 3) and c.advertisingMs == 2500.0 and c.measureFactor == 4
	assert c.measureSeconds == 10.0 and devicecfg.TX_POWER[c.txPower] == "+0.04"
	assert c.connectLatency == pytest.approx(1.0) and c.lcdStep == pytest.approx(2.45)
	assert c.averaging == 180 and c.recordSeconds == 1800.0 and c.extra == b""
	assert c.tempOffset == 0.0 and c.humOffset == 0.0


def test_the_settings_of_the_user_are_decoded():
	# advertising 5000 ms, measure x5, BT5.0 PHY on and long range off, humidity offset -2.5, temperature +0.3
	c = devicecfg.parseConfig(cfg(b5=80, b6=5, b2=0x20, b3=3, b4=(-25) & 255))
	assert c.advertisingMs == 5000.0 and c.measureSeconds == 25.0
	assert c.tempOffset == 0.3 and c.humOffset == -2.5
	text = "\n".join(devicecfg.configLines(c))
	assert "Advertising interval: 5000 ms (raw 80)" in text and "Measure interval: 25 s" in text
	assert "BT5.0 PHY: on (raw flags2 bit 5)" in text and "Long range: off (raw flags2 bit 6)" in text
	assert "Humidity offset: -2.5 (raw -25)" in text and "Temperature offset: 0.3 (raw 3)" in text
	assert "Firmware version: 4.3 (raw 0x43)" in text and "Hardware: LYWSD03MMC B1.6 (raw 4)" in text


def test_the_real_configuration_of_a_sensor_with_firmware_5_9_matches_its_web_page():
	# Read from the sensor Bedroom; the web page showed: delay 10, duplicates 6, advertising 5000, measure 5, BT5 PHY
	# and AdFlags on, BTHome v2, latency 1000, TX +0.04, LCD 2.45, recording 180 x measure = 75 min, B1.1.
	c = devicecfg.parseConfig(bytes.fromhex("59 07 30 0A 06 50 05 A9 31 31 0E B4 00"))
	text = "\n".join(devicecfg.configLines(c))
	for line in (
		"Firmware version: 5.9 (raw 0x59)", "Hardware: LYWSD03MMC B1.1 (raw 14)", "Random delay of the advertising: 6.25 ms (raw 10)",
		"Duplicates of an event beacon: 6", "Advertising interval: 5000 ms (raw 80)", "Measure interval: 25 s",
		"Memory recording: 4500 s between recordings (raw 180)", "Connection latency: 1 s (raw 49)",
		"Screen update step: 2.45 s (raw 49)", "Advertising type: BTHome v2 (raw 3)", "BT5.0 PHY: on (raw flags2 bit 5)",
		"Advertising flags: on (raw flags2 bit 4)", "Comfort smiley: on (raw flags bit 2)", "Further bytes (not decoded): 00",
	):
		assert line in text, line
	assert "offset" not in text


def test_the_real_configuration_and_clock_of_mythermo2_match_its_web_page():
	# The page showed: screen off, delay 10, duplicates 6, advertising 5062.5, measure 5, LCD 10.00, recording 180,
	# B1.5; its log said that the clock was set at 09:12:04 (local time).
	c = devicecfg.parseConfig(bytes.fromhex("59 07 B0 0A 06 51 05 A9 31 C8 0A B4 00"))
	text = "\n".join(devicecfg.configLines(c))
	for line in (
		"Hardware: LYWSD03MMC B1.5 (raw 10)", "Screen off: on (raw flags2 bit 7)", "Advertising interval: 5062.5 ms (raw 81)",
		"Screen update step: 10 s (raw 200)", "Memory recording: 4556.25 s between recordings (raw 180)",
	):
		assert line in text, line
	lines = devicecfg.describeTime(bytes.fromhex("05 4B 26 6B 64 4A 26 6B"), 1797671685.0 - 25200.0, 25200.0)
	assert lines[0].startswith("Clock of the sensor: 2026-12-19 09:14:45 UTC")
	assert lines[2] == "Difference to the local time of this computer: 0 s"
	assert lines[3].startswith("Clock was set at: 2026-12-19 09:12:04 UTC")


# Read from the sensors and equal to the web page: Kt 17500, Kh 10000, Zt -4500, Zh -440 (MyThermo2) and 0 (Bedroom).
SENSOR_MYTHERMO2 = bytes.fromhex("5C 44 00 00 10 27 00 00 6C EE 48 FE 87 08 C3 00 E0 01")
SENSOR_BEDROOM = bytes.fromhex("5C 44 00 00 10 27 00 00 6C EE 00 00 87 08 C3 00 E0 01")


def test_the_sensor_settings_are_decoded_like_the_web_page_shows_them():
	text = "\n".join(devicecfg.sensorLines(devicecfg.parseSensorConfig(SENSOR_MYTHERMO2)))
	for line in (
		"Temperature slope factor: 175.00 (raw 17500)", "Temperature zero offset: -45.00 (raw -4500)",
		"Humidity slope factor: 100.00 (raw 10000)", "Humidity zero offset: -4.40 (raw -440)",
		"Sensor chip identifier: 00C30887", "I2C address: 0xE0", "Sensor type code: 1",
	):
		assert line in text, line
	assert "Humidity zero offset: 0.00 (raw 0)" in "\n".join(devicecfg.sensorLines(devicecfg.parseSensorConfig(SENSOR_BEDROOM)))
	assert devicecfg.parseSensorConfig(SENSOR_BEDROOM[:17]) is None
	assert "Further bytes (not decoded): 07" in "\n".join(devicecfg.sensorLines(devicecfg.parseSensorConfig(SENSOR_BEDROOM + b"\x07")))
	report = "\n".join(devicecfg.describeReplies({devicecfg.CMD_SENSOR: SENSOR_MYTHERMO2}, 0.0))
	assert "Humidity zero offset: -4.40 (raw -440)" in report and "Command 0x25: 5C 44 00 00" in report


def test_a_clock_that_was_never_set_is_said_so():
	assert devicecfg.describeTime(bytes.fromhex("5D 85 02 00 00 00 00 00"), 1.8e9) == [
		"The clock of the sensor was not set (it holds 165213 s)."]


def test_a_value_that_is_not_known_is_shown_with_a_question_mark_and_extra_bytes_are_kept():
	c = devicecfg.parseConfig(cfg(b7=1, b10=0x0F) + b"\x01\x02")
	text = "\n".join(devicecfg.configLines(c))
	assert "Transmit power: ? (raw 1)" in text and "Hardware: ? (raw 15)" in text
	assert "Further bytes (not decoded): 01 02" in text
	assert devicecfg.parseConfig(README_CFG[:11]) is None and devicecfg.parseConfig(b"") is None
	no = devicecfg.parseConfig(cfg(b11=0))
	assert "Memory recording: not recording (raw 0)" in "\n".join(devicecfg.configLines(no))


def test_the_clock_and_the_difference_to_this_computer():
	lines = devicecfg.describeTime((1800000000).to_bytes(4, "little") + b"\x00" * 4, 1800000005.0)
	assert lines[0].startswith("Clock of the sensor: 2027-01-15 08:00:00 UTC") and lines[1] == "Difference to UTC of this computer: -5 s"
	assert lines[2] == "Difference to the local time of this computer: -5 s" and len(lines) == 4
	# the clock that the web page sets holds the local time (here UTC+7) and the moment of setting after it
	lines = devicecfg.describeTime((1800025205).to_bytes(4, "little") + (1800020000).to_bytes(4, "little"), 1800000000.0, 25200.0)
	assert lines[1] == "Difference to UTC of this computer: 25205 s" and lines[2] == "Difference to the local time of this computer: 5 s"
	assert lines[3].startswith("Clock was set at: 2027-01-15 13:33:20 UTC")
	assert devicecfg.describeTime(b"\x01\x02", 0.0) == []


def test_the_whole_report_has_every_part_and_says_what_did_not_answer():
	replies = {devicecfg.CMD_CONFIG: README_CFG, devicecfg.CMD_SENSOR: bytes.fromhex("0A 00 14 00"), devicecfg.CMD_NAME: b"Bedroom"}
	text = "\n".join(devicecfg.describeReplies(replies, 1800000000.0))
	assert "Name: Bedroom" in text and "Command 0x25: 0A 00 14 00" in text and "Command 0x55: 43 85 10" in text
	assert "Clock (command 0x23)\nNo answer." in text and "Command 0x23: -" in text
	assert "Sensor settings (command 0x25)\nThe answer has 4 bytes" in text
	short = "\n".join(devicecfg.describeReplies({devicecfg.CMD_CONFIG: b"\x43\x85"}, 0.0))
	assert "The answer has 2 bytes" in short
	empty = devicecfg.describeReplies({}, 0.0)
	assert empty.count("No answer.") == 4


# The connection ---------------------------------------------------------------------------------------

def fakeBleak(monkeypatch, answers, fail=None, writes=None, extra=None, refuse=0, attempts=None, targets=None):
	"""A bleak whose sensor answers each command with [command] + answers[command] as a notification. The first
	`refuse` attempts to connect fail; fail is an error that every attempt raises."""
	count = [0]

	class BleakScanner:
		@staticmethod
		async def find_device_by_address(address, timeout=None):
			return None

	class BleakClient:
		def __init__(self, address, timeout=None):
			self.address = address
			if targets is not None:
				targets.append(address)

		async def connect(self):
			count[0] += 1
			if attempts is not None:
				attempts.append(count[0])
			if fail:
				raise fail
			if count[0] <= refuse:
				raise TimeoutError("not yet")

		async def disconnect(self):
			pass

		async def start_notify(self, uuid, handler):
			assert uuid == deviceclient.CHARACTERISTIC
			self._handler = handler

		async def stop_notify(self, uuid):
			pass

		async def write_gatt_char(self, uuid, data, response=None):
			assert uuid == deviceclient.CHARACTERISTIC and response is True and len(data) in (1, 3)
			if writes is not None:
				writes.append(bytes(data))
			if extra is not None:
				self._handler(None, bytearray(extra))
			if data[0] in answers:
				self._handler(None, bytearray([data[0]]) + answers[data[0]])

	monkeypatch.setitem(sys.modules, "bleak", types.SimpleNamespace(BleakClient=BleakClient, BleakScanner=BleakScanner))


def readNow(address=A1, cancel=None):
	done, got = threading.Event(), []
	deviceclient.read(address, lambda result: (got.append(result), done.set()), cancel=cancel)
	assert done.wait(10)
	return got[0]


def test_the_sensor_is_read_with_the_four_read_commands_only(monkeypatch):
	writes = []
	fakeBleak(monkeypatch, {0x55: README_CFG, 0x23: b"\x01\x00\x00\x00", 0x01: b"Kitchen"}, writes=writes)
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.05)
	result = readNow()
	assert result.error == "" and result.replies == {0x55: README_CFG, 0x23: b"\x01\x00\x00\x00", 0x01: b"Kitchen"}
	assert writes == [b"\x55", b"\x25", b"\x25", b"\x23", b"\x01", b"\x24", b"\x24"]  # 0x25 got no answer twice: it is missing, not an error


def test_a_lost_first_answer_is_asked_again_and_the_second_command_of_the_configuration_is_the_fallback(monkeypatch):
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.05)
	calls = []

	fakeBleak(monkeypatch, {0x23: b"\x01\x00\x00\x00"}, writes=calls)
	assert readNow().replies == {0x23: b"\x01\x00\x00\x00"}
	assert calls.count(b"\x55") == 2 and calls.count(b"\x5a") == 2  # no answer to 0x55: 0x5A is tried
	calls.clear()
	fakeBleak(monkeypatch, {0x5A: README_CFG}, writes=calls)
	result = readNow()
	assert result.replies == {0x5A: README_CFG}
	assert "Firmware version: 4.3" in "\n".join(devicecfg.describeReplies(result.replies, 0.0))
	calls.clear()
	fakeBleak(monkeypatch, {0x55: README_CFG}, writes=calls)
	assert readNow().replies == {0x55: README_CFG} and b"\x5a" not in calls


def test_notifications_that_are_not_answers_are_kept_and_shown(monkeypatch):
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.05)
	fakeBleak(monkeypatch, {0x55: README_CFG}, extra=bytes.fromhex("33 01 02"))
	result = readNow()
	assert result.replies == {0x55: README_CFG} and set(result.others) == {bytes.fromhex("33 01 02")} and len(result.others) >= 3
	text = "\n".join(devicecfg.describeReplies(result.replies, 0.0, 0.0, result.others))
	assert text.count("Other notification: 33 01 02") == len(result.others) and "Command 0x5A: -" in text


def test_the_connection_is_tried_again_until_it_works(monkeypatch):
	monkeypatch.setattr(deviceclient, "RETRY_PAUSE", 0.01)
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.05)
	attempts = []
	fakeBleak(monkeypatch, {0x55: README_CFG}, refuse=3, attempts=attempts)
	result = readNow()
	assert result.error == "" and result.replies == {0x55: README_CFG} and attempts == [1, 2, 3, 4]


def test_when_the_window_is_over_the_last_error_and_the_number_of_attempts_are_reported(monkeypatch):
	monkeypatch.setattr(deviceclient, "RETRY_PAUSE", 0.01)
	monkeypatch.setattr(deviceclient, "CONNECT_WINDOW", 0.1)
	fakeBleak(monkeypatch, {}, fail=TimeoutError("not found"))
	failed = readNow()
	assert failed.error == deviceclient.FAILED and failed.replies == {}
	assert failed.detail.startswith("RuntimeError: TimeoutError: not found, after ") and "attempts" in failed.detail


def test_a_reading_can_be_cancelled_between_two_attempts(monkeypatch):
	monkeypatch.setattr(deviceclient, "RETRY_PAUSE", 0.01)
	cancel = threading.Event()
	cancel.set()
	attempts = []
	fakeBleak(monkeypatch, {}, fail=TimeoutError("x"), attempts=attempts)
	assert readNow(cancel=cancel).error == deviceclient.CANCELLED and attempts == []


def test_a_missing_bleak_is_reported_not_raised(monkeypatch):
	monkeypatch.setitem(sys.modules, "bleak", None)
	assert readNow().error == deviceclient.UNAVAILABLE


def test_only_one_reading_runs_at_a_time(monkeypatch):
	fakeBleak(monkeypatch, {})
	assert deviceclient._busy.acquire(blocking=False)
	try:
		got = []
		deviceclient.read(A1, got.append)
		assert got[0].error == deviceclient.BUSY
	finally:
		deviceclient._busy.release()
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.01)
	assert readNow().error == ""  # the lock is free again after a reading












# The settings panel -----------------------------------------------------------------------------------

def test_the_dialog_of_the_sensors_opens_the_advanced_settings_and_keeps_what_was_read(plugin, monkeypatch):
	from XiaomiThermoStat import advdialog
	plugin.setDevices([Device(A1, "Kitchen"), Device("AA:BB:CC:DD:EE:02", "Hall")])
	sensors = fakeSensors(plugin)
	sensors._selectDevice = lambda index: None
	sensors.deviceList.states[1] = True
	seen = []

	class Fake:
		info = (("humOffset", -440), ("tempOffset", 0))

		def __init__(self, parent, name, address, owner=None, devicesList=()):
			seen.append((name, address, owner is plugin, len(devicesList)))

		def ShowModal(self):
			return 5100

		def Destroy(self):
			seen.append("destroyed")

	monkeypatch.setattr(advdialog, "SensorAdvancedDialog", Fake)
	sensors._hardwareSelected()
	assert seen == [("Hall", "AA:BB:CC:DD:EE:02", True, 2), "destroyed"]
	assert sensors._pending[1].info == Fake.info and sensors.deviceList.rows[1][5] == "Temperature +0.00, humidity -4.40"
	assert sensors._pending[0].info == ()
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices[1].info == Fake.info  # saved with the list of sensors
	sensors.deviceList.states[1] = False
	seen.clear()
	sensors._hardwareSelected()  # nothing is selected
	assert seen == []


def test_the_panel_has_the_button_and_the_menu_item():
	import os
	with open(os.path.join(os.path.dirname(sensorsdialog.__file__), "sensorsdialog.py"), encoding="utf-8") as f:
		source = f.read()
	assert 'label=_("Advanced &BLE settings...")' in source and "self.hardwareButton" in source
	assert source.count("Advanced &BLE settings...") == 2  # the button and the context menu








def test_every_attempt_to_connect_is_reported_to_the_log_function(monkeypatch):
	monkeypatch.setattr(deviceclient, "RETRY_PAUSE", 0.01)
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.05)
	fakeBleak(monkeypatch, {0x55: README_CFG}, refuse=2)
	done, lines = threading.Event(), []
	deviceclient.read(A1, lambda result: done.set(), log=lines.append)
	assert done.wait(10)
	assert [line.split(" after ")[0] for line in lines] == [
		"connection attempt 1 failed", "connection attempt 2 failed", "connected"]
	assert "TimeoutError: not yet" in lines[0] and lines[2].startswith("connected after 3 attempts")
	fakeBleak(monkeypatch, {0x55: README_CFG}, refuse=1)
	done.clear()
	deviceclient.read(A1, lambda result: done.set(), log=lambda text: 1 / 0)  # a failing log function does no harm
	assert done.wait(10)




def test_the_device_that_the_scanner_heard_is_used_as_it_is(monkeypatch):
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.05)
	heard = object()
	targets = []
	fakeBleak(monkeypatch, {0x55: README_CFG}, targets=targets)
	done, got = threading.Event(), []
	deviceclient.read(A1, lambda result: (got.append(result), done.set()), device=heard)
	assert done.wait(10) and got[0].error == "" and targets == [heard]  # no search for the sensor before
	targets.clear()
	assert readNow().error == "" and targets == [A1]  # nothing heard: the address, after a search that found nothing


# The memory of the sensor ----------------------------------------------------------------------------

def record(index, when, millivolts, temperature, humidity):
	# time, temperature, humidity and the battery, as the sensor sends them
	return (
		bytes([index & 255, index >> 8]) + when.to_bytes(4, "little")
		+ int(round(temperature * 100)).to_bytes(2, "little", signed=True) + int(round(humidity * 100)).to_bytes(2, "little")
		+ millivolts.to_bytes(2, "little")
	)


def test_a_real_record_of_the_memory_is_decoded_in_the_order_that_the_sensor_sends_it():
	# The newest record of a sensor: 32.11 degrees, 72.53 percent and 3043 mV (the web page showed Vbat 3043 mV)
	r = devicecfg.parseRecord(bytes.fromhex("01 00 9A 28 27 6B 8B 0C 55 1C E3 0B"))
	assert (r.index, r.time, r.temperature, r.humidity, r.millivolts) == (1, 0x6B27289A, 32.11, 72.53, 3043)


def test_a_record_of_the_memory_is_decoded():
	r = devicecfg.parseRecord(record(1, 1797679147, 3042, 31.7, 70.2))
	assert (r.index, r.time, r.millivolts, r.temperature, r.humidity) == (1, 1797679147, 3042, 31.7, 70.2)
	assert devicecfg.parseRecord(record(1, 5, 3000, -5.25, 40.0)).temperature == -5.25
	assert devicecfg.parseRecord(b"\x01\x00" + b"\x00" * 9) is None


def test_the_records_are_shown_newest_first_with_the_time_by_this_computer():
	now = 1797679147.0 - 25200.0 + 5  # the clock of the sensor is 5 seconds ahead of this computer
	replies = {devicecfg.CMD_TIME: (1797679147).to_bytes(4, "little") + b"\x00" * 4}
	data = (record(2, 1797678547, 3040, 31.6, 70.0), record(1, 1797679147 - 60, 3042, 31.7, 70.2))
	lines = devicecfg.describeRecords(data, replies, now, 25200.0, 50)
	assert lines[1] == "2 records read of 50 asked for, the newest first."
	assert lines[2].startswith("1: 2026-12-19 11:18:07 by its clock") and lines[2].endswith("31.70 degrees, 70.20 percent, 3042 mV")
	assert lines[3].startswith("2: ") and lines[-1].startswith("Bytes of the newest record: 01 00")
	assert "No records were received." in devicecfg.describeRecords((), {}, 0.0)[1]
	unset = devicecfg.describeRecords((record(1, 0xFFFFFFFE, 3000, 20.0, 50.0),), {}, 0.0)
	assert "1: clock not set;" in unset[2]
	noClock = devicecfg.describeRecords((record(1, 1797679147, 3000, 20.0, 50.0),), {}, 0.0)
	assert "by this computer" not in noClock[2] and noClock[2].startswith("1: 2026-12-19 11:19:07;")


def test_the_memory_is_read_after_the_commands_until_the_sensor_says_that_it_is_done(monkeypatch):
	monkeypatch.setattr(deviceclient, "REPLY_TIMEOUT", 0.05)
	writes = []
	sent = [record(1, 1797679147, 3042, 31.7, 70.2), record(2, 1797678547, 3040, 31.6, 70.0)]

	import sys as _sys
	fakeBleak(monkeypatch, {0x23: b"\x01\x00\x00\x00"}, writes=writes)
	client = _sys.modules["bleak"].BleakClient
	original = client.write_gatt_char

	async def write(self, uuid, data, response=None):
		await original(self, uuid, data, response)
		if data[0] == 0x35:
			for item in sent:
				self._handler(None, bytearray([0x35]) + item)
			self._handler(None, bytearray([0x35, 0, 0]))  # the end

	monkeypatch.setattr(client, "write_gatt_char", write)
	done, got = threading.Event(), []
	deviceclient.read(A1, lambda result: (got.append(result), done.set()), (devicecfg.CMD_TIME,), records=50)
	assert done.wait(10)
	assert got[0].error == "" and got[0].records == tuple(sent) and got[0].others == ()
	assert writes == [b"\x23", b"\x35\x32\x00"]  # the request is the command, the count (two bytes) and nothing else


``n
## File: test_devices.py
`py
import json

from XiaomiThermoStat import devices
from XiaomiThermoStat.devices import Device


def test_missing_and_damaged_files_give_an_empty_list(tmp_path):
	assert devices.load(str(tmp_path / "none.json")) == []
	bad = tmp_path / "bad.json"
	bad.write_text("{not json", encoding="utf-8")
	assert devices.load(str(bad)) == []
	bad.write_text('["a"]', encoding="utf-8")
	assert devices.load(str(bad)) == []


def test_roundtrip_keeps_order_names_and_unicode(tmp_path):
	path = str(tmp_path / "sub" / "devices.json")
	items = [Device("AA:BB:CC:DD:EE:02", "ห้องนอน", "ATC_DDEE02"), Device("AA:BB:CC:DD:EE:01")]
	devices.save(path, items)
	assert devices.load(path) == items
	assert not (tmp_path / "sub" / "devices.json.tmp").exists()


def test_load_cleans_up_addresses_and_skips_duplicates_and_junk(tmp_path):
	path = tmp_path / "d.json"
	path.write_text(json.dumps({"devices": [
		{"address": "aa:bb", "name": "A"}, {"address": "AA:BB", "name": "again"}, {"address": ""}, 5,
		{"name": "no address"}]}), encoding="utf-8")
	assert devices.load(str(path)) == [Device("AA:BB", "A", "")]


def test_the_alerts_of_a_sensor_roundtrip_and_damaged_entries_mean_the_default(tmp_path):
	path = str(tmp_path / "d.json")
	items = [
		Device("AA:01", "A", "", 0, devices.MODE_OWN, devices.Limits(tempHigh=30.0, humLow=25.5)),
		Device("AA:02", "B", "", 0, devices.MODE_OFF),
		Device("AA:03"),
	]
	devices.save(path, items)
	assert devices.load(path) == items
	data = json.load(open(path, encoding="utf-8"))
	data["devices"][0]["alerts"] = {"mode": "sometimes", "tempHigh": "hot", "humLow": True, "humHigh": 70}
	data["devices"][1]["alerts"] = "off"
	del data["devices"][2]["alerts"]
	json.dump(data, open(path, "w", encoding="utf-8"))
	loaded = devices.load(path)
	assert loaded[0] == Device("AA:01", "A", "", 0, devices.MODE_DEFAULT, devices.Limits(humHigh=70.0))
	assert loaded[1] == Device("AA:02", "B") and loaded[2] == Device("AA:03")

``n
## File: test_diagnostics.py
`py
import os

from XiaomiThermoStat.diagnostics import DiagnosticLog


def test_lines_are_added_with_the_time(tmp_path):
	log = DiagnosticLog(str(tmp_path / "sub" / "log.txt"))
	log.write("first")
	log.write("second")
	lines = open(log.path, encoding="utf-8").read().splitlines()
	assert [line.split(" ", 1)[1] for line in lines] == ["first", "second"] and lines[0][10] == "T"


def test_a_file_that_gets_too_long_loses_its_older_half_and_keeps_whole_lines(tmp_path):
	log = DiagnosticLog(str(tmp_path / "log.txt"), maxBytes=2000)
	for number in range(200):
		log.write("line %03d" % number)
	data = open(log.path, encoding="utf-8").read().splitlines()
	assert os.path.getsize(log.path) <= 2000 and data[-1].endswith("line 199")
	assert all(" line " in line and line[:4].isdigit() for line in data)  # no line was cut in two
	assert not any(line.endswith("line 000") for line in data) and len(data) > 20


def test_a_file_that_cannot_be_written_is_not_a_problem(tmp_path):
	blocked = tmp_path / "blocked"
	blocked.write_text("a file where the folder should be", encoding="utf-8")
	DiagnosticLog(str(blocked / "log.txt")).write("nothing happens")

``n
## File: test_dialogs.py
`py
from XiaomiThermoStat import dialogs


def test_order_columns_puts_shown_first_and_skips_required():
	columns = [("sensor", "S", 1), ("a", "A", 1), ("b", "B", 1), ("c", "C", 1)]
	assert dialogs.orderColumns(columns, ["c", "sensor", "x", "c"], ("sensor",)) == (["c", "a", "b"], 1)
	assert dialogs.orderColumns(columns, [], ("sensor",)) == (["a", "b", "c"], 0)


def test_chosen_columns_keep_required_first_and_follow_the_list_order():
	columns = [("sensor", "S", 1), ("a", "A", 1), ("b", "B", 1)]
	assert dialogs.chosenColumns(columns, ["b", "a"], {0}, ("sensor",)) == ["sensor", "b"]
	assert dialogs.chosenColumns(columns, ["b", "a"], {0, 1}, ("sensor",)) == ["sensor", "b", "a"]


def test_custom_range_problem():
	d = dialogs.CustomRangeDialog.__new__(dialogs.CustomRangeDialog)

	class Edit:
		def __init__(self, v):
			self.v = v

		def GetValue(self):
			return self.v

	d.firstEdit, d.lastEdit = Edit("2026-12-01"), Edit("2026-12-03")
	assert d.problem() is None and d.chosen() == ("2026-12-01", "2026-12-03")
	d.lastEdit = Edit("2026-11-30")
	assert d.problem()[1] is d.lastEdit
	d.firstEdit = Edit("nope")
	assert d.problem()[1] is d.firstEdit

``n
## File: test_exporter.py
`py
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

``n
## File: test_formatter.py
`py
from datetime import datetime, timedelta, timezone

from XiaomiThermoStat import formatter
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import Record

TZ = timezone(timedelta(hours=7))
RECORD = Record(datetime(2026, 12, 13, 9, 5, 0, tzinfo=TZ), "AA:BB", Reading(22.5, 50.55, 95, 3083))


def values(record=RECORD, name="Kitchen", **kwargs):
	args = dict(ageText="just now", fahrenheit=False, temperatureDecimals=1, humidityDecimals=0)
	args.update(kwargs)
	return formatter.buildValues(record, name, **args)


def test_format_number():
	assert formatter.formatNumber(22.5, 1) == "22.5"
	assert formatter.formatNumber(22.5, 0) == "22"
	assert formatter.formatNumber(50.55, 2) == "50.55"
	assert formatter.formatNumber(-0.04, 1) == "0.0"
	assert formatter.formatNumber(-1.25, 2) == "-1.25"


def test_build_values_celsius_and_fahrenheit():
	v = values()
	assert (v["device"], v["temp"], v["unit"], v["hum"], v["when"]) == ("Kitchen", "22.5", "C", "51", "just now")
	assert (v["time"], v["date"], v["battery"], v["mv"]) == ("09:05", "2026-12-13", "95", "3083")
	f = values(fahrenheit=True, temperatureDecimals=2)
	assert (f["temp"], f["unit"]) == ("72.50", "F")


def test_missing_battery_and_missing_record():
	v = values(Record(RECORD.when, "X", Reading(20.0, 40.0)))
	assert v["battery"] == "" and v["mv"] == ""
	none = values(None, "Hall", ageText="no reading yet")
	assert none["device"] == "Hall" and none["temp"] == "" and none["when"] == "no reading yet" and none["unit"] == "C"


def test_merge_gives_numbered_variables_and_plain_ones_for_the_first_sensor():
	merged = formatter.mergeValues([values(name="Kitchen"), values(None, "Hall", ageText="x")])
	assert merged["device"] == "Kitchen" and merged["device01"] == "Kitchen" and merged["device02"] == "Hall"
	assert merged["temp"] == merged["temp01"] == "22.5" and merged["temp02"] == "" and merged["unit"] == "C"
	assert formatter.mergeValues([]) == {}


def test_suffix_variables():
	line = "$device: temperature $temp degrees $unit, humidity $hum%, $when"
	assert formatter.suffixVariables(line, 2) == "$device02: temperature $temp02 degrees $unit, humidity $hum02%, $when02"
	assert formatter.suffixVariables("$mv $date $time $battery $other", 10) == "$mv10 $date10 $time10 $battery10 $other"


def test_render_replaces_known_variables_and_keeps_unknown_ones():
	assert formatter.render("t: $temp$unit\nh $hum%\n$when", formatter.mergeValues([values()])) == "t: 22.5C\nh 51%\njust now"
	assert formatter.render("$temp and $nothing and $", values()) == "22.5 and $nothing and $"
	assert formatter.render("  $hum  ", values()) == "51"


def test_template_encoding_roundtrip():
	text = "temperature: $temp\nhumidity $hum%\n$when\\n"
	encoded = formatter.encodeTemplate(text)
	assert "\n" not in encoded and encoded.startswith("temperature: $temp\\nhumidity")
	assert formatter.decodeTemplate(encoded) == text
	assert formatter.encodeTemplate("a\r\nb") == "a\\nb"
	assert formatter.decodeTemplate("a\\nb\\\\c") == "a\nb\\c"
	assert formatter.decodeTemplate("") == ""

``n
## File: test_importer.py
`py
"""Filling gaps from the memory of a sensor."""
import threading
from datetime import datetime

from XiaomiThermoStat import deviceclient, devicecfg, devices, importer
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.devices import Device
from XiaomiThermoStat.store import ReadingStore, Record

from test_devicecfg import README_CFG, record
from test_plugin_smoke import SD, plugin  # noqa: F401

import XiaomiThermoStat

A1 = "AA:BB:CC:DD:EE:01"
NOW = datetime(2026, 12, 20, 12, 0).timestamp()


def clock(seconds, setAt=0):
	return seconds.to_bytes(4, "little") + setAt.to_bytes(4, "little")


def test_the_number_of_records_covers_the_last_days():
	assert importer.recordCount({0x55: README_CFG}) == 337  # one record each 30 minutes
	assert importer.recordCount({0x55: README_CFG[:11] + b"\x00"}) == 0 and importer.recordCount({}) == 0


def test_the_times_are_corrected_with_the_drift_since_the_clock_was_set():
	offset = 25200
	sensorNow = int(NOW) + offset + 100  # 100 s ahead
	replies = {devicecfg.CMD_TIME: clock(sensorNow, sensorNow - 1000)}
	data = [record(1, sensorNow, 3000, 20.0, 50.0), record(2, sensorNow - 500, 3000, 21.0, 50.0),
		record(3, sensorNow - 2000, 3000, 22.0, 50.0), record(4, 0xFFFFFFFE, 3000, 22.0, 50.0),
		record(5, sensorNow - 8 * 86400, 3000, 22.0, 50.0)]
	got = importer.samplesFrom(data, replies, NOW, offset)
	assert [round(when - NOW) for when, t, h, mv in got] == [0, -450, -1900]
	assert importer.samplesFrom(data, {devicecfg.CMD_TIME: clock(5)}, NOW, offset) is None
	assert importer.samplesFrom(data, {}, NOW, offset) is None


def test_only_empty_intervals_are_filled_and_the_newest_reading_stays_last(tmp_path):
	store = ReadingStore(str(tmp_path))
	at = lambda seconds: datetime.fromtimestamp(NOW + seconds).astimezone()  # noqa: E731
	store.append(Record(at(0), A1, Reading(20.0, 50.0)))
	store.append(Record(at(1800), A1, Reading(23.0, 50.0)))
	assert len(store.sensors()[A1].between(None, None)) == 2  # read into the cache before the file is rewritten
	samples = [(NOW + 60, 99.0, 50.0, 3000), (NOW + 600, 21.0, 51.0, 3000), (NOW + 1200, 22.0, 52.0, 3000)]
	assert store.merge(A1.lower(), samples, 600) == 2
	assert store.sensors()[A1].between(None, None).temps() == [20.0, 21.0, 22.0, 23.0]
	assert store.last(A1).reading.temperature == 23.0
	assert store.merge(A1, samples, 600) == 0  # a second import adds nothing


def test_a_compressed_month_can_be_filled(tmp_path):
	store = ReadingStore(str(tmp_path))
	when = datetime(2026, 11, 30, 10, 0).astimezone()
	store.append(Record(when, A1, Reading(20.0, 50.0)))
	store.archive(datetime(2026, 12, 2))
	assert store.merge(A1, [(when.timestamp() + 600, 21.0, 50.0, 3000)], 600) == 1
	assert len(store.lines(A1)) == 2


def test_the_outcome_of_one_sensor(monkeypatch, tmp_path):
	sensorNow = int(NOW) + 25200
	answers = {}

	def read(address, onDone, commands, cancel=None, log=None, device=None, records=0):
		assert records is importer.recordCount
		onDone(answers["result"])

	monkeypatch.setattr(deviceclient, "read", read)
	monkeypatch.setattr(importer.time, "localtime", lambda: type("T", (), {"tm_gmtoff": 25200})())
	store = ReadingStore(str(tmp_path))
	one = lambda: importer.importSensor(store, A1, 600, None, threading.Event())  # noqa: E731
	replies = {devicecfg.CMD_CONFIG: README_CFG, devicecfg.CMD_TIME: clock(sensorNow)}
	answers["result"] = deviceclient.ReadResult(replies, records=(record(1, sensorNow - 600, 3000, 20.0, 50.0),), clockAt=NOW)
	assert one() == (importer.ADDED, 1)
	answers["result"] = deviceclient.ReadResult({devicecfg.CMD_CONFIG: README_CFG}, records=(), clockAt=NOW)
	assert one() == (importer.NO_CLOCK, 0)
	answers["result"] = deviceclient.ReadResult({devicecfg.CMD_CONFIG: README_CFG[:11] + b"\x00"})
	assert one() == (importer.OFF, 0)
	answers["result"] = deviceclient.ReadResult({}, deviceclient.FAILED, "x")
	assert one() == (importer.FAILED, 0)


def test_a_sensor_heard_again_after_a_long_silence_has_its_memory_imported(plugin, monkeypatch):
	asked = []
	plugin.setDevices([Device(A1, "Kitchen", importMemory=True)])
	plugin.importMemory = lambda items, manual=False: asked.append(items[0].address)
	clock = [1e9]
	monkeypatch.setattr(XiaomiThermoStat.time, "time", lambda: clock[0])
	for step, expected in ((0, 0), (60, 0), (1300, 1), (1300, 1), (2000, 2)):
		clock[0] += step
		plugin._onAdvertisement(A1, SD, -60)
		assert len(asked) == expected  # not at the start, not after a short pause, and not twice in the cooldown


def test_imports_come_one_after_the_other_and_a_manual_one_stays_manual(plugin, monkeypatch):
	done = []
	plugin._import = lambda sensors, report, manual=False: done.append((sensors[0][0].address, manual))
	one, two = Device(A1, importMemory=True), Device("AA:BB:CC:DD:EE:02", importMemory=True)
	plugin._importRunning = True  # one is running: the others wait
	plugin.importMemory([one])
	plugin.importMemory([one, two], manual=True)
	plugin.importMemory([one])
	plugin._importRunning = False
	plugin._importLoop()
	assert done == [(A1, True), ("AA:BB:CC:DD:EE:02", True)] and not plugin._importRunning


def test_the_choice_of_a_sensor_is_saved(tmp_path):
	path = str(tmp_path / "d.json")
	items = [Device(A1, importMemory=True), Device("AA:02")]
	devices.save(path, items)
	assert devices.load(path) == items

``n
## File: test_plugin_smoke.py
`py
"""Imports the real plugin module against stub NVDA modules and drives it without BLE."""
import json
from datetime import datetime, timedelta

import pytest

from stubs import CLIP, CONF, CONF_DEFAULTS, LOG, OPENED, REPEAT, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402

BTHOME = bytes.fromhex("40 00 05 01 5f 02 ca 08 03 bf 13 0c 0b 0c")
SD = {decoder.BTHOME_UUID: BTHOME}  # 22.5 C, 50.55 %, battery 95 %, 3083 mV
OTHER = {decoder.BTHOME_UUID: bytes.fromhex("40 02 d0 07 03 10 27")}  # 20.0 C, 100 %
A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
DEFAULT_TEXT = "temperature: 22.5 degrees C\nhumidity 51%\njust now"


@pytest.fixture
def plugin(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS)
	UI.clear()
	LOG.clear()
	CLIP.clear()
	OPENED.clear()
	REPEAT[0] = 0
	return XiaomiThermoStat.GlobalPlugin()


def rows(plugin):
	return len(plugin._store.lines())


def test_nothing_yet(plugin):
	plugin.script_speakLatest(None)
	assert UI == ["No reading available"]
	assert not hasattr(plugin, "script_speakBattery")  # the battery is a variable of the template


def test_first_sensor_is_added_saved_stored_and_spoken(plugin, monkeypatch):
	plugin._onAdvertisement("aa:bb:cc:dd:ee:01", SD, -60, "ATC_DDEE01")
	assert plugin.devices == [Device(A1, "ATC_DDEE01", "ATC_DDEE01")]
	assert UI == ["Thermometer sensor selected"]
	assert json.load(open(plugin._devicesPath, encoding="utf-8"))["devices"][0]["address"] == A1
	plugin.script_speakLatest(None)
	assert UI[1] == DEFAULT_TEXT
	assert rows(plugin) == 1
	# a second advertisement inside the interval updates the latest value but writes nothing
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 1
	# after the interval it writes again
	monkeypatch.setattr(plugin, "_now", lambda: datetime.now().astimezone() + timedelta(seconds=601))
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 2


def test_unlisted_sensors_are_not_followed_but_are_detected(plugin):
	plugin._onAdvertisement(A1, SD, -70, "ATC_1")
	plugin._onAdvertisement(A2, OTHER, -40, "ATC_2")
	plugin._onAdvertisement("AA:BB:CC:DD:EE:03", OTHER, None)
	assert A2 not in plugin._latest and rows(plugin) == 1
	assert [s[0] for s in plugin.detectedSensors()] == [A2, A1, "AA:BB:CC:DD:EE:03"]
	assert plugin.detectedSensors()[0][3] == "ATC_2"


def test_garbage_and_empty_service_data_are_ignored(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:04", {}, -70)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:04", {"0000fe9f-0000-1000-8000-00805f9b34fb": b"1"}, -70)
	assert plugin.devices == [] and not any(lvl == "error" for lvl, _ in LOG)


def test_several_sensors_are_followed_and_stored_independently(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2.lower())])
	plugin._onAdvertisement(A1, SD, -60)
	plugin._onAdvertisement(A2, OTHER, -50)
	plugin._onAdvertisement(A1, SD, -60)
	assert rows(plugin) == 2 and UI == []
	plugin.script_speakLatest(None)
	assert UI[-1] == (
		"Kitchen: temperature 22.5 degrees C, humidity 51%, just now\n"
		"Sensor 2: temperature 20.0 degrees C, humidity 100%, just now")


def test_numbered_variables_and_plain_ones_for_the_first_sensor(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin._onAdvertisement(A2, OTHER, -50)
	CONF["conf"]["XiaomiThermoStat"]["template"] = "$device01 $temp01|$device02 $temp02|$device $temp|$temp03"
	plugin.script_speakLatest(None)
	assert UI[-1] == "Kitchen 22.5|Hall 20.0|Kitchen 22.5|$temp03"


def test_a_listed_sensor_without_reading_says_so(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin.script_speakLatest(None)
	assert UI[-1].splitlines()[1] == "Hall: temperature  degrees C, humidity %, no reading yet"


def test_set_devices_reorders_removes_and_persists(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin.setDevices([Device(A2, "Hall")])
	assert A1 not in plugin._latest and A1 not in plugin._lastBucket
	again = XiaomiThermoStat.GlobalPlugin()
	assert again.devices == [Device(A2, "Hall")]


def test_devices_and_latest_are_loaded_at_startup(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	again = XiaomiThermoStat.GlobalPlugin()
	assert again.devices == [Device(A1, "Kitchen")] and again._latest[A1].reading.temperature == 22.5


def test_a_sensor_chosen_by_an_earlier_version_is_migrated(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS, deviceAddress="aa:bb:cc:dd:ee:09")
	plugin = XiaomiThermoStat.GlobalPlugin()
	assert plugin.devices == [Device("AA:BB:CC:DD:EE:09")]
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device("AA:BB:CC:DD:EE:09")]


def test_the_value_heard_last_is_spoken_with_its_own_age(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\njust now")
	plugin._latest[A1] = plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5))
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\n5 minutes ago")


def test_after_a_start_the_last_stored_row_is_spoken_until_the_sensor_is_heard(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin._store.append(plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5)))
	again = XiaomiThermoStat.GlobalPlugin()
	again.script_speakLatest(None)
	assert UI[-1].endswith("\njust now") is False and UI[-1].endswith("\n5 minutes ago")
	again._onAdvertisement(A1, SD, -60)
	again.script_speakLatest(None)
	assert UI[-1].endswith("\njust now")


def test_formatting_options_and_template(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	conf = CONF["conf"]["XiaomiThermoStat"]
	conf.update(temperatureUnit="fahrenheit", temperatureDecimals=2, humidityDecimals=2)
	conf["template"] = "$temp $unit|$hum|$battery|$mv|$device"
	plugin.script_speakLatest(None)
	assert UI[-1] == "72.50 F|50.55|95|3083|Sensor 1"
	conf["template"] = "t $temp\\n$hum%\\n$when"
	conf.update(temperatureUnit="celsius", temperatureDecimals=1, humidityDecimals=0)
	plugin.script_speakLatest(None)
	assert UI[-1] == "t 22.5\n51%\njust now"


def test_pressing_twice_copies_and_three_times_opens_the_settings(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	UI.clear()
	REPEAT[0] = 1
	plugin.script_speakLatest(None)
	assert CLIP == [DEFAULT_TEXT] and UI == []
	REPEAT[0] = 2
	plugin.script_speakLatest(None)
	assert len(OPENED) == 1 and OPENED[0][1].__name__ == "XiaomiThermoStatSettingsPanel"


def test_preview_always_uses_invented_values_for_the_sensors_it_is_given(plugin):
	assert plugin.previewReport("", False, 1, 0) == "temperature: 22.5 degrees C\nhumidity 55%\njust now"
	plugin._onAdvertisement(A1, OTHER, -60)  # a real reading does not change the preview
	assert plugin.previewReport("$temp$unit $hum", True, 0, 0) == "72F 55"
	assert plugin.previewReport("$device01 $temp01|$device02 $temp02|$temp03", False, 1, 0, ["Kitchen", "Hall"]) == (
		"Kitchen 22.5|Hall 24.0|$temp03")
	default = plugin.previewReport("", False, 1, 0, ["Kitchen", "Hall"])
	assert default.splitlines()[0].startswith("Kitchen: temperature 22.5") and "Hall: temperature 24.0" in default


def test_reload_settings_changes_the_store_interval(plugin):
	CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] = 120
	plugin.reloadSettings()
	assert plugin._storeInterval == 120.0


def test_default_templates():
	assert XiaomiThermoStat.defaultTemplateText(1) == "temperature: $temp degrees $unit\nhumidity $hum%\n$when"
	assert XiaomiThermoStat.defaultTemplateText(2).splitlines()[1].startswith("$device02: temperature $temp02")


def test_settings_panel_is_registered_and_removed_by_the_plugin(plugin):
	from gui.settingsDialogs import NVDASettingsDialog
	names = lambda: [c.__name__ for c in NVDASettingsDialog.categoryClasses]  # noqa: E731
	assert "XiaomiThermoStatSettingsPanel" in names()
	plugin.terminate()
	assert "XiaomiThermoStatSettingsPanel" not in names()


@pytest.mark.parametrize("seconds,text", [
	(5, "just now"), (60, "1 minute ago"), (125, "2 minutes ago"), (3600, "1 hour ago"),
	(7200, "2 hours ago"), (47 * 3600, "47 hours ago"), (50 * 3600, "2 days ago"),
])
def test_age_text(seconds, text):
	assert XiaomiThermoStat._describeAge(seconds) == text


def test_the_months_that_are_over_are_compressed_once_for_each_month_when_the_option_is_on(plugin, monkeypatch):
	from datetime import datetime

	class Now:
		def __init__(self, target, name=None, daemon=None):
			self.target = target

		def start(self):
			self.target()

	monkeypatch.setattr(XiaomiThermoStat.threading, "Thread", Now)
	calls = []
	plugin._archive = lambda: calls.append(1)
	plugin._maybeArchive(datetime(2026, 12, 1))
	assert calls == []  # the option is off
	CONF["conf"]["XiaomiThermoStat"]["compressOldData"] = True
	plugin.reloadSettings()
	plugin._maybeArchive(datetime(2026, 12, 1))
	plugin._maybeArchive(datetime(2026, 12, 20))
	assert calls == [1]
	plugin._maybeArchive(datetime(2027, 1, 1))
	assert calls == [1, 1]
	CONF["conf"]["XiaomiThermoStat"]["compressOldData"] = False
	plugin.reloadSettings()
	plugin._maybeArchive(datetime(2027, 2, 1))
	assert calls == [1, 1]
	CONF["conf"]["XiaomiThermoStat"]["compressOldData"] = True
	plugin.reloadSettings()
	plugin._maybeArchive(datetime(2027, 2, 2))  # switched on again: the old months are looked at again
	assert calls == [1, 1, 1]


def test_changing_the_scanning_mode_restarts_a_running_scan_with_the_new_mode(plugin, monkeypatch):
	events = []
	scanner = plugin._scanner
	running = [False]
	monkeypatch.setattr(type(scanner), "running", property(lambda self: running[0]))
	monkeypatch.setattr(type(scanner), "start", lambda self: (events.append(("start", self.mode)), running.__setitem__(0, True)))
	monkeypatch.setattr(type(scanner), "stop", lambda self, timeout=2.0: (events.append(("stop", self.mode)), running.__setitem__(0, False)))
	assert scanner.mode == "active"
	CONF["conf"]["XiaomiThermoStat"]["scanMode"] = "passive"
	plugin.reloadSettings()  # not scanning: only the mode is kept for the next start
	assert scanner.mode == "passive" and not any(kind == "start" for kind, mode in events)
	plugin._startScanning()
	events.clear()
	CONF["conf"]["XiaomiThermoStat"]["scanMode"] = "active"
	plugin.reloadSettings()
	assert events == [("stop", "passive"), ("start", "active")] and plugin._scanner.mode == "active"
	events.clear()
	plugin.reloadSettings()  # nothing changed: the scan is not touched
	assert events == []

``n
## File: test_scanner.py
`py
import sys
import threading
import types
from types import SimpleNamespace

from XiaomiThermoStat.scanner import Scanner

MODES = []  # the scanning mode that each BleakScanner was made with


def _fakeBleak(monkeypatch, fail=False):
	class BleakScanner:
		def __init__(self, detection_callback=None, scanning_mode="active"):
			self._cb = detection_callback
			MODES.append(scanning_mode)

		async def __aenter__(self):
			if fail:
				raise RuntimeError("no bluetooth")
			self._cb(SimpleNamespace(address="AA:BB"), SimpleNamespace(service_data={"u": b"\x01"}, rssi=-50, local_name="ATC_1"))
			return self

		async def __aexit__(self, *exc):
			return False

	monkeypatch.setitem(sys.modules, "bleak", types.SimpleNamespace(BleakScanner=BleakScanner))


def test_scanner_delivers_advertisements_and_stops_cleanly(monkeypatch):
	_fakeBleak(monkeypatch)
	got, failures, seen = [], [], threading.Event()

	def onAdv(*args):
		got.append(args)
		seen.set()

	scanner = Scanner(onAdv, failures.append)
	scanner.start()
	assert seen.wait(3)
	assert scanner.running
	scanner.stop()
	assert not scanner.running
	assert got == [("AA:BB", {"u": b"\x01"}, -50, "ATC_1")] and failures == []
	scanner.start()  # can be restarted
	assert scanner.running
	scanner.stop()
	assert not scanner.running


def test_scanner_reports_a_start_failure_and_can_be_stopped(monkeypatch):
	_fakeBleak(monkeypatch, fail=True)
	failures, done = [], threading.Event()
	scanner = Scanner(lambda *a: None, lambda e: (failures.append(e), done.set()))
	scanner.start()
	assert done.wait(3)
	scanner.stop()
	assert not scanner.running and isinstance(failures[0], RuntimeError)


def test_missing_bleak_is_reported_not_raised(monkeypatch):
	monkeypatch.setitem(sys.modules, "bleak", None)
	failures, done = [], threading.Event()
	scanner = Scanner(lambda *a: None, lambda e: (failures.append(e), done.set()))
	scanner.start()
	assert done.wait(3)
	assert isinstance(failures[0], ImportError)


def test_the_scanner_remembers_the_device_that_it_heard(monkeypatch):
	_fakeBleak(monkeypatch)
	seen = threading.Event()
	scanner = Scanner(lambda *args: seen.set(), lambda e: None)
	assert scanner.deviceFor("aa:bb") is None
	scanner.start()
	assert seen.wait(3)
	scanner.stop()
	assert scanner.deviceFor("aa:bb").address == "AA:BB" and scanner.deviceFor("AA:BB") is scanner.deviceFor("aa:bb")


def test_the_scanning_mode_is_passed_to_bleak(monkeypatch):
	_fakeBleak(monkeypatch)
	MODES.clear()
	scanner = Scanner(lambda *a: None, lambda e: None)
	assert scanner.mode == "active"
	for mode in ("active", "passive"):
		scanner.mode = mode
		scanner.start()
		deadline = __import__("time").time() + 3
		while len(MODES) < (1 if mode == "active" else 2) and __import__("time").time() < deadline:
			__import__("time").sleep(0.01)
		scanner.stop()
	assert MODES == ["active", "passive"]

``n
## File: test_sensor_removal.py
`py
"""Removing a sensor: the questions, the deletion of its readings and what happens when none is left."""
from datetime import datetime, timedelta, timezone

from stubs import ANSWERS, CONF, MESSAGES, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder  # noqa: E402
from XiaomiThermoStat.decoder import Reading  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import ReadingStore, Record  # noqa: E402

from test_settings import SD, fakePanel, fakeSensors, keepSensors, plugin  # noqa: E402,F401

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
YES, NO = 2, 8
TZ = timezone(timedelta(hours=7))


def rec(minute, device, t=22.5):
	return Record(datetime(2026, 12, 12, 10, 0, 0, tzinfo=TZ) + timedelta(minutes=minute), device, Reading(t, 50.0, 90, None))


def test_store_deletes_the_rows_of_one_sensor_only(tmp_path):
	s = ReadingStore(str(tmp_path))
	for i in range(4):
		s.append(rec(i, A1))
		s.append(rec(i, A2.lower() if i == 0 else A2, t=30.0))
	assert len(s.samples()) == 8
	assert s.deleteDevice(A1.lower()) == 4
	assert {x.device.upper() for x in s.samples()} == {A2} and len(s.samples()) == 4
	assert s.last(A1) is None and s.last(A2).reading.temperature == 30.0
	assert s.files(A1) == [] and not (tmp_path / "readings" / "AA-BB-CC-DD-EE-01").exists()  # its folder is gone
	assert s.files(A2) and s.lines(A2)  # the other sensor is untouched
	assert s.deleteDevice(A1) == 0 and s.deleteDevice("AA:BB:CC:DD:EE:99") == 0
	s.append(rec(9, A1))  # appending still works after the folder was deleted
	assert len(s.samples()) == 5


def test_store_delete_without_a_file(tmp_path):
	assert ReadingStore(str(tmp_path / "none.csv")).deleteDevice(A1) == 0


def test_remove_asks_first_and_keeps_the_sensor_on_no(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	MESSAGES.clear()
	ANSWERS[:] = [NO]
	sensors._removeSelected()
	assert [d.address for d in sensors._pending] == [A1, A2] and len(MESSAGES) == 1
	assert "Kitchen" in MESSAGES[0][0] and sensors._purge == set()


def test_remove_without_stored_readings_asks_once(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	MESSAGES.clear()
	ANSWERS[:] = [YES]
	sensors._removeSelected()
	assert [d.address for d in sensors._pending] == [A2] and len(MESSAGES) == 1 and sensors._purge == set()


def test_remove_with_readings_asks_about_them_and_deletes_them_only_on_save(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, SD, -60)
	plugin._onAdvertisement(A2, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	MESSAGES.clear()
	ANSWERS[:] = [YES, YES]
	sensors._removeSelected()
	assert len(MESSAGES) == 2 and "cannot be undone" in MESSAGES[1][0] and sensors._purge == {A1}
	assert plugin.store.last(A1) is not None  # nothing is deleted before OK
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices == [Device(A2, "Hall")] and plugin.store.last(A1) is None
	assert plugin.store.last(A2) is not None and panel._purge == set()


def test_answering_no_to_the_second_question_keeps_the_readings(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	ANSWERS[:] = [YES, NO]
	sensors._removeSelected()
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices == [] and plugin.store.last(A1) is not None


def test_adding_the_sensor_again_before_saving_keeps_its_readings(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	ANSWERS[:] = [YES, YES]
	sensors._removeSelected()
	sensors._addDevice(A1, "")
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.store.last(A1) is not None and plugin.devices[0].address == A1


def test_cancelling_the_settings_deletes_nothing(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	ANSWERS[:] = [YES, YES]
	sensors._removeSelected()
	del sensors  # the dialog was cancelled: nothing was kept
	assert plugin.store.last(A1) is not None and plugin.devices == [Device(A1, "Kitchen")]


def test_a_followed_sensor_cannot_have_its_readings_deleted(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, SD, -60)
	assert plugin.hasReadings(A1) and not plugin.hasReadings(A2)
	assert plugin.deleteReadings(A1) == 0 and plugin.store.last(A1) is not None


def test_no_sensor_is_chosen_again_after_the_user_removed_every_sensor(plugin):
	plugin._onAdvertisement(A1, SD, -60, "ATC_1")
	assert plugin.devices == [Device(A1, "ATC_1", "ATC_1")]
	plugin.setDevices([])
	UI.clear()
	plugin._onAdvertisement(A1, SD, -60, "ATC_1")
	assert plugin.devices == [] and UI == []
	assert [s[0] for s in plugin.detectedSensors()] == [A1]  # it can still be picked in the list of detected sensors
	again = XiaomiThermoStat.GlobalPlugin()
	again._onAdvertisement(A1, SD, -60)
	assert again.devices == []

``n
## File: test_settings.py
`py
"""Settings panel and sensor picker, driven against the stub GUI modules of stubs.py."""
from types import SimpleNamespace

import pytest

from stubs import ANSWERS, BEEPS, CONF, CONF_DEFAULTS, MESSAGES, OPENED, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import alerts, decoder, sensorsdialog, settings  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402

SD = {decoder.BTHOME_UUID: bytes.fromhex("40 00 05 01 5f 02 ca 08 03 bf 13 0c 0b 0c")}
A1, A2, A3 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02", "AA:BB:CC:DD:EE:03"


@pytest.fixture
def plugin(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	CONF["conf"]["XiaomiThermoStat"].update(CONF_DEFAULTS)
	UI.clear()
	p = XiaomiThermoStat.GlobalPlugin()
	settings.register(p)
	yield p
	settings.unregister()


class Box:
	"""A control with a value."""

	def __init__(self, value=None):
		self.value = value
		self.focused = False
		self.written = []

	def GetValue(self):
		return self.value

	def SetValue(self, value):
		self.value = value

	def GetSelection(self):
		return self.value

	def SetFocus(self):
		self.focused = True

	def WriteText(self, text):
		self.written.append(text)


class FakeList:
	def __init__(self):
		self.rows = []
		self.states = {}
		self.focused = False

	def GetItemCount(self):
		return len(self.rows)

	def InsertItem(self, index, text):
		self.rows.insert(index, {0: text})
		return index

	def SetItem(self, index, column, text):
		self.rows[index][column] = text

	def DeleteItem(self, index):
		del self.rows[index]

	def DeleteAllItems(self):
		self.rows = []

	def GetFirstSelected(self):
		for index in range(len(self.rows)):
			if self.states.get(index):
				return index
		return -1

	def SetItemState(self, index, state, mask):
		self.states[index] = bool(state)

	def EnsureVisible(self, index):
		pass

	def SetFocus(self):
		self.focused = True


def fakePanel(plugin, template=""):
	panel = settings.XiaomiThermoStatSettingsPanel.__new__(settings.XiaomiThermoStatSettingsPanel)
	panel.autoStartCheckBox, panel.intervalEdit, panel.intervalUnitChoice = Box(False), Box(10), Box(1)
	panel.compressCheckBox = Box(True)
	panel.scanModeChoice = Box(0)
	panel.unitChoice = Box(0)
	panel._alertSettings = alerts.loadSettings(CONF["conf"]["XiaomiThermoStat"])
	panel.temperatureDecimalsEdit, panel.humidityDecimalsEdit = Box(1), Box(0)
	panel.templateEdit, panel.previewEdit = Box(template), Box("")
	panel.sensorsButton = Box()
	panel._pending = list(plugin.devices)
	panel._purge = set()
	return panel


def fakeSensors(plugin, fahrenheit=False, defaultInterval=600):
	"""The dialog of the sensors, as it is when it is opened from the panel."""
	dialog = sensorsdialog.SensorsDialog.__new__(sensorsdialog.SensorsDialog)
	dialog._plugin = plugin
	dialog._pending = list(plugin.devices)
	dialog._purge = set()
	dialog._defaultInterval = defaultInterval
	dialog._alertSettings = alerts.loadSettings(CONF["conf"]["XiaomiThermoStat"])
	dialog._fahrenheit = fahrenheit
	dialog.deviceList, dialog.addButton = FakeList(), Box()
	for index in range(len(dialog._pending)):
		dialog.deviceList.InsertItem(index, "")
		dialog._setRow(index)
	return dialog


def keepSensors(panel, dialog):
	"""What the panel does when the dialog of the sensors is closed with OK."""
	panel._setSensors(*dialog.chosen())


def test_register_and_unregister_add_and_remove_the_category(plugin):
	from gui.settingsDialogs import NVDASettingsDialog
	assert settings.XiaomiThermoStatSettingsPanel in NVDASettingsDialog.categoryClasses
	settings.unregister()
	assert settings.XiaomiThermoStatSettingsPanel not in NVDASettingsDialog.categoryClasses
	settings.register(plugin)
	settings.register(plugin)  # twice is harmless
	assert NVDASettingsDialog.categoryClasses.count(settings.XiaomiThermoStatSettingsPanel) == 1


def test_panel_builds_its_controls(plugin, monkeypatch):
	# The stub controls have no numbers to preview with; the preview has its own test.
	monkeypatch.setattr(settings.XiaomiThermoStatSettingsPanel, "_updatePreview", lambda self: None)
	panel = settings.XiaomiThermoStatSettingsPanel(None)
	panel.makeSettings(object())
	for name in (
		"autoStartCheckBox", "compressCheckBox", "intervalEdit", "intervalUnitChoice", "sensorsButton", "alertsButton",
		"unitChoice", "temperatureDecimalsEdit", "humidityDecimalsEdit", "templateEdit", "insertButton", "previewEdit",
		"statsButton",
	):
		assert hasattr(panel, name)
	assert panel._pending == []
	assert not any(hasattr(panel, name) for name in ("deviceList", "addButton", "renameButton", "removeButton"))


def test_the_dialog_of_the_sensors_builds_its_controls(plugin):
	plugin.setDevices([Device(A1, "Kitchen")])
	dialog = sensorsdialog.SensorsDialog(None, plugin, plugin.devices, set(), 600, alerts.AlertSettings(), False)
	for name in (
		"deviceList", "addButton", "renameButton", "removeButton", "intervalButton", "sensorAlertsButton", "hardwareButton",
	):
		assert hasattr(dialog, name)
	assert dialog.chosen() == ([Device(A1, "Kitchen")], set())


def test_the_panel_opens_the_dialog_of_the_sensors_and_keeps_what_it_returns(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen")])
	panel = fakePanel(plugin, template="$device01")
	panel.intervalEdit, panel.intervalUnitChoice, panel.unitChoice = Box(2), Box(1), Box(1)
	seen = []

	class Fake:
		def __init__(self, parent, owner, devicesList, purge, interval, alertSettings, fahrenheit):
			seen.append((owner is plugin, [d.address for d in devicesList], purge, interval, fahrenheit))

		def ShowModal(self):
			return 5100

		def chosen(self):
			return [Device(A2, "Hall")], {A1}

		def Destroy(self):
			seen.append("destroyed")

	monkeypatch.setattr(sensorsdialog, "SensorsDialog", Fake)
	panel.onSensors(None)
	assert seen == [(True, [A1], set(), 120, True), "destroyed"] and panel.sensorsButton.focused
	assert panel._pending == [Device(A2, "Hall")] and panel._purge == {A1}
	assert panel.previewEdit.value == "Hall"  # the preview follows the sensors


def test_rows_show_position_name_and_address(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2)])
	sensors = fakeSensors(plugin)
	assert [row[2] for row in sensors.deviceList.rows] == [A1, A2]
	assert [row[0] for row in sensors.deviceList.rows] == ["1", "2"]
	assert [row[1] for row in sensors.deviceList.rows] == ["Kitchen", "Sensor 2"]
	assert [row[4] for row in sensors.deviceList.rows] == ["Default", "Default"]
	assert [row[5] for row in sensors.deviceList.rows] == ["", ""]


def test_add_rename_move_and_remove(plugin):
	sensors = fakeSensors(plugin)
	sensors._addDevice(A1, "ATC_1")
	sensors._addDevice(A2, "ATC_2")
	sensors._addDevice(A1, "ATC_1")  # already listed: nothing is added
	assert [d.address for d in sensors._pending] == [A1, A2] and sensors.deviceList.focused
	sensors._renameDevice(1, "  Hall ")
	assert sensors._pending[1].name == "Hall" and sensors.deviceList.rows[1][1] == "Hall"
	assert sensors._moveDevice(1, -1) and [d.address for d in sensors._pending] == [A2, A1]
	assert [row[2] for row in sensors.deviceList.rows] == [A2, A1] and sensors.deviceList.rows[0][0] == "1"
	assert sensors.deviceList.states[0] is True and sensors.deviceList.states[1] is False
	assert not sensors._moveDevice(0, -1) and not sensors._moveDevice(1, 1)
	sensors._removeDevice(0)
	assert [d.address for d in sensors._pending] == [A1] and sensors.deviceList.rows[0][0] == "1"
	sensors._removeDevice(0)
	assert sensors._pending == [] and sensors.addButton.focused


def test_ctrl_up_and_down_move_the_selected_sensor(plugin):
	plugin.setDevices([Device(A1), Device(A2)])
	sensors = fakeSensors(plugin)
	sensors.deviceList.states[0] = True
	skipped = []
	evt = lambda key, ctrl=False: SimpleNamespace(  # noqa: E731
		ControlDown=lambda: ctrl, GetKeyCode=lambda: key, HasAnyModifiers=lambda: ctrl,
		Skip=lambda: skipped.append(key))
	sensors.onDeviceKey(evt(317, True))  # Ctrl+Down
	assert [d.address for d in sensors._pending] == [A2, A1]
	sensors.onDeviceKey(evt(315, False))  # Up without Ctrl is left to the list
	assert skipped == [315]
	renamed = []
	sensors._renameSelected = lambda: renamed.append("rename")
	sensors.onDeviceKey(evt(341))  # F2
	sensors.onDeviceKey(evt(341, True))  # Ctrl+F2 is not ours
	assert renamed == ["rename"] and skipped == [315, 341]
	sensors.deviceList.states[0] = True
	sensors.deviceList.states[1] = False
	ANSWERS[:] = [8]
	sensors.onDeviceKey(evt(127))  # Delete asks first: No keeps the sensor
	assert [d.address for d in sensors._pending] == [A2, A1]
	ANSWERS[:] = [2]
	sensors.onDeviceKey(evt(127))  # Yes removes the selected sensor
	assert [d.address for d in sensors._pending] == [A1]
	assert sensors.deviceList.rows[0][2] == A1


def test_enter_in_the_template_is_a_new_line_not_ok(plugin):
	panel = fakePanel(plugin)
	calls = []
	enter = SimpleNamespace(GetKeyCode=lambda: 13, DoAllowNextEvent=lambda: calls.append("allow"), Skip=lambda: calls.append("skip"))
	other = SimpleNamespace(GetKeyCode=lambda: 65, DoAllowNextEvent=lambda: calls.append("allow"), Skip=lambda: calls.append("skip"))
	panel.onTemplateCharHook(enter)
	panel.onTemplateCharHook(other)
	assert calls == ["allow", "skip"]


def test_variable_menu_lists_plain_and_numbered_variables(plugin, monkeypatch):
	class Menu:
		def __init__(self):
			self.items, self.subs = [], []

		def Append(self, itemId, label):
			self.items.append(label)
			return label

		def AppendSubMenu(self, submenu, label):
			self.subs.append((label, submenu))

	monkeypatch.setattr(settings.wx, "Menu", Menu, raising=False)
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2)])
	panel = fakePanel(plugin)
	menu = panel._buildVariableMenu()
	assert "$&device: sensor name" in menu.items and "$&unit: C or F" in menu.items
	assert "$t&ime: time of the reading (hh:mm)" in menu.items and "$d&ate: date of the reading" in menu.items
	assert [label for label, _ in menu.subs] == ["&1. Sensor 1: Kitchen", "&2. Sensor 2: Sensor 2"]
	assert "$&temp02: temperature" in menu.subs[1][1].items
	keys = [label.split("&")[1][0] for label in menu.items]  # one shortcut key for each item of the menu
	assert len(set(keys)) == len(keys) == 9
	panel._insertText("$hum")
	assert panel.templateEdit.written == ["$hum"] and panel.templateEdit.focused


def test_preview_follows_the_unsaved_options(plugin):
	panel = fakePanel(plugin, template="$temp$unit $hum")
	panel.unitChoice, panel.temperatureDecimalsEdit, panel.humidityDecimalsEdit = Box(1), Box(0), Box(1)
	panel._updatePreview()
	assert panel.previewEdit.value == "72F 55.0"


def test_panel_saves_options_template_and_devices(plugin):
	plugin._onAdvertisement(A1, SD, -60)
	plugin._onAdvertisement(A2, SD, -50)
	panel = fakePanel(plugin, template="t $temp\n$hum")
	panel.autoStartCheckBox, panel.intervalEdit = Box(True), Box(30)
	panel.intervalUnitChoice = Box(1)  # minutes
	panel.unitChoice, panel.temperatureDecimalsEdit, panel.humidityDecimalsEdit = Box(1), Box(2), Box(1)
	sensors = fakeSensors(plugin)
	sensors._addDevice(A2, "")
	sensors._renameDevice(0, "Kitchen")
	keepSensors(panel, sensors)
	panel.onSave()
	conf = CONF["conf"]["XiaomiThermoStat"]
	assert conf["autoStart"] is True and conf["storeIntervalSeconds"] == 1800
	assert conf["temperatureUnit"] == "fahrenheit" and conf["temperatureDecimals"] == 2 and conf["humidityDecimals"] == 1
	assert conf["template"] == "t $temp\\n$hum" and plugin._storeInterval == 1800.0
	assert plugin.devices == [Device(A1, "Kitchen"), Device(A2)]


def test_the_scanning_mode_is_saved_and_given_to_the_scanner(plugin):
	panel = fakePanel(plugin)
	panel.scanModeChoice = Box(1)
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["scanMode"] == "passive" and plugin._scanner.mode == "passive"
	panel.scanModeChoice = Box(0)
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["scanMode"] == "active" and plugin._scanner.mode == "active"


def test_default_template_is_saved_as_empty(plugin):
	from XiaomiThermoStat import defaultTemplateText
	panel = fakePanel(plugin, template=defaultTemplateText(0))
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["template"] == ""
	panel.templateEdit = Box("   ")
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["template"] == ""
	panel._pending = [Device(A1), Device(A2)]
	panel.templateEdit = Box(defaultTemplateText(2))
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["template"] == ""


def test_picker_lists_sensors_strongest_first_and_returns_the_choice(plugin):
	plugin._onAdvertisement(A1, SD, -70, "ATC_1")
	plugin._onAdvertisement(A2, SD, -40, "ATC_2")
	dialog = sensorsdialog.SensorPickerDialog.__new__(sensorsdialog.SensorPickerDialog)
	dialog.chosenAddress, dialog.chosenName, dialog._sensors, dialog.sensorList = "", "", [], FakeList()
	dialog._exclude, dialog._timer, dialog._plugin = set(), None, plugin
	dialog.sensorList.GetFirstSelected = lambda: dialog.selected
	dialog._fillList()
	assert dialog._sensors == [(A2, "ATC_2"), (A1, "ATC_1")]
	row = dialog.sensorList.rows[0]
	assert (row[0], row[1], row[2], row[3], row[4], row[5]) == ("ATC_2", A2, "22.5", "51%", "-40 dBm", "just now")
	dialog.selected = 1
	dialog.onOk(SimpleNamespace())
	assert (dialog.chosenAddress, dialog.chosenName) == (A1, "ATC_1")
	dialog.chosenAddress = ""
	dialog.selected = -1
	dialog.onOk(SimpleNamespace())
	assert dialog.chosenAddress == ""


def test_open_settings_opens_the_addon_category(plugin):
	OPENED.clear()
	settings.openSettings()
	assert OPENED[0][1] is settings.XiaomiThermoStatSettingsPanel


def pickerDialog(plugin, exclude=()):
	dialog = sensorsdialog.SensorPickerDialog.__new__(sensorsdialog.SensorPickerDialog)
	dialog.chosenAddress, dialog.chosenName, dialog._sensors, dialog.sensorList = "", "", [], FakeList()
	dialog._exclude, dialog._timer, dialog._plugin = {a.upper() for a in exclude}, None, plugin
	dialog.sensorList.SetFocus = lambda: None
	dialog.FindWindowById = lambda windowId: dialog.okButton
	dialog.okButton = Box()
	dialog.okButton.Enable = lambda flag: setattr(dialog.okButton, "enabled", flag)
	return dialog


def test_the_picker_does_not_list_sensors_that_are_followed_already(plugin):
	plugin._onAdvertisement(A1, SD, -70, "ATC_1")
	plugin._onAdvertisement(A2, SD, -40, "ATC_2")
	dialog = pickerDialog(plugin, exclude=[A2.lower()])
	dialog._fillList()
	assert dialog._sensors == [(A1, "ATC_1")]


def test_the_picker_finds_new_sensors_by_itself_adds_them_at_the_end_and_beeps(plugin):
	dialog = pickerDialog(plugin)
	dialog._fillList()
	dialog._updateOk()
	assert dialog._sensors == [] and dialog.okButton.enabled is False
	BEEPS.clear()
	dialog._addNewSensors()
	assert BEEPS == []  # nothing new: no beep
	plugin._onAdvertisement(A1, SD, -70, "ATC_1")
	dialog._addNewSensors()
	assert dialog._sensors == [(A1, "ATC_1")] and len(BEEPS) == 1 and dialog.okButton.enabled is True
	assert dialog.sensorList.states[0] is True  # the first one is selected, so that OK can use it
	plugin._onAdvertisement(A2, SD, -30, "ATC_2")  # a stronger signal, but the list does not move under the user
	dialog._addNewSensors()
	assert dialog._sensors == [(A1, "ATC_1"), (A2, "ATC_2")] and len(BEEPS) == 2
	dialog._addNewSensors()
	assert len(BEEPS) == 2
	plugin._onAdvertisement("AA:BB:CC:DD:EE:03", SD, -60, "ATC_3")
	dialog._exclude = {"AA:BB:CC:DD:EE:03"}
	dialog._addNewSensors()
	assert len(dialog._sensors) == 2 and len(BEEPS) == 2  # a sensor that is followed is not announced


def test_a_sensor_that_is_added_takes_the_name_that_it_advertises(plugin):
	sensors = fakeSensors(plugin)
	sensors._addDevice(A1, "ATC_DDEE01")
	sensors._addDevice(A2, "")
	assert sensors._pending == [Device(A1, "ATC_DDEE01", "ATC_DDEE01"), Device(A2)]
	assert [row[1] for row in sensors.deviceList.rows] == ["ATC_DDEE01", "Sensor 2"]

``n
## File: test_stats.py
`py
from datetime import datetime

import pytest

from XiaomiThermoStat import stats
from XiaomiThermoStat.stats import Fmt
from XiaomiThermoStat.store import Sample

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
BASE = datetime(2026, 12, 1, 0, 0, 0).timestamp()
DAY = 86400.0


def series(count, step=600.0, device=A1, temp=lambda i: 20.0 + (i % 10), hum=lambda i: 50.0, pct=None, start=BASE):
	return [
		Sample(start + i * step, device, temp(i), hum(i), pct(i) if pct else None, None) for i in range(count)
	]


def test_psychrometrics_match_the_reference_table():
	assert stats.dewPoint(30, 70) == pytest.approx(23.9, abs=0.1)
	assert stats.dewPoint(25, 60) == pytest.approx(16.7, abs=0.1)
	assert stats.dewPoint(24, 45) == pytest.approx(11.3, abs=0.1)
	assert stats.absoluteHumidity(30, 70) == pytest.approx(21.2, abs=0.1)
	assert stats.absoluteHumidity(25, 60) == pytest.approx(13.8, abs=0.1)
	assert stats.dewPoint(20, 0) is None


def test_fmt_units_and_decimals():
	f = Fmt(True, 1, 0)
	assert f.temp(25.0) == "77.0" and f.delta(1.0) == "1.8" and f.hum(55.5) == "56" and f.temp(None) == ""
	assert Fmt().temp(-0.04) == "0.0"


def test_spacing_and_weights_cap_gaps():
	s = series(5)
	assert stats.spacingOf(s) == 600.0
	gapped = s[:3] + [Sample(s[2].when + 10 * 600, A1, 20, 50)]
	weights = stats.weightsOf(gapped, 600.0)
	assert weights == [600.0, 600.0, 1800.0, 600.0]  # the gap counts for three spacings at most
	assert stats.weightsOf([], 600.0) == []
	assert stats.spacingOf(s[:1]) == stats.DEFAULT_SPACING


def test_summary_of_a_regular_series():
	s = series(144, temp=lambda i: 20.0 + (i % 10))  # one day
	r = stats.summarize(s, BASE, BASE + DAY, BASE)
	assert r.count == 144 and r.tMin == 20.0 and r.tMax == 29.0 and r.hAvg == 50.0
	assert r.tAvg == pytest.approx(24.5, abs=0.1) and r.coverage == pytest.approx(1.0, abs=0.01)
	assert r.gapCount == 0 and r.longestGap is None and r.dailyRange == 9.0
	assert r.tLast == s[-1].temperature and r.lastAt == s[-1].when
	assert r.humComfort == pytest.approx(1.0) and r.humHigh == 0.0
	assert r.dewAvg is not None and r.ahAvg > 0


def test_summary_counts_gaps_and_coverage():
	first, second = series(72), series(54, start=BASE + 15 * 3600)  # 12 hours, 3 hours without data, 9 hours
	r = stats.summarize(first + second, BASE, BASE + DAY, BASE)
	assert r.gapCount == 1 and r.longestGap == pytest.approx(3 * 3600 + 600)
	assert 0.8 < r.coverage < 0.95


def test_coverage_ignores_the_time_before_the_sensor_was_stored():
	s = series(72, start=BASE + DAY / 2)
	assert stats.summarize(s, BASE, BASE + DAY, BASE + DAY / 2).coverage == pytest.approx(1.0, abs=0.02)
	assert stats.summarize(s, BASE, BASE + DAY, BASE).coverage < 0.6


def test_empty_and_single_samples():
	assert stats.summarize([], BASE, BASE + DAY) == stats.Summary()
	one = stats.summarize(series(1), BASE, BASE + DAY, BASE)
	assert one.count == 1 and one.tAvg == 20.0 and one.dailyRange is None


def test_trend_compares_with_the_period_before():
	now = series(50, temp=lambda i: 25.0)
	before = series(50, temp=lambda i: 23.0, start=BASE - 50 * 600)
	assert stats.summarize(now, BASE, BASE + 3e4, BASE, before).trend == pytest.approx(2.0)
	assert stats.summarize(now, BASE, BASE + 3e4, BASE).trend is None


def test_humidity_shares_of_time():
	s = series(100, hum=lambda i: 40.0 if i < 50 else 80.0)
	r = stats.summarize(s, BASE, BASE + 6e4, BASE)
	assert r.humComfort == pytest.approx(0.5, abs=0.02) and r.humHigh == pytest.approx(0.5, abs=0.02)


def test_battery_estimate_and_replacement():
	days = 10
	s = series(days * 144, pct=lambda i: 100 - (i // 144) * 2)  # two points a day
	level, drain, left = stats.batteryEstimate(s)
	assert level == 82 and drain == pytest.approx(2.0, abs=0.2) and left == pytest.approx(41, abs=4)
	# a new battery: the fall before it is left out
	new = s + series(5 * 144, pct=lambda i: 100, start=s[-1].when + 600)
	assert stats.batteryEstimate(new)[1] is None  # too little change since the replacement
	flat = series(10 * 144, pct=lambda i: 100)
	assert stats.batteryEstimate(flat) == (100, None, None)
	assert stats.batteryEstimate(series(5)) == (None, None, None)


def test_period_range():
	now = datetime(2026, 12, 14, 15, 30).timestamp()
	assert stats.periodRange("24h", now) == (now - DAY, now)
	assert stats.periodRange("7d", now)[0] == now - 7 * DAY
	assert stats.periodRange("month", now)[0] == datetime(2026, 12, 1).timestamp()
	assert stats.periodRange("year", now)[0] == datetime(2026, 1, 1).timestamp()
	assert stats.periodRange("all", now, firstTime=now - 5 * DAY) == (now - 5 * DAY, now)
	start, end = stats.customRange(stats.parseDate("2026-12-01"), stats.parseDate("2026-12-03"))
	assert end - start == 3 * DAY
	assert stats.periodRange("custom", now, (start, now + 10 * DAY)) == (start, now)  # never later than now
	assert stats.previousRange("7d", now - 7 * DAY, now) == (now - 14 * DAY, now - 7 * DAY)
	assert stats.previousRange("all", 0, 10) is None
	assert stats.parseDate("2026-13-01") is None and stats.parseDate("x") is None


def test_period_rows_by_day_month_and_hour():
	s = series(3 * 144, temp=lambda i: 20.0 + (i // 6) % 24 * 0.5)  # three days, warmest in the evening
	days = stats.periodRows(s, "day", BASE, BASE + 3 * DAY, BASE)
	assert [r.label for r in days] == ["2026-12-03", "2026-12-02", "2026-12-01"]
	assert days[0].count == 144 and days[0].coverage == pytest.approx(1.0, abs=0.01)
	hours = stats.periodRows(s, "hour", BASE, BASE + 3 * DAY, BASE)
	assert [r.label for r in hours][:2] == ["00:00", "01:00"] and len(hours) == 24
	assert hours[0].count == 18 and hours[0].coverage is None and hours[23].tAvg > hours[0].tAvg
	months = stats.periodRows(s, "month", BASE, BASE + 3 * DAY, BASE)
	assert [r.label for r in months] == ["2026-12"] and months[0].count == 432
	assert stats.periodRows([], "day", 0, 1) == []


def test_compute_with_three_sensors_and_a_sensor_only_in_the_data():
	a, b = series(144), series(144, device=A2, temp=lambda i: 30.0)
	c = series(10, device="AA:BB:CC:DD:EE:09")
	samples = sorted(a + b + c, key=lambda s: s.when)
	now = BASE + DAY
	devices = [(A1, "Kitchen"), (A2, "Hall"), ("AA:BB:CC:DD:EE:03", "Silent")]
	r = stats.compute(samples, devices, None, "24h", None, "readings", Fmt(), True, now)
	assert [e[1] for e in r.entries] == ["Kitchen", "Hall", "Silent", "AA:BB:CC:DD:EE:09"]
	assert len(r.summary) == 4 and r.total == 298 and len(r.detail) == 298
	names = [r.summary.cells(i)[0] for i in range(4)]
	assert names[:3] == ["Kitchen", "Hall", "Silent"]
	silent = r.summary.cells(2)
	assert silent[1] == "0" and silent[3] == ""
	assert r.detail.cells(0)[1] >= r.detail.cells(5)[1] > r.detail.cells(200)[1]  # newest first
	only = stats.compute(samples, devices, A2.lower(), "24h", None, "day", Fmt(), True, now)
	assert len(only.summary) == 1 and only.summary.device(0) == A2 and only.total == 144
	assert only.detail.cells(0)[0] == "Hall" and len(only.detail) == 1
	oldest = stats.compute(samples, devices, None, "24h", None, "readings", Fmt(), False, now)
	assert oldest.detail.cells(0)[1] < oldest.detail.cells(200)[1]


def test_columns_and_cells_have_the_same_length():
	r = stats.compute(series(144), [(A1, "Kitchen")], None, "24h", None, "readings", Fmt(), True, BASE + DAY)
	assert len(r.summary.cells(0)) == len(stats.summaryColumns())
	assert len(r.summary.detail(0)) == len(stats.summaryDetailHeaders()) == len(r.summary.detailHeaders)
	assert len(r.detail.cells(0)) == len(stats.readingColumns())
	assert len(r.detail.detail(0)) == len(stats.readingDetailHeaders())
	for view in ("day", "hour", "month"):
		t = stats.compute(series(144), [(A1, "K")], None, "24h", None, view, Fmt(), True, BASE + DAY).detail
		assert len(t.cells(0)) == len(stats.periodColumns(view))
		assert len(t.detail(0)) == len(stats.periodDetailHeaders())
	ids = [c[0] for c in stats.summaryColumns()]
	assert len(ids) == len(set(ids)) and set(stats.SUMMARY_HIDDEN) <= set(ids)


def test_the_gaps_say_whether_the_other_sensors_were_silent_too():
	a = series(30) + series(30, start=BASE + 30 * 600 + 3 * 3600)  # a pause of three hours in the first sensor
	b = series(30, device=A2) + series(30, device=A2, start=BASE + 30 * 600 + 3 * 3600)  # and in the second
	c = series(80, device="AA:BB:CC:DD:EE:03")  # heard all the time
	samples = sorted(a + b + c, key=lambda s: s.when)
	devices = [(A1, "K"), (A2, "H"), ("AA:BB:CC:DD:EE:03", "C")]
	r = stats.compute(samples, devices, A1, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert len(r.detail) == 1 and r.detail.cells(0)[0] == "K" and r.detail.cells(0)[3] == "3 hr 10 min"
	assert r.detail.cells(0)[4] == "1 of 2 other sensors were silent" and len(r.detail.cells(0)) == len(stats.gapColumns())
	assert r.detail.detail(0)[3:] == (11400, 1, 2) and len(r.detail.detail(0)) == len(stats.gapDetailHeaders())
	only = stats.compute(a, [(A1, "K")], None, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert only.detail.cells(0)[4] == ""  # no other sensor: nothing to compare
	whole = stats.compute(samples, devices, None, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert [row for row in range(len(whole.detail))] == [0, 1] and whole.detail.device(1) == A2


def test_fahrenheit_display_and_celsius_detail():
	r = stats.compute(series(10, temp=lambda i: 25.0), [(A1, "K")], None, "24h", None, "readings", Fmt(True, 1, 0), True, BASE + DAY)
	assert r.detail.cells(0)[2] == "77.0" and r.detail.detail(0)[2] == 25.0
	assert r.summary.cells(0)[3] == "77.0"

``n
## File: test_statswindow.py
`py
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

``n
## File: test_stats_logic.py
`py
"""Corner cases of the calculations."""
from datetime import datetime

import pytest

from XiaomiThermoStat import stats
from XiaomiThermoStat.stats import Fmt
from XiaomiThermoStat.store import Sample

A1 = "AA:BB:CC:DD:EE:01"
BASE = datetime(2026, 12, 1, 0, 0, 0).timestamp()
DAY = 86400.0


def series(count, step=600.0, temp=lambda i: 20.0, pct=None, start=BASE):
	return [Sample(start + i * step, A1, temp(i), 50.0, pct(i) if pct else None, None) for i in range(count)]


def test_few_readings_use_the_usual_spacing_of_the_sensor():
	few = [Sample(BASE + 0, A1, 20, 50), Sample(BASE + 3 * 3600, A1, 20, 50), Sample(BASE + 6 * 3600, A1, 20, 50)]
	assert stats.spacingOf(few) == stats.DEFAULT_SPACING  # three readings tell nothing
	assert stats.spacingOf(few, 900.0) == 900.0
	assert stats.spacingOf(series(30), 900.0) == 600.0  # enough readings: their own spacing
	r = stats.summarize(few, BASE, BASE + 12 * 3600, BASE, fallbackSpacing=600.0)
	assert r.gapCount == 2 and r.coverage < 0.1  # without the fallback the 3 hours would look like the usual pause


def test_compute_uses_the_spacing_of_the_whole_sensor():
	data = series(300) + [Sample(BASE + 5 * DAY, A1, 20, 50), Sample(BASE + 5 * DAY + 600, A1, 20, 50)]
	r = stats.compute(data, [(A1, "K")], None, "7d", None, "readings", Fmt(), True, BASE + 6 * DAY)
	assert r.summary.cells(0)[2] != "100%"  # most of the week has no readings
	assert stats.periodRows(data[-2:], "day", BASE, BASE + 6 * DAY, BASE, 600.0)[0].coverage < 0.05


def test_the_daily_range_leaves_out_partial_days():
	# a day that is complete (range 10) and a day with only a few readings (range 1)
	full = series(144, temp=lambda i: 20.0 + (10 if i == 70 else 0))
	part = series(6, temp=lambda i: 20.0 + (1 if i == 3 else 0), start=BASE + DAY)
	r = stats.summarize(full + part, BASE, BASE + 2 * DAY, BASE)
	assert r.dailyRange == 10.0
	assert stats.summarize(part, BASE + DAY, BASE + 2 * DAY, BASE).dailyRange is None


def test_the_battery_line_starts_after_a_long_plateau():
	plateau = series(30 * 144, pct=lambda i: 100)
	fall = series(20 * 144, pct=lambda i: 100 - 1 - i // 144, start=plateau[-1].when + 600)
	level, drain, left = stats.batteryEstimate(plateau + fall)
	assert level == 80 and drain == pytest.approx(1.0, abs=0.15) and left == pytest.approx(80, abs=15)
	assert stats.batteryEstimate(plateau)[1:] == (None, None)

``n
## File: test_storage_interval.py
`py
"""The storage interval: the default one, one for each sensor, the migration from minutes."""
from types import SimpleNamespace

from datetime import datetime, timedelta

import pytest

from stubs import ANSWERS, CONF, CONF_DEFAULTS, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import devices, intervals, sensorsdialog, settings  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402

from test_settings import Box, FakeList, SD, fakePanel, fakeSensors, keepSensors, plugin  # noqa: E402,F401
from test_plugin_smoke import OTHER  # noqa: E402

A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


def rows(plugin):
	return len(plugin._store.lines())


def test_split_join_and_describe():
	assert intervals.split(600) == (10, 1) and intervals.split(7200) == (2, 2) and intervals.split(90) == (90, 0)
	assert intervals.split(3600 * 24) == (24, 2) and intervals.split(10) == (10, 0)
	assert intervals.join(10, 1) == 600 and intervals.join(2, 2) == 7200
	assert intervals.join(3, 0) == intervals.MIN_SECONDS  # never shorter than the least interval
	assert intervals.minimumNumber(0) == 10 and intervals.minimumNumber(1) == 1
	assert [intervals.describe(s) for s in (10, 1, 600, 60, 3600, 7200)] == [
		"10 seconds", "1 second", "10 minutes", "1 minute", "1 hour", "2 hours"]
	for seconds in (10, 45, 600, 5400, 86400, 123456):
		number, unit = intervals.split(seconds)
		assert intervals.join(number, unit) == seconds


def test_the_interval_of_a_sensor_is_saved_and_loaded(tmp_path):
	path = str(tmp_path / "d.json")
	items = [Device(A1, "Kitchen", "ATC_1", 30), Device(A2)]
	devices.save(path, items)
	assert devices.load(path) == items
	import json
	data = json.load(open(path, encoding="utf-8"))
	data["devices"][0]["interval"] = "junk"
	data["devices"][1]["interval"] = -5
	json.dump(data, open(path, "w", encoding="utf-8"))
	assert [d.interval for d in devices.load(path)] == [0, 0]


def test_each_sensor_stores_at_its_own_interval(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen", "", 30), Device(A2, "Hall")])
	clock = [0.0]
	start = datetime(2026, 12, 20, 10, 0, 0).astimezone()  # a time that is a multiple of ten minutes
	monkeypatch.setattr(plugin, "_now", lambda: start + timedelta(seconds=clock[0]))
	for second in (0, 10, 20, 29, 30, 45, 60):
		clock[0] = second
		plugin._onAdvertisement(A1, SD, -60)
		plugin._onAdvertisement(A2, SD, -60)
	stored = [line.split(",")[1] for line in plugin._store.lines()]
	assert stored.count(A1) == 3  # the first value of the intervals at 0, 30 and 60 seconds
	assert stored.count(A2) == 1  # the default is ten minutes
	clock[0] = 600
	plugin._onAdvertisement(A2, SD, -60)
	assert rows(plugin) == 5


def test_the_interval_of_a_sensor_survives_setdevices_and_a_restart(plugin):
	plugin.setDevices([Device(A1.lower(), "Kitchen", "", 120)])
	assert plugin.devices == [Device(A1, "Kitchen", "", 120)]
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device(A1, "Kitchen", "", 120)]


def test_an_interval_in_minutes_from_an_earlier_version_is_moved_to_seconds(tmp_path):
	import globalVars
	globalVars.appArgs.configPath = str(tmp_path)
	conf = CONF["conf"]["XiaomiThermoStat"]
	conf.update(CONF_DEFAULTS, storeIntervalMinutes=30, storeIntervalSeconds=600)
	p = XiaomiThermoStat.GlobalPlugin()
	assert conf["storeIntervalSeconds"] == 1800 and conf["storeIntervalMinutes"] == 0 and p._storeInterval == 1800.0
	conf.update(CONF_DEFAULTS)
	assert XiaomiThermoStat.GlobalPlugin()._storeInterval == 600.0


def test_the_panel_saves_a_number_and_a_unit(plugin):
	panel = fakePanel(plugin)
	panel.intervalEdit, panel.intervalUnitChoice = Box(2), Box(2)  # 2 hours
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] == 7200 and plugin._storeInterval == 7200.0
	panel.intervalEdit, panel.intervalUnitChoice = Box(5), Box(0)  # less than the least: raised to ten seconds
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] == 10


def test_rows_show_the_interval_of_each_sensor(plugin):
	plugin.setDevices([Device(A1, "Kitchen", "", 90), Device(A2)])
	sensors = fakeSensors(plugin)
	assert [row[3] for row in sensors.deviceList.rows] == ["90 seconds", "Default"]


def test_choosing_the_interval_of_the_selected_sensor(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	sensors = fakeSensors(plugin, defaultInterval=900)  # the default shown in the dialog: 15 minutes
	sensors._selectDevice = lambda index: None
	sensors.deviceList.states[1] = True
	seen = []

	class Dialog:
		def __init__(self, parent, name, current, default):
			seen.append((name, current, default))

		def ShowModal(self):
			return 5100

		def chosen(self):
			return 45

		def Destroy(self):
			pass

	monkeypatch.setattr(sensorsdialog, "SensorIntervalDialog", Dialog)
	sensors._intervalSelected()
	assert seen == [("Hall", 0, 900)]
	assert sensors._pending[1].interval == 45 and sensors.deviceList.rows[1][3] == "45 seconds"
	assert sensors._pending[0].interval == 0
	panel = fakePanel(plugin)
	keepSensors(panel, sensors)
	panel.onSave()
	assert plugin.devices[1].interval == 45


def test_the_dialog_returns_the_default_or_an_own_interval():
	d = sensorsdialog.SensorIntervalDialog.__new__(sensorsdialog.SensorIntervalDialog)
	d.modeChoice, d.numberEdit, d.unitChoice = Box(0), Box(20), Box(1)
	assert d.chosen() == 0
	d.modeChoice = Box(1)
	assert d.chosen() == 1200
	d.numberEdit, d.unitChoice = Box(4), Box(0)
	assert d.chosen() == intervals.MIN_SECONDS


def test_the_sensors_store_in_the_same_minutes_whatever_the_moment_they_are_heard(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] = 60
	plugin.reloadSettings()
	clock = [0.0]
	start = datetime(2026, 12, 20, 10, 0, 0).astimezone()
	monkeypatch.setattr(plugin, "_now", lambda: start + timedelta(seconds=clock[0]))
	# the first sensor is heard every 2.5 seconds, the second only every 7 seconds and from another moment
	for step in range(0, 240):
		clock[0] = step * 2.5
		plugin._onAdvertisement(A1, SD, -60)
		if step % 3 == 1:
			clock[0] = step * 2.5 + 0.7
			plugin._onAdvertisement(A2, SD, -60)
	times = {address: [line.split(",")[0] for line in plugin._store.lines(address)] for address in (A1, A2)}
	assert len(times[A1]) == len(times[A2]) == 10  # one row for each minute of the ten minutes, for both
	minutes = {address: [t[:16] for t in rows_] for address, rows_ in times.items()}
	assert minutes[A1] == minutes[A2]
	assert all(t[17:19] == "00" for t in times[A1])  # the first value of a minute is heard at its start
	assert all(t[17:19] == "03" for t in times[A2])  # for the second sensor three seconds later: the same minutes


def test_a_minute_without_any_value_is_a_gap_and_the_next_value_is_stored_at_once(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen")])
	CONF["conf"]["XiaomiThermoStat"]["storeIntervalSeconds"] = 60
	plugin.reloadSettings()
	clock = [0.0]
	start = datetime(2026, 12, 20, 10, 0, 0).astimezone()
	monkeypatch.setattr(plugin, "_now", lambda: start + timedelta(seconds=clock[0]))
	for second in (5, 30, 190, 200):
		clock[0] = second
		plugin._onAdvertisement(A1, SD, -60)
	assert [line.split(",")[0][14:19] for line in plugin._store.lines()] == ["00:05", "03:10"]


def test_temp_the_reception_of_a_sensor_is_logged_every_five_minutes(plugin, monkeypatch):
	from stubs import LOG
	plugin.setDevices([Device(A1, "Kitchen")])
	clock = [1000.0]
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: clock[0])
	LOG.clear()
	for second in range(0, 301, 5):
		clock[0] = 1000.0 + second
		plugin._onAdvertisement(A1, SD if second % 20 else OTHER, -60)
	rxLines = lambda: [  # noqa: E731
		line for line in open(plugin._diag.path, encoding="utf-8").read().splitlines() if " rx sensor=" in line
	]
	lines = rxLines()
	assert len(lines) == 1 and "address=%s" % A1 in lines[0] and "heard=61" in lines[0] and "different=2" in lines[0]
	assert "gaps(<3/<6/<12/<30/more s)=0/60/0/0/0" in lines[0] and "longest=5.0s" in lines[0]
	plugin._onAdvertisement("AA:BB:CC:DD:EE:77", SD, -60)  # a sensor that is not followed is not counted
	assert len(rxLines()) == 1

``n
## File: test_store.py
`py
import gzip
from datetime import datetime, timedelta, timezone

from XiaomiThermoStat import store
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import HEADER, Record, ReadingStore

TZ = timezone(timedelta(hours=7))
A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


def rec(minute, device=A1, t=22.5, h=50.0, pct=90, mv=3000, month=12):
	return Record(datetime(2026, month, 12, 10, minute, 0, tzinfo=TZ), device, Reading(t, h, pct, mv))


def test_missing_folder(tmp_path):
	s = ReadingStore(str(tmp_path / "none"))
	assert s.last() is None and s.last(A1) is None and not s.hasData() and s.sensors() == {} and s.files() == []


def test_append_makes_the_folders_and_the_header_and_last_roundtrips(tmp_path):
	s = ReadingStore(str(tmp_path / "sub"))
	s.append(rec(1))
	s.append(rec(11, t=23.0))
	[path] = s.files()
	assert path.endswith("readings" + __import__("os").sep + "AA-BB-CC-DD-EE-01" + __import__("os").sep + "2026-12.csv")
	lines = open(path, encoding="utf-8").read().splitlines()
	assert lines[0] == ",".join(HEADER) and len(lines) == 3
	assert lines[1].startswith("2026-12-12T10:01:00+07:00,AA:BB:CC:DD:EE:01,22.50,50.00,90,3000")
	assert s.lines() == lines[1:] and s.hasData()
	last = s.last()
	assert last.reading.temperature == 23.0 and last.when == rec(11).when


def test_each_sensor_and_each_month_has_a_file_of_its_own(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1))
	s.append(rec(2, month=11))
	s.append(rec(3, device=A2))
	assert [f.split(__import__("os").sep)[-2:] for f in s.files()] == [
		["AA-BB-CC-DD-EE-01", "2026-11.csv"], ["AA-BB-CC-DD-EE-01", "2026-12.csv"], ["AA-BB-CC-DD-EE-02", "2026-12.csv"]]
	assert s.files(A2.lower()) == [f for f in s.files() if "EE-02" in f]
	assert s.last(A1).when == rec(1).when and s.last(A2).when == rec(3).when and s.last().when == rec(3).when
	assert sorted(s.sensors()) == [A1, A2]
	assert store.addressOf("AA-BB-CC-DD-EE-01") == A1 and store.addressOf("some-id") == "SOME-ID"


def test_optional_battery_fields(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(Record(rec(1).when, "X", Reading(20.0, 40.0)))
	last = s.last()
	assert last.reading.batteryPct is None and last.reading.batteryMv is None


def test_partial_last_line_is_skipped_and_next_append_starts_a_new_line(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1))
	with open(s.files()[0], "a", encoding="utf-8") as f:
		f.write("2026-12-12T10:11:00+07:00,AA:BB")
	assert s.last().when == rec(1).when
	s.append(rec(21))
	assert s.last().when == rec(21).when


def test_last_of_a_device_looks_beyond_the_first_window_and_into_earlier_months(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1, device="AA:AA:AA:AA:AA:01", t=11.0, month=11))
	for i in range(2000):
		s.append(rec(i % 60, device="AA:AA:AA:AA:AA:01", month=12))
	s.append(rec(5, device="AA:AA:AA:AA:AA:02"))
	assert s.last("aa:aa:aa:aa:aa:01").when.month == 12
	assert s.last("AA:AA:AA:AA:AA:99") is None
	first = ReadingStore(str(tmp_path / "other"))
	first.append(rec(1, month=11, t=11.0))
	first.append(Record(rec(2).when, "BB", Reading(1.0, 1.0)))
	assert first.last(A1).reading.temperature == 11.0


def test_header_only_file(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1))
	open(s.files()[0], "w", encoding="utf-8").write(",".join(HEADER) + "\n")
	assert s.last() is None and not s.hasData()


def test_a_month_that_is_over_is_compressed_and_still_read(tmp_path):
	s = ReadingStore(str(tmp_path))
	for i in range(5):
		s.append(rec(i, month=11))
	s.append(rec(0, month=12))
	assert s.archive(datetime(2026, 12, 20)) == 1  # November only: December is the month that is being written
	assert [f.split(__import__("os").sep)[-1] for f in s.files()] == ["2026-11.csv.gz", "2026-12.csv"]
	assert s.archive(datetime(2026, 12, 20)) == 0
	assert len(s.lines()) == 6 and s.last().when == rec(0).when
	assert len(s.samples()) == 6 and s.hasData()
	assert gzip.open(s.files()[0], "rt", encoding="utf-8").read().startswith(",".join(HEADER))
	assert s.last(A1).when.month == 12


def test_a_late_reading_for_a_compressed_month_opens_the_month_again(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(1, month=11))
	s.archive(datetime(2026, 12, 20))
	s.append(rec(2, month=11))
	assert [f.split(__import__("os").sep)[-1] for f in s.files()] == ["2026-11.csv"] and len(s.lines()) == 2


def test_the_battery_gets_one_point_for_each_hour(tmp_path):
	s = ReadingStore(str(tmp_path))
	for minute in (1, 20, 40):
		s.append(rec(minute, pct=90))
	s.append(Record(rec(1).when + timedelta(hours=1), A1, Reading(22.5, 50.0, 89, 2990)))
	s.append(Record(rec(1).when + timedelta(hours=2), A1, Reading(22.5, 50.0)))  # no battery value: no point
	points = s.sensors()[A1].batteryUpTo(1e12)
	assert [(p.batteryPct, p.batteryMv) for p in points] == [(90, 3000), (89, 2990)] and points[0].device == A1
	assert s.sensors()[A1].batteryUpTo(rec(1).when.timestamp() + 1)[0].batteryPct == 90 and len(s.sensors()[A1].batteryUpTo(rec(1).when.timestamp() + 1)) == 1
	again = ReadingStore(str(tmp_path))  # after a restart the same hour is not written twice
	again.append(rec(50, pct=90))
	assert len(again.sensors()[A1].batteryUpTo(1e12)) == 2


def test_a_deleted_battery_file_is_made_again_from_the_readings(tmp_path):
	s = ReadingStore(str(tmp_path))
	for minute in (1, 2):
		s.append(rec(minute, pct=77))
	import os
	os.remove(os.path.join(str(tmp_path), "readings", "AA-BB-CC-DD-EE-01", "battery.csv"))
	assert [p.batteryPct for p in s.sensors()[A1].batteryUpTo(1e12)] == [77]

``n
## File: test_store_samples.py
`py
import os
from datetime import datetime, timedelta, timezone

import pytest

from XiaomiThermoStat import stats
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import Columns, ReadingStore, Record, Sample, Series

TZ = timezone(timedelta(hours=7))
A1, A2 = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"


def rec(minute, device=A1, t=22.5, month=12):
	return Record(datetime(2026, month, 12, 10, 0, 0, tzinfo=TZ) + timedelta(minutes=minute), device, Reading(t, 50.0, 90, None))


def test_samples_read_incrementally_and_skip_damaged_lines(tmp_path):
	s = ReadingStore(str(tmp_path))
	assert s.samples() == [] and not s.hasData()
	s.append(rec(0))
	assert s.hasData()
	s.append(rec(10, t=23.0))
	first = s.samples()
	assert [x.temperature for x in first] == [22.5, 23.0] and first[0].batteryMv is None and first[0].batteryPct == 90
	with open(s.files()[0], "a", encoding="utf-8") as f:
		f.write("2026-12-12T10:20:00+07:00,AA:BB")  # a row that is still being written
	assert len(s.samples()) == 2
	s.append(rec(30))
	assert [x.when for x in s.samples()] == sorted(x.when for x in s.samples()) and len(s.samples()) == 3


def test_samples_are_sorted_when_the_file_is_not(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(rec(30))
	s.append(rec(0))
	s.append(rec(10))
	assert [x.temperature for x in s.samples()] == [22.5] * 3
	whens = [x.when for x in s.samples()]
	assert whens == sorted(whens)
	s.append(rec(5))  # older than the last one that was read
	whens = [x.when for x in s.samples()]
	assert len(whens) == 4 and whens == sorted(whens)


def test_samples_after_the_file_was_replaced_by_a_shorter_one(tmp_path):
	s = ReadingStore(str(tmp_path))
	for i in range(5):
		s.append(rec(i))
	assert len(s.samples()) == 5
	open(s.files()[0], "w", encoding="utf-8").write("")
	assert s.samples() == []
	s.append(rec(0))
	assert len(s.samples()) == 1


def test_a_period_reads_only_its_months_and_a_view_is_made_of_columns(tmp_path):
	s = ReadingStore(str(tmp_path))
	for month in (10, 11, 12):
		for minute in range(3):
			s.append(rec(minute, month=month, t=month))
	sensor = s.sensors()[A1]
	start = datetime(2026, 11, 1).timestamp()
	end = datetime(2026, 12, 1).timestamp()
	view = sensor.between(start, end)
	assert isinstance(view, Series) and len(view) == 3 and view[0].temperature == 11.0 and view[-1].temperature == 11.0
	assert sorted(key[1] for key in s._months) == ["2026-11"]  # the other months were not read
	assert len(sensor.between(None, None)) == 9 and len(sensor.between(start, 1e10)) == 6
	assert sensor.first == rec(0, month=10).when.timestamp()
	assert [x.temperature for x in sensor.between(None, None)[2:5]] == [10.0, 11.0, 11.0]
	assert len(sensor.between(None, None)[:0]) == 0 and not sensor.between(5e9, 6e9)
	assert len(sensor.recent()) == 9
	s.release()
	assert sorted(key[1] for key in s._months) == ["2026-12"]  # the newest month stays


def test_a_series_gives_its_columns_without_making_samples(tmp_path):
	s = ReadingStore(str(tmp_path))
	s.append(Record(rec(0).when, A1, Reading(-5.25, 99.99, None, 3001)))
	s.append(rec(1, t=22.5))
	view = s.sensors()[A1].between(None, None)
	assert view.temps() == [-5.25, 22.5] and view.hums() == [99.99, 50.0] and view.pcts() == [None, 90]
	assert view.mvs() == [3001, None] and list(view.whens()) == [rec(0).when.timestamp(), rec(1).when.timestamp()]
	assert view[0] == Sample(rec(0).when.timestamp(), A1, -5.25, 99.99, None, 3001)
	assert [x.temperature for x in view] == [-5.25, 22.5] and view[::2][0].temperature == -5.25
	with pytest.raises(IndexError):
		view[2]


def test_columns_refuse_a_value_that_does_not_fit_and_stay_in_step():
	columns = Columns(A1)
	assert columns.add(Sample(1.0, A1, 20.0, 50.0, 90, 3000))
	assert not columns.add(Sample(2.0, A1, 2000.0, 50.0))  # 2000 degrees is not a temperature
	assert not columns.add(Sample(3.0, A1, 20.0, -5.0))
	assert len(columns) == 1 and len(columns.temp) == len(columns.hum) == len(columns.mv) == 1


def test_the_statistics_are_the_same_from_the_files_as_from_a_list(tmp_path):
	s = ReadingStore(str(tmp_path))
	base = datetime(2026, 11, 20, tzinfo=TZ)
	for i in range(900):
		for k, address in enumerate((A1, A2)):
			when = base + timedelta(hours=i)
			s.append(Record(when, address, Reading(20.0 + k * 3 + (i % 24) * 0.25, 40.0 + (i % 17), 100 - i // 300, 3000 - i // 10)))
	now = datetime(2026, 12, 30, tzinfo=TZ).timestamp()
	devices = [(A1, "K"), (A2, "H")]
	for period in ("30d", "all"):
		for view in ("readings", "day", "hour"):
			fromFiles = stats.compute(s.sensors(), devices, None, period, None, view, stats.Fmt(), True, now)
			fromList = stats.compute(s.samples(), devices, None, period, None, view, stats.Fmt(), True, now)
			assert fromFiles.total == fromList.total and len(fromFiles.detail) == len(fromList.detail)
			assert [fromFiles.summary.cells(i) for i in range(2)] == [fromList.summary.cells(i) for i in range(2)]
			assert [fromFiles.summary.detail(i) for i in range(2)] == [fromList.summary.detail(i) for i in range(2)]
			assert fromFiles.detail.cells(0) == fromList.detail.cells(0)
			assert fromFiles.detail.cells(len(fromList.detail) - 1) == fromList.detail.cells(len(fromList.detail) - 1)
			assert fromFiles.entries == fromList.entries

``n
