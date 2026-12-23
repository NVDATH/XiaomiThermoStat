# Mithermo patch 05: statistics window, export, F2/Delete in the sensor list, menu shortcut keys

Apply the set once, in Notepad++, with the files below open. NEW FILES are separate attachments (create them in the folders shown).

@@@ PATCH 1/24 | addon/globalPlugins/mithermo/store.py | store: imports
@@@ OLD
import csv
import os
from datetime import datetime
from typing import NamedTuple, Optional
@@@ NEW
import csv
import os
import threading
from datetime import datetime
from typing import List, NamedTuple, Optional
@@@ END

@@@ PATCH 2/24 | addon/globalPlugins/mithermo/store.py | store: Sample, a light row for the statistics
@@@ OLD
def _parseLine(line: str) -> Optional[Record]:
@@@ NEW
class Sample(NamedTuple):
	"""A stored reading with the time as epoch seconds: light enough to keep a hundred thousand of them."""

	when: float
	device: str
	temperature: float
	humidity: float
	batteryPct: Optional[int] = None
	batteryMv: Optional[int] = None


def _parseSample(line: str) -> Optional[Sample]:
	parts = line.split(",")
	if len(parts) != len(HEADER) or parts[0] == HEADER[0]:
		return None
	try:
		return Sample(
			datetime.fromisoformat(parts[0]).timestamp(),
			parts[1],
			float(parts[2]),
			float(parts[3]),
			int(parts[4]) if parts[4] else None,
			int(parts[5]) if parts[5] else None,
		)
	except ValueError:
		return None


def _parseLine(line: str) -> Optional[Record]:
@@@ END

@@@ PATCH 3/24 | addon/globalPlugins/mithermo/store.py | store: samples() and hasData()
@@@ OLD
	def __init__(self, path: str):
		self._path = path

	@property
	def path(self) -> str:
		return self._path
@@@ NEW
	def __init__(self, path: str):
		self._path = path
		# The samples read so far, in time order, and how many bytes of the file they came from. The file only
		# grows, so a later call reads just what was added.
		self._lock = threading.Lock()
		self._samples: List[Sample] = []
		self._offset = 0

	@property
	def path(self) -> str:
		return self._path

	def hasData(self) -> bool:
		"""Whether the file holds more than its header line."""
		try:
			return os.path.getsize(self._path) > len(",".join(HEADER)) + 1
		except OSError:
			return False

	def samples(self) -> List[Sample]:
		"""Every stored reading, sorted by time. Meant for a background thread: the first call reads the whole file."""
		with self._lock:
			try:
				size = os.path.getsize(self._path)
			except OSError:
				self._samples, self._offset = [], 0
				return []
			if size < self._offset:
				self._samples, self._offset = [], 0  # the file was replaced by a shorter one
			if size > self._offset:
				with open(self._path, "rb") as f:
					f.seek(self._offset)
					data = f.read(size - self._offset)
				end = data.rfind(b"\n")
				if end >= 0:  # a last line without its line end is still being written
					self._offset += end + 1
					parsed = (_parseSample(line) for line in data[:end + 1].decode("utf-8", errors="replace").splitlines())
					new = [sample for sample in parsed if sample is not None]
					inOrder = all(a.when <= b.when for a, b in zip(new, new[1:]))
					if self._samples and new:
						inOrder = inOrder and self._samples[-1].when <= new[0].when
					self._samples.extend(new)
					if not inOrder:
						self._samples.sort(key=lambda sample: sample.when)
			return list(self._samples)
@@@ END

@@@ PATCH 4/24 | addon/globalPlugins/mithermo/__init__.py | plugin: configuration of the statistics window
@@@ OLD
	"template": "string(default='')",
}
@@@ NEW
	"template": "string(default='')",
	# The statistics window: the period (24h, 7d, 30d, month, year, all), what the second list shows (readings,
	# day, hour, month), the order of the readings, the columns (comma separated ids; empty: the default
	# ones) and the options of the export menu.
	"statsPeriod": "string(default='7d')",
	"statsView": "string(default='readings')",
	"statsNewestFirst": "boolean(default=True)",
	"statsSummaryColumns": "string(default='')",
	"statsReadingColumns": "string(default='')",
	"statsExportDetailed": "boolean(default=True)",
	"statsExportNotes": "boolean(default=True)",
}
@@@ END

@@@ PATCH 5/24 | addon/globalPlugins/mithermo/__init__.py | plugin: store property
@@@ OLD
	@property
	def isScanning(self) -> bool:
		return self._scanner.running
@@@ NEW
	@property
	def isScanning(self) -> bool:
		return self._scanner.running

	@property
	def store(self) -> ReadingStore:
		return self._store
@@@ END

