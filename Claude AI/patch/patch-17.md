# Patch 17: Bluetooth scanning mode (active or passive) to test the reception

Files to open before applying: __init__.py scanner.py settings.py stubs.py test_plugin_smoke.py test_scanner.py test_settings.py

@@@ PATCH 1/15 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 1
@@@ OLD
	"compressOldData": "boolean(default=True)",
@@@ NEW
	"compressOldData": "boolean(default=True)",
	# How the computer scans: "active" (the default of Bluetooth) or "passive" (it only listens, which uses less of
	# the radio that other Bluetooth devices share).
	"scanMode": "option('active', 'passive', default='active')",
@@@ END

@@@ PATCH 2/15 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 2
@@@ OLD
		self._scanner = Scanner(self._onAdvertisement, self._onScannerFailure)
@@@ NEW
		self._scanner = Scanner(self._onAdvertisement, self._onScannerFailure)
		self._scanner.mode = section["scanMode"]
@@@ END

@@@ PATCH 3/15 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 3
@@@ OLD
		self._compressOld = bool(section["compressOldData"])
@@@ NEW
		self._compressOld = bool(section["compressOldData"])
		if section["scanMode"] != self._scanner.mode:
			running = self._scanner.running
			self._scanner.stop()
			self._scanner.mode = section["scanMode"]
			if running:
				self._startScanning()  # the new mode takes effect now
@@@ END

@@@ PATCH 4/15 | addon/globalPlugins/XiaomiThermoStat/scanner.py | change 4
@@@ OLD
		self._stopEvent: Optional[asyncio.Event] = None
		self._stopRequested = False

@@@ NEW
		self._stopEvent: Optional[asyncio.Event] = None
		self._stopRequested = False
		# "active": the computer asks each sensor for its scan response too; "passive": it only listens.
		self.mode = "active"

@@@ END

@@@ PATCH 5/15 | addon/globalPlugins/XiaomiThermoStat/scanner.py | change 5
@@@ OLD
		async with BleakScanner(detection_callback=callback):
@@@ NEW
		async with BleakScanner(detection_callback=callback, scanning_mode=self.mode):
@@@ END

@@@ PATCH 6/15 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 6
@@@ OLD
		self.compressCheckBox.SetValue(section["compressOldData"])
@@@ NEW
		self.compressCheckBox.SetValue(section["compressOldData"])
		# Translators: Label of a choice in the XiaomiThermoStat settings: how the computer listens for the sensors.
		self.scanModeChoice = sHelper.addLabeledControl(
			_("Bluetooth scanning mode:"),
			wx.Choice,
			# Translators: Choices of the scanning mode: the default one, and the one that only listens.
			choices=[_("Active (default)"), _("Passive (listens only)")],
		)
		self.scanModeChoice.SetSelection(1 if section["scanMode"] == "passive" else 0)
@@@ END

@@@ PATCH 7/15 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 7
@@@ OLD
		section["compressOldData"] = self.compressCheckBox.GetValue()
@@@ NEW
		section["compressOldData"] = self.compressCheckBox.GetValue()
		section["scanMode"] = "passive" if self.scanModeChoice.GetSelection() == 1 else "active"
@@@ END

@@@ PATCH 8/15 | tests/stubs.py | change 8
@@@ OLD
	"compressOldData": False,
@@@ NEW
	"compressOldData": False, "scanMode": "active",
@@@ END

@@@ PATCH 9/15 | tests/test_plugin_smoke.py | change 9
@@@ OLD
	assert calls == [1, 1, 1]

@@@ NEW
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

@@@ END

@@@ PATCH 10/15 | tests/test_scanner.py | change 10
@@@ OLD
from XiaomiThermoStat.scanner import Scanner


@@@ NEW
from XiaomiThermoStat.scanner import Scanner

MODES = []  # the scanning mode that each BleakScanner was made with


@@@ END

@@@ PATCH 11/15 | tests/test_scanner.py | change 11
@@@ OLD
		def __init__(self, detection_callback=None):
			self._cb = detection_callback
@@@ NEW
		def __init__(self, detection_callback=None, scanning_mode="active"):
			self._cb = detection_callback
			MODES.append(scanning_mode)
@@@ END

@@@ PATCH 12/15 | tests/test_scanner.py | change 12
@@@ OLD
	assert isinstance(failures[0], ImportError)

@@@ NEW
	assert isinstance(failures[0], ImportError)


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

@@@ END

@@@ PATCH 13/15 | tests/test_settings.py | change 13
@@@ OLD
	panel.compressCheckBox = Box(True)
@@@ NEW
	panel.compressCheckBox, panel.scanModeChoice = Box(True), Box(0)
@@@ END

@@@ PATCH 14/15 | tests/test_settings.py | change 14
@@@ OLD
		"autoStartCheckBox", "compressCheckBox", "intervalEdit", "intervalUnitChoice", "intervalButton", "sensorAlertsButton", "alertsButton", "unitChoice", "temperatureDecimalsEdit",
@@@ NEW
		"autoStartCheckBox", "compressCheckBox", "scanModeChoice", "intervalEdit", "intervalUnitChoice", "intervalButton", "sensorAlertsButton", "alertsButton", "unitChoice", "temperatureDecimalsEdit",
@@@ END

@@@ PATCH 15/15 | tests/test_settings.py | change 15
@@@ OLD
	assert [row[1] for row in panel.deviceList.rows] == ["ATC_DDEE01", "Sensor 2"]

@@@ NEW
	assert [row[1] for row in panel.deviceList.rows] == ["ATC_DDEE01", "Sensor 2"]


def test_the_scanning_mode_is_saved(plugin):
	panel = fakePanel(plugin)
	panel.scanModeChoice = Box(1)
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["scanMode"] == "passive" and plugin._scanner.mode == "passive"
	panel.scanModeChoice = Box(0)
	panel.onSave()
	assert CONF["conf"]["XiaomiThermoStat"]["scanMode"] == "active"

@@@ END
