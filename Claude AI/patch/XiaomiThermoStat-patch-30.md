# XiaomiThermoStat patch 30: write all changed settings, set the clock

Files to open: deviceclient.py, hwdialog.py, advanced.py, advdialog.py, test_advanced.py

@@@ PATCH 1/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Module text
@@@ OLD
planner: it gets the fresh answers of the same connection and returns the command to send, and the sensor settings
are then read back.
@@@ NEW
planner: it gets the fresh answers of the same connection and returns the commands to send; after each one the same
value is read back.
@@@ END

@@@ PATCH 2/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Import time
@@@ OLD
import threading
@@@ NEW
import threading
import time
@@@ END

@@@ PATCH 3/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Several commands, time of the clock
@@@ OLD
	written: bytes = b""  # the write command that was sent (or whose sending was started)
@@@ NEW
	written: Tuple[bytes, ...] = ()  # the write commands that were sent (or whose sending was started)
	clockAt: float = 0.0  # time.time() when the last answer with the clock of the sensor came
@@@ END

@@@ PATCH 4/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Parameter for the time of the clock
@@@ OLD
	written=None,
):
	"""(the answers
@@@ NEW
	written=None,
	clockAt=None,
):
	"""(the answers
@@@ END

@@@ PATCH 5/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Note when the clock answered
@@@ OLD
			replies[data[0]] = data[1:]
			arrived
@@@ NEW
			replies[data[0]] = data[1:]
			if data[0] == devicecfg.CMD_TIME and clockAt is not None:
				clockAt[:] = [time.time()]
			arrived
@@@ END

@@@ PATCH 6/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Write several commands, read each back
@@@ OLD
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
@@@ NEW
				commands = list(write(dict(replies)))  # raises devicecfg.WriteRefused when nothing may be written
				if cancel is not None and cancel.is_set():
					raise asyncio.CancelledError()

				async def send(data) -> None:
					code = data[0]
					replies.pop(code, None)
					arrived[code].clear()
					await client.write_gatt_char(CHARACTERISTIC, data, response=True)
					try:
						await asyncio.wait_for(arrived[code].wait(), replyTimeout)
					except asyncio.TimeoutError:
						pass

				for command in commands:
					written.append(command)  # before sending: from here on the sensor may have changed
					_say(log, "writing %s" % command.hex(" "))
					await send(command)
					# Read back. The answer to the write itself is thrown away.
					for attempt in range(ATTEMPTS):
						await send(command[:1])
						if command[0] in replies:
							break
@@@ END

@@@ PATCH 7/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Collect the clock time
@@@ OLD
	written = []
	try:
@@@ NEW
	written, clockAt = [], []
	try:
@@@ END

@@@ PATCH 8/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Pass it
@@@ OLD
log, device, records, write, written),
@@@ NEW
log, device, records, write, written, clockAt),
@@@ END

@@@ PATCH 9/26 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Give both in the result
@@@ OLD
result = result._replace(written=written[0])
	onDone
@@@ NEW
result = result._replace(written=tuple(written))
	if clockAt:
		result = result._replace(clockAt=clockAt[0])
	onDone
@@@ END

@@@ PATCH 10/26 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | Initial state
@@@ OLD
self._written = b""
		self._token
@@@ NEW
self._written = ()
		self._token
@@@ END

@@@ PATCH 11/26 | addon/globalPlugins/XiaomiThermoStat/hwdialog.py | State at start
@@@ OLD
		self._written = b""
		self._timer.Start
@@@ NEW
		self._written = ()
		self._timer.Start
@@@ END

@@@ PATCH 12/26 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Commands, checks and clock
@@@ OLD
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


@@@ NEW
def normalized(edits: Edits) -> Edits:
	"""The edited values as the sensor can hold them: the advertising interval in its steps and a name that fits."""
	name = edits.name.strip().encode("utf-8")[:MAX_NAME].decode("utf-8", errors="ignore").strip()
	return edits._replace(
		advertisingMs=round(edits.advertisingMs / ADVERTISING_STEP) * ADVERTISING_STEP, name=name
	)


