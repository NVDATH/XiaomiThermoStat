# Patch 13: rename the add-on to XiaomiThermoStat

Before applying: rename the folder addon/globalPlugins/mithermo to addon/globalPlugins/XiaomiThermoStat, then open the files below from the new folder.

Files: __init__.py alertsounds.py exporter.py settings.py statswindow.py test_alerts.py test_alerts_ui.py test_battery_packets.py test_decoder.py test_devices.py test_dialogs.py test_exporter.py test_formatter.py test_plugin_smoke.py test_scanner.py test_sensor_removal.py test_settings.py test_stats.py test_stats_logic.py test_statswindow.py test_storage_interval.py test_store.py test_store_samples.py

@@@ PATCH 1/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 1
@@@ OLD
# Mithermo: reads BLE thermometers in the background and speaks the latest values.
@@@ NEW
# XiaomiThermoStat: reads BLE thermometers in the background and speaks the latest values.
@@@ END

@@@ PATCH 2/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 2
@@@ OLD

_SECTION = "mithermo"
@@@ NEW

# The old name of the add-on: the configuration section and the data folder keep it, so that the saved settings
# and the stored readings stay where they are.
_SECTION = "mithermo"
@@@ END

@@@ PATCH 3/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 3
@@@ OLD
	scriptCategory = _("Mithermo")
@@@ NEW
	scriptCategory = _("XiaomiThermoStat")
@@@ END

@@@ PATCH 4/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 4
@@@ OLD
				log.error("Mithermo: error while handling an advertisement", exc_info=True)

	def _onScannerFailure(self, error: BaseException) -> None:
		log.error("Mithermo: the scanner stopped because of an error", exc_info=error)
@@@ NEW
				log.error("XiaomiThermoStat: error while handling an advertisement", exc_info=True)

	def _onScannerFailure(self, error: BaseException) -> None:
		log.error("XiaomiThermoStat: the scanner stopped because of an error", exc_info=error)
@@@ END

