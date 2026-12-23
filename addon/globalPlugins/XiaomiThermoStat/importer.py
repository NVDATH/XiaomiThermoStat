"""Fills gaps in the stored readings from the memory of the sensors.

For each sensor the newest records of its memory are read over a connection, their times are corrected with the
difference of the clock of the sensor measured in the same connection, and the store adds those that fall into
storage intervals that have no reading. Records without a set clock are useless and are not added.

The work runs in a thread of its own. No NVDA and no wx modules here.
"""

import math
import threading
import time
from typing import Callable, Dict, Sequence, Tuple

from . import deviceclient, devicecfg

DAYS = 7  # how far back the memory is used
MAX_RECORDS = 2000
_HEAR_SECONDS = 90.0  # how long to wait until the scanner has heard the sensor
_BUSY_PAUSE = 10.0
_BUSY_TRIES = 30
_RETRY_PAUSE = 3.0
_YEAR_2000 = 946684800

# The outcome of one sensor: (status, number of readings added).
ADDED, NO_CLOCK, OFF, FAILED = "added", "noclock", "off", "failed"


def _config(replies):
	data = replies.get(devicecfg.CMD_CONFIG, replies.get(devicecfg.CMD_CONFIG_ALT))
	return devicecfg.parseConfig(data) if data is not None else None


def recordCount(replies: Dict[int, bytes]) -> int:
	"""How many records cover the last days; 0 when the sensor records nothing or did not say."""
	config = _config(replies)
	if config is None or not config.recordSeconds:
		return 0
	return min(MAX_RECORDS, int(math.ceil(DAYS * 86400.0 / config.recordSeconds)) + 1)


def samplesFrom(records, replies: Dict[int, bytes], now: float, localOffset: float):
	"""(time, temperature, humidity, millivolts) of the records of the last days, with the time of this computer.
	None when the clock of the sensor is not known.

	The clock of the sensor holds the local time counted as UTC. It drifts, so the difference measured now is
	taken in proportion to the time since the clock was set; records from before that are not corrected."""
	clock = replies.get(devicecfg.CMD_TIME)
	if clock is None or len(clock) < 4:
		return None
	sensorNow = int.from_bytes(clock[:4], "little")
	if sensorNow < _YEAR_2000:
		return None
	delta = sensorNow - (now + localOffset)
	setAt = int.from_bytes(clock[4:8], "little") if len(clock) >= 8 else 0
	result = []
	for data in records:
		record = devicecfg.parseRecord(data)
		if record is None or not _YEAR_2000 <= record.time <= sensorNow:
			continue
		if _YEAR_2000 <= setAt < sensorNow:
			share = max(0.0, (record.time - setAt) / (sensorNow - setAt))
		else:
			share = 1.0
		when = record.time - delta * share - localOffset
		if when >= now - DAYS * 86400.0:
			result.append((when, record.temperature, record.humidity, record.millivolts))
	return result


def _read(address: str, device, cancel: threading.Event, log):
	"""The result of one connection, or None when cancelled."""
	for attempt in range(_BUSY_TRIES):
		done, got = threading.Event(), []
		deviceclient.read(
			address,
			lambda result: (got.append(result), done.set()),
			(devicecfg.CMD_CONFIG, devicecfg.CMD_TIME),
			cancel=cancel,
			log=log,
			device=device,
			records=recordCount,
		)
		while not done.wait(1.0):
			if cancel.is_set():
				return None
		if got[0].error != deviceclient.BUSY:
			return got[0]
		if cancel.wait(_BUSY_PAUSE):
			return None
	return got[0]


def importSensor(store, address: str, interval: float, device, cancel: threading.Event, log=None):
	"""(status, readings added) for one sensor, or None when cancelled."""
	for attempt in (1, 2):
		result = _read(address, device, cancel, log)
		if result is not None and log is not None:
			log("attempt %d: error=%r detail=%r config=%s wanted=%d records=%d" % (
				attempt, result.error, result.detail, _config(result.replies) is not None,
				recordCount(result.replies), len(result.records)))
		# Once more when the connection worked but something was missing, or it broke off. Not after a connection that
		# was tried for minutes.
		if attempt == 2 or result is None or result.error == deviceclient.CANCELLED or " attempts" in result.detail:
			break
		config = _config(result.replies)
		if not result.error and config is not None and (result.records or not recordCount(result.replies)):
			break
		if cancel.wait(_RETRY_PAUSE):
			return None
	if result is None or result.error == deviceclient.CANCELLED:
		return None
	if result.error:
		return FAILED, 0
	if _config(result.replies) is None:
		return FAILED, 0
	if not recordCount(result.replies):
		return OFF, 0
	now = result.clockAt or time.time()
	samples = samplesFrom(result.records, result.replies, now, time.localtime().tm_gmtoff or 0)
	if samples is None:
		return NO_CLOCK, 0
	if not result.records:
		return FAILED, 0
	try:
		return ADDED, store.merge(address, samples, interval)
	except OSError:
		return FAILED, 0


def run(
	store,
	sensors: Sequence[Tuple[object, float]],
	bleDevice: Callable[[str], object],
	report: Callable[[object, str, int], None],
	cancel: threading.Event,
	log=None,
) -> None:
	"""sensors: (Device, storage interval in seconds). One after the other; report gets the outcome of each."""
	for sensor, interval in sensors:
		deadline = time.monotonic() + _HEAR_SECONDS
		while bleDevice(sensor.address) is None and time.monotonic() < deadline:
			if cancel.wait(2.0):
				return
		outcome = importSensor(store, sensor.address, interval, bleDevice(sensor.address), cancel, log)
		if outcome is None:
			return
		report(sensor, *outcome)
