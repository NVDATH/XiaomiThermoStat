# Mithermo patch 06: confirmation before removing a sensor, first item focus, calculation fixes

Apply the set once, in Notepad++, with the files below open. NEW FILES are separate attachments.

@@@ PATCH 1/30 | addon/globalPlugins/mithermo/stats.py | stats: the usual spacing falls back to the one of the sensor when the period has few readings
@@@ OLD
def spacingOf(samples: Sequence[Sample]) -> float:
	"""The usual time between two readings (median of the differences)."""
	diffs = [b.when - a.when for a, b in zip(samples, samples[1:]) if b.when > a.when]
	return statistics.median(diffs) if diffs else DEFAULT_SPACING
@@@ NEW
_MIN_DIFFS = 10  # fewer differences than this do not tell the usual spacing


def spacingOf(samples: Sequence[Sample], fallback: float = DEFAULT_SPACING) -> float:
	"""The usual time between two readings (median of the differences).

	With only a few readings, for example in a period in which the sensor was nearly always out of range, the
	spacing is not guessed from them: the fallback (the usual spacing of the whole sensor) is used."""
	diffs = [b.when - a.when for a, b in zip(samples, samples[1:]) if b.when > a.when]
	return statistics.median(diffs) if len(diffs) >= _MIN_DIFFS else fallback
@@@ END

@@@ PATCH 2/30 | addon/globalPlugins/mithermo/stats.py | stats: battery estimate starts where the level was last at its highest
@@@ OLD
	points = points[segment:]
	span = points[-1][0] - points[0][0]
	levels = [p for t, p in points]
@@@ NEW
	points = points[segment:]
	# The percent often stays at 100 for months: the line starts where it was last at the highest level, or the
	# long plateau would make the battery look much better than it is.
	peak = max(p for t, p in points)
	points = points[max(index for index, (t, p) in enumerate(points) if p == peak):]
	span = points[-1][0] - points[0][0]
	levels = [p for t, p in points]
@@@ END

@@@ PATCH 3/30 | addon/globalPlugins/mithermo/stats.py | stats: summarize takes the usual spacing of the sensor
@@@ OLD
	previous: Sequence[Sample] = (),
	batterySamples: Optional[Sequence[Sample]] = None,
) -> Summary:
@@@ NEW
	previous: Sequence[Sample] = (),
	batterySamples: Optional[Sequence[Sample]] = None,
	fallbackSpacing: float = DEFAULT_SPACING,
) -> Summary:
@@@ END

@@@ PATCH 4/30 | addon/globalPlugins/mithermo/stats.py | stats: spacing of the sensor in summarize
@@@ OLD
	spacing = spacingOf(samples)
	weights = weightsOf(samples, spacing)
	cap = spacing * GAP_FACTOR
@@@ NEW
	spacing = spacingOf(samples, fallbackSpacing)
	weights = weightsOf(samples, spacing)
	cap = spacing * GAP_FACTOR
@@@ END

@@@ PATCH 5/30 | addon/globalPlugins/mithermo/stats.py | stats: the daily range counts only the days that are nearly complete
@@@ OLD
	ranges = [hi - lo for lo, hi, count in byDay.values() if count >= 2]
@@@ NEW
	# The first and the last day of a period are usually partial: their range would be too small.
	ranges = [hi - lo for lo, hi, count in byDay.values() if count >= 0.5 * DAY / spacing]
@@@ END

@@@ PATCH 6/30 | addon/globalPlugins/mithermo/stats.py | stats: periodRows takes the usual spacing of the sensor
@@@ OLD
	samples: Sequence[Sample], mode: str, start: float, end: float, firstEver: Optional[float] = None
) -> List[PeriodRow]:
@@@ NEW
	samples: Sequence[Sample],
	mode: str,
	start: float,
	end: float,
	firstEver: Optional[float] = None,
	fallbackSpacing: float = DEFAULT_SPACING,
) -> List[PeriodRow]:
@@@ END

@@@ PATCH 7/30 | addon/globalPlugins/mithermo/stats.py | stats: spacing of the sensor in periodRows
@@@ OLD
	weights = weightsOf(samples, spacingOf(samples))
	buckets: Dict[object, list] = {}