@@@ PATCH 6/24 | addon/globalPlugins/mithermo/__init__.py | plugin: script that opens the statistics window
@@@ OLD
			lines.append(text)
		ui.message("\n".join(lines))
@@@ NEW
			lines.append(text)
		ui.message("\n".join(lines))

	@scriptHandler.script(
		# Translators: Description of a command in the Input Gestures dialog.
		description=_("Opens the statistics window with the stored readings"),
	)
	def script_openStatistics(self, gesture):
		try:
			from . import statswindow
			statswindow.openStatistics(self)
		except Exception:
			log.error("Mithermo: could not open the statistics window", exc_info=True)
@@@ END

@@@ PATCH 7/24 | addon/globalPlugins/mithermo/settings.py | settings: shortcut keys of the template variables
@@@ OLD
_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
@@@ NEW
_SELECTED = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
# The shortcut key of each template variable in the Insert variable menu: a letter of its name.
_VARIABLE_KEYS = {
	"device": "d", "temp": "t", "hum": "h", "when": "w", "time": "i", "date": "a", "battery": "b", "mv": "m",
	"unit": "u",
}
@@@ END

@@@ PATCH 8/24 | addon/globalPlugins/mithermo/settings.py | settings: label and keys of the list of sensors
@@@ OLD
		# Translators: Label of the list of followed sensors in the Mithermo settings. The keys move the
		# selected sensor in the list.
		self.deviceList = sHelper.addLabeledControl(
			_("S&ensors (Ctrl+Up and Ctrl+Down change the order):"),
@@@ NEW
		# Translators: Label of the list of followed sensors in the Mithermo settings. The keys rename, remove
		# and move the selected sensor in the list.
		self.deviceList = sHelper.addLabeledControl(
			_("S&ensors (F2 renames, Delete removes, Ctrl+Up and Ctrl+Down change the order):"),
@@@ END

@@@ PATCH 9/24 | addon/globalPlugins/mithermo/settings.py | settings: context menu of the list of sensors
@@@ OLD
		self.deviceList.Bind(wx.EVT_KEY_DOWN, self.onDeviceKey)
@@@ NEW
		self.deviceList.Bind(wx.EVT_KEY_DOWN, self.onDeviceKey)
		self.deviceList.Bind(wx.EVT_CONTEXT_MENU, self.onDeviceContextMenu)
@@@ END

@@@ PATCH 10/24 | addon/globalPlugins/mithermo/settings.py | settings: button that opens the statistics window
@@@ OLD
		self.unitChoice.Bind(wx.EVT_CHOICE, self.onPreviewChange)
@@@ NEW
		# Translators: Label of a button in the Mithermo settings that opens the statistics window.
		self.statsButton = sHelper.addItem(wx.Button(self, label=_("&Open statistics...")))
		self.statsButton.Bind(wx.EVT_BUTTON, self.onOpenStatistics)
		self.unitChoice.Bind(wx.EVT_CHOICE, self.onPreviewChange)
@@@ END

@@@ PATCH 11/24 | addon/globalPlugins/mithermo/settings.py | settings: keys F2 and Delete in the list of sensors
@@@ OLD
	def onDeviceKey(self, evt):
		if evt.ControlDown() and evt.GetKeyCode() in (wx.WXK_UP, wx.WXK_DOWN):
			index = self.deviceList.GetFirstSelected()
			if index >= 0:
				self._moveDevice(index, -1 if evt.GetKeyCode() == wx.WXK_UP else 1)
			return
		evt.Skip()
@@@ NEW
	def onDeviceKey(self, evt):
		keyCode = evt.GetKeyCode()
		if evt.ControlDown() and keyCode in (wx.WXK_UP, wx.WXK_DOWN):
			self._moveSelected(-1 if keyCode == wx.WXK_UP else 1)
			return
		if keyCode == wx.WXK_F2 and not evt.HasAnyModifiers():
			self._renameSelected()
			return
		if keyCode == wx.WXK_DELETE and not evt.HasAnyModifiers():
			self._removeSelected()
			return
		evt.Skip()

	def onDeviceContextMenu(self, evt):
		if self.deviceList.GetFirstSelected() < 0:
			return
		menu = wx.Menu()
		for label, handler in (
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("&Rename...\tF2"), self._renameSelected),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Remo&ve\tDelete"), self._removeSelected),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Move &up\tCtrl+Up"), lambda: self._moveSelected(-1)),
			# Translators: Item of the context menu of the list of sensors, followed by its key. The letter
			# after & is the shortcut key.
			(_("Move &down\tCtrl+Down"), lambda: self._moveSelected(1)),
		):
			item = menu.Append(wx.ID_ANY, label)
			self.Bind(wx.EVT_MENU, lambda e, handler=handler: handler(), item)
		self.deviceList.PopupMenu(menu)
		menu.Destroy()

	def _moveSelected(self, step: int) -> None:
		index = self.deviceList.GetFirstSelected()
		if index >= 0:
			self._moveDevice(index, step)

	def _removeSelected(self) -> None:
		index = self.deviceList.GetFirstSelected()
		if index >= 0:
			self._removeDevice(index)
