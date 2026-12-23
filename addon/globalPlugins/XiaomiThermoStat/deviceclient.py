"""Reads the configuration of one sensor over a connection (pvvx firmware: service 0x1F10, characteristic 0x1F1F).

The commands that are read (devicecfg.READ_COMMANDS) change nothing. A write is made only when the caller gives a
planner: it gets the fresh answers of the same connection and returns the commands to send; after each one the same
value is read back.
The work is done in a thread of its own, with its own asyncio loop, like the scanner; bleak is imported inside the
thread, so a missing or broken bleak never stops the add-on from loading. The result is given to a callback that
runs in that thread: it must not touch NVDA's user interface directly.

A sensor that advertises only every few seconds is hard to connect to: the computer has to catch one of its
advertisements. So the connection is tried again and again, for CONNECT_WINDOW seconds at most, and the reading can be
cancelled at any time (the cancel event is looked at between two attempts).

A sensor that is connected does not advertise, so the scanner hears nothing from it for a few seconds. The sensor
accepts one connection at a time, so only one reading runs at a time here too.
"""

import asyncio
import threading
import time
from typing import Callable, Dict, NamedTuple, Optional, Sequence, Tuple

from . import devicecfg

CHARACTERISTIC = "00001f1f-0000-1000-8000-00805f9b34fb"
CONNECT_TIMEOUT = 20.0  # one attempt to connect
SCAN_TIMEOUT = 4.0  # looking for the sensor before an attempt
RETRY_PAUSE = 0.5
CONNECT_WINDOW = 180.0  # all the attempts together
REPLY_TIMEOUT = 3.0
# How often a command that got no answer is sent again (the first answer after a connection is sometimes lost).
ATTEMPTS = 2
MEMORY_TIMEOUT = 5.0  # without a new record
MEMORY_LIMIT = 80.0  # for all the records
TOTAL_TIMEOUT = CONNECT_WINDOW + 90.0

# What went wrong, for ReadResult.error.
BUSY, UNAVAILABLE, FAILED, CANCELLED, REFUSED = "busy", "unavailable", "failed", "cancelled", "refused"

_busy = threading.Lock()


class ReadResult(NamedTuple):
	replies: Dict[int, bytes]  # command -> the bytes after the command byte of the answer
	error: str = ""  # empty, or BUSY, UNAVAILABLE or FAILED
	detail: str = ""  # the exception, for the person who has to report it
	others: Tuple[bytes, ...] = ()  # notifications that were not the answer to a command that was sent
	records: Tuple[bytes, ...] = ()  # the records of the memory: index (two bytes) and data, newest first
	written: Tuple[bytes, ...] = ()  # the write commands that were sent (or whose sending was started)
	clockAt: float = 0.0  # time.time() when the last answer with the clock of the sensor came


def _say(log, text: str) -> None:
	if log is not None:
		try:
			log(text)
		except Exception:
			pass


async def _connect(
	address: str, connectTimeout: float, window: float, cancel: Optional[threading.Event], log=None, device=None
):
	"""A connected client. When the scanner of the add-on has heard the sensor, that device is used as it is:
	bleak then does not look for it again, which failed ("device not found") whenever no advertisement came
	within a few seconds. Otherwise the sensor is looked for first. The connection is tried again until it
	works, the window is over, or the reading is cancelled."""
	from bleak import BleakClient, BleakScanner

	loop = asyncio.get_running_loop()
	deadline = loop.time() + window
	attempts, last = 0, ""
	started = loop.time()
	while True:
		if cancel is not None and cancel.is_set():
			raise asyncio.CancelledError()
		attempts += 1
		client = None
		try:
			target = device
			if target is None:
				target = await BleakScanner.find_device_by_address(address, timeout=SCAN_TIMEOUT)
			client = BleakClient(target if target is not None else address, timeout=connectTimeout)
			await client.connect()
			_say(log, "connected after %d attempts in %.1f s" % (attempts, loop.time() - started))
			return client
		except Exception as e:
			last = "%s: %s" % (type(e).__name__, e)
			_say(log, "connection attempt %d failed after %.1f s: %s" % (attempts, loop.time() - started, last))
			if client is not None:
				try:
					await client.disconnect()
				except Exception:
					pass
		if loop.time() >= deadline:
			raise RuntimeError("%s, after %d attempts" % (last, attempts))
		await asyncio.sleep(RETRY_PAUSE)