def writeCommands(shown: Snapshot, edits: Edits) -> List[bytes]:
	"""The commands that write what differs from the shown values. The name comes last: the sensor restarts after
	it. Raises ValueError for a value that is out of range."""
	commands = []
	sensor = sensorCommand(shown, edits)
	if sensor is not None:
		commands.append(sensor)
	config = configCommand(shown, edits)
	if config != configCommand(shown, editsOf(shown)):
		commands.append(config)
	name = nameCommand(shown, edits)
	if name is not None:
		commands.append(name)
	return commands


def checkFresh(shown: Snapshot, commands: List[bytes], replies: Dict[int, bytes]) -> None:
	"""Makes sure that what is going to be overwritten is still what the form showed. replies are the answers just
	read from the sensor. Raises devicecfg.WriteRefused."""
	for command in commands:
		code = command[0]
		data = replies.get(code)
		if data is None:
			# Translators: Why a value was not written to a sensor.
			raise devicecfg.WriteRefused(_("Nothing was written: the sensor did not send its settings. Try again."))
		if code == devicecfg.CMD_SENSOR:
			length = devicecfg.COEFFICIENTS_LENGTH
			same = shown.sensor is not None and data[:length] == shown.sensor.raw[:length]
		elif code == devicecfg.CMD_CONFIG:
			length = devicecfg.CONFIG_LENGTH
			same = data[:length] == shown.config.raw[:length]
		else:
			same = data.decode("utf-8", errors="replace").rstrip("\x00") == shown.name
		if not same:
			# Translators: Why a value was not written to a sensor.
			raise devicecfg.WriteRefused(_(
				"Nothing was written: the settings of the sensor changed since they were read. Read again, then write."
			))


def clockCommand(now: float, localOffset: float) -> bytes:
	"""Sets the clock: the local time counted as if it were UTC, as the web page of the firmware does."""
	return bytes([devicecfg.CMD_TIME]) + int(round(now + localOffset)).to_bytes(4, "little")


def clockDifference(replies: Dict[int, bytes], now: float, localOffset: float) -> Optional[int]:
	"""How many seconds the clock of the sensor is ahead of this computer; None when it is not known or not set."""
	data = replies.get(devicecfg.CMD_TIME)
	if data is None or len(data) < 4:
		return None
	seconds = int.from_bytes(data[:4], "little")
	return int(round(seconds - now - localOffset)) if seconds >= 946684800 else None


@@@ END

@@@ PATCH 13/26 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Backup of several commands
@@@ OLD
def appendBackup(path: str, address: str, name: str, replies: Dict[int, bytes], command: bytes) -> None:
@@@ NEW
def appendBackup(path: str, address: str, name: str, replies: Dict[int, bytes], commands: List[bytes]) -> None:
@@@ END

@@@ PATCH 14/26 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Back up the name too
@@@ OLD
	for code in (devicecfg.CMD_CONFIG, devicecfg.CMD_SENSOR):
@@@ NEW
	for code in (devicecfg.CMD_CONFIG, devicecfg.CMD_SENSOR, devicecfg.CMD_NAME):
@@@ END

@@@ PATCH 15/26 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Log every command
@@@ OLD
	parts.append("write: %s" % _hex(command))
@@@ NEW
	parts.extend("write: %s" % _hex(command) for command in commands)
@@@ END

@@@ PATCH 16/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Module text
@@@ OLD
"Write to the sensor" writes
only the humidity offset so far: the old settings are saved to a file first and the new ones are read back. The other
buttons that would write only show a message.
@@@ NEW
"Write to the sensor" writes what
was changed: the old settings are saved to a file first and the new ones are read back. "Set the clock" sets the clock
of the sensor. The button that resets the sensor does not work yet.
@@@ END

@@@ PATCH 17/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Set clock button
@@@ OLD
self.clockButton.Bind(wx.EVT_BUTTON, self.onUnavailable)
@@@ NEW
self.clockButton.Bind(wx.EVT_BUTTON, self.onSetClock)
@@@ END

