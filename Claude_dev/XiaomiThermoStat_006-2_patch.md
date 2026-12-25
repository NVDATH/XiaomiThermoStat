# Patch 36: remove the temporary diagnostics

@@@ PATCH 1/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the diagnostics import
@@@ OLD
devices, diagnostics, formatter
@@@ NEW
devices, formatter
@@@ END

@@@ PATCH 2/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the diagnostic log
@@@ OLD
		# TEMP diagnostic: lines about the reception of the sensors, in a file of the data folder
		self._diag = diagnostics.DiagnosticLog(os.path.join(folder, diagnostics.FILE_NAME))
@@@ NEW
@@@ END

@@@ PATCH 3/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the reception counters
@@@ OLD
		self._tempStats: Dict[str, dict] = {}  # TEMP diagnostic: how often each sensor is heard
@@@ NEW
@@@ END

@@@ PATCH 4/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the loaded event
@@@ OLD
		self._diag.write("event loaded scanMode=%s storeInterval=%d" % (section["scanMode"], self._storeInterval))
@@@ NEW
@@@ END

@@@ PATCH 5/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the reception call
@@@ OLD
			self._tempRx(address, serviceData, name)
@@@ NEW
@@@ END

@@@ PATCH 6/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the reception statistics
@@@ OLD
	def _tempRx(self, address: str, serviceData: Dict[str, bytes], name: Optional[str]) -> None:
		"""TEMP diagnostic: every 5 minutes one line in reception-log.txt for each followed sensor: how many
		advertisements were heard, how many of them were different, and the gaps between them."""
		position = next((i for i, device in enumerate(self._devices) if device.address == address), -1)
		if position < 0:
			return
		now = time.monotonic()
		entry = self._tempStats.get(address)
		if entry is None:
			entry = self._tempStats[address] = {"start": now, "last": None, "count": 0, "gaps": [0] * 5, "max": 0.0, "payloads": set()}
		if entry["last"] is not None:
			gap = now - entry["last"]
			entry["max"] = max(entry["max"], gap)
			entry["gaps"][sum(gap >= limit for limit in (3.0, 6.0, 12.0, 30.0))] += 1
		entry["last"] = now
		entry["count"] += 1
		entry["payloads"].add(b"".join(bytes(data) for data in serviceData.values()))
		if now - entry["start"] >= 300.0:
			self._diag.write(
				"rx sensor=%s address=%s bleName=%s mode=%s heard=%d different=%d gaps(<3/<6/<12/<30/more s)=%s longest=%.1fs" % (
					deviceLabel(self._devices[position], position), address, name, self._scanner.mode, entry["count"],
					len(entry["payloads"]), "/".join(str(n) for n in entry["gaps"]), entry["max"]))
			del self._tempStats[address]

@@@ NEW
@@@ END

@@@ PATCH 7/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the scanner failure event
@@@ OLD
		self._diag.write("event scanner failed: %r" % (error,))
@@@ NEW
@@@ END

@@@ PATCH 8/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the TEMP import log
@@@ OLD
			importer.run(
				self._store, sensors, self.bleDevice, report, self._importCancel,
				lambda text: log.info("XiaomiThermoStat: TEMP import: %s" % text),
			)
@@@ NEW
			importer.run(self._store, sensors, self.bleDevice, report, self._importCancel)
@@@ END

@@@ PATCH 9/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the diagnostic method
@@@ OLD
	def diagnostic(self, text: str) -> None:
		"""A line of text in reception-log.txt (an event), for the windows that connect to a sensor."""
		self._diag.write("event " + text)
@@@ NEW
@@@ END

@@@ PATCH 10/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the settings event
@@@ OLD
		self._diag.write("event settings scanMode=%s storeInterval=%d" % (section["scanMode"], self._storeInterval))
@@@ NEW
@@@ END

@@@ PATCH 11/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the scan started event
@@@ OLD
		self._diag.write("event scan started scanMode=%s" % self._scanner.mode)
@@@ NEW
@@@ END

@@@ PATCH 12/24 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Drop the scan stopped event
@@@ OLD
			self._diag.write("event scan stopped")
@@@ NEW
@@@ END

@@@ PATCH 13/24 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Drop the log import
@@@ OLD
from logHandler import log
@@@ NEW
@@@ END

@@@ PATCH 14/24 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Do not pass the diagnostic log
@@@ OLD
			log=getattr(self._plugin, "diagnostic", None),
@@@ NEW
@@@ END

@@@ PATCH 15/24 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Drop the TEMP read log
@@@ OLD
				log.info("XiaomiThermoStat: TEMP sensor read failed: %s %s" % (result.error, result.detail))
@@@ NEW
@@@ END

@@@ PATCH 16/24 | addon/globalPlugins/XiaomiThermoStat/importer.py | Drop the attempt log
@@@ OLD
		if result is not None and log is not None:
			log("attempt %d: error=%r detail=%r config=%s wanted=%d records=%d" % (
				attempt, result.error, result.detail, _config(result.replies) is not None,
				recordCount(result.replies), len(result.records)))
@@@ NEW
@@@ END

@@@ PATCH 17/24 | tests/test_advanced.py | Rename the test
@@@ OLD
def test_an_error_is_logged_with_the_temp_prefix_and
@@@ NEW
def test_a_failed_reading_is_spoken_and
@@@ END

@@@ PATCH 18/24 | tests/test_advanced.py | No log to clear
@@@ OLD
	UI.clear()
	LOG.clear()
@@@ NEW
	UI.clear()
@@@ END

@@@ PATCH 19/24 | tests/test_advanced.py | Drop the log check
@@@ OLD
	assert LOG[-1] == ("info", "XiaomiThermoStat: TEMP sensor read failed: failed TimeoutError: not found")
@@@ NEW
@@@ END

@@@ PATCH 20/24 | tests/test_advanced.py | No log function is passed
@@@ OLD
owner.diagnostic, 0)]
@@@ NEW
None, 0)]
@@@ END

@@@ PATCH 21/24 | tests/test_advanced.py | Plain owner
@@@ OLD
device of", address), diagnostic=lambda text: None)
@@@ NEW
device of", address))
@@@ END

@@@ PATCH 22/24 | tests/test_advanced.py | Rename the test
@@@ OLD
def test_the_window_gives_the_device_of_the_scanner_and_the_log_function_to_the_client
@@@ NEW
def test_the_window_gives_the_device_of_the_scanner_to_the_client
@@@ END

@@@ PATCH 23/24 | tests/test_advanced.py | LOG is not used
@@@ OLD
from stubs import ANSWERS, BEEPS, LOG, MESSAGES, UI
@@@ NEW
from stubs import ANSWERS, BEEPS, MESSAGES, UI
@@@ END

@@@ PATCH 24/24 | tests/test_storage_interval.py | Drop the reception test
@@@ OLD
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
@@@ NEW
	assert [line.split(",")[0][14:19] for line in plugin._store.lines()] == ["00:05", "03:10"]
@@@ END