@@@ NEW
	weights = weightsOf(samples, spacingOf(samples, fallbackSpacing))
	buckets: Dict[object, list] = {}
@@@ END

@@@ PATCH 8/30 | addon/globalPlugins/mithermo/stats.py | stats: compute passes the spacing of each sensor (summary)
@@@ OLD
			full[:bisect_left(full, end, key=_when)],
		)
@@@ NEW
			full[:bisect_left(full, end, key=_when)],
			spacingOf(full),
		)
@@@ END

@@@ PATCH 9/30 | addon/globalPlugins/mithermo/stats.py | stats: compute keeps the spacing of each sensor
@@@ OLD
		perDevice.append((address, name, inRange, full[0].when if full else None))
@@@ NEW
		perDevice.append((address, name, inRange, full[0].when if full else None, spacingOf(full)))
@@@ END

@@@ PATCH 10/30 | addon/globalPlugins/mithermo/stats.py | stats: compute passes the spacing of each sensor (periods)
@@@ OLD
		for address, name, inRange, first in perDevice:
			for row in periodRows(inRange, view, start, end, first):
@@@ NEW
		for address, name, inRange, first, spacing in perDevice:
			for row in periodRows(inRange, view, start, end, first, spacing):
@@@ END

@@@ PATCH 11/30 | addon/globalPlugins/mithermo/exporter.py | exporter: note about lowest and highest
@@@ OLD
			_("The trend compares the average temperature with the period of the same length right before it."),
@@@ NEW
			_("The trend compares the average temperature with the period of the same length right before it."),
			# Translators: Note at the end of an export of the summary.
			_(
				"Lowest and highest are those of the stored readings, so a short peak between two readings is not seen."
			),
@@@ END

@@@ PATCH 12/30 | addon/globalPlugins/mithermo/exporter.py | exporter: note about the daily range
@@@ OLD
"(Magnus formula). The daily range is the average of highest minus lowest temperature of each day."
@@@ NEW
"(Magnus formula). The daily range is the average of highest minus lowest temperature of each day, "
				"leaving out days with fewer than half of their readings (usually the first and the last day)."
@@@ END

@@@ PATCH 13/30 | addon/globalPlugins/mithermo/exporter.py | exporter: note about the battery estimate
@@@ OLD
				"replacement (a rise of {rise} points or more). It needs at least {days} days and a fall of {points} "
				"points, so it is empty for a long time after a new battery. The percent is a coarse value that "
				"the sensor calculates from the voltage."
@@@ NEW
				"replacement (a rise of {rise} points or more), starting where the level was last at its highest "
				"because the percent often stays at 100 for months. It needs at least {days} days and a fall of "
				"{points} points, so it is empty for a long time after a new battery. The percent is a coarse value "
				"that the sensor calculates from the voltage."
@@@ END

@@@ PATCH 14/30 | addon/globalPlugins/mithermo/store.py | store: a lock for writing the file
@@@ OLD
		self._lock = threading.Lock()
		self._samples: List[Sample] = []
@@@ NEW
		self._lock = threading.Lock()
		# Appending a row and rewriting the file (deleting the readings of a sensor) never happen together.
		self._fileLock = threading.Lock()
		self._samples: List[Sample] = []
@@@ END

@@@ PATCH 15/30 | addon/globalPlugins/mithermo/store.py | store: append under the lock
@@@ OLD
	def append(self, record: Record) -> None:
		folder = os.path.dirname(self._path)
@@@ NEW
	def append(self, record: Record) -> None:
		with self._fileLock:
			self._append(record)

	def _append(self, record: Record) -> None:
		folder = os.path.dirname(self._path)
@@@ END

@@@ PATCH 16/30 | addon/globalPlugins/mithermo/store.py | store: delete the readings of a sensor
@@@ OLD
	def last(self, device: Optional[str] = None) -> Optional[Record]:
