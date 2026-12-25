# Patch 20: tests that were behind patches 17 and 18 (scanning mode, reception log in a file)

Files to open in Notepad++ before applying: stubs.py, test_settings.py, test_scanner.py, test_storage_interval.py

@@@ PATCH 1/8 | tests/stubs.py | The default of the scanning mode in the stub configuration
@@@ OLD
	"compressOldData": False,
@@@ NEW
	"compressOldData": False, "scanMode": "active",
@@@ END

@@@ PATCH 2/8 | tests/test_settings.py | The fake panel has the scanning mode choice
@@@ OLD
	panel.compressCheckBox = Box(True)
@@@ NEW
	panel.compressCheckBox = Box(True)
	panel.scanModeChoice = Box(0)
@@@ END

@@@ PATCH 3/8 | tests/test_settings.py | Test: the scanning mode is saved and reaches the scanner
@@@ OLD
def test_default_template_is_saved_as_empty(plugin):
@@@ NEW
def test_the_scanning_mode_is_saved_and_given_to_the_scanner(plugin):
	panel = fakePanel(plugin)
	panel.scanModeChoice = Box(1)
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["scanMode"] == "passive" and plugin._scanner.mode == "passive"
	panel.scanModeChoice = Box(0)
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["scanMode"] == "active" and plugin._scanner.mode == "active"


def test_default_template_is_saved_as_empty(plugin):
@@@ END

@@@ PATCH 4/8 | tests/test_scanner.py | The fake BleakScanner takes the scanning mode
@@@ OLD
def _fakeBleak(monkeypatch, fail=False):
@@@ NEW
MODES = []


def _fakeBleak(monkeypatch, fail=False):
@@@ END

@@@ PATCH 5/8 | tests/test_scanner.py | The fake BleakScanner remembers the mode, and a test for it
@@@ OLD
		def __init__(self, detection_callback=None):
			self._cb = detection_callback
@@@ NEW
		def __init__(self, detection_callback=None, scanning_mode="active"):
			self._cb = detection_callback
			MODES.append(scanning_mode)
@@@ END

@@@ PATCH 6/8 | tests/test_scanner.py | Test: the scanning mode is passed to bleak
@@@ OLD
def test_scanner_reports_a_start_failure_and_can_be_stopped(monkeypatch):
@@@ NEW
def test_the_scanning_mode_is_passed_to_bleak(monkeypatch):
	_fakeBleak(monkeypatch)
	MODES.clear()
	seen = threading.Event()
	scanner = Scanner(lambda *args: seen.set(), lambda e: None)
	scanner.mode = "passive"
	scanner.start()
	assert seen.wait(3)
	scanner.stop()
	assert MODES == ["passive"]


def test_scanner_reports_a_start_failure_and_can_be_stopped(monkeypatch):
@@@ END

@@@ PATCH 7/8 | tests/test_storage_interval.py | The reception lines are in reception-log.txt now
@@@ OLD
	lines = [text for level, text in LOG if "TEMP rx" in text]
@@@ NEW
	rxLines = lambda: [  # noqa: E731
		line for line in open(plugin._diag.path, encoding="utf-8").read().splitlines() if " rx sensor=" in line
	]
	lines = rxLines()
@@@ END

@@@ PATCH 8/8 | tests/test_storage_interval.py | A sensor that is not followed is not counted in the file either
@@@ OLD
	assert len([text for level, text in LOG if "TEMP rx" in text]) == 1
@@@ NEW
	assert len(rxLines()) == 1
@@@ END
