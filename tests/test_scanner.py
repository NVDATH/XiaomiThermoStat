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
