# Patch 26: advanced settings of a sensor (read only), offsets suggested from the readings, memory records

Files to open in Notepad++ before applying: __init__.py, settings.py
New files (separate attachments): advanced.py, calibration.py, advdialog.py, caldialog.py
Files replaced as a whole: devicecfg.py, deviceclient.py, hwdialog.py, devices.py, test_devicecfg.py

@@@ PATCH 1/5 | addon/globalPlugins/XiaomiThermoStat/__init__.py | The scan is not paused for a connection any more
@@@ OLD
		self._diag.write("event " + text)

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

@@@ NEW
		self._diag.write("event " + text)
@@@ END

@@@ PATCH 2/5 | addon/globalPlugins/XiaomiThermoStat/settings.py | The module with the form values is imported
@@@ OLD
from . import alertsdialogs, alerts, formatter, intervals
@@@ NEW
from . import advanced, alertsdialogs, alerts, formatter, intervals
@@@ END

@@@ PATCH 3/5 | addon/globalPlugins/XiaomiThermoStat/settings.py | A column with the offsets that were read
@@@ OLD
		self.deviceList.InsertColumn(4, _("Alerts"), width=self.scaleSize(110))
@@@ NEW
		self.deviceList.InsertColumn(4, _("Alerts"), width=self.scaleSize(110))
		# Translators: Column header in the list of followed sensors: the offsets of temperature and humidity that were read from the sensor.
		self.deviceList.InsertColumn(5, _("Offsets"), width=self.scaleSize(200))
@@@ END

@@@ PATCH 4/5 | addon/globalPlugins/XiaomiThermoStat/settings.py | The offsets of a row
@@@ OLD
		self.deviceList.SetItem(index, 4, alerts.modeColumn(device.alertMode))
@@@ NEW
		self.deviceList.SetItem(index, 4, alerts.modeColumn(device.alertMode))
		self.deviceList.SetItem(index, 5, advanced.offsetsText(device.info))
@@@ END

@@@ PATCH 5/5 | addon/globalPlugins/XiaomiThermoStat/settings.py | The button opens the advanced settings; what was read is kept in the table of the sensors
@@@ OLD
		from . import deviceLabel, hwdialog

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = hwdialog.SensorHardwareDialog(self, deviceLabel(device, index), device.address, _plugin)
		try:
			dialog.ShowModal()
		finally:
			dialog.Destroy()
		self._selectDevice(index)
@@@ NEW
		from . import advdialog, deviceLabel

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = advdialog.SensorAdvancedDialog(self, deviceLabel(device, index), device.address, _plugin, self._pending)
		try:
			dialog.ShowModal()
			if dialog.info:  # what was read is kept with the sensor (saved with OK or Apply)
				self._pending[index] = self._pending[index]._replace(info=dialog.info)
				self._setRow(index)
		finally:
			dialog.Destroy()
		self._selectDevice(index)
@@@ END