@@@ END

@@@ PATCH 12/24 | addon/globalPlugins/mithermo/settings.py | settings: rename works from a key and from the button
@@@ OLD
	def onRename(self, evt):
		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		dialog = wx.TextEntryDialog(
@@@ NEW
	def onRename(self, evt):
		self._renameSelected()

	def _renameSelected(self) -> None:
		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		dialog = wx.TextEntryDialog(
@@@ END

@@@ PATCH 13/24 | addon/globalPlugins/mithermo/settings.py | settings: remove uses the shared method; statistics button handler
@@@ OLD
	def onRemove(self, evt):
		index = self.deviceList.GetFirstSelected()
		if index >= 0:
			self._removeDevice(index)
@@@ NEW
	def onRemove(self, evt):
		self._removeSelected()

	def onOpenStatistics(self, evt):
		from . import statswindow

		plugin = _plugin
		if plugin is not None:
			statswindow.showStatistics(plugin, self)
@@@ END

@@@ PATCH 14/24 | addon/globalPlugins/mithermo/settings.py | settings: shortcut keys in the Insert variable menu
@@@ OLD
	def _addInsertItem(self, menu, text: str, description: str) -> None:
		item = menu.Append(wx.ID_ANY, "%s: %s" % (text, description))
@@@ NEW
	def _addInsertItem(self, menu, text: str, description: str, key: str = "") -> None:
		label = text
		at = text.find(key, 1) if key else -1
		if at > 0:  # the letter of the variable name that is the shortcut key of the item
			label = text[:at] + "&" + text[at:]
		item = menu.Append(wx.ID_ANY, "%s: %s" % (label, description))
@@@ END

@@@ PATCH 15/24 | addon/globalPlugins/mithermo/settings.py | settings: shortcut keys in the Insert variable menu (items and submenus)
@@@ OLD
		for name, description in variables:
			self._addInsertItem(menu, "$" + name, description)
		# Translators: Description of the template variable that holds the temperature unit, C or F.
		self._addInsertItem(menu, "$unit", _("C or F"))
		for index, device in enumerate(self._pending):
			submenu = wx.Menu()
			for name, description in variables:
				self._addInsertItem(submenu, "$%s%02d" % (name, index + 1), description)
			# Translators: Name of a submenu of the template variables of one sensor. {number} is the position
			# of the sensor and {name} its name.
			menu.AppendSubMenu(
				submenu, _("Sensor {number}: {name}").format(number=index + 1, name=deviceLabel(device, index))
			)
		return menu
@@@ NEW
		for name, description in variables:
			self._addInsertItem(menu, "$" + name, description, _VARIABLE_KEYS.get(name, ""))
		# Translators: Description of the template variable that holds the temperature unit, C or F.
		self._addInsertItem(menu, "$unit", _("C or F"), _VARIABLE_KEYS["unit"])
		for index, device in enumerate(self._pending):
			submenu = wx.Menu()
			for name, description in variables:
				self._addInsertItem(
					submenu, "$%s%02d" % (name, index + 1), description, _VARIABLE_KEYS.get(name, "")
				)
			# Translators: Name of a submenu of the template variables of one sensor. {number} is the position
			# of the sensor and {name} its name.
			title = _("Sensor {number}: {name}").format(
				number=index + 1, name=deviceLabel(device, index).replace("&", "&&")
			)
			# The digit of the position is the shortcut key of the submenu (for the first nine sensors).
			menu.AppendSubMenu(submenu, "&%d. %s" % (index + 1, title) if index < 9 else title)
		return menu
@@@ END

@@@ PATCH 16/24 | tests/stubs.py | tests: defaults of the statistics settings
@@@ OLD
	"temperatureUnit": "celsius", "temperatureDecimals": 1, "humidityDecimals": 0, "template": ""}
@@@ NEW
	"temperatureUnit": "celsius", "temperatureDecimals": 1, "humidityDecimals": 0, "template": "",
	"statsPeriod": "7d", "statsView": "readings", "statsNewestFirst": True, "statsSummaryColumns": "",
	"statsReadingColumns": "", "statsExportDetailed": True, "statsExportNotes": True}
@@@ END

@@@ PATCH 17/24 | tests/stubs.py | tests: more wx stubs for the statistics window
@@@ OLD
		EVT_MENU=object(), CallAfter=lambda f, *a, **k: f(*a, **k))
