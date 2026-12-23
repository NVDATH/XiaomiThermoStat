# Patch 21: the connection to a sensor is tried again and again, with a beep, and the scan waits

Files to open in Notepad++ before applying: __init__.py, settings.py

@@@ PATCH 1/2 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Pause and resume the scan around a connection
@@@ OLD
	def hasReadings(self, address: str) -> bool:
@@@ NEW
	def pauseScanning(self) -> bool:
		"""Stops the scan while a sensor is connected to (the two share the radio, and the sensor does not advertise
		while it is connected). Returns whether it was running, to give to resumeScanning."""
		if not self._scanner.running:
			return False
		self._diag.write("event scan paused for a connection")
		self._scanner.stop()
		return True

	def resumeScanning(self, wasRunning: bool) -> None:
		if wasRunning and not self._scanner.running:
			self._diag.write("event scan resumed after a connection scanMode=%s" % self._scanner.mode)
			self._scanner.start()

	def hasReadings(self, address: str) -> bool:
@@@ END

@@@ PATCH 2/2 | addon/globalPlugins/XiaomiThermoStat/settings.py | The window gets the plugin, to pause the scan
@@@ OLD
		dialog = hwdialog.SensorHardwareDialog(self, deviceLabel(device, index), device.address)
@@@ NEW
		dialog = hwdialog.SensorHardwareDialog(self, deviceLabel(device, index), device.address, _plugin)
@@@ END