@@@ PATCH 5/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 5
@@@ OLD
			log.error("Mithermo: could not save the list of sensors", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not save the list of sensors", exc_info=True)
@@@ END

@@@ PATCH 6/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 6
@@@ OLD
			record = self._store.last(address)
		except Exception:
			log.error("Mithermo: could not read the stored readings", exc_info=True)
			return
@@@ NEW
			record = self._store.last(address)
		except Exception:
			log.error("XiaomiThermoStat: could not read the stored readings", exc_info=True)
			return
@@@ END

@@@ PATCH 7/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 7
@@@ OLD
			log.error("Mithermo: could not open the settings", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not open the settings", exc_info=True)
@@@ END

@@@ PATCH 8/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 8
@@@ OLD
			log.error("Mithermo: could not add the settings panel", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not add the settings panel", exc_info=True)
@@@ END

@@@ PATCH 9/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 9
@@@ OLD
			log.error("Mithermo: could not remove the settings panel", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not remove the settings panel", exc_info=True)
@@@ END

@@@ PATCH 10/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 10
@@@ OLD
		except Exception:
			log.error("Mithermo: could not read the stored readings", exc_info=True)
			return False
@@@ NEW
		except Exception:
			log.error("XiaomiThermoStat: could not read the stored readings", exc_info=True)
			return False
@@@ END

@@@ PATCH 11/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 11
@@@ OLD
			log.error("Mithermo: could not delete the stored readings", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not delete the stored readings", exc_info=True)
@@@ END

@@@ PATCH 12/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 12
@@@ OLD
					log.error("Mithermo: error while looking for silent sensors", exc_info=True)
@@@ NEW
					log.error("XiaomiThermoStat: error while looking for silent sensors", exc_info=True)
@@@ END

@@@ PATCH 13/78 | addon/globalPlugins/XiaomiThermoStat/__init__.py | change 13
@@@ OLD
			log.error("Mithermo: could not open the statistics window", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not open the statistics window", exc_info=True)
@@@ END

@@@ PATCH 14/78 | addon/globalPlugins/XiaomiThermoStat/alertsounds.py | change 14
@@@ OLD
			log.error("Mithermo: could not copy the sound file %s" % value, exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not copy the sound file %s" % value, exc_info=True)
@@@ END

@@@ PATCH 15/78 | addon/globalPlugins/XiaomiThermoStat/alertsounds.py | change 15
@@@ OLD
						log.warning("Mithermo: could not play the alert sound %s" % path, exc_info=True)
@@@ NEW
						log.warning("XiaomiThermoStat: could not play the alert sound %s" % path, exc_info=True)
@@@ END

@@@ PATCH 16/78 | addon/globalPlugins/XiaomiThermoStat/alertsounds.py | change 16
@@@ OLD
			log.error("Mithermo: could not play the alert beep", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not play the alert beep", exc_info=True)
@@@ END

@@@ PATCH 17/78 | addon/globalPlugins/XiaomiThermoStat/exporter.py | change 17
@@@ OLD
	pageTitle: str = "Mithermo",
@@@ NEW
	pageTitle: str = "XiaomiThermoStat",
@@@ END

@@@ PATCH 18/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 18
@@@ OLD
# Mithermo: the settings panel and the sensor picker dialog.
@@@ NEW
# XiaomiThermoStat: the settings panel and the sensor picker dialog.
@@@ END

@@@ PATCH 19/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 19
@@@ OLD
	"""Adds the Mithermo category to NVDA's Settings dialog."""
@@@ NEW
	"""Adds the XiaomiThermoStat category to NVDA's Settings dialog."""
@@@ END

@@@ PATCH 20/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 20
@@@ OLD
	"""Removes the Mithermo category again (plugin termination)."""
@@@ NEW
	"""Removes the XiaomiThermoStat category again (plugin termination)."""
@@@ END

@@@ PATCH 21/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 21
@@@ OLD
	"""Opens NVDA's Settings dialog on the Mithermo category."""
@@@ NEW
	"""Opens NVDA's Settings dialog on the XiaomiThermoStat category."""
@@@ END

@@@ PATCH 22/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 22
@@@ OLD
	title = _("Mithermo")
@@@ NEW
	title = _("XiaomiThermoStat")
@@@ END

@@@ PATCH 23/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 23
@@@ OLD
		# Translators: Label of a check box in the Mithermo settings.
@@@ NEW
		# Translators: Label of a check box in the XiaomiThermoStat settings.
@@@ END

@@@ PATCH 24/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 24
@@@ OLD
		# Translators: Label of a number field in the Mithermo settings: the time between two stored readings
@@@ NEW
		# Translators: Label of a number field in the XiaomiThermoStat settings: the time between two stored readings
@@@ END

@@@ PATCH 25/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 25
@@@ OLD
		# Translators: Label of a choice in the Mithermo settings: the unit of the time between two stored readings.
@@@ NEW
		# Translators: Label of a choice in the XiaomiThermoStat settings: the unit of the time between two stored readings.
@@@ END

@@@ PATCH 26/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 26
@@@ OLD
		# Translators: Label of a choice in the Mithermo settings: Celsius or Fahrenheit.
@@@ NEW
		# Translators: Label of a choice in the XiaomiThermoStat settings: Celsius or Fahrenheit.
@@@ END

@@@ PATCH 27/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 27
@@@ OLD
		self.unitChoice.SetSelection(1 if section["temperatureUnit"] == "fahrenheit" else 0)
		# Translators: Label of a number field in the Mithermo settings: digits after the decimal point.
@@@ NEW
		self.unitChoice.SetSelection(1 if section["temperatureUnit"] == "fahrenheit" else 0)
		# Translators: Label of a number field in the XiaomiThermoStat settings: digits after the decimal point.
@@@ END

@@@ PATCH 28/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 28
@@@ OLD
		)
		# Translators: Label of a number field in the Mithermo settings: digits after the decimal point.
@@@ NEW
		)
		# Translators: Label of a number field in the XiaomiThermoStat settings: digits after the decimal point.
@@@ END

@@@ PATCH 29/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 29
@@@ OLD
		# Translators: Label of the list of followed sensors in the Mithermo settings.
@@@ NEW
		# Translators: Label of the list of followed sensors in the XiaomiThermoStat settings.
@@@ END

@@@ PATCH 30/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 30
@@@ OLD
		# Translators: Label of a button in the Mithermo settings that opens the list of detected sensors.
		self.addButton = bHelper.addButton(self, label=_("&Detect and add..."))
		self.addButton.Bind(wx.EVT_BUTTON, self.onAdd)
		# Translators: Label of a button in the Mithermo settings that renames the selected sensor.
		self.renameButton = bHelper.addButton(self, label=_("&Rename..."))
		self.renameButton.Bind(wx.EVT_BUTTON, self.onRename)
		# Translators: Label of a button in the Mithermo settings that removes the selected sensor.
		self.removeButton = bHelper.addButton(self, label=_("Remo&ve"))
		self.removeButton.Bind(wx.EVT_BUTTON, self.onRemove)
		# Translators: Label of a button in the Mithermo settings that sets the storage interval of the selected sensor.
		self.intervalButton = bHelper.addButton(self, label=_("Stora&ge interval..."))
		self.intervalButton.Bind(wx.EVT_BUTTON, self.onSensorInterval)
		# Translators: Label of a button in the Mithermo settings that sets the alert limits of the selected sensor.
		self.sensorAlertsButton = bHelper.addButton(self, label=_("Alert li&mits..."))
		self.sensorAlertsButton.Bind(wx.EVT_BUTTON, self.onSensorAlerts)
		# Translators: Label of a multi-line field in the Mithermo settings: the template of the spoken reading.
@@@ NEW
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the list of detected sensors.
		self.addButton = bHelper.addButton(self, label=_("&Detect and add..."))
		self.addButton.Bind(wx.EVT_BUTTON, self.onAdd)
		# Translators: Label of a button in the XiaomiThermoStat settings that renames the selected sensor.
		self.renameButton = bHelper.addButton(self, label=_("&Rename..."))
		self.renameButton.Bind(wx.EVT_BUTTON, self.onRename)
		# Translators: Label of a button in the XiaomiThermoStat settings that removes the selected sensor.
		self.removeButton = bHelper.addButton(self, label=_("Remo&ve"))
		self.removeButton.Bind(wx.EVT_BUTTON, self.onRemove)
		# Translators: Label of a button in the XiaomiThermoStat settings that sets the storage interval of the selected sensor.
		self.intervalButton = bHelper.addButton(self, label=_("Stora&ge interval..."))
		self.intervalButton.Bind(wx.EVT_BUTTON, self.onSensorInterval)
		# Translators: Label of a button in the XiaomiThermoStat settings that sets the alert limits of the selected sensor.
		self.sensorAlertsButton = bHelper.addButton(self, label=_("Alert li&mits..."))
		self.sensorAlertsButton.Bind(wx.EVT_BUTTON, self.onSensorAlerts)
		# Translators: Label of a multi-line field in the XiaomiThermoStat settings: the template of the spoken reading.
@@@ END

@@@ PATCH 31/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 31
@@@ OLD
		# Translators: Label of a button in the Mithermo settings that inserts a template variable.
		self.insertButton = sHelper.addItem(wx.Button(self, label=_("&Insert variable...")))
		self.insertButton.Bind(wx.EVT_BUTTON, self.onInsertVariable)
		# Translators: Label of a read-only field in the Mithermo settings: how the spoken message will sound.
@@@ NEW
		# Translators: Label of a button in the XiaomiThermoStat settings that inserts a template variable.
		self.insertButton = sHelper.addItem(wx.Button(self, label=_("&Insert variable...")))
		self.insertButton.Bind(wx.EVT_BUTTON, self.onInsertVariable)
		# Translators: Label of a read-only field in the XiaomiThermoStat settings: how the spoken message will sound.
@@@ END

@@@ PATCH 32/78 | addon/globalPlugins/XiaomiThermoStat/settings.py | change 32
@@@ OLD
		# Translators: Label of a button in the Mithermo settings that opens the dialog of the alerts.
		self.alertsButton = sHelper.addItem(wx.Button(self, label=_("A&lerts...")))
		self.alertsButton.Bind(wx.EVT_BUTTON, self.onAlerts)
		# Translators: Label of a button in the Mithermo settings that opens the statistics window.
@@@ NEW
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the dialog of the alerts.
		self.alertsButton = sHelper.addItem(wx.Button(self, label=_("A&lerts...")))
		self.alertsButton.Bind(wx.EVT_BUTTON, self.onAlerts)
		# Translators: Label of a button in the XiaomiThermoStat settings that opens the statistics window.
@@@ END

@@@ PATCH 33/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 33
@@@ OLD
		super().__init__(parent, title=_("Mithermo statistics"))
@@@ NEW
		super().__init__(parent, title=_("XiaomiThermoStat statistics"))
@@@ END

@@@ PATCH 34/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 34
@@@ OLD
				log.error("Mithermo: could not calculate the statistics", exc_info=True)
@@@ NEW
				log.error("XiaomiThermoStat: could not calculate the statistics", exc_info=True)
@@@ END

@@@ PATCH 35/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 35
@@@ OLD
		text = exporter.formatExport(fmt, title, headers, rows, sections, _("Mithermo statistics"))
@@@ NEW
		text = exporter.formatExport(fmt, title, headers, rows, sections, _("XiaomiThermoStat statistics"))
@@@ END

@@@ PATCH 36/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 36
@@@ OLD
			defaultFile="mithermo-%s.%s" % (name, extension),
@@@ NEW
			defaultFile="XiaomiThermoStat-%s.%s" % (name, extension),
@@@ END

@@@ PATCH 37/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 37
@@@ OLD
			log.error("Mithermo: could not save the statistics", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not save the statistics", exc_info=True)
@@@ END

@@@ PATCH 38/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 38
@@@ OLD
		path = os.path.join(tempfile.gettempdir(), "mithermo-%s.html" % name)
@@@ NEW
		path = os.path.join(tempfile.gettempdir(), "XiaomiThermoStat-%s.html" % name)
@@@ END

@@@ PATCH 39/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 39
@@@ OLD
			log.error("Mithermo: could not open the report", exc_info=True)
@@@ NEW
			log.error("XiaomiThermoStat: could not open the report", exc_info=True)
@@@ END

@@@ PATCH 40/78 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | change 40
@@@ OLD
			_("Mithermo statistics"),
@@@ NEW
			_("XiaomiThermoStat statistics"),
@@@ END

@@@ PATCH 41/78 | tests/test_alerts.py | change 41
@@@ OLD
from mithermo import alerts, alertsounds  # noqa: E402
from mithermo.alerts import AlertEngine, AlertSettings, Event  # noqa: E402
from mithermo.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402
@@@ NEW
from XiaomiThermoStat import alerts, alertsounds  # noqa: E402
from XiaomiThermoStat.alerts import AlertEngine, AlertSettings, Event  # noqa: E402
from XiaomiThermoStat.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402
@@@ END

@@@ PATCH 42/78 | tests/test_alerts.py | change 42
@@@ OLD
	folder = os.path.join(os.path.dirname(__file__), "..", "addon", "globalPlugins", "mithermo")
@@@ NEW
	folder = os.path.join(os.path.dirname(__file__), "..", "addon", "globalPlugins", "XiaomiThermoStat")
@@@ END

@@@ PATCH 43/78 | tests/test_alerts_ui.py | change 43
@@@ OLD
import mithermo  # noqa: E402
from mithermo import alerts, alertsdialogs, decoder, stats  # noqa: E402
from mithermo.alerts import AlertSettings  # noqa: E402
from mithermo.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402
from mithermo.store import Sample  # noqa: E402
@@@ NEW
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import alerts, alertsdialogs, decoder, stats  # noqa: E402
from XiaomiThermoStat.alerts import AlertSettings  # noqa: E402
from XiaomiThermoStat.devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits  # noqa: E402
from XiaomiThermoStat.store import Sample  # noqa: E402
@@@ END

@@@ PATCH 44/78 | tests/test_alerts_ui.py | change 44
@@@ OLD
	monkeypatch.setattr(mithermo.time, "monotonic", lambda: now[0])
@@@ NEW
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: now[0])
@@@ END

@@@ PATCH 45/78 | tests/test_alerts_ui.py | change 45
@@@ OLD
	assert mithermo.GlobalPlugin().devices == [Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0, humLow=30.0))]
@@@ NEW
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device(A1, "Kitchen", alertMode=MODE_OWN, limits=Limits(tempHigh=28.0, humLow=30.0))]
@@@ END

@@@ PATCH 46/78 | tests/test_battery_packets.py | change 46
@@@ OLD
import mithermo  # noqa: E402
from mithermo import decoder, stats  # noqa: E402
from mithermo.devices import Device  # noqa: E402
from mithermo.store import Sample  # noqa: E402
@@@ NEW
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder, stats  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import Sample  # noqa: E402
@@@ END

@@@ PATCH 47/78 | tests/test_battery_packets.py | change 47
@@@ OLD
	monkeypatch.setattr(mithermo.time, "monotonic", lambda: clock[0])
	plugin._onAdvertisement(A1, BATTERY, -60)
	clock[0] += mithermo._BATTERY_MAX_AGE + 1
@@@ NEW
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: clock[0])
	plugin._onAdvertisement(A1, BATTERY, -60)
	clock[0] += XiaomiThermoStat._BATTERY_MAX_AGE + 1
@@@ END

@@@ PATCH 48/78 | tests/test_decoder.py | change 48
@@@ OLD
from mithermo import decoder
from mithermo.decoder import ATC_UUID, BTHOME_UUID, Reading
@@@ NEW
from XiaomiThermoStat import decoder
from XiaomiThermoStat.decoder import ATC_UUID, BTHOME_UUID, Reading
@@@ END

@@@ PATCH 49/78 | tests/test_devices.py | change 49
@@@ OLD
from mithermo import devices
from mithermo.devices import Device
@@@ NEW
from XiaomiThermoStat import devices
from XiaomiThermoStat.devices import Device
@@@ END

@@@ PATCH 50/78 | tests/test_dialogs.py | change 50
@@@ OLD
from mithermo import dialogs
@@@ NEW
from XiaomiThermoStat import dialogs
@@@ END

@@@ PATCH 51/78 | tests/test_exporter.py | change 51
@@@ OLD
from mithermo import exporter
@@@ NEW
from XiaomiThermoStat import exporter
@@@ END

@@@ PATCH 52/78 | tests/test_formatter.py | change 52
@@@ OLD
from mithermo import formatter
from mithermo.decoder import Reading
from mithermo.store import Record
@@@ NEW
from XiaomiThermoStat import formatter
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import Record
@@@ END

@@@ PATCH 53/78 | tests/test_plugin_smoke.py | change 53
@@@ OLD
import mithermo  # noqa: E402
from mithermo import decoder  # noqa: E402
from mithermo.devices import Device  # noqa: E402
@@@ NEW
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
@@@ END

@@@ PATCH 54/78 | tests/test_plugin_smoke.py | change 54
@@@ OLD
	return mithermo.GlobalPlugin()
@@@ NEW
	return XiaomiThermoStat.GlobalPlugin()
@@@ END

@@@ PATCH 55/78 | tests/test_plugin_smoke.py | change 55
@@@ OLD
	monkeypatch.setattr(mithermo.time, "monotonic", lambda t=[plugin._lastStore[A1]]: t[0] + 601)
@@@ NEW
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda t=[plugin._lastStore[A1]]: t[0] + 601)
@@@ END

@@@ PATCH 56/78 | tests/test_plugin_smoke.py | change 56
@@@ OLD
	assert A1 not in plugin._latest and A1 not in plugin._lastStore
	again = mithermo.GlobalPlugin()
@@@ NEW
	assert A1 not in plugin._latest and A1 not in plugin._lastStore
	again = XiaomiThermoStat.GlobalPlugin()
@@@ END

@@@ PATCH 57/78 | tests/test_plugin_smoke.py | change 57
@@@ OLD
	plugin._onAdvertisement(A1, SD, -60)
	again = mithermo.GlobalPlugin()
@@@ NEW
	plugin._onAdvertisement(A1, SD, -60)
	again = XiaomiThermoStat.GlobalPlugin()
@@@ END

@@@ PATCH 58/78 | tests/test_plugin_smoke.py | change 58
@@@ OLD
	plugin = mithermo.GlobalPlugin()
	assert plugin.devices == [Device("AA:BB:CC:DD:EE:09")]
	assert mithermo.GlobalPlugin().devices == [Device("AA:BB:CC:DD:EE:09")]
@@@ NEW
	plugin = XiaomiThermoStat.GlobalPlugin()
	assert plugin.devices == [Device("AA:BB:CC:DD:EE:09")]
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device("AA:BB:CC:DD:EE:09")]
@@@ END

