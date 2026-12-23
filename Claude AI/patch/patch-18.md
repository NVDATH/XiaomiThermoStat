# Patch 18: the reception log goes into a file of the data folder (reception-log.txt)

Apply after patch-17. Files to open before applying: __init__.py, test_storage_interval.py. New files: diagnostics.py (next to the others in the add-on folder), test_diagnostics.py (in tests)

@@@ PATCH 1/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 1
@@@ OLD
from . import alerts, alertsounds, decoder, devices, formatter
@@@ NEW
from . import alerts, alertsounds, decoder, devices, diagnostics, formatter
@@@ END

@@@ PATCH 2/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 2
@@@ OLD
		self._store = ReadingStore(folder)
@@@ NEW
		self._store = ReadingStore(folder)
		# TEMP diagnostic: lines about the reception of the sensors, in a file of the data folder
		self._diag = diagnostics.DiagnosticLog(os.path.join(folder, diagnostics.FILE_NAME))
@@@ END

@@@ PATCH 3/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 3
@@@ OLD
		self._registerSettings()
@@@ NEW
		self._registerSettings()
		self._diag.write("event loaded scanMode=%s storeInterval=%d" % (section["scanMode"], self._storeInterval))
@@@ END

@@@ PATCH 4/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 4
@@@ OLD
		"""TEMP diagnostic: every 5 minutes one line for each followed sensor: how many advertisements were heard, how
		many of them were different, and the gaps between them."""
		if all(device.address != address for device in self._devices):
@@@ NEW
		"""TEMP diagnostic: every 5 minutes one line in reception-log.txt for each followed sensor: how many
		advertisements were heard, how many of them were different, and the gaps between them."""
		position = next((i for i, device in enumerate(self._devices) if device.address == address), -1)
		if position < 0:
@@@ END

@@@ PATCH 5/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 5
@@@ OLD
			log.info("XiaomiThermoStat: TEMP rx address=%s name=%s heard=%d different=%d gaps(<3/<6/<12/<30/more s)=%s longest=%.1fs" % (
				address, name, entry["count"], len(entry["payloads"]), "/".join(str(n) for n in entry["gaps"]), entry["max"]))
@@@ NEW
			self._diag.write(
				"rx sensor=%s address=%s bleName=%s mode=%s heard=%d different=%d gaps(<3/<6/<12/<30/more s)=%s longest=%.1fs" % (
					deviceLabel(self._devices[position], position), address, name, self._scanner.mode, entry["count"],
					len(entry["payloads"]), "/".join(str(n) for n in entry["gaps"]), entry["max"]))
@@@ END

@@@ PATCH 6/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 6
@@@ OLD
	def _onScannerFailure(self, error: BaseException) -> None:
@@@ NEW
	def _onScannerFailure(self, error: BaseException) -> None:
		self._diag.write("event scanner failed: %r" % (error,))
@@@ END

@@@ PATCH 7/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 7
@@@ OLD
		self._compressOld = bool(section["compressOldData"])
@@@ NEW
		self._compressOld = bool(section["compressOldData"])
		self._diag.write("event settings scanMode=%s storeInterval=%d" % (section["scanMode"], self._storeInterval))
@@@ END

@@@ PATCH 8/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 8
@@@ OLD
		self._alertEngine.reset(time.monotonic())
		self._scanner.start()
@@@ NEW
		self._alertEngine.reset(time.monotonic())
		self._diag.write("event scan started scanMode=%s" % self._scanner.mode)
		self._scanner.start()
@@@ END

@@@ PATCH 9/11 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 9
@@@ OLD
		if self._scanner.running:
@@@ NEW
		if self._scanner.running:
			self._diag.write("event scan stopped")
@@@ END

@@@ PATCH 10/11 | tests/test_storage_interval.py | change 10
@@@ OLD
def test_temp_the_reception_of_a_sensor_is_logged_every_five_minutes(plugin, monkeypatch):
	from stubs import LOG
@@@ NEW
def diagnosticLines(plugin):
	import os
	path = plugin._diag.path
	return open(path, encoding="utf-8").read().splitlines() if os.path.exists(path) else []


def test_temp_the_reception_of_a_sensor_goes_into_a_file_every_five_minutes(plugin, monkeypatch):
@@@ END

@@@ PATCH 11/11 | tests/test_storage_interval.py | change 11
@@@ OLD
	LOG.clear()
	for second in range(0, 301, 5):
		clock[0] = 1000.0 + second
		plugin._onAdvertisement(A1, SD if second % 20 else OTHER, -60)
	lines = [text for level, text in LOG if "TEMP rx" in text]
	assert len(lines) == 1 and "address=%s" % A1 in lines[0] and "heard=61" in lines[0] and "different=2" in lines[0]
	assert "gaps(<3/<6/<12/<30/more s)=0/60/0/0/0" in lines[0] and "longest=5.0s" in lines[0]
	plugin._onAdvertisement("AA:BB:CC:DD:EE:77", SD, -60)  # a sensor that is not followed is not counted
	assert len([text for level, text in LOG if "TEMP rx" in text]) == 1

@@@ NEW
	for second in range(0, 301, 5):
		clock[0] = 1000.0 + second
		plugin._onAdvertisement(A1, SD if second % 20 else OTHER, -60, "MyThermo2")
	lines = [line for line in diagnosticLines(plugin) if " rx " in line]
	assert len(lines) == 1 and "sensor=Kitchen address=%s bleName=MyThermo2 mode=active" % A1 in lines[0]
	assert "heard=61" in lines[0] and "different=2" in lines[0]
	assert "gaps(<3/<6/<12/<30/more s)=0/60/0/0/0" in lines[0] and "longest=5.0s" in lines[0]
	assert lines[0][:4].isdigit() and lines[0][10] == "T"  # it starts with the date and time
	plugin._onAdvertisement("AA:BB:CC:DD:EE:77", SD, -60)  # a sensor that is not followed is not counted
	assert len([line for line in diagnosticLines(plugin) if " rx " in line]) == 1


def test_temp_the_events_of_the_scan_are_in_the_file_too(plugin, monkeypatch):
	monkeypatch.setattr(type(plugin._scanner), "start", lambda self: None)
	monkeypatch.setattr(type(plugin._scanner), "stop", lambda self, timeout=2.0: None)
	monkeypatch.setattr(type(plugin._scanner), "running", property(lambda self: True))
	plugin._startScanning()
	CONF["conf"]["XiaomiThermoStat"]["scanMode"] = "passive"
	plugin.reloadSettings()
	events = [line.split(" ", 1)[1] for line in diagnosticLines(plugin)]
	assert "event scan started scanMode=active" in events
	assert "event settings scanMode=passive storeInterval=600" in events
	assert events.count("event scan started scanMode=passive") == 1  # restarted with the new mode

@@@ END
