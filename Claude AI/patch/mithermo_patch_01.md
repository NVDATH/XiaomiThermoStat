# Mithermo patch set 1: reading format, payload diagnostics, settings panel

@@@ PATCH 1/13 | __init__.py | Typing imports for the sensor list
@@@ OLD
from typing import Dict, Optional
@@@ NEW
from typing import Dict, List, Optional, Tuple
@@@ END

@@@ PATCH 2/13 | __init__.py | Constants for payload diagnostics and the seen-sensors limit
@@@ OLD
_MAX_UNDECODED_LOGGED = 10  # TEMP
@@@ NEW
_MAX_UNDECODED_LOGGED = 10  # TEMP
_MAX_SHAPES_LOGGED = 6  # TEMP
_MAX_SEEN_SENSORS = 50
@@@ END

@@@ PATCH 3/13 | __init__.py | State for payload diagnostics and detected sensors
@@@ OLD
		self._undecoded = set()  # TEMP
@@@ NEW
		self._undecoded = set()  # TEMP
		self._shapes = set()  # TEMP
		# Every recognised sensor heard since NVDA started (address -> (record, rssi)), for the sensor picker.
		self._seen: Dict[str, Tuple[Record, Optional[int]]] = {}
@@@ END

@@@ PATCH 4/13 | __init__.py | Register and unregister the settings panel
@@@ OLD
		if section["autoStart"]:
			self._startScanning()

	def terminate(self):
		try:
			self._scanner.stop()
@@@ NEW
		self._registerSettings()
		if section["autoStart"]:
			self._startScanning()

	def terminate(self):
		try:
			self._unregisterSettings()
			self._scanner.stop()
@@@ END

@@@ PATCH 5/13 | __init__.py | TEMP: log one raw payload per shape
@@@ OLD
			address = address.upper()
@@@ NEW
			address = address.upper()
			for uuid in (decoder.BTHOME_UUID, decoder.ATC_UUID):  # TEMP: one line per payload shape
				data = serviceData.get(uuid)
				shape = (address, uuid, None if data is None else len(data))
				if (
					data is not None
					and (not self._deviceAddress or address == self._deviceAddress)
					and shape not in self._shapes
					and len(self._shapes) < _MAX_SHAPES_LOGGED
				):
					self._shapes.add(shape)
					log.info(
						f"Mithermo: TEMP payload address={address} uuid={uuid[4:8]} len={len(data)} "
						f"data={bytes(data).hex()} decoded={reading is not None}"
					)
@@@ END

@@@ PATCH 6/13 | __init__.py | Remember every recognised sensor before the device filter
@@@ OLD
			if self._deviceAddress and address != self._deviceAddress:
				return
			if not self._deviceAddress:
				self._deviceAddress = address
				log.info(f"Mithermo: TEMP selected address={address}")  # TEMP
				queueHandler.queueFunction(queueHandler.eventQueue, self._rememberDevice, address)
			record = Record(datetime.now().astimezone(), address, reading)
			self._latest = record
@@@ NEW
			record = Record(datetime.now().astimezone(), address, reading)
			if address in self._seen or len(self._seen) < _MAX_SEEN_SENSORS:
				self._seen[address] = (record, rssi)
			if self._deviceAddress and address != self._deviceAddress:
				return
			if not self._deviceAddress:
				self._deviceAddress = address
				log.info(f"Mithermo: TEMP selected address={address}")  # TEMP
				queueHandler.queueFunction(queueHandler.eventQueue, self._rememberDevice, address)
			self._latest = record
@@@ END

@@@ PATCH 7/13 | __init__.py | Plugin methods used by the settings panel
@@@ OLD
	def _rememberDevice(self, address: str) -> None:
@@@ NEW
	def _registerSettings(self) -> None:
		try:
			from . import settings
			settings.register(self)
		except Exception:
			log.error("Mithermo: could not add the settings panel", exc_info=True)

	def _unregisterSettings(self) -> None:
		try:
			from . import settings
			settings.unregister()
		except Exception:
			log.error("Mithermo: could not remove the settings panel", exc_info=True)

	# Used by the settings panel ---------------------------------------------------------

	@property
	def deviceAddress(self) -> str:
		return self._deviceAddress

	@property
	def isScanning(self) -> bool:
		return self._scanner.running

	def detectedSensors(self) -> List[Tuple[str, Record, Optional[int]]]:
		"""The recognised sensors heard since NVDA started, strongest signal first."""
		items = [(address, record, rssi) for address, (record, rssi) in list(self._seen.items())]
		items.sort(key=lambda item: -999 if item[2] is None else item[2], reverse=True)
		return items

	def selectSensor(self, address: str) -> None:
		address = address.upper()
		self._deviceAddress = address
		seen = self._seen.get(address)
		latest = seen[0] if seen is not None else None
		if latest is None:
			try:
				latest = self._store.last(address)
			except Exception:
				log.error("Mithermo: could not read the stored readings", exc_info=True)
		self._latest = latest
		self._lastStore = None
		config.conf[_SECTION]["deviceAddress"] = address
		config.conf.save()

	def forgetDevice(self) -> None:
		self._deviceAddress = ""
		self._latest = None
		config.conf[_SECTION]["deviceAddress"] = ""
		config.conf.save()

	def reloadSettings(self) -> None:
		self._storeInterval = config.conf[_SECTION]["storeIntervalMinutes"] * 60.0

	def _rememberDevice(self, address: str) -> None:
@@@ END