@@@ PATCH 59/78 | tests/test_plugin_smoke.py | change 59
@@@ OLD
	plugin._store.append(plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5)))
	again = mithermo.GlobalPlugin()
@@@ NEW
	plugin._store.append(plugin._latest[A1]._replace(when=plugin._latest[A1].when - timedelta(minutes=5)))
	again = XiaomiThermoStat.GlobalPlugin()
@@@ END

@@@ PATCH 60/78 | tests/test_plugin_smoke.py | change 60
@@@ OLD
	assert mithermo.defaultTemplateText(1) == "temperature: $temp degrees $unit\nhumidity $hum%\n$when"
	assert mithermo.defaultTemplateText(2).splitlines()[1].startswith("$device02: temperature $temp02")
@@@ NEW
	assert XiaomiThermoStat.defaultTemplateText(1) == "temperature: $temp degrees $unit\nhumidity $hum%\n$when"
	assert XiaomiThermoStat.defaultTemplateText(2).splitlines()[1].startswith("$device02: temperature $temp02")
@@@ END

@@@ PATCH 61/78 | tests/test_plugin_smoke.py | change 61
@@@ OLD
	assert mithermo._describeAge(seconds) == text
@@@ NEW
	assert XiaomiThermoStat._describeAge(seconds) == text
