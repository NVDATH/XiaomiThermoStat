# Patch 27: the button and the menu item are called "Advanced"

Files to open in Notepad++ before applying: settings.py

@@@ PATCH 1/2 | addon/globalPlugins/XiaomiThermoStat/settings.py | The button
@@@ OLD
		self.hardwareButton = bHelper.addButton(self, label=_("Sensor &BLE settings..."))
@@@ NEW
		self.hardwareButton = bHelper.addButton(self, label=_("Advanced &BLE settings..."))
@@@ END

@@@ PATCH 2/2 | addon/globalPlugins/XiaomiThermoStat/settings.py | The item of the context menu
@@@ OLD
			(_("Sensor &BLE settings..."), self._hardwareSelected),
@@@ NEW
			(_("Advanced &BLE settings..."), self._hardwareSelected),
@@@ END
