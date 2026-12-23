# XiaomiThermoStat patch 29: write the humidity offset

Files to open: devicecfg.py, deviceclient.py, hwdialog.py, advanced.py, advdialog.py, test_advanced.py

@@@ PATCH 1/34 | addon/globalPlugins/XiaomiThermoStat/devicecfg.py | Exception for a refused write
@@@ OLD
def _signed(value: int) -> int:
@@@ NEW
class WriteRefused(Exception):
	"""A write that is not made. The text says why, for the person."""


def _signed(value: int) -> int:
@@@ END

@@@ PATCH 2/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Module description
@@@ OLD
Only reading: the commands that are sent (devicecfg.READ_COMMANDS) ask the sensor for its values and change nothing.
@@@ NEW
The commands that are read (devicecfg.READ_COMMANDS) change nothing. A write is made only when the caller gives a
planner: it gets the fresh answers of the same connection and returns the command to send, and the sensor settings
are then read back.
@@@ END

@@@ PATCH 3/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Error code for a refused write
@@@ OLD
BUSY, UNAVAILABLE, FAILED, CANCELLED = "busy", "unavailable", "failed", "cancelled"
@@@ NEW
BUSY, UNAVAILABLE, FAILED, CANCELLED, REFUSED = "busy", "unavailable", "failed", "cancelled", "refused"
@@@ END

@@@ PATCH 4/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Result says what was written
@@@ OLD
newest first
@@@ NEW
newest first
	written: bytes = b""  # the write command that was sent (or whose sending was started)
@@@ END

@@@ PATCH 5/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Writer parameters
@@@ OLD
	records=0,
):
	"""(the answers
@@@ NEW
	records=0,
	write=None,
	written=None,
):
	"""(the answers
@@@ END

@@@ PATCH 6/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Write and read back in the same connection
@@@ OLD
					except asyncio.TimeoutError:
						pass  # no answer to this command: the others may still come
			if records:
@@@ NEW
					except asyncio.TimeoutError:
						pass  # no answer to this command: the others may still come
			if write is not None:
				command = write(dict(replies))  # raises devicecfg.WriteRefused when nothing may be written
				if cancel is not None and cancel.is_set():
					raise asyncio.CancelledError()
				code = command[0]

				async def send(data) -> None:
					replies.pop(code, None)
					arrived[code].clear()
					await client.write_gatt_char(CHARACTERISTIC, data, response=True)
					try:
						await asyncio.wait_for(arrived[code].wait(), replyTimeout)
					except asyncio.TimeoutError:
						pass

				written.append(command)  # before sending: from here on the sensor may have changed
				_say(log, "writing %s" % command.hex(" "))
				await send(command)
				# Read back. The answer to the write itself is thrown away.
				for attempt in range(ATTEMPTS):
					await send(bytes([code]))
					if code in replies:
						break
			if records:
@@@ END

@@@ PATCH 7/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Pass the planner to the thread
@@@ OLD
	address: str, commands: Sequence[int], onDone: Callable[[ReadResult], None], cancel, log=None, device=None, records=0
) -> None:
	try:
@@@ NEW
	address: str, commands: Sequence[int], onDone: Callable[[ReadResult], None], cancel, log=None, device=None, records=0,
	write=None,
) -> None:
	written = []
	try:
@@@ END

@@@ PATCH 8/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Call with the planner
@@@ OLD
					_readAll(address, commands, CONNECT_TIMEOUT, REPLY_TIMEOUT, cancel, log, device, records), TOTAL_TIMEOUT
				)
			)
			result = ReadResult(replies, others=others, records=memory)
@@@ NEW
					_readAll(address, commands, CONNECT_TIMEOUT, REPLY_TIMEOUT, cancel, log, device, records, write, written),
					TOTAL_TIMEOUT,
				)
			)
			result = ReadResult(replies, others=others, records=memory)
@@@ END

