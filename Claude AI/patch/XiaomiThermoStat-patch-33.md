# XiaomiThermoStat patch 33: reset to firmware defaults, import after a break in reception

Files to open: devicecfg.py, deviceclient.py, advdialog.py, sensorsdialog.py, __init__.py, test_advanced.py, test_importer.py

@@@ PATCH 1/19 | addon/globalPlugins/XiaomiThermoStat/devicecfg.py | Reset commands
@@@ OLD
CMD_TADJUST = 0x24
@@@ NEW
CMD_CFG_DEFAULT = 0x56  # sets the device configuration to the defaults of the firmware and saves it
CMD_SENSOR_DEFAULT = 0x26  # sets the sensor settings to the defaults, in RAM only: 0x25 saves them afterwards
# The command that reads back what a command wrote (these two are not read with their own number).
ANSWER = {CMD_CFG_DEFAULT: 0x55}  # the answer of 0x56 is the configuration, as for a write of 0x55
READ_BACK = {CMD_CFG_DEFAULT: 0x55, CMD_SENSOR_DEFAULT: 0x25}
CMD_TADJUST = 0x24
@@@ END

@@@ PATCH 2/19 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Reset commands in the client
@@@ OLD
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
@@@ NEW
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
@@@ END

@@@ PATCH 3/19 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Initial value
@@@ OLD
		self._name = name
@@@ NEW
		self._name = name
		self._wanted = None
@@@ END

@@@ PATCH 4/19 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Reset button
@@@ OLD
self.resetButton.Bind(wx.EVT_BUTTON, self.onUnavailable)
@@@ NEW
self.resetButton.Bind(wx.EVT_BUTTON, self.onReset)
@@@ END

@@@ PATCH 5/19 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Codes that are read back
@@@ OLD
		codes = [command[0] for command in result.written]
@@@ NEW
		codes = [devicecfg.READ_BACK.get(command[0], command[0]) for command in result.written]
@@@ END

@@@ PATCH 6/19 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Result of a reset
@@@ OLD
		if codes:
			wrong = advanced.changeLines(snapshot, self._wanted)
			if wrong:
@@@ NEW
		if codes:
			wrong = advanced.changeLines(snapshot, self._wanted) if self._wanted is not None else []
			if self._wanted is None:
				# Translators: Shown after the sensor was reset to the defaults of the firmware.
				spoken = _("Reset done. The sensor now holds these values:")
				lines[0:0] = [spoken, ""]
			elif wrong:
@@@ END

@@@ PATCH 7/19 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Reset instead of the message
@@@ OLD
	def onUnavailable(self, evt):
		gui.messageBox(
			# Translators: Message when a button that writes to the sensor is used: it does not work yet.
			_(
				"Resetting the sensor does not work yet in this version. Use the web page of the firmware."
			),
			# Translators: Title of a message in the advanced settings of a sensor.
			_("Not available yet"),
			wx.OK | wx.ICON_INFORMATION,
			self,
		)

@@@ NEW
	def onReset(self, evt):
		if self._snapshot is None:
			return
		# Translators: Title of the messages about resetting a sensor.
		title = _("Reset to firmware defaults")
		if not self._snapshot.writable or self._plugin is None:
			# Translators: Why nothing can be written to a sensor.
			text = _("This sensor cannot be written: its firmware or its settings are not those that were checked.")
			gui.messageBox(text, title, wx.OK | wx.ICON_INFORMATION, self)
			return
		# Translators: Question before a sensor is reset. {name} is the sensor.
		text = _(
			"Reset {name} to the defaults of its firmware? The device configuration (intervals, memory recording, "
			"transmit power, screen and the other options) and the offsets of the temperature and the humidity go back "
			"to their defaults. Its name, its clock, the clock correction and the records of its memory stay. The old "
			"settings are saved to a file first."
		).format(name=self._name)
		if gui.messageBox(text, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING, self) != wx.YES:
			return
		self._wanted = None
		commands = [bytes([devicecfg.CMD_CFG_DEFAULT]), bytes([devicecfg.CMD_SENSOR_DEFAULT])]
		path = os.path.join(self._plugin.store.folder, _BACKUP_FILE)
		address, name = self._address, self._name

		def plan(replies):
			"""Runs in the thread of the connection: no window may be touched here."""
			try:
				advanced.appendBackup(path, address, name, replies, commands)
			except OSError as e:
				# Translators: Why a value was not written to a sensor. {detail} is the technical reason.
				raise devicecfg.WriteRefused(
					_("Nothing was written: the old settings could not be saved ({detail}).").format(detail=e))
			return commands

		self.statusEdit.SetFocus()
		self._start(write=plan)