@@@ END

@@@ PATCH 62/78 | tests/test_scanner.py | change 62
@@@ OLD
from mithermo.scanner import Scanner
@@@ NEW
from XiaomiThermoStat.scanner import Scanner
@@@ END

@@@ PATCH 63/78 | tests/test_sensor_removal.py | change 63
@@@ OLD
import mithermo  # noqa: E402
from mithermo import decoder  # noqa: E402
from mithermo.decoder import Reading  # noqa: E402
from mithermo.devices import Device  # noqa: E402
from mithermo.store import ReadingStore, Record  # noqa: E402
@@@ NEW
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder  # noqa: E402
from XiaomiThermoStat.decoder import Reading  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import ReadingStore, Record  # noqa: E402
@@@ END

@@@ PATCH 64/78 | tests/test_sensor_removal.py | change 64
@@@ OLD
	again = mithermo.GlobalPlugin()
@@@ NEW
	again = XiaomiThermoStat.GlobalPlugin()
@@@ END

@@@ PATCH 65/78 | tests/test_settings.py | change 65
@@@ OLD
import mithermo  # noqa: E402
from mithermo import alerts, decoder, settings  # noqa: E402
from mithermo.devices import Device  # noqa: E402
@@@ NEW
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import alerts, decoder, settings  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
@@@ END