@@@ NEW
	def deleteDevice(self, device: str) -> int:
		"""Deletes every row of a sensor from the file. Returns how many rows were deleted."""
		wanted = device.upper()
		with self._fileLock:
			try:
				with open(self._path, "rb") as f:
					text = f.read().decode("utf-8", errors="replace")
			except OSError:
				return 0
			lines = text.split("\n")
			kept = [line for line in lines if len(line.split(",", 2)) < 3 or line.split(",", 2)[1].upper() != wanted]
			removed = len(lines) - len(kept)
			if not removed:
				return 0
			temporary = self._path + ".tmp"
			with open(temporary, "w", encoding="utf-8", newline="") as f:
				f.write("\n".join(kept))
			os.replace(temporary, self._path)
			with self._lock:
				self._samples, self._offset = [], 0  # read again from the new file
			return removed

	def last(self, device: Optional[str] = None) -> Optional[Record]:
@@@ END

@@@ PATCH 17/30 | addon/globalPlugins/mithermo/__init__.py | plugin: no new sensor is chosen after the user removed every sensor
@@@ OLD
			if not followed:
				# Nothing is followed yet: the first sensor heard becomes the first one of the list.
				self._devices = (Device(address, "", name or ""),)
@@@ NEW
			if not followed:
				if os.path.exists(self._devicesPath):
					return  # the list was saved: the user removed every sensor on purpose
				# Nothing is followed yet: the first sensor heard becomes the first one of the list.
				self._devices = (Device(address, "", name or ""),)
@@@ END

@@@ PATCH 18/30 | addon/globalPlugins/mithermo/__init__.py | plugin: readings of a sensor can be checked and deleted
@@@ OLD
	def reloadSettings(self) -> None:
@@@ NEW
	def hasReadings(self, address: str) -> bool:
		"""Whether the stored readings hold a reading of the sensor."""
		try:
			return self._store.last(address) is not None
		except Exception:
			log.error("Mithermo: could not read the stored readings", exc_info=True)
			return False

	def deleteReadings(self, address: str) -> int:
		"""Deletes the stored readings of a sensor that is not followed any more. Returns the number of rows."""
		address = address.upper()
		if any(device.address == address for device in self._devices):
			return 0
		try:
			return self._store.deleteDevice(address)
		except Exception:
			log.error("Mithermo: could not delete the stored readings", exc_info=True)
			return 0

	def reloadSettings(self) -> None:
@@@ END

