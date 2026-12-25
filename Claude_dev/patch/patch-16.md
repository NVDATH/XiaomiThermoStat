# Patch 16: store on the clock grid (rows of all sensors at the same times), TEMP log of how often each sensor is heard

Files to open before applying: __init__.py, test_plugin_smoke.py, test_storage_interval.py

@@@ PATCH 1/14 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 1
@@@ OLD
		self._lastStore: Dict[str, float] = {}
@@@ NEW
		self._lastBucket: Dict[str, tuple] = {}
		self._tempStats: Dict[str, dict] = {}  # TEMP diagnostic: how often each sensor is heard
@@@ END

@@@ PATCH 2/14 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 2
@@@ OLD
			address = address.upper()
@@@ NEW
			address = address.upper()
			self._tempRx(address, serviceData, name)
@@@ END

@@@ PATCH 3/14 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 3
@@@ OLD
			record = Record(datetime.now().astimezone(), address, reading)
@@@ NEW
			record = Record(self._now(), address, reading)
@@@ END

@@@ PATCH 4/14 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 4
@@@ OLD
			last = self._lastStore.get(address)
			if last is None or now - last >= interval:
				self._lastStore[address] = now
@@@ NEW
			# A reading is stored for the first value heard in each interval of the clock (a minute, ten minutes, ...),
			# so the rows of all sensors come at the same times and none of them drifts later and later.
			bucket = (interval, int(record.when.timestamp() // interval))
			if self._lastBucket.get(address) != bucket:
				self._lastBucket[address] = bucket
@@@ END

@@@ PATCH 5/14 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 5
@@@ OLD
				log.error("XiaomiThermoStat: error while handling an advertisement", exc_info=True)
@@@ NEW
				log.error("XiaomiThermoStat: error while handling an advertisement", exc_info=True)

	@staticmethod
	def _now() -> datetime:
		return datetime.now().astimezone()

	def _tempRx(self, address: str, serviceData: Dict[str, bytes], name: Optional[str]) -> None:
		"""TEMP diagnostic: every 5 minutes one line for each followed sensor: how many advertisements were heard, how
		many of them were different, and the gaps between them."""
		if all(device.address != address for device in self._devices):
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
			log.info("XiaomiThermoStat: TEMP rx address=%s name=%s heard=%d different=%d gaps(<3/<6/<12/<30/more s)=%s longest=%.1fs" % (
				address, name, entry["count"], len(entry["payloads"]), "/".join(str(n) for n in entry["gaps"]), entry["max"]))
			del self._tempStats[address]
@@@ END

@@@ PATCH 6/14 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 6
@@@ OLD
		for address in list(self._lastStore):
			if address not in keep:
				self._lastStore.pop(address, None)
@@@ NEW
		for address in list(self._lastBucket):
			if address not in keep:
				self._lastBucket.pop(address, None)
@@@ END

@@@ PATCH 7/14 | tests/test_plugin_smoke.py | change 7
@@@ OLD
from datetime import timedelta
@@@ NEW
from datetime import datetime, timedelta
@@@ END

@@@ PATCH 8/14 | tests/test_plugin_smoke.py | change 8
@@@ OLD
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda t=[plugin._lastStore[A1]]: t[0] + 601)
@@@ NEW
	monkeypatch.setattr(plugin, "_now", lambda: datetime.now().astimezone() + timedelta(seconds=601))
@@@ END

@@@ PATCH 9/14 | tests/test_plugin_smoke.py | change 9
@@@ OLD
	assert A1 not in plugin._latest and A1 not in plugin._lastStore
@@@ NEW
	assert A1 not in plugin._latest and A1 not in plugin._lastBucket
@@@ END

@@@ PATCH 10/14 | tests/test_storage_interval.py | change 10
@@@ OLD
from types import SimpleNamespace
@@@ NEW
from types import SimpleNamespace

from datetime import datetime, timedelta
@@@ END

@@@ PATCH 11/14 | tests/test_storage_interval.py | change 11
@@@ OLD
from test_settings import Box, FakeList, SD, fakePanel, plugin  # noqa: E402,F401
@@@ NEW
from test_settings import Box, FakeList, SD, fakePanel, plugin  # noqa: E402,F401
from test_plugin_smoke import OTHER  # noqa: E402
@@@ END

@@@ PATCH 12/14 | tests/test_storage_interval.py | change 12
@@@ OLD
	clock = [1000.0]
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: clock[0])
	for second in (0, 10, 20, 29, 30, 45, 60):
		clock[0] = 1000.0 + second
@@@ NEW
	clock = [0.0]
	start = datetime(2026, 12, 20, 10, 0, 0).astimezone()  # a time that is a multiple of ten minutes
	monkeypatch.setattr(plugin, "_now", lambda: start + timedelta(seconds=clock[0]))
	for second in (0, 10, 20, 29, 30, 45, 60):
		clock[0] = second
@@@ END

@@@ PATCH 13/14 | tests/test_storage_interval.py | change 13
@@@ OLD
	assert stored.count(A1) == 3  # at 0, 30 and 60 seconds
	assert stored.count(A2) == 1  # the default is ten minutes
	clock[0] = 1000.0 + 600
@@@ NEW
	assert stored.count(A1) == 3  # the first value of the intervals at 0, 30 and 60 seconds
	assert stored.count(A2) == 1  # the default is ten minutes
	clock[0] = 600
@@@ END

@@@ PATCH 14/14 | tests/test_storage_interval.py | change 14
@@@ OLD
	assert d.chosen() == intervals.MIN_SECONDS

@@@ NEW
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
	lines = [text for level, text in LOG if "TEMP rx" in text]
	assert len(lines) == 1 and "address=%s" % A1 in lines[0] and "heard=61" in lines[0] and "different=2" in lines[0]
	assert "gaps(<3/<6/<12/<30/more s)=0/60/0/0/0" in lines[0] and "longest=5.0s" in lines[0]
	plugin._onAdvertisement("AA:BB:CC:DD:EE:77", SD, -60)  # a sensor that is not followed is not counted
	assert len([text for level, text in LOG if "TEMP rx" in text]) == 1

@@@ END