async def _readAll(
	address: str,
	commands: Sequence[int],
	connectTimeout: float,
	replyTimeout: float,
	cancel=None,
	log=None,
	device=None,
	records=0,
	write=None,
	written=None,
	clockAt=None,
):
	"""(the answers, the other notifications). A command without an answer is sent again; when the device
	configuration still has none, its second command (0x5A) is tried."""
	replies: Dict[int, bytes] = {}
	others = []
	wanted = list(commands)
	if devicecfg.CMD_CONFIG in wanted:
		wanted.append(devicecfg.CMD_CONFIG_ALT)
	arrived = {command: asyncio.Event() for command in wanted}
	memory: Dict[int, bytes] = {}
	memoryEnd = asyncio.Event()

	def onNotify(sender, data) -> None:
		data = bytes(data)
		if records and len(data) >= 3 and data[0] == devicecfg.CMD_MEMORY:
			index = data[1] | data[2] << 8
			if index == 0:
				memoryEnd.set()  # the sensor has sent all that it has (or all that was asked for)
			else:
				memory[index] = data[1:]
		elif data and data[0] in arrived and data[0] not in replies:
			replies[data[0]] = data[1:]
			if data[0] == devicecfg.CMD_TIME and clockAt is not None:
				clockAt[:] = [time.time()]
			arrived[data[0]].set()
		elif data and len(others) < 20:
			others.append(data)

	client = await _connect(address, connectTimeout, CONNECT_WINDOW, cancel, log, device)
	try:
		await client.start_notify(CHARACTERISTIC, onNotify)
		try:
			for command in wanted:
				if command == devicecfg.CMD_CONFIG_ALT and devicecfg.CMD_CONFIG in replies:
					continue
				for attempt in range(ATTEMPTS):
					await client.write_gatt_char(CHARACTERISTIC, bytes([command]), response=True)
					try:
						await asyncio.wait_for(arrived[command].wait(), replyTimeout)
						break
					except asyncio.TimeoutError:
						pass  # no answer to this command: the others may still come
			if write is not None:
				commands = list(write(dict(replies)))  # raises devicecfg.WriteRefused when nothing may be written
				if cancel is not None and cancel.is_set():
					raise asyncio.CancelledError()

				async def send(data, answer=None) -> None:
					"""Sends a command and waits for its answer, which has the same number unless answer says other."""
					answer = data[0] if answer is None else answer
					event = arrived.setdefault(answer, asyncio.Event())
					replies.pop(answer, None)
					event.clear()
					await client.write_gatt_char(CHARACTERISTIC, data, response=True)
					try:
						await asyncio.wait_for(event.wait(), replyTimeout)
					except asyncio.TimeoutError:
						pass

				for command in commands:
					code = command[0]
					written.append(command)  # before sending: from here on the sensor may have changed
					_say(log, "writing %s" % command.hex(" "))
					await send(command, devicecfg.ANSWER.get(code))
					if code == devicecfg.CMD_SENSOR_DEFAULT:
						# The defaults are only in RAM until they are written like any sensor settings.
						coefficients = replies.get(code)
						if coefficients is None or len(coefficients) < devicecfg.COEFFICIENTS_LENGTH:
							raise RuntimeError("no answer to the default sensor settings")
						save = bytes([devicecfg.CMD_SENSOR]) + bytes(coefficients[:devicecfg.COEFFICIENTS_LENGTH])
						written.append(save)
						_say(log, "writing %s" % save.hex(" "))
						await send(save)
					# Read back. The answer to the write itself is thrown away.
					back = devicecfg.READ_BACK.get(code, code)
					if code != devicecfg.CMD_CFG_DEFAULT:
						replies.pop(back, None)
					for attempt in range(ATTEMPTS):
						if back in replies:
							break
						await send(bytes([back]))
			# records may be a function of the answers: how many to ask for.
			count = records(dict(replies)) if callable(records) else records
			if count:
				# A request that brought nothing is sent once more.
				for attempt in range(ATTEMPTS):
					memoryEnd.clear()
					await client.write_gatt_char(
						CHARACTERISTIC, bytes([devicecfg.CMD_MEMORY, count & 255, count >> 8]), response=True
					)
					deadline = asyncio.get_running_loop().time() + MEMORY_LIMIT
					while asyncio.get_running_loop().time() < deadline:
						received = len(memory)
						try:
							await asyncio.wait_for(memoryEnd.wait(), MEMORY_TIMEOUT)
							break
						except asyncio.TimeoutError:
							if len(memory) == received:
								break  # nothing more comes: what came is used
					if memory:
						break
					_say(log, "no memory records after request %d" % (attempt + 1))
		finally:
			try:
				await client.stop_notify(CHARACTERISTIC)
			except Exception:
				pass
	finally:
		try:
			await client.disconnect()
		except Exception:
			pass
	return replies, tuple(others), tuple(memory[index] for index in sorted(memory))


def _run(
	address: str, commands: Sequence[int], onDone: Callable[[ReadResult], None], cancel, log=None, device=None, records=0,
	write=None,
) -> None:
	written, clockAt = [], []
	try:
		try:
			replies, others, memory = asyncio.run(
				asyncio.wait_for(
					_readAll(address, commands, CONNECT_TIMEOUT, REPLY_TIMEOUT, cancel, log, device, records, write, written, clockAt),
					TOTAL_TIMEOUT,
				)
			)
			result = ReadResult(replies, others=others, records=memory)
		except asyncio.CancelledError:
			result = ReadResult({}, CANCELLED)
		except ImportError as e:
			result = ReadResult({}, UNAVAILABLE, repr(e))
		except devicecfg.WriteRefused as e:
			result = ReadResult({}, REFUSED, str(e))
		except Exception as e:
			result = ReadResult({}, FAILED, "%s: %s" % (type(e).__name__, e))
	finally:
		_busy.release()
	if written:
		result = result._replace(written=tuple(written))
	if clockAt:
		result = result._replace(clockAt=clockAt[0])
	onDone(result)


def read(
	address: str,
	onDone: Callable[[ReadResult], None],
	commands: Sequence[int] = devicecfg.READ_COMMANDS,
	cancel: Optional[threading.Event] = None,
	log: Optional[Callable[[str], None]] = None,
	device=None,
	records: int = 0,
	write: Optional[Callable[[Dict[int, bytes]], bytes]] = None,
) -> None:
	"""Starts reading a sensor and returns at once; onDone gets the result in another thread. Setting the cancel
	event ends the attempts to connect. log, if given, gets a line of text for every attempt (in that thread).
	device is the BLEDevice that the scanner heard, if any. records: how many records of the memory of the sensor
	to read after the commands (the newest ones; 0: none). write is the planner of a write (see the module text)."""
	if not _busy.acquire(blocking=False):
		onDone(ReadResult({}, BUSY))
		return
	threading.Thread(
		target=_run,
		args=(address, tuple(commands), onDone, cancel, log, device, records, write),
		name="XiaomiThermoStatSensorRead",
		daemon=True,
	).start()