@@@ PATCH 66/78 | tests/test_settings.py | change 66
@@@ OLD
	p = mithermo.GlobalPlugin()
@@@ NEW
	p = XiaomiThermoStat.GlobalPlugin()
@@@ END

@@@ PATCH 67/78 | tests/test_settings.py | change 67
@@@ OLD
	from mithermo import defaultTemplateText
@@@ NEW
	from XiaomiThermoStat import defaultTemplateText
@@@ END

@@@ PATCH 68/78 | tests/test_stats.py | change 68
@@@ OLD
from mithermo import stats
from mithermo.stats import Fmt
from mithermo.store import Sample
@@@ NEW
from XiaomiThermoStat import stats
from XiaomiThermoStat.stats import Fmt
from XiaomiThermoStat.store import Sample
@@@ END

@@@ PATCH 69/78 | tests/test_stats_logic.py | change 69
@@@ OLD
from mithermo import stats
from mithermo.stats import Fmt
from mithermo.store import Sample
@@@ NEW
from XiaomiThermoStat import stats
from XiaomiThermoStat.stats import Fmt
from XiaomiThermoStat.store import Sample
@@@ END

@@@ PATCH 70/78 | tests/test_statswindow.py | change 70
@@@ OLD
import mithermo  # noqa: E402
from mithermo import decoder, stats, statswindow  # noqa: E402
from mithermo.devices import Device  # noqa: E402
from mithermo.store import Record  # noqa: E402
@@@ NEW
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder, stats, statswindow  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import Record  # noqa: E402
@@@ END

