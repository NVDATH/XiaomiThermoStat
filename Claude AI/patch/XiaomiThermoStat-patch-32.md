# XiaomiThermoStat patch 32: clock correction, import retry, progress beeps

Files to open: devicecfg.py, advanced.py, advdialog.py, deviceclient.py, importer.py, __init__.py, test_devicecfg.py, test_advanced.py

@@@ PATCH 1/33 | addon/globalPlugins/XiaomiThermoStat/devicecfg.py | Clock correction command
@@@ OLD
CMD_TIME = 0x23
@@@ NEW
CMD_TIME = 0x23
CMD_TADJUST = 0x24  # the correction of the speed of the clock
TICKS_PER_SECOND = 16000000  # ticks of the timer that make a second of the clock, without correction
@@@ END

@@@ PATCH 2/33 | addon/globalPlugins/XiaomiThermoStat/devicecfg.py | Read it
@@@ OLD
READ_COMMANDS = (CMD_CONFIG, CMD_SENSOR, CMD_TIME, CMD_NAME)
@@@ NEW
READ_COMMANDS = (CMD_CONFIG, CMD_SENSOR, CMD_TIME, CMD_NAME, CMD_TADJUST)
@@@ END

@@@ PATCH 3/33 | addon/globalPlugins/XiaomiThermoStat/devicecfg.py | Conversions
@@@ OLD
def _signed(value: int) -> int:
@@@ NEW
def parseClockDelta(payload: bytes) -> Optional[int]:
	"""How many ticks are added to a second of the clock (positive: the clock runs slower), from the answer, which
	holds the ticks of one second."""
	if len(payload) < 4:
		return None
	return int.from_bytes(payload[:4], "little") - TICKS_PER_SECOND


def secondsPerDay(delta: int) -> float:
	"""The correction as seconds that the clock gains in a day (negative: it is slowed down)."""
	return -delta * 86400.0 / TICKS_PER_SECOND


def clockDeltaFor(correction: float) -> int:
	return int(round(-correction * TICKS_PER_SECOND / 86400.0))


def _signed(value: int) -> int:
@@@ END

@@@ PATCH 4/33 | addon/globalPlugins/XiaomiThermoStat/devicecfg.py | Show the correction
@@@ OLD
	lines += timeLines or [_("No answer.")]
@@@ NEW
	lines += timeLines or [_("No answer.")]
	delta = parseClockDelta(replies.get(CMD_TADJUST, b""))
	if delta is not None:
		# Translators: A line of the window that shows the settings of a sensor. {value} is in seconds per day.
		lines.append(_row(_("Clock correction, seconds per day"), "%+.2f" % secondsPerDay(delta), str(delta)))
@@@ END

@@@ PATCH 5/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Snapshot fields
@@@ OLD
	clock: Optional[int]  # the clock of the sensor, if it was set
@@@ NEW
	clock: Optional[int]  # the clock of the sensor, if it was set
	clockSetAt: Optional[int] = None  # when the clock was last set, by the clock of the sensor
	clockDelta: Optional[int] = None  # the correction of its speed, in ticks; None: the sensor did not say
@@@ END

@@@ PATCH 6/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Edited correction
@@@ OLD
	name: str


def snapshotFrom
@@@ NEW
	name: str
	clockCorrection: float = 0.0  # seconds per day


def snapshotFrom
@@@ END

@@@ PATCH 7/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Read the fields
@@@ OLD
		seconds if seconds is not None and seconds >= 946684800 else None,
	)
@@@ NEW
		seconds if seconds is not None and seconds >= 946684800 else None,
		int.from_bytes(clock[4:8], "little") if clock is not None and len(clock) >= 8 else None,
		devicecfg.parseClockDelta(replies.get(devicecfg.CMD_TADJUST, b"")),
	)
@@@ END

@@@ PATCH 8/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Current correction
@@@ OLD
		name=snapshot.name,
	)
@@@ NEW
		name=snapshot.name,
		clockCorrection=0.0 if snapshot.clockDelta is None else _correction(snapshot.clockDelta),
	)
