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