@@@ PATCH 71/78 | tests/test_statswindow.py | change 71
@@@ OLD
	return mithermo.GlobalPlugin()
@@@ NEW
	return XiaomiThermoStat.GlobalPlugin()
@@@ END

@@@ PATCH 72/78 | tests/test_statswindow.py | change 72
@@@ OLD
	assert CLIP[-1].startswith("<!DOCTYPE html>") and "Mithermo statistics" in CLIP[-1]
@@@ NEW
	assert CLIP[-1].startswith("<!DOCTYPE html>") and "XiaomiThermoStat statistics" in CLIP[-1]
@@@ END

@@@ PATCH 73/78 | tests/test_storage_interval.py | change 73
@@@ OLD
import mithermo  # noqa: E402
from mithermo import devices, intervals, settings  # noqa: E402
from mithermo.devices import Device  # noqa: E402
@@@ NEW
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import devices, intervals, settings  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
@@@ END

@@@ PATCH 74/78 | tests/test_storage_interval.py | change 74
@@@ OLD
	monkeypatch.setattr(mithermo.time, "monotonic", lambda: clock[0])
@@@ NEW
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: clock[0])
@@@ END

@@@ PATCH 75/78 | tests/test_storage_interval.py | change 75
@@@ OLD
	assert mithermo.GlobalPlugin().devices == [Device(A1, "Kitchen", "", 120)]