@@@ PATCH 19/30 | addon/globalPlugins/mithermo/settings.py | settings: no key hints in the label of the list of sensors
@@@ OLD
		# Translators: Label of the list of followed sensors in the Mithermo settings. The keys rename, remove
		# and move the selected sensor in the list.
		self.deviceList = sHelper.addLabeledControl(
			_("S&ensors (F2 renames, Delete removes, Ctrl+Up and Ctrl+Down change the order):"),
@@@ NEW
		# Translators: Label of the list of followed sensors in the Mithermo settings.
		self.deviceList = sHelper.addLabeledControl(
			_("S&ensors:"),
@@@ END

@@@ PATCH 20/30 | addon/globalPlugins/mithermo/settings.py | settings: the list of sensors starts with its first sensor selected
@@@ OLD
		for index in range(len(self._pending)):
			self.deviceList.InsertItem(index, "")
			self._setRow(index)
		bHelper = sHelper.addItem(
@@@ NEW
		for index in range(len(self._pending)):
			self.deviceList.InsertItem(index, "")
			self._setRow(index)
		if self._pending:
			self.deviceList.SetItemState(0, _SELECTED, _SELECTED)  # else the list has no current item
		bHelper = sHelper.addItem(
@@@ END

@@@ PATCH 21/30 | addon/globalPlugins/mithermo/settings.py | settings: readings to delete when the settings are saved
@@@ OLD
		self._pending = list(plugin.devices) if plugin is not None else []
@@@ NEW
		self._pending = list(plugin.devices) if plugin is not None else []
		# Sensors whose stored readings are deleted when OK or Apply is pressed.
		self._purge = set()
@@@ END

@@@ PATCH 22/30 | addon/globalPlugins/mithermo/settings.py | settings: adding a sensor again keeps its readings
@@@ OLD
		self._pending.append(Device(address, "", bleName))
@@@ NEW
		self._pending.append(Device(address, "", bleName))
		self._purge.discard(address)
@@@ END

@@@ PATCH 23/30 | addon/globalPlugins/mithermo/settings.py | settings: questions before a sensor is removed
@@@ OLD
	def _removeSelected(self) -> None:
		index = self.deviceList.GetFirstSelected()
		if index >= 0:
			self._removeDevice(index)
@@@ NEW
	def _removeSelected(self) -> None:
		from . import deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		name = deviceLabel(device, index)
		answer = gui.messageBox(
			# Translators: Question before a sensor is removed from the list of followed sensors. {name} is its name.
			_("Remove the sensor {name} from the list?").format(name=name),
			# Translators: Title of the questions before a sensor is removed from the list.
			_("Remove sensor"),
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		)
		if answer != wx.YES:
			return
		plugin = _plugin
		if plugin is not None and plugin.hasReadings(device.address):
			answer = gui.messageBox(
				# Translators: Second question before a sensor is removed. {name} is its name.
				_(
					"Also delete all the readings that are stored for {name}? This cannot be undone. "
					"They are deleted when you press OK or Apply, and kept if you cancel."
				).format(name=name),
				# Translators: Title of the second question before a sensor is removed.
				_("Delete stored readings"),
				wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
				self,
			)
			if answer == wx.YES:
				self._purge.add(device.address)
		self._removeDevice(index)
@@@ END

@@@ PATCH 24/30 | addon/globalPlugins/mithermo/settings.py | settings: the readings are deleted when the settings are saved
@@@ OLD
		plugin.reloadSettings()
		if self._pending != plugin.devices:
			plugin.setDevices(self._pending)
@@@ NEW
		plugin.reloadSettings()
		if self._pending != plugin.devices:
			plugin.setDevices(self._pending)
		for address in sorted(self._purge):
			if all(device.address != address for device in self._pending):
				plugin.deleteReadings(address)
		self._purge.clear()
@@@ END

@@@ PATCH 25/30 | tests/stubs.py | tests: answers of message boxes
@@@ OLD
CLIP, OPENED, REPEAT, MESSAGES = [], [], [0], []
@@@ NEW
CLIP, OPENED, REPEAT, MESSAGES, ANSWERS = [], [], [0], [], []
@@@ END

@@@ PATCH 26/30 | tests/stubs.py | tests: message boxes answer from a list (No when the list is empty)
@@@ OLD
		messageBox=lambda *a, **k: MESSAGES.append(a))
@@@ NEW
		messageBox=lambda *a, **k: MESSAGES.append(a) or (ANSWERS.pop(0) if ANSWERS else 8))
@@@ END

@@@ PATCH 27/30 | tests/stubs.py | tests: wx constants of the questions
@@@ OLD
		WXK_DELETE=127, __getattr__=lambda name: 0)
@@@ NEW
		WXK_DELETE=127, YES=2, NO=8, YES_NO=10, NO_DEFAULT=16, ICON_QUESTION=1024, ICON_WARNING=256,
		__getattr__=lambda name: 0)
@@@ END

@@@ PATCH 28/30 | tests/test_settings.py | tests: imports of the answers
@@@ OLD
from stubs import CONF, CONF_DEFAULTS, OPENED, UI  # noqa: E402
@@@ NEW
from stubs import ANSWERS, CONF, CONF_DEFAULTS, MESSAGES, OPENED, UI  # noqa: E402
@@@ END

@@@ PATCH 29/30 | tests/test_settings.py | tests: the panel has the set of readings to delete
@@@ OLD
	panel._pending = list(plugin.devices)
@@@ NEW
	panel._pending = list(plugin.devices)
	panel._purge = set()
@@@ END

@@@ PATCH 30/30 | tests/test_settings.py | tests: Delete asks before it removes
@@@ OLD
	panel.onDeviceKey(evt(127))  # Delete removes the selected sensor
	assert [d.address for d in panel._pending] == [A1]
	assert panel.deviceList.rows[0][2] == A1
@@@ NEW
	ANSWERS[:] = [8]
	panel.onDeviceKey(evt(127))  # Delete asks first: No keeps the sensor
	assert [d.address for d in panel._pending] == [A2, A1]
	ANSWERS[:] = [2]
	panel.onDeviceKey(evt(127))  # Yes removes the selected sensor
	assert [d.address for d in panel._pending] == [A1]
	assert panel.deviceList.rows[0][2] == A1
@@@ END