@@@ END

@@@ PATCH 8/19 | addon/globalPlugins/XiaomiThermoStat/sensorsdialog.py | Label
@@@ OLD
_("&Fill gaps from its memory when NVDA starts")
@@@ NEW
_("&Fill gaps from its memory at start and after a break")
@@@ END

@@@ PATCH 9/19 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Constants
@@@ OLD
_TICK_SECONDS = 30.0
@@@ NEW
_TICK_SECONDS = 30.0
# A sensor heard again after this long (or twice its storage interval) has a gap: its memory is imported, at most once
# in the cooldown.
_RESUME_SECONDS = 600.0
_IMPORT_COOLDOWN = 1800.0
@@@ END

@@@ PATCH 10/19 | addon/globalPlugins/XiaomiThermoStat/__init__.py | State
@@@ OLD
		self._importThread: Optional[threading.Thread] = None
@@@ NEW
		self._importThread: Optional[threading.Thread] = None
		self._importLock = threading.Lock()
		self._importPending: Dict[str, Tuple[Device, bool]] = {}
		self._importRunning = False
		self._heardAt: Dict[str, float] = {}
		self._importedAt: Dict[str, float] = {}
@@@ END

@@@ PATCH 11/19 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Look for a gap
@@@ OLD
			if device is not None:
				self._checkAlerts(device, reading, now)
		except Exception:
@@@ NEW
			if device is not None:
				self._checkAlerts(device, reading, now)
				if device.importMemory:
					self._checkResume(device, interval)
		except Exception:
@@@ END

@@@ PATCH 12/19 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Queue of imports
@@@ OLD
	def importMemory(self, items: List[Device], manual: bool = False) -> None:
		"""Fills gaps of these sensors from their memory, in a thread. manual: the user asked for it now, so every
		outcome is spoken; otherwise only what is worth knowing."""
		if self._importThread is not None and self._importThread.is_alive():
			# Translators: Spoken when an import from the memory of the sensors is asked for while one runs.
			ui.message(_("An import is still running"))
			return
		sensors = [(device, device.interval or self._storeInterval) for device in items]

		def report(device, status, count):
			queueHandler.queueFunction(queueHandler.eventQueue, self._reportImport, device, status, count, manual)

		self._importThread = threading.Thread(
			target=self._import, args=(sensors, report, manual), name="XiaomiThermoStatImport", daemon=True
		)
		self._importThread.start()

@@@ NEW
	def _checkResume(self, device: Device, interval: float) -> None:
		"""Scanner thread: a sensor heard again after a long silence (the computer slept, or it was out of range) has a
		gap that its memory can fill."""
		now = time.time()
		before = self._heardAt.get(device.address)
		self._heardAt[device.address] = now
		if before is None or now - before < max(_RESUME_SECONDS, 2 * interval):
			return
		if now - self._importedAt.get(device.address, 0.0) < _IMPORT_COOLDOWN:
			return
		self._importedAt[device.address] = now
		queueHandler.queueFunction(queueHandler.eventQueue, self.importMemory, [device])

	def importMemory(self, items: List[Device], manual: bool = False) -> None:
		"""Fills gaps of these sensors from their memory, one after the other in a thread. manual: the user asked for
		it now, so every outcome is spoken and a beep sounds meanwhile; otherwise only what is worth knowing."""
		with self._importLock:
			for device in items:
				before = self._importPending.get(device.address)
				self._importPending[device.address] = (device, manual or (before is not None and before[1]))
			if self._importRunning:
				return  # the thread takes them when it is done with the one it has
			self._importRunning = True
		self._importThread = threading.Thread(target=self._importLoop, name="XiaomiThermoStatImport", daemon=True)
		self._importThread.start()

	def _importLoop(self) -> None:
		while True:
			with self._importLock:
				if not self._importPending or self._importCancel.is_set():
					self._importPending.clear()
					self._importRunning = False
					return
				address = next(iter(self._importPending))
				device, manual = self._importPending.pop(address)

			def report(device, status, count, manual=manual):
				queueHandler.queueFunction(queueHandler.eventQueue, self._reportImport, device, status, count, manual)

			self._import([(device, device.interval or self._storeInterval)], report, manual)

@@@ END

@@@ PATCH 13/19 | tests/test_advanced.py | Test of the removed message
@@@ OLD
	MESSAGES.clear()
	d.onUnavailable(None)
	assert "does not work yet" in MESSAGES[-1][0]