@@@ PATCH 8/13 | __init__.py | Three-line spoken reading
@@@ OLD
			# Translators: Spoken latest reading. {temperature} and {humidity} are numbers and
			# {age} is a phrase such as "3 minutes ago".
			_("{temperature} degrees Celsius, humidity {humidity} percent, {age}").format(
@@@ NEW
			# Translators: Spoken latest reading, one item per line. {temperature} is a number in degrees
			# Celsius, {humidity} is a number in percent and {age} is a phrase such as "3 minutes ago".
			_("temperature: {temperature} degrees C\nhumidity {humidity}%\n{age}").format(
@@@ END

@@@ PATCH 9/13 | __init__.py | Forget script uses the shared method
@@@ OLD
	def script_forgetDevice(self, gesture):
		self._deviceAddress = ""
		self._latest = None
		config.conf[_SECTION]["deviceAddress"] = ""
		config.conf.save()
@@@ NEW
	def script_forgetDevice(self, gesture):
		self.forgetDevice()
@@@ END

@@@ PATCH 10/13 | stubs.py | Stub GUI modules for the settings tests
@@@ OLD
def _install_stubs():
@@@ NEW
def _installGuiStubs(mod):
	"""Permissive stand-ins for wx and NVDA's gui package: enough to import and drive the add-on's panels."""

	class Anything:
		def __init__(self, *args, **kwargs):
			pass

		def __getattr__(self, name):
			return Anything()

		def __call__(self, *args, **kwargs):
			return Anything()

	class Base:
		def __init__(self, parent=None, *args, **kwargs):
			pass

		def scaleSize(self, size):
			return size

		def FindWindowById(self, windowId):
			return None

	class SettingsPanel(Base):
		title = ""

	class SettingsDialog(Base):
		title = ""

		def onOk(self, evt):
			pass

	class NVDASettingsDialog:
		categoryClasses = []

	class BoxSizerHelper:
		def __init__(self, parent, sizer=None, orientation=None):
			pass

		def addItem(self, item, **kwargs):
			return item

		def addLabeledControl(self, label, ctrlClass, **kwargs):
			return Anything()

	class ButtonHelper:
		def __init__(self, orientation=None):
			pass

		def addButton(self, parent, **kwargs):
			return Anything()

	mod("wx", CheckBox=Anything, TextCtrl=Anything, ListCtrl=Anything, Button=Anything, ID_OK=5100,
		EVT_BUTTON=object(), HORIZONTAL=4, LC_REPORT=32, LC_SINGLE_SEL=4, TE_MULTILINE=32, TE_READONLY=16,
		LIST_STATE_SELECTED=2, LIST_STATE_FOCUSED=1, CallAfter=lambda f, *a, **k: f(*a, **k))
	guiHelper = mod("gui.guiHelper", BoxSizerHelper=BoxSizerHelper, ButtonHelper=ButtonHelper)
	nvdaControls = mod("gui.nvdaControls", SelectOnFocusSpinCtrl=Anything)
	settingsDialogs = mod(
		"gui.settingsDialogs", SettingsPanel=SettingsPanel, SettingsDialog=SettingsDialog,
		NVDASettingsDialog=NVDASettingsDialog)
	mod("gui", guiHelper=guiHelper, nvdaControls=nvdaControls, settingsDialogs=settingsDialogs)


def _install_stubs():
@@@ END

@@@ PATCH 11/13 | stubs.py | Install the GUI stubs
@@@ OLD
	mod("addonHandler", initTranslation=initTranslation)
@@@ NEW
	mod("addonHandler", initTranslation=initTranslation)
	_installGuiStubs(mod)
@@@ END

@@@ PATCH 12/13 | test_plugin_smoke.py | Expect the three-line reading
@@@ OLD
	assert UI[1] == "22.5 degrees Celsius, humidity 51 percent, just now"
@@@ NEW
	assert UI[1] == "temperature: 22.5 degrees C\nhumidity 51%\njust now"
@@@ END

@@@ PATCH 13/13 | test_plugin_smoke.py | Tests for age, detected sensors, selection and payload diagnostics
@@@ OLD
	assert mithermo._describeAge(seconds) == text
@@@ NEW
	assert mithermo._describeAge(seconds) == text


def test_speak_latest_reports_the_age_of_an_old_reading(plugin):
	from datetime import timedelta
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	plugin._latest = plugin._latest._replace(when=plugin._latest.when - timedelta(minutes=5))
	plugin.script_speakLatest(None)
	assert UI[-1].endswith("\n5 minutes ago")


OTHER = {decoder.BTHOME_UUID: bytes.fromhex("40 02 d0 07 03 10 27")}


def test_detected_sensors_include_other_sensors_strongest_first(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -70)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:02", OTHER, -40)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:03", OTHER, None)
	assert [s[0] for s in plugin.detectedSensors()] == [
		"AA:BB:CC:DD:EE:02", "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:03"]
	assert plugin._latest.device == "AA:BB:CC:DD:EE:01"


def test_select_sensor_switches_and_remembers(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -70)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:02", OTHER, -40)
	plugin.selectSensor("aa:bb:cc:dd:ee:02")
	assert plugin.deviceAddress == "AA:BB:CC:DD:EE:02"
	assert CONF["conf"]["mithermo"]["deviceAddress"] == "AA:BB:CC:DD:EE:02"
	assert plugin._latest.reading.temperature == 20.0
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -70)
	assert plugin._latest.device == "AA:BB:CC:DD:EE:02"


def test_reload_settings_changes_the_store_interval(plugin):
	CONF["conf"]["mithermo"]["storeIntervalMinutes"] = 2
	plugin.reloadSettings()
	assert plugin._storeInterval == 120.0
	CONF["conf"]["mithermo"]["storeIntervalMinutes"] = 10


def test_payload_shapes_are_logged_once_per_shape_for_the_selected_sensor(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", OTHER, -60)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:02", SD, -50)
	lines = [m for _, m in LOG if "TEMP payload" in m]
	assert len(lines) == 2 and "decoded=True" in lines[0]
	assert "data=400005015f02ca0803bf130c0b0c" in lines[0]


def test_settings_panel_is_registered_and_removed_by_the_plugin(plugin):
	from gui.settingsDialogs import NVDASettingsDialog
	names = lambda: [c.__name__ for c in NVDASettingsDialog.categoryClasses]  # noqa: E731
	assert "MithermoSettingsPanel" in names()
	plugin.terminate()
	assert "MithermoSettingsPanel" not in names()
@@@ END