@@@ END

@@@ PATCH 9/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Rounded correction
@@@ OLD
def editsOf(snapshot
@@@ NEW
def _correction(delta: int) -> float:
	return round(devicecfg.secondsPerDay(delta), 2) + 0.0


def editsOf(snapshot
@@@ END

@@@ PATCH 10/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | List the change
@@@ OLD
		add(_("Name"), old.name, edits.name.strip())
@@@ NEW
		add(_("Name"), old.name, edits.name.strip())
	if edits.clockCorrection != old.clockCorrection:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Clock correction, seconds per day"), "%+.2f" % old.clockCorrection, "%+.2f" % edits.clockCorrection)
@@@ END

@@@ PATCH 11/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Preview its bytes
@@@ OLD
	name = nameCommand(snapshot, edits)
	if name is not None:
		# Translators
@@@ NEW
	clock = correctionCommand(snapshot, edits)
	if clock is not None:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal.
		lines.append(_("Clock correction: {data}").format(data=_hex(clock)))
	name = nameCommand(snapshot, edits)
	if name is not None:
		# Translators
@@@ END

@@@ PATCH 12/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Normalize the correction
@@@ OLD
		advertisingMs=round(edits.advertisingMs / ADVERTISING_STEP) * ADVERTISING_STEP, name=name
	)
@@@ NEW
		advertisingMs=round(edits.advertisingMs / ADVERTISING_STEP) * ADVERTISING_STEP, name=name,
		clockCorrection=_correction(devicecfg.clockDeltaFor(edits.clockCorrection)),
	)
@@@ END

