"""The advanced settings of a sensor: the form values, the preview of what would be written, the offsets that are
suggested from the readings, and the windows."""
import json
import math
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from stubs import ANSWERS, BEEPS, MESSAGES, UI  # noqa: E402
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


def test_a_failed_reading_is_spoken_and_a_second_start_while_reading_is_refused(monkeypatch):
	UI.clear()
	d, started = advancedDialog(monkeypatch)
	d._start()
	assert UI[-1] == "Still reading the sensor" and len(started) == 1
	d._onResult(d._token, deviceclient.ReadResult({}, deviceclient.FAILED, "TimeoutError: not found"))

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


def test_the_window_gives_the_device_of_the_scanner_to_the_client(monkeypatch):
	seen = []
	monkeypatch.setattr(deviceclient, "read", lambda address, onDone, commands=None, cancel=None, log=None, device=None, records=0: seen.append((commands, device, log, records)))
	owner = SimpleNamespace(bleDevice=lambda address: ("device of", address))
	d = advdialog.SensorAdvancedDialog(None, "Bedroom", A2, owner)
	assert seen == [(devicecfg.READ_COMMANDS, ("device of", A2), None, 0)]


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