@@@ NEW
		EVT_MENU=object(), CallAfter=lambda f, *a, **k: f(*a, **k), Dialog=Anything, StaticText=Anything,
		BoxSizer=Anything, FileDialog=Anything, LC_VIRTUAL=1, NOT_FOUND=-1, ID_CLOSE=5101, WXK_F2=341, WXK_F5=344,
		WXK_DELETE=127, __getattr__=lambda name: 0)
@@@ END

@@@ PATCH 18/24 | tests/stubs.py | tests: stub of gui.messageBox and CustomCheckListBox
@@@ OLD
	nvdaControls = mod("gui.nvdaControls", SelectOnFocusSpinCtrl=Anything)
@@@ NEW
	nvdaControls = mod("gui.nvdaControls", SelectOnFocusSpinCtrl=Anything, CustomCheckListBox=Anything)
@@@ END

@@@ PATCH 19/24 | tests/stubs.py | tests: stub of gui.messageBox (main frame line)
@@@ OLD
		mainFrame=SimpleNamespace(popupSettingsDialog=lambda *a, **k: OPENED.append(a)))
@@@ NEW
		mainFrame=SimpleNamespace(
			popupSettingsDialog=lambda *a, **k: OPENED.append(a), prePopup=lambda: None, postPopup=lambda: None),
		messageBox=lambda *a, **k: MESSAGES.append(a))
@@@ END

@@@ PATCH 20/24 | tests/stubs.py | tests: list of message boxes
@@@ OLD
CLIP, OPENED, REPEAT = [], [], [0]
@@@ NEW
CLIP, OPENED, REPEAT, MESSAGES = [], [], [0], []
@@@ END

@@@ PATCH 21/24 | tests/stubs.py | tests: stub of tones
@@@ OLD
	mod("ui", message=lambda text, **kw: UI.append(text))
@@@ NEW
	mod("ui", message=lambda text, **kw: UI.append(text))
	mod("tones", beep=lambda *a, **k: None)
@@@ END

@@@ PATCH 22/24 | tests/test_settings.py | tests: Ctrl+Up/Down, F2 and Delete in the list of sensors
@@@ OLD
	evt = lambda key, ctrl: SimpleNamespace(  # noqa: E731
		ControlDown=lambda: ctrl, GetKeyCode=lambda: key, Skip=lambda: skipped.append(key))
	panel.onDeviceKey(evt(317, True))  # Ctrl+Down
	assert [d.address for d in panel._pending] == [A2, A1]
	panel.onDeviceKey(evt(315, False))  # Up without Ctrl is left to the list
	assert skipped == [315]
@@@ NEW
	evt = lambda key, ctrl=False: SimpleNamespace(  # noqa: E731
		ControlDown=lambda: ctrl, GetKeyCode=lambda: key, HasAnyModifiers=lambda: ctrl,
		Skip=lambda: skipped.append(key))
	panel.onDeviceKey(evt(317, True))  # Ctrl+Down
	assert [d.address for d in panel._pending] == [A2, A1]
	panel.onDeviceKey(evt(315, False))  # Up without Ctrl is left to the list
	assert skipped == [315]
	renamed = []
	panel._renameSelected = lambda: renamed.append("rename")
	panel.onDeviceKey(evt(341))  # F2
	panel.onDeviceKey(evt(341, True))  # Ctrl+F2 is not ours
	assert renamed == ["rename"] and skipped == [315, 341]
	panel.deviceList.states[0] = True
	panel.deviceList.states[1] = False
	panel.onDeviceKey(evt(127))  # Delete removes the selected sensor
	assert [d.address for d in panel._pending] == [A1]
	assert panel.deviceList.rows[0][2] == A1
@@@ END

@@@ PATCH 23/24 | tests/test_settings.py | tests: shortcut keys in the Insert variable menu
@@@ OLD
	assert "$device: sensor name" in menu.items and "$unit: C or F" in menu.items
	assert [label for label, _ in menu.subs] == ["Sensor 1: Kitchen", "Sensor 2: Sensor 2"]
	assert "$temp02: temperature" in menu.subs[1][1].items
@@@ NEW
	assert "$&device: sensor name" in menu.items and "$&unit: C or F" in menu.items
	assert "$t&ime: time of the reading (hh:mm)" in menu.items and "$d&ate: date of the reading" in menu.items
	assert [label for label, _ in menu.subs] == ["&1. Sensor 1: Kitchen", "&2. Sensor 2: Sensor 2"]
	assert "$&temp02: temperature" in menu.subs[1][1].items
	keys = [label.split("&")[1][0] for label in menu.items]  # one shortcut key for each item of the menu
	assert len(set(keys)) == len(keys) == 9
@@@ END

@@@ PATCH 24/24 | tests/test_settings.py | tests: the statistics button is built
@@@ OLD
		"insertButton", "previewEdit",
@@@ NEW
		"insertButton", "previewEdit", "statsButton",
@@@ END