@@@ NEW
	assert XiaomiThermoStat.GlobalPlugin().devices == [Device(A1, "Kitchen", "", 120)]
@@@ END

@@@ PATCH 76/78 | tests/test_storage_interval.py | change 76
@@@ OLD
	p = mithermo.GlobalPlugin()
	assert conf["storeIntervalSeconds"] == 1800 and conf["storeIntervalMinutes"] == 0 and p._storeInterval == 1800.0
	conf.update(CONF_DEFAULTS)
	assert mithermo.GlobalPlugin()._storeInterval == 600.0
@@@ NEW
	p = XiaomiThermoStat.GlobalPlugin()
	assert conf["storeIntervalSeconds"] == 1800 and conf["storeIntervalMinutes"] == 0 and p._storeInterval == 1800.0
	conf.update(CONF_DEFAULTS)
	assert XiaomiThermoStat.GlobalPlugin()._storeInterval == 600.0
@@@ END

@@@ PATCH 77/78 | tests/test_store.py | change 77
@@@ OLD
from mithermo.decoder import Reading
from mithermo.store import HEADER, Record, ReadingStore
@@@ NEW
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import HEADER, Record, ReadingStore
@@@ END

@@@ PATCH 78/78 | tests/test_store_samples.py | change 78
@@@ OLD
from mithermo.decoder import Reading
from mithermo.store import ReadingStore, Record
@@@ NEW
from XiaomiThermoStat.decoder import Reading
from XiaomiThermoStat.store import ReadingStore, Record
@@@ END