@@@ PATCH 13/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Command and suggestion
@@@ OLD
def writeCommands(shown
@@@ NEW
def correctionCommand(snapshot: Snapshot, edits: Edits) -> Optional[bytes]:
	if snapshot.clockDelta is None or edits.clockCorrection == _correction(snapshot.clockDelta):
		return None
	delta = devicecfg.clockDeltaFor(edits.clockCorrection)
	if not -32768 <= delta <= 32767:
		raise ValueError("clock correction out of range: %s" % edits.clockCorrection)
	return bytes([devicecfg.CMD_TADJUST]) + delta.to_bytes(2, "little", signed=True)


# The shortest time since the clock was set from which a correction is suggested: the difference is only known to
# about a second.
MIN_DRIFT_SECONDS = 12 * 3600


def suggestCorrection(snapshot: Snapshot, readAt: float, localOffset: float) -> Optional[float]:
	"""The correction that would have kept the clock right since it was set, or None when that is too recent or not
	known. readAt: the time of this computer when the clock was read."""
	clock, setAt = snapshot.clock, snapshot.clockSetAt
	if snapshot.clockDelta is None or clock is None or setAt is None or setAt < 946684800:
		return None
	elapsed = clock - setAt
	if elapsed < MIN_DRIFT_SECONDS:
		return None
	drift = (clock - readAt - localOffset) * 86400.0 / elapsed
	return round(_correction(snapshot.clockDelta) - drift, 2)


def writeCommands(shown
@@@ END

@@@ PATCH 14/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Write it
@@@ OLD
		commands.append(config)
	name
@@@ NEW
		commands.append(config)
	correction = correctionCommand(shown, edits)
	if correction is not None:
		commands.append(correction)
	name
@@@ END

@@@ PATCH 15/33 | addon/globalPlugins/XiaomiThermoStat/advanced.py | Check it before writing
@@@ OLD
		else:
			same = data.decode
@@@ NEW
		elif code == devicecfg.CMD_TADJUST:
			same = devicecfg.parseClockDelta(data) == shown.clockDelta
		else:
			same = data.decode
@@@ END

@@@ PATCH 16/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Field and button
@@@ OLD
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button that shows what
@@@ NEW
		self.clockCorrectionEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: how many seconds a day are added
			# to its clock (negative: the clock is slowed down).
			_("Cloc&k correction, seconds per day:"), min=-170.0, max=170.0, initial=0.0, inc=0.1,
		)
		self.clockCorrectionEdit.SetDigits(2)
		# Translators: Label of a button that suggests the clock correction from how far the clock went wrong.
		self.suggestClockButton = sHelper.addItem(wx.Button(self, label=_("Suggest the clock correction...")))
		self.suggestClockButton.Bind(wx.EVT_BUTTON, self.onSuggestClock)
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button that shows what
@@@ END

@@@ PATCH 17/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Enable them together
@@@ OLD
			self.nameEdit, self.clockButton,
@@@ NEW
			self.nameEdit, self.clockButton, self.clockCorrectionEdit, self.suggestClockButton,
@@@ END

@@@ PATCH 18/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Off when the sensor has none
@@@ OLD
			control.Enable(flag)

	def _show(
@@@ NEW
			control.Enable(flag)
		if flag and self._snapshot is not None and self._snapshot.clockDelta is None:
			self.clockCorrectionEdit.Enable(False)
			self.suggestClockButton.Enable(False)

	def _show(
@@@ END

@@@ PATCH 19/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Fill the field
@@@ OLD
		self._clockText(snapshot, now)
		self.onCalculated(None)
@@@ NEW
		self._clockText(snapshot, now)
		self.clockCorrectionEdit.SetValue(values.clockCorrection)
		self._readAt = now or time.time()
		self.onCalculated(None)
@@@ END

@@@ PATCH 20/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Keep the new setting moment
@@@ OLD
			self._snapshot = self._snapshot._replace(clock=snapshot.clock)
@@@ NEW
			self._snapshot = self._snapshot._replace(clock=snapshot.clock, clockSetAt=snapshot.clockSetAt)
			self._readAt = now
@@@ END

@@@ PATCH 21/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Read the field
@@@ OLD
			name=self.nameEdit.GetValue(),
		)
@@@ NEW
			name=self.nameEdit.GetValue(),
			clockCorrection=round(float(self.clockCorrectionEdit.GetValue()), 2),
		)
@@@ END

@@@ PATCH 22/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Set the clock with a new correction
@@@ OLD
		self._wanted = wanted
		path
@@@ NEW
		self._wanted = wanted
		setClock = any(command[0] == devicecfg.CMD_TADJUST for command in commands)
		path
@@@ END

@@@ PATCH 23/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Append the time
@@@ OLD
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			return commands
@@@ NEW
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			if setClock:  # the drift is measured from here with the new correction
				now = time.time()
				return commands + [advanced.clockCommand(now, time.localtime().tm_gmtoff or 0)]
			return commands
@@@ END

@@@ PATCH 24/33 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Suggestion
@@@ OLD
	def onUnavailable(self, evt):
@@@ NEW
	def onSuggestClock(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the message that suggests the clock correction.
		title = _("Suggested clock correction")
		new = advanced.suggestCorrection(self._snapshot, self._readAt, time.localtime().tm_gmtoff or 0)
		if new is None:
			# Translators: Message when no clock correction can be suggested yet.
			text = _(
				"Set the clock, wait at least 12 hours (a few days is more exact), read the sensor again, then ask again."
			)
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
		else:
			# Translators: Question of the suggestion of the clock correction. {now} and {new} are seconds per day.
			text = _("Change the clock correction from {now} to {new} seconds per day?").format(
				now="%+.2f" % advanced.editsOf(self._snapshot).clockCorrection, new="%+.2f" % new)
			if gui.messageBox(text, title, wx.YES_NO | wx.ICON_QUESTION, self) == wx.YES:
				self.clockCorrectionEdit.SetValue(new)
		self.clockCorrectionEdit.SetFocus()

	def onUnavailable(self, evt):
@@@ END

@@@ PATCH 25/33 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Ask for the records again when none came
@@@ OLD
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
@@@ NEW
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
@@@ END

@@@ PATCH 26/33 | addon/globalPlugins/XiaomiThermoStat/importer.py | Pause before a second try
@@@ OLD
_BUSY_TRIES = 30
@@@ NEW
_BUSY_TRIES = 30
_RETRY_PAUSE = 3.0
@@@ END

@@@ PATCH 27/33 | addon/globalPlugins/XiaomiThermoStat/importer.py | Second try and log
@@@ OLD
	result = _read(address, device, cancel, log)
	if
@@@ NEW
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
	if
@@@ END

@@@ PATCH 28/33 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Import tones
@@@ OLD
import scriptHandler
@@@ NEW
import scriptHandler
import tones
@@@ END

@@@ PATCH 29/33 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Pass manual
@@@ OLD
target=self._import, args=(sensors, report),
@@@ NEW
target=self._import, args=(sensors, report, manual),
@@@ END

@@@ PATCH 30/33 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Progress beeps and log
@@@ OLD
	def _import(self, sensors, report) -> None:
		try:
			importer.run(self._store, sensors, self.bleDevice, report, self._importCancel, self.diagnostic)
		except Exception:
			log.error("XiaomiThermoStat: could not import from the memory of a sensor", exc_info=True)

@@@ NEW
	def _import(self, sensors, report, manual: bool = False) -> None:
		finished = threading.Event()
		if manual:  # the user is waiting: a beep every second and a half, as when a sensor is read
			threading.Thread(
				target=self._beepUntil, args=(finished,), name="XiaomiThermoStatProgress", daemon=True
			).start()
		try:
			importer.run(
				self._store, sensors, self.bleDevice, report, self._importCancel,
				lambda text: log.info("XiaomiThermoStat: TEMP import: %s" % text),
			)
		except Exception:
			log.error("XiaomiThermoStat: could not import from the memory of a sensor", exc_info=True)
		finally:
			finished.set()

	def _beepUntil(self, finished: threading.Event) -> None:
		while not finished.wait(1.5):
			if self._importCancel.is_set():
				return
			tones.beep(660, 40)

@@@ END

@@@ PATCH 31/33 | tests/test_devicecfg.py | One more read command
@@@ OLD
assert writes == [b"\x55", b"\x25", b"\x25", b"\x23", b"\x01"]
@@@ NEW
assert writes == [b"\x55", b"\x25", b"\x25", b"\x23", b"\x01", b"\x24", b"\x24"]
@@@ END

@@@ PATCH 32/33 | tests/test_advanced.py | New field in the fake window
@@@ OLD
"screenOffCheck", "txChoice", "bt5Check", "nameEdit", "clockEdit",
@@@ NEW
"screenOffCheck", "txChoice", "bt5Check", "nameEdit", "clockEdit", "clockCorrectionEdit",
@@@ END

@@@ PATCH 33/33 | tests/test_advanced.py | Test of the clock correction
@@@ OLD
def test_the_windows_can_be_built(
@@@ NEW
def test_the_clock_correction_is_suggested_and_written_as_ticks():
	sensorNow = 1797671524 + 211060
	replies = dict(MYTHERMO2)
	replies[devicecfg.CMD_TIME] = sensorNow.to_bytes(4, "little") + (1797671524).to_bytes(4, "little")
	replies[devicecfg.CMD_TADJUST] = (16000000).to_bytes(4, "little")
	snapshot = advanced.snapshotFrom(replies)
	new = advanced.suggestCorrection(snapshot, sensorNow - 175, 0)
	assert new == pytest.approx(-71.64, abs=0.05)
	wanted = advanced.normalized(advanced.editsOf(snapshot)._replace(clockCorrection=new))
	[command] = advanced.writeCommands(snapshot, wanted)
	assert command[0] == 0x24 and int.from_bytes(command[1:], "little", signed=True) == pytest.approx(13267, abs=10)
	replies[devicecfg.CMD_TADJUST] = (16000000 + int.from_bytes(command[1:], "little")).to_bytes(4, "little")
	assert advanced.changeLines(advanced.snapshotFrom(replies), wanted) == []
	assert advanced.suggestCorrection(snapshot._replace(clockSetAt=sensorNow - 3600), sensorNow, 0) is None


def test_the_windows_can_be_built(
@@@ END