@@@ PATCH 9/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Refused write
@@@ OLD
			result = ReadResult({}, UNAVAILABLE, repr(e))
		except Exception as e:
@@@ NEW
			result = ReadResult({}, UNAVAILABLE, repr(e))
		except devicecfg.WriteRefused as e:
			result = ReadResult({}, REFUSED, str(e))
		except Exception as e:
@@@ END

@@@ PATCH 10/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Keep what was written, also after an error
@@@ OLD
	finally:
		_busy.release()
	onDone(result)
@@@ NEW
	finally:
		_busy.release()
	if written:
		result = result._replace(written=written[0])
	onDone(result)
@@@ END

@@@ PATCH 11/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Public parameter
@@@ OLD
	records: int = 0,
) -> None:
@@@ NEW
	records: int = 0,
	write: Optional[Callable[[Dict[int, bytes]], bytes]] = None,
) -> None:
@@@ END

@@@ PATCH 12/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Docstring
@@@ OLD
	to read after the commands (the newest ones; 0: none)."""
@@@ NEW
	to read after the commands (the newest ones; 0: none). write is the planner of a write (see the module text)."""
@@@ END

@@@ PATCH 13/34 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Thread arguments
@@@ OLD
		args=(address, tuple(commands), onDone, cancel, log, device, records),
@@@ NEW
		args=(address, tuple(commands), onDone, cancel, log, device, records, write),
@@@ END

@@@ PATCH 14/34 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Error texts of a write
@@@ OLD
def errorText(result: deviceclient.ReadResult) -> str:
@@@ NEW
def errorText(result: deviceclient.ReadResult) -> str:
	if result.error == deviceclient.REFUSED:
		return result.detail
	if result.written:
		# Translators: Shown when the connection failed after a write was started. {detail} is the technical reason.
		return _(
			"The connection failed while writing ({detail}). The sensor may or may not have the new value. "
			"Read again to see what it holds."
		).format(detail=result.detail)
@@@ END

@@@ PATCH 15/34 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Write state
@@@ OLD
		self._records = 0
		self._token = 0
@@@ NEW
		self._records = 0
		self._writing = False
		self._written = b""
		self._token = 0
@@@ END

@@@ PATCH 16/34 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Start can write
@@@ OLD
	def _start(self, records: int = 0) -> None:
@@@ NEW
	def _start(self, records: int = 0, write=None) -> None:
@@@ END

@@@ PATCH 17/34 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Remember that this is a write
@@@ OLD
		self._records = records
		self._timer.Start
@@@ NEW
		self._records = records
		self._writing = write is not None
		self._written = b""
		self._timer.Start
@@@ END

@@@ PATCH 18/34 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Give the planner to the client
@@@ OLD
			records=records,
		)
@@@ NEW
			records=records,
			**({"write": write} if write is not None else {}),
		)
@@@ END

@@@ PATCH 19/34 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Keep what was written
@@@ OLD
			self._timer.Stop()
			if result.error:
@@@ NEW
			self._timer.Stop()
			self._written = result.written
			if result.error:
@@@ END

@@@ PATCH 20/34 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Spoken result
@@@ OLD
				# Translators: Spoken when a sensor could not be read.
				message = _("Reading failed")
			else:
				self.showResult(result)
				# Translators: Spoken when the settings of a sensor were read.
				message = _("Reading finished")
@@@ NEW
				if self._writing:
					# Translators: Spoken when a value could not be written to a sensor.
					message = _("Writing failed")
				else:
					# Translators: Spoken when a sensor could not be read.
					message = _("Reading failed")
			else:
				spoken = self.showResult(result)
				# Translators: Spoken when the settings of a sensor were read.
				message = spoken or _("Reading finished")
@@@ END

@@@ PATCH 21/34 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Imports
@@@ OLD
from typing import Dict, List, NamedTuple, Optional, Tuple
@@@ NEW
import os
from datetime import datetime
from typing import Dict, List, NamedTuple, Optional, Tuple
@@@ END