@@@ PATCH 18/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Show the result of a write or of setting the clock
@@@ OLD
		snapshot = advanced.snapshotFrom(result.replies)
		matches = advanced.writeMatches(result.written, result.replies) if result.written else None
		if result.written and (matches is None or snapshot is None):
			# Translators: Shown when a value was sent to a sensor but could not be read back.
			text = _("The value was sent but could not be read back. Read again to see what the sensor holds.")
			self._snapshot = None
			self.showError(text)
			return text
		if snapshot is None:
			# Translators: Shown when a sensor answered but did not send its configuration.
			self.showError(_("The sensor did not send its configuration. Read again."))
			return
		self._snapshot = snapshot
		self.info = advanced.makeInfo(snapshot, time.time())
		self._fill(snapshot)
		offset = time.localtime().tm_gmtoff or 0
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

@@@ NEW
		snapshot = advanced.snapshotFrom(result.replies)
		codes = [command[0] for command in result.written]
		if codes and (snapshot is None or any(code not in result.replies for code in codes)):
			# Translators: Shown when a value was sent to a sensor but could not be read back.
			text = _("The value was sent but could not be read back. Read again to see what the sensor holds.")
			self._snapshot = None
			self.showError(text)
			return text
		now = result.clockAt or time.time()
		offset = time.localtime().tm_gmtoff or 0
		if codes == [devicecfg.CMD_TIME]:
			return self._showClockSet(snapshot, result, now, offset)
		if snapshot is None:
			# Translators: Shown when a sensor answered but did not send its configuration.
			self.showError(_("The sensor did not send its configuration. Read again."))
			return
		self._snapshot = snapshot
		self.info = advanced.makeInfo(snapshot, time.time())
		self._fill(snapshot, now)
		lines = devicecfg.describeReplies(result.replies, now, offset, result.others)
		spoken = None
		if codes:
			wrong = advanced.changeLines(snapshot, self._wanted)
			if wrong:
				# Translators: Shown after a write; a list follows. Each line has what the sensor holds, then what was wanted.
				spoken = _("The sensor did not take these values (what it holds, then what was wanted):")
				lines[0:0] = [spoken] + wrong + [""]
			else:
				# Translators: Shown after a write.
				spoken = _("Written and checked")
				lines[0:0] = [spoken, ""]
		self._show("\n".join(lines))
		self._enable(True)
		self._updateSuggestions()
		(self.statusEdit if codes else self.advertisingEdit).SetFocus()
		return spoken

	def _showClockSet(self, snapshot, result, now, offset) -> str:
		"""Only the clock was written: the other fields keep what the person has in them."""
		after = advanced.clockDifference(result.replies, now, offset)
		if snapshot is not None and self._snapshot is not None:
			self._snapshot = self._snapshot._replace(clock=snapshot.clock)
			self._clockText(self._snapshot, now)
		# Translators: A clock of a sensor that was not set.
		before = _("not set") if self._clockBefore is None else "%+d s" % self._clockBefore
		# Translators: Shown after the clock of a sensor was set. {after} and {before} are how far its clock is from
		# this computer now and was before, for example "+0 s".
		spoken = _("Clock set. Difference now {after}, before {before}").format(
			after=_("not set") if after is None else "%+d s" % after, before=before)
		self._show(spoken + "\n\n" + "\n".join(devicecfg.describeReplies(result.replies, now, offset, result.others)))
		self._enable(True)
		self._updateSuggestions()
		self.statusEdit.SetFocus()
		return spoken

@@@ END

@@@ PATCH 19/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Fill with the time of the reading
@@@ OLD
	def _fill(self, snapshot) -> None:
@@@ NEW
	def _fill(self, snapshot, now=None) -> None:
@@@ END

@@@ PATCH 20/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Pass the time
@@@ OLD
		self._clockText(snapshot)
		self.onCalculated(None)
@@@ NEW
		self._clockText(snapshot, now)
		self.onCalculated(None)
@@@ END

@@@ PATCH 21/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Clock text with a given time
@@@ OLD
	def _clockText(self, snapshot) -> None:
@@@ NEW
	def _clockText(self, snapshot, now=None) -> None:
@@@ END

@@@ PATCH 22/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Use the time of the reading
@@@ OLD
seconds = int(round(snapshot.clock - time.time() - (time.localtime().tm_gmtoff or 0)))
@@@ NEW
seconds = int(round(snapshot.clock - (now or time.time()) - (time.localtime().tm_gmtoff or 0)))
@@@ END

@@@ PATCH 23/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Write all changes, set the clock
@@@ OLD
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

@@@ NEW
		if not shown.writable or shown.sensor is None or self._plugin is None:
			# Translators: Why nothing can be written to a sensor.
			text = _("This sensor cannot be written: its firmware or its settings are not those that were checked.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		wanted = advanced.normalized(edits)
		if not wanted.name:
			wanted = wanted._replace(name=shown.name)
		try:
			commands = advanced.writeCommands(shown, wanted)
		except ValueError as e:
			gui.messageBox(str(e), title, wx.OK | wx.ICON_ERROR, self)
			return
		if not commands:
			# Translators: Message when the write button is used and nothing was changed.
			gui.messageBox(_("Nothing was changed."), title, wx.OK | wx.ICON_INFORMATION, self)
			return
		# Translators: Question before a write; {name} is the sensor. The list of changes follows.
		text = _("Write these changes to {name}?").format(name=self._name)
		text += "\n\n" + "\n".join(advanced.changeLines(shown, wanted))
		old = advanced.editsOf(shown)
		if wanted.name != old.name or wanted.bt5phy != old.bt5phy:
			# Translators: Part of the question before a write.
			text += "\n\n" + _("The sensor restarts after this. Check its clock afterwards.")
		if gui.messageBox(text, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self) != wx.YES:
			return
		self._wanted = wanted
		path = os.path.join(self._plugin.store.folder, _BACKUP_FILE)
		address, name = self._address, self._name

		def plan(replies):
			"""Runs in the thread of the connection: no window may be touched here."""
			advanced.checkFresh(shown, commands, replies)
			try:
				advanced.appendBackup(path, address, name, replies, commands)
			except OSError as e:
				# Translators: Why a value was not written to a sensor. {detail} is the technical reason.
				raise devicecfg.WriteRefused(
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			return commands

		self.statusEdit.SetFocus()
		self._start(write=plan)

	def onSetClock(self, evt):
		if self._snapshot is None:
			return
		self._clockBefore = None

		def plan(replies):
			"""Runs in the thread of the connection, so the time is that of the moment of sending."""
			offset = time.localtime().tm_gmtoff or 0
			now = time.time()
			self._clockBefore = advanced.clockDifference(replies, now, offset)
			return [advanced.clockCommand(now, offset)]

		self.statusEdit.SetFocus()
		self._start(write=plan)

@@@ END

@@@ PATCH 24/26 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Reset message
@@@ OLD
				"This does not work yet in this version: only the humidity offset can be written, with "
				"\"Write to the sensor\". Change other settings with the web page of the firmware."
@@@ NEW
				"Resetting the sensor does not work yet in this version. Use the web page of the firmware."
@@@ END

@@@ PATCH 25/26 | tests/test_advanced.py | Tests of writing and of the clock
@@@ OLD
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


@@@ NEW
def writeSensor(monkeypatch, tmp_path, stored=None, ignore=False, drop=False, change=None, clock=False):
	"""A fake sensor that keeps what is written, and a window that has read it."""
	state = {"values": {code: bytearray(value) for code, value in MYTHERMO2.items()}, "writes": []}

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
			value = state["values"].get(code)
			if len(data) > 1:
				state["writes"].append(bytes(data))
				if drop:
					raise OSError("gone")
				if not ignore:
					if code == devicecfg.CMD_NAME:
						value[:] = data[1:]
					else:
						start = 1 if code == devicecfg.CMD_CONFIG else 0
						value[start:start + len(data) - 1] = data[1:]
			if value is not None:
				self.handler(None, bytearray([code]) + value)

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
		state["values"][devicecfg.CMD_SENSOR] = bytearray(stored)
	for name, value in (change or {}).items():
		getattr(d, name).value = value
	MESSAGES.clear()
	ANSWERS[:] = [2]
	(d.onSetClock if clock else d.onWrite)(None)
	if d._busy:
		assert done.wait(10)
		d._onResult(d._token, got[0])
	return d, state


HUM = {"humOffsetEdit": -4.0}


def test_every_kind_of_change_is_backed_up_written_and_read_back(monkeypatch, tmp_path):
	change = {"humOffsetEdit": -4.0, "tempOffsetEdit": 0.25, "factorEdit": 4, "screenOffCheck": False, "nameEdit": "Study"}
	d, state = writeSensor(monkeypatch, tmp_path, change=change)
	assert [w[0] for w in state["writes"]] == [0x25, 0x55, 0x01]
	assert state["writes"][0] == bytes.fromhex("25 5C 44 00 00 10 27 00 00 85 EE 70 FE")
	assert state["writes"][1] == bytes.fromhex("55 07 30 0A 06 51 04 A9 31 C8 0A B4")
	assert state["writes"][2] == b"\x01Study"
	assert d.statusEdit.value.startswith("Written and checked") and UI[-1] == "Written and checked"
	assert d.humOffsetEdit.value == -4.0 and d.nameEdit.value == "Study" and dict(d.info)["factor"] == 4
	backup = (tmp_path / "config-backups.txt").read_text(encoding="utf-8")
	assert "before 0x25: 5C 44" in backup and "before 0x55: 59 07 B0" in backup and "before 0x01" in backup


def test_only_what_changed_is_written_and_an_interval_is_rounded_to_its_steps(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, change={"advertisingEdit": 5010.0})
	assert [w[0] for w in state["writes"]] == [0x55] and state["writes"][0][5] == 80
	assert d.statusEdit.value.startswith("Written and checked") and d.advertisingEdit.value == 5000.0


def test_a_sensor_that_ignores_the_write_is_reported(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, ignore=True, change=HUM)
	assert d.statusEdit.value.startswith("The sensor did not take") and "-4.40 to -4.00" in d.statusEdit.value
	assert d.humOffsetEdit.value == -4.4


def test_nothing_is_written_when_the_sensor_changed_since_it_was_read(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, stored=BEDROOM[devicecfg.CMD_SENSOR], change=HUM)
	assert state["writes"] == [] and "changed since" in d.statusEdit.value and UI[-1] == "Writing failed"
	assert not (tmp_path / "config-backups.txt").exists()


def test_nothing_is_written_when_the_backup_cannot_be_saved(monkeypatch, tmp_path):
	(tmp_path / "file").write_text("x")
	d, state = writeSensor(monkeypatch, tmp_path / "file", change=HUM)
	assert state["writes"] == [] and "could not be saved" in d.statusEdit.value


def test_a_connection_that_drops_while_writing_leaves_the_form_off(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, drop=True, change=HUM)
	assert "may or may not" in d.statusEdit.value and d._snapshot is None and d.advertisingEdit.enabled is False


def test_without_a_change_nothing_is_started(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path)
	assert state["writes"] == [] and "Nothing was changed" in MESSAGES[-1][0] and not d._busy


def test_the_clock_is_set_to_the_local_time_and_the_other_fields_stay(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, change=HUM, clock=True)
	assert [w[0] for w in state["writes"]] == [0x23] and len(state["writes"][0]) == 5
	offset = time.localtime().tm_gmtoff or 0
	assert abs(int.from_bytes(state["writes"][0][1:], "little") - time.time() - offset) < 5
	assert d.statusEdit.value.startswith("Clock set. Difference now +0 s, before ")
	assert d.humOffsetEdit.value == -4.0 and d.clockEdit.value == "+0 s"


@@@ END

@@@ PATCH 26/26 | tests/test_advanced.py | Import time in the tests
@@@ OLD
import sys
import threading
@@@ NEW
import sys
import threading
import time
@@@ END