@@@ NEW

@@@ END

@@@ PATCH 14/19 | tests/test_advanced.py | Reset in the helper
@@@ OLD
def writeSensor(monkeypatch, tmp_path, stored=None, ignore=False, drop=False, change=None, clock=False):
@@@ NEW
def writeSensor(monkeypatch, tmp_path, stored=None, ignore=False, drop=False, change=None, clock=False, reset=False):
@@@ END

@@@ PATCH 15/19 | tests/test_advanced.py | Reset in the fake sensor
@@@ OLD
			code = data[0]
			value = state["values"].get(code)
			if len(data) > 1:
@@@ NEW
			code = data[0]
			state.setdefault("sent", []).append(bytes(data))
			if code == devicecfg.CMD_CFG_DEFAULT:
				state["values"][0x55][:] = BEDROOM[devicecfg.CMD_CONFIG]
				self.handler(None, bytearray([0x55]) + state["values"][0x55])
				return
			if code == devicecfg.CMD_SENSOR_DEFAULT:
				state["values"][0x25][:12] = BEDROOM[devicecfg.CMD_SENSOR][:12]
				self.handler(None, bytearray([0x26]) + state["values"][0x25])
				return
			value = state["values"].get(code)
			if len(data) > 1:
@@@ END

@@@ PATCH 16/19 | tests/test_advanced.py | Call it
@@@ OLD
	(d.onSetClock if clock else d.onWrite)(None)
@@@ NEW
	(d.onSetClock if clock else d.onReset if reset else d.onWrite)(None)
@@@ END

@@@ PATCH 17/19 | tests/test_advanced.py | Test of the reset
@@@ OLD
def test_the_windows_can_be_built(
@@@ NEW
def test_a_reset_gives_the_defaults_and_saves_them_to_the_sensor(monkeypatch, tmp_path):
	d, state = writeSensor(monkeypatch, tmp_path, reset=True)
	assert [s[0] for s in state["sent"] if s[0] in (0x56, 0x26)] == [0x56, 0x26]
	assert [w for w in state["writes"]] == [bytes([0x25]) + BEDROOM[devicecfg.CMD_SENSOR][:12]]  # saved, not only in RAM
	assert d.statusEdit.value.startswith("Reset done") and d.humOffsetEdit.value == 0.0 and d.screenOffCheck.value is False
	assert "before 0x55: 59 07 B0" in (tmp_path / "config-backups.txt").read_text(encoding="utf-8")


def test_the_windows_can_be_built(
@@@ END

@@@ PATCH 18/19 | tests/test_importer.py | Imports
@@@ OLD
from test_devicecfg import README_CFG, record
@@@ NEW
from test_devicecfg import README_CFG, record
from test_plugin_smoke import SD, plugin  # noqa: F401

import XiaomiThermoStat
@@@ END

@@@ PATCH 19/19 | tests/test_importer.py | Tests of the import after a break
@@@ OLD
def test_the_choice_of_a_sensor_is_saved(tmp_path):
@@@ NEW
def test_a_sensor_heard_again_after_a_long_silence_has_its_memory_imported(plugin, monkeypatch):
	asked = []
	plugin.setDevices([Device(A1, "Kitchen", importMemory=True)])
	plugin.importMemory = lambda items, manual=False: asked.append(items[0].address)
	clock = [1e9]
	monkeypatch.setattr(XiaomiThermoStat.time, "time", lambda: clock[0])
	for step, expected in ((0, 0), (60, 0), (1300, 1), (1300, 1), (2000, 2)):
		clock[0] += step
		plugin._onAdvertisement(A1, SD, -60)
		assert len(asked) == expected  # not at the start, not after a short pause, and not twice in the cooldown


def test_imports_come_one_after_the_other_and_a_manual_one_stays_manual(plugin, monkeypatch):
	done = []
	plugin._import = lambda sensors, report, manual=False: done.append((sensors[0][0].address, manual))
	one, two = Device(A1, importMemory=True), Device("AA:BB:CC:DD:EE:02", importMemory=True)
	plugin._importRunning = True  # one is running: the others wait
	plugin.importMemory([one])
	plugin.importMemory([one, two], manual=True)
	plugin.importMemory([one])
	plugin._importRunning = False
	plugin._importLoop()
	assert done == [(A1, True), ("AA:BB:CC:DD:EE:02", True)] and not plugin._importRunning


def test_the_choice_of_a_sensor_is_saved(tmp_path):
@@@ END