@@@ PATCH 22/34 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Humidity write command, check and backup
@@@ OLD
def nameCommand(snapshot
@@@ NEW
def humidityCommand(shown: Snapshot, edits: Edits, replies: Dict[int, bytes]) -> bytes:
	"""The command that writes the humidity offset and nothing else. replies are the answers just read from the
	sensor: the bytes that are not changed come from them, and the sensor settings must still be those that the
	form shows. Raises devicecfg.WriteRefused."""
	data = replies.get(devicecfg.CMD_SENSOR)
	fresh = devicecfg.parseSensorConfig(data) if data is not None else None
	if fresh is None or shown.sensor is None:
		# Translators: Why a value was not written to a sensor.
		raise devicecfg.WriteRefused(_("Nothing was written: the sensor did not send its settings. Try again."))
	length = devicecfg.COEFFICIENTS_LENGTH
	if fresh.raw[:length] != shown.sensor.raw[:length]:
		# Translators: Why a value was not written to a sensor.
		raise devicecfg.WriteRefused(_(
			"Nothing was written: the settings of the sensor changed since they were read. Read again, then write."
		))
	humZero = shown.baseHum + int(round(edits.humOffset * 100))
	return bytes([devicecfg.CMD_SENSOR]) + fresh.raw[:10] + humZero.to_bytes(2, "little", signed=True)


def writeMatches(command: bytes, replies: Dict[int, bytes]) -> Optional[bool]:
	"""Whether the sensor settings read back are those that were written; None when they could not be read."""
	data = replies.get(devicecfg.CMD_SENSOR)
	if data is None or len(data) < devicecfg.SENSOR_LENGTH:
		return None
	return data[:devicecfg.COEFFICIENTS_LENGTH] == command[1:]


def appendBackup(path: str, address: str, name: str, replies: Dict[int, bytes], command: bytes) -> None:
	"""Adds the settings as they were before a write to a text file. Raises OSError."""
	parts = [datetime.now().astimezone().isoformat(timespec="seconds"), address, name]
	for code in (devicecfg.CMD_CONFIG, devicecfg.CMD_SENSOR):
		if code in replies:
			parts.append("before 0x%02X: %s" % (code, _hex(replies[code])))
	parts.append("write: %s" % _hex(command))
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "a", encoding="utf-8") as f:
		f.write("; ".join(parts) + "\n")


