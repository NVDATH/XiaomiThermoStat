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
