"""Continuous BLE advertisement scanner running in its own thread.

Uses the bleak library that NVDA bundles. bleak is imported inside the thread, so a missing
or broken bleak never stops the add-on from loading. Callbacks run in the scanner thread:
they must not touch NVDA UI objects directly.
"""

import asyncio
import threading
from typing import Callable, Dict, Optional


class Scanner:
	def __init__(
		self,
		onAdvertisement: Callable[[str, Dict[str, bytes], Optional[int], Optional[str]], None],
		onFailure: Callable[[BaseException], None],
	):
		self._onAdvertisement = onAdvertisement
		self._onFailure = onFailure
		self._thread: Optional[threading.Thread] = None
		self._loop: Optional[asyncio.AbstractEventLoop] = None
		self._stopEvent: Optional[asyncio.Event] = None
		self._stopRequested = False
		# "active": the computer asks each sensor for its scan response too; "passive": it only listens.
		self.mode = "active"
		# The last BLEDevice heard of each address that sent service data (limited), for a connection to a sensor.
		self._devices: Dict[str, object] = {}

	@property
	def running(self) -> bool:
		thread = self._thread
		return thread is not None and thread.is_alive()

	def deviceFor(self, address: str) -> Optional[object]:
		"""The BLEDevice that was heard last with this address, or None."""
		return self._devices.get(address.upper())

	def start(self) -> None:
		if self.running:
			return
		self._stopRequested = False
		self._thread = threading.Thread(target=self._run, name="XiaomiThermoStatScanner", daemon=True)
		self._thread.start()

	def stop(self, timeout: float = 2.0) -> None:
		self._stopRequested = True
		loop, event = self._loop, self._stopEvent
		if loop is not None and event is not None:
			try:
				loop.call_soon_threadsafe(event.set)
			except RuntimeError:
				pass  # the loop is already closed
		thread = self._thread
		if thread is not None and thread is not threading.current_thread():
			thread.join(timeout)

	def _run(self) -> None:
		try:
			asyncio.run(self._main())
		except Exception as e:
			self._onFailure(e)
		finally:
			self._loop = None
			self._stopEvent = None

	async def _main(self) -> None:
		from bleak import BleakScanner

		def callback(device, advertisementData):
			if advertisementData.service_data:
				address = str(device.address).upper()
				if address in self._devices or len(self._devices) < 100:
					self._devices[address] = device
			self._onAdvertisement(
				device.address,
				advertisementData.service_data,
				advertisementData.rssi,
				getattr(advertisementData, "local_name", None),
			)

		self._loop = asyncio.get_running_loop()
		self._stopEvent = asyncio.Event()
		if self._stopRequested:
			return
		async with BleakScanner(detection_callback=callback, scanning_mode=self.mode):
			await self._stopEvent.wait()