def nameCommand(snapshot
@@@ END

@@@ PATCH 23/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Module description
@@@ OLD
The values are in the order in which they are likely to be changed, the most often first. Reading works. Writing back
does not work yet: the buttons that would write only show a message, and "Preview the changes" shows the bytes that
would be sent, to be compared with what the web page of the firmware sends.
@@@ NEW
The values are in the order in which they are likely to be changed, the most often first. "Write to the sensor" writes
only the humidity offset so far: the old settings are saved to a file first and the new ones are read back. The other
buttons that would write only show a message.
@@@ END

@@@ PATCH 24/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Import os
@@@ OLD
import time

import addonHandler
@@@ NEW
import os
import time

import addonHandler
@@@ END

@@@ PATCH 25/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Backup file name
@@@ OLD
# How many of the newest records of the memory are read.
@@@ NEW
# The settings before each write, in the data folder.
_BACKUP_FILE = "config-backups.txt"
# How many of the newest records of the memory are read.
@@@ END

@@@ PATCH 26/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Keep the name
@@@ OLD
		super().__init__(parent, _("Advanced settings: {name}").format(name=name), address, plugin)
@@@ NEW
		super().__init__(parent, _("Advanced settings: {name}").format(name=name), address, plugin)
		self._name = name
@@@ END

@@@ PATCH 27/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Write button
@@@ OLD
		self.writeButton.Bind(wx.EVT_BUTTON, self.onUnavailable)
@@@ NEW
		self.writeButton.Bind(wx.EVT_BUTTON, self.onWrite)
@@@ END

@@@ PATCH 28/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | No old values after an uncertain write
@@@ OLD
		self._show(text)
		if self._snapshot is not None:
@@@ NEW
		self._show(text)
		if self._written:  # what the sensor holds is not known any more
			self._snapshot = None
		if self._snapshot is not None:
@@@ END

@@@ PATCH 29/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Write that cannot be checked
@@@ OLD
		snapshot = advanced.snapshotFrom(result.replies)
		if snapshot is None:
@@@ NEW
		snapshot = advanced.snapshotFrom(result.replies)
		matches = advanced.writeMatches(result.written, result.replies) if result.written else None
		if result.written and (matches is None or snapshot is None):
			# Translators: Shown when a value was sent to a sensor but could not be read back.
			text = _("The value was sent but could not be read back. Read again to see what the sensor holds.")
			self._snapshot = None
			self.showError(text)
			return text
		if snapshot is None:
@@@ END

@@@ PATCH 30/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Show the result of a write
@@@ OLD
		self._show("\n".join(devicecfg.describeReplies(result.replies, time.time(), offset, result.others)))
		self._enable(True)
		self._updateSuggestions()
		self.advertisingEdit.SetFocus()
@@@ NEW
		lines = devicecfg.describeReplies(result.replies, time.time(), offset, result.others)
		spoken = None
		if result.written:
			value = "%+.2f" % advanced.editsOf(snapshot).humOffset
			if matches:
				# Translators: Shown after a write. {value} is the humidity offset that was read back.
				spoken = _("Humidity offset written and checked: {value}").format(value=value)
			else:
				# Translators: Shown after a write. {value} is the humidity offset that was read back.
				spoken = _("The write did not work: the sensor holds the humidity offset {value}").format(value=value)
			lines.insert(0, spoken)
		self._show("\n".join(lines))
		self._enable(True)
		self._updateSuggestions()
		(self.statusEdit if result.written else self.advertisingEdit).SetFocus()
		return spoken
@@@ END

@@@ PATCH 31/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Write the humidity offset
@@@ OLD
	def onUnavailable(self, evt):
@@@ NEW
	def onWrite(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the messages about writing to a sensor.
		title = _("Write to the sensor")
		shown, edits = self._snapshot, self.edits()
		old = advanced.editsOf(shown)
		if not shown.writable or shown.sensor is None or self._plugin is None:
			# Translators: Why nothing can be written to a sensor.
			text = _("This sensor cannot be written: its firmware or its settings are not those that were checked.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		if edits.humOffset == old.humOffset:
			# Translators: Message when the write button is used and the humidity offset was not changed.
			text = _("Only the humidity offset can be written in this version, and it was not changed.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		# Translators: Question before a write. {name} is the sensor, {before} and {after} are humidity offsets.
		text = _("Write the humidity offset of {name}: {before} to {after}?").format(
			name=self._name, before="%+.2f" % old.humOffset, after="%+.2f" % edits.humOffset)
		others = advanced.changeLines(shown, edits._replace(humOffset=old.humOffset))
		if others:
			# Translators: Part of the question before a write; a list of changes follows.
			text += "\n\n" + _("These other changes are not written, and the form goes back to the values of the sensor:")
			text += "\n" + "\n".join(others)
		if gui.messageBox(text, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self) != wx.YES:
			return
		path = os.path.join(self._plugin.store.folder, _BACKUP_FILE)
		address, name = self._address, self._name

		def plan(replies):
			"""Runs in the thread of the connection: no window may be touched here."""
			command = advanced.humidityCommand(shown, edits, replies)
			try:
				advanced.appendBackup(path, address, name, replies, command)
			except OSError as e:
				# Translators: Why a value was not written to a sensor. {detail} is the technical reason.
				raise devicecfg.WriteRefused(
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			return command

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onUnavailable(self, evt):
@@@ END

@@@ PATCH 32/34 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Message of the buttons that do not work
@@@ OLD
				"Writing to the sensor does not work yet in this version. Use \"Preview the changes\" to see what "
				"would be sent, and change the sensor with the web page of the firmware."
@@@ NEW
				"This does not work yet in this version: only the humidity offset can be written, with "
				"\"Write to the sensor\". Change other settings with the web page of the firmware."
@@@ END

@@@ PATCH 33/34 | tests/test_advanced.py | Tests of the write
@@@ OLD
def test_the_windows_can_be_built(monkeypatch):
@@@ NEW
def writeSensor(monkeypatch, tmp_path, stored=None, ignore=False, drop=False, humidity=-4.0):
	"""A fake sensor that keeps its settings, and a window that has read it, with a changed humidity offset."""
	state = {"cfs": bytearray(MYTHERMO2[devicecfg.CMD_SENSOR]), "writes": []}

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
			if code == devicecfg.CMD_SENSOR and len(data) > 1:
				state["writes"].append(bytes(data))
				if drop:
					raise OSError("gone")
				if not ignore:
					state["cfs"][:len(data) - 1] = data[1:]
			answer = bytes(state["cfs"]) if code == devicecfg.CMD_SENSOR else MYTHERMO2.get(code)
			if answer is not None:
				self.handler(None, bytearray([code]) + answer)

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
		state["cfs"] = bytearray(stored)
	d.humOffsetEdit.value = humidity
	MESSAGES.clear()
	ANSWERS[:] = [2]
	d.onWrite(None)
	if d._busy:
		assert done.wait(10)
		d._onResult(d._token, got[0])
	return d, state


def test_the_humidity_offset_is_backed_up_written_and_read_back(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path)
	assert state["writes"] == [bytes.fromhex("25 5C 44 00 00 10 27 00 00 6C EE 70 FE")]
	assert d.statusEdit.value.startswith("Humidity offset written and checked: -4.00")
	assert dict(d.info)["humOffset"] == -400 and UI[-1].endswith("-4.00") and d.humOffsetEdit.value == -4.0
	backup = (tmp_path / "config-backups.txt").read_text(encoding="utf-8")
	assert "before 0x25: 5C 44 00 00 10 27 00 00 6C EE 48 FE" in backup and "before 0x55: 59 07 B0" in backup


def test_a_sensor_that_ignores_the_write_is_reported(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, ignore=True)
	assert d.statusEdit.value.startswith("The write did not work") and d.humOffsetEdit.value == -4.4


def test_nothing_is_written_when_the_sensor_changed_since_it_was_read(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, stored=BEDROOM[devicecfg.CMD_SENSOR])
	assert state["writes"] == [] and "changed since" in d.statusEdit.value and UI[-1] == "Writing failed"
	assert not (tmp_path / "config-backups.txt").exists()


def test_nothing_is_written_when_the_backup_cannot_be_saved(monkeypatch, tmp_path):
	(tmp_path / "file").write_text("x")
	d, state = writeSensor(monkeypatch, tmp_path / "file")
	assert state["writes"] == [] and "could not be saved" in d.statusEdit.value


def test_a_connection_that_drops_while_writing_leaves_the_form_off(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, drop=True)
	assert "may or may not" in d.statusEdit.value and d._snapshot is None and d.advertisingEdit.enabled is False


def test_without_a_changed_humidity_offset_nothing_is_started(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, humidity=-4.4)
	assert state["writes"] == [] and "was not changed" in MESSAGES[-1][0] and not d._busy


def test_the_windows_can_be_built(monkeypatch):
@@@ END

@@@ PATCH 34/34 | tests/test_advanced.py | Imports of the tests
@@@ OLD
import json
import math
@@@ NEW
import json
import math
import sys
import threading
@@@ END
