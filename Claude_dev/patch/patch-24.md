# Patch 24: the connection uses the device that the scanner of the add-on has heard

Files to open in Notepad++ before applying: scanner.py, __init__.py, test_scanner.py

@@@ PATCH 1/5 | addon/globalPlugins/XiaomiThermoStat/scanner.py | The scanner remembers the devices that it has heard
@@@ OLD
		self.mode = "active"
@@@ NEW
		self.mode = "active"
		# The last BLEDevice heard of each address that sent service data (limited), for a connection to a sensor.
		self._devices: Dict[str, object] = {}
@@@ END

@@@ PATCH 2/5 | addon/globalPlugins/XiaomiThermoStat/scanner.py | A method to get such a device
@@@ OLD
	def start(self) -> None:
@@@ NEW
	def deviceFor(self, address: str) -> Optional[object]:
		"""The BLEDevice that was heard last with this address, or None."""
		return self._devices.get(address.upper())

	def start(self) -> None:
@@@ END

@@@ PATCH 3/5 | addon/globalPlugins/XiaomiThermoStat/scanner.py | Remember the device in the callback
@@@ OLD
		def callback(device, advertisementData):
@@@ NEW
		def callback(device, advertisementData):
			if advertisementData.service_data:
				address = str(device.address).upper()
				if address in self._devices or len(self._devices) < 100:
					self._devices[address] = device
@@@ END

@@@ PATCH 4/5 | addon/globalPlugins/XiaomiThermoStat/__init__.py | The plugin gives the device to the windows
@@@ OLD
	def diagnostic(self, text: str) -> None:
@@@ NEW
	def bleDevice(self, address: str):
		"""The BLEDevice that the scanner heard last for a sensor, or None."""
		return self._scanner.deviceFor(address)

	def diagnostic(self, text: str) -> None:
@@@ END

@@@ PATCH 5/5 | tests/test_scanner.py | Test: the scanner remembers the devices that sent service data
@@@ OLD
def test_the_scanning_mode_is_passed_to_bleak(monkeypatch):
@@@ NEW
def test_the_scanner_remembers_the_device_that_it_heard(monkeypatch):
	_fakeBleak(monkeypatch)
	seen = threading.Event()
	scanner = Scanner(lambda *args: seen.set(), lambda e: None)
	assert scanner.deviceFor("aa:bb") is None
	scanner.start()
	assert seen.wait(3)
	scanner.stop()
	assert scanner.deviceFor("aa:bb").address == "AA:BB" and scanner.deviceFor("AA:BB") is scanner.deviceFor("aa:bb")


def test_the_scanning_mode_is_passed_to_bleak(monkeypatch):
@@@ END
