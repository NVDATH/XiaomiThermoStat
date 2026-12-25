# Patch 19: read-only window with the settings that a sensor holds (advanced settings, step 1)

Files to open in Notepad++ before applying: settings.py

@@@ PATCH 1/3 | addon/globalPlugins/XiaomiThermoStat/settings.py | Button "Sensor BLE settings" in the list of sensors
@@@ OLD
		self.sensorAlertsButton.Bind(wx.EVT_BUTTON, self.onSensorAlerts)
@@@ NEW
		self.sensorAlertsButton.Bind(wx.EVT_BUTTON, self.onSensorAlerts)
		# Translators: Label of a button in the XiaomiThermoStat settings that reads the settings that the selected sensor holds.
		self.hardwareButton = bHelper.addButton(self, label=_("Sensor &BLE settings..."))
		self.hardwareButton.Bind(wx.EVT_BUTTON, self.onSensorHardware)
@@@ END

@@@ PATCH 2/3 | addon/globalPlugins/XiaomiThermoStat/settings.py | Item in the context menu of the list of sensors
@@@ OLD
			(_("Alert &limits..."), self._alertSelected),
@@@ NEW
			(_("Alert &limits..."), self._alertSelected),
			# Translators: Item of the context menu of the list of sensors. The letter after & is the shortcut key.
			(_("Sensor &BLE settings..."), self._hardwareSelected),
@@@ END

@@@ PATCH 3/3 | addon/globalPlugins/XiaomiThermoStat/settings.py | Handlers that open the window
@@@ OLD
	def onAlerts(self, evt):
@@@ NEW
	def onSensorHardware(self, evt):
		self._hardwareSelected()

	def _hardwareSelected(self) -> None:
		from . import deviceLabel, hwdialog

		index = self.deviceList.GetFirstSelected()
		if index < 0:
			return
		device = self._pending[index]
		dialog = hwdialog.SensorHardwareDialog(self, deviceLabel(device, index), device.address)
		try:
			dialog.ShowModal()
		finally:
			dialog.Destroy()
		self._selectDevice(index)

	def onAlerts(self, evt):
@@@ END
