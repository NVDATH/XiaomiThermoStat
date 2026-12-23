# XiaomiThermoStat patch 31: fill gaps from the memory of a sensor

New files (copy first): importer.py, test_importer.py
Files to open: devices.py, deviceclient.py, store.py, __init__.py, sensorsdialog.py

@@@ PATCH 1/13 | addon/globalPlugins/XiaomiThermoStat/devices.py | Option of a sensor
@@@ OLD
sorted by name

	def infoValue
@@@ NEW
sorted by name
	importMemory: bool = False  # fill gaps from the memory of the sensor when NVDA starts

	def infoValue
@@@ END

@@@ PATCH 2/13 | addon/globalPlugins/XiaomiThermoStat/devices.py | Load it
@@@ OLD
			address, str(item.get("name", "")), str(item.get("bleName", "")), interval, mode, limits, _loadInfo(item)
@@@ NEW
			address, str(item.get("name", "")), str(item.get("bleName", "")), interval, mode, limits, _loadInfo(item),
			item.get("import") is True
@@@ END

@@@ PATCH 3/13 | addon/globalPlugins/XiaomiThermoStat/devices.py | Save it
@@@ OLD
				**({"info": dict(d.info)} if d.info else {}),
@@@ NEW
				**({"info": dict(d.info)} if d.info else {}),
				**({"import": True} if d.importMemory else {}),
@@@ END

@@@ PATCH 4/13 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Timeouts of the memory
@@@ OLD
MEMORY_TIMEOUT = 30.0  # for all the records
@@@ NEW
MEMORY_TIMEOUT = 5.0  # without a new record
MEMORY_LIMIT = 80.0  # for all the records
@@@ END

@@@ PATCH 5/13 | addon/globalPlugins/XiaomiThermoStat/deviceclient.py | Count from the answers, wait while records come
@@@ OLD
			if records:
				await client.write_gatt_char(
					CHARACTERISTIC, bytes([devicecfg.CMD_MEMORY, records & 255, records >> 8]), response=True
				)
				try:
					await asyncio.wait_for(memoryEnd.wait(), MEMORY_TIMEOUT)
				except asyncio.TimeoutError:
					pass  # what came is shown
@@@ NEW
			# records may be a function of the answers: how many to ask for.
			count = records(dict(replies)) if callable(records) else records
			if count:
				await client.write_gatt_char(
					CHARACTERISTIC, bytes([devicecfg.CMD_MEMORY, count & 255, count >> 8]), response=True
				)
				deadline = asyncio.get_running_loop().time() + MEMORY_LIMIT
				while asyncio.get_running_loop().time() < deadline:
					received = len(memory)
					try:
						await asyncio.wait_for(memoryEnd.wait(), MEMORY_TIMEOUT)
						break
					except asyncio.TimeoutError:
						if len(memory) == received:
							break  # nothing more comes: what came is used
@@@ END

@@@ PATCH 6/13 | addon/globalPlugins/XiaomiThermoStat/store.py | Add past readings
@@@ OLD
	def archive(self, now
@@@ NEW
	def merge(self, address: str, samples, interval: float) -> int:
		"""Adds readings of the past: samples of (time, temperature, humidity, millivolts). Only those are added whose
		storage interval has no reading yet. The month files are rewritten in time order, because the newest reading is
		taken from the end of a file. Returns how many were added. Raises OSError."""
		address = address.upper()
		months: Dict[str, list] = {}
		for sample in sorted(samples):
			months.setdefault(monthKey(sample[0]), []).append(sample)
		added = 0
		with self._fileLock:
			folder = self._sensorFolder(address)
			os.makedirs(folder, exist_ok=True)
			for month, items in months.items():
				path = os.path.join(folder, month + ".csv")
				if not os.path.exists(path) and os.path.exists(path + ".gz"):
					self._unarchive(path)
				rows = []
				for line in _lines(path) if os.path.exists(path) else []:
					sample = _parseSample(line)
					if sample is not None:
						rows.append((sample.when, line))
				used = {int(when // interval) for when, line in rows}
				new = 0
				for when, temperature, humidity, millivolts in items:
					bucket = int(when // interval)
					if bucket in used:
						continue
					used.add(bucket)
					new += 1
					rows.append((when, ",".join([
						datetime.fromtimestamp(when).astimezone().isoformat(timespec="seconds"), address,
						"%.2f" % temperature, "%.2f" % humidity, "", str(millivolts),
					])))
				if not new:
					continue
				rows.sort(key=lambda row: row[0])
				with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
					f.write("".join(line + "\n" for line in [_HEADER_LINE] + [row[1] for row in rows]))
				os.replace(path + ".tmp", path)
				with self._lock:
					self._months.pop((address, month), None)
					self._firsts.pop(address, None)
				added += new
		return added

	def archive(self, now
@@@ END

@@@ PATCH 7/13 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Import the module
@@@ OLD
from . import alerts, alertsounds, decoder, devices, diagnostics, formatter
@@@ NEW
from . import alerts, alertsounds, decoder, devices, diagnostics, formatter, importer
@@@ END

@@@ PATCH 8/13 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Import when NVDA starts
@@@ OLD
		if section["autoStart"]:
			self._startScanning()
@@@ NEW
		self._importThread: Optional[threading.Thread] = None
		self._importCancel = threading.Event()
		if section["autoStart"]:
			self._startScanning()
			wanted = [device for device in self._devices if device.importMemory]
			if wanted:
				self.importMemory(wanted)
@@@ END

@@@ PATCH 9/13 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Stop it at exit
@@@ OLD
			self._unregisterSettings()
@@@ NEW
			self._unregisterSettings()
			self._importCancel.set()
@@@ END

@@@ PATCH 10/13 | addon/globalPlugins/XiaomiThermoStat/__init__.py | Import and its messages
@@@ OLD
	def bleDevice(self, address: str):
@@@ NEW
	def importMemory(self, items: List[Device], manual: bool = False) -> None:
		"""Fills gaps of these sensors from their memory, in a thread. manual: the user asked for it now, so every
		outcome is spoken; otherwise only what is worth knowing."""
		if self._importThread is not None and self._importThread.is_alive():
			# Translators: Spoken when an import from the memory of the sensors is asked for while one runs.
			ui.message(_("An import is still running"))
			return
		sensors = [(device, device.interval or self._storeInterval) for device in items]

		def report(device, status, count):
			queueHandler.queueFunction(queueHandler.eventQueue, self._reportImport, device, status, count, manual)

		self._importThread = threading.Thread(
			target=self._import, args=(sensors, report), name="XiaomiThermoStatImport", daemon=True
		)
		self._importThread.start()

	def _import(self, sensors, report) -> None:
		try:
			importer.run(self._store, sensors, self.bleDevice, report, self._importCancel, self.diagnostic)
		except Exception:
			log.error("XiaomiThermoStat: could not import from the memory of a sensor", exc_info=True)

	def _reportImport(self, device: Device, status: str, count: int, manual: bool) -> None:
		position = next((i for i, d in enumerate(self._devices) if d.address == device.address), 0)
		name = deviceLabel(device, position)
		if status == importer.ADDED:
			if not count and not manual:
				return
			# Translators: Spoken after an import. {name} is the sensor, {count} the number of readings.
			text = ngettext(
				"{name}: {count} reading added from its memory", "{name}: {count} readings added from its memory", count
			).format(name=name, count=count)
		elif status == importer.NO_CLOCK:
			# Translators: Spoken when nothing can be imported. {name} is the sensor.
			text = _("{name}: its clock is not set, nothing was imported").format(name=name)
		elif not manual:
			return
		elif status == importer.OFF:
			# Translators: Spoken when nothing can be imported. {name} is the sensor.
			text = _("{name}: memory recording is off").format(name=name)
		else:
			# Translators: Spoken when the memory of a sensor could not be read. {name} is the sensor.
			text = _("{name}: the memory could not be read").format(name=name)
		ui.message(text)

	def bleDevice(self, address: str):
@@@ END

@@@ PATCH 11/13 | addon/globalPlugins/XiaomiThermoStat/sensorsdialog.py | Check box of the selected sensor
@@@ OLD
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the dialog of the sensors that opens the list of detected sensors.
@@@ NEW
		# Translators: Label of a check box in the dialog of the sensors; it belongs to the selected sensor.
		self.importCheck = sHelper.addItem(wx.CheckBox(self, label=_("&Fill gaps from its memory when NVDA starts")))
		self.importCheck.Bind(wx.EVT_CHECKBOX, self.onImportCheck)
		self.deviceList.Bind(wx.EVT_LIST_ITEM_FOCUSED, self.onDeviceFocused)
		if self._pending:
			self.importCheck.SetValue(self._pending[0].importMemory)
		else:
			self.importCheck.Disable()
		bHelper = sHelper.addItem(guiHelper.ButtonHelper(orientation=wx.HORIZONTAL))
		# Translators: Label of a button in the dialog of the sensors that opens the list of detected sensors.
@@@ END

@@@ PATCH 12/13 | addon/globalPlugins/XiaomiThermoStat/sensorsdialog.py | Import now button
@@@ OLD
		sHelper.addDialogDismissButtons
@@@ NEW
		# Translators: Label of a button that fills gaps of the selected sensor from its memory at once.
		self.importButton = bHelper.addButton(self, label=_("Import memory no&w"))
		self.importButton.Bind(wx.EVT_BUTTON, self.onImportNow)
		sHelper.addDialogDismissButtons
@@@ END

@@@ PATCH 13/13 | addon/globalPlugins/XiaomiThermoStat/sensorsdialog.py | Handlers
@@@ OLD
	def onDeviceKey(self, evt):
@@@ NEW
	def onDeviceFocused(self, evt):
		index = evt.GetIndex()
		if 0 <= index < len(self._pending):
			self.importCheck.Enable(True)
			self.importCheck.SetValue(self._pending[index].importMemory)
		evt.Skip()

	def onImportCheck(self, evt):
		index = self.deviceList.GetFirstSelected()
		if 0 <= index < len(self._pending):
			self._pending[index] = self._pending[index]._replace(importMemory=bool(self.importCheck.GetValue()))

	def onImportNow(self, evt):
		index = self.deviceList.GetFirstSelected()
		if self._plugin is None or not 0 <= index < len(self._pending):
			return
		# Translators: Spoken when an import from the memory of a sensor starts.
		ui.message(_("Importing in the background"))
		self._plugin.importMemory([self._pending[index]], manual=True)

	def onDeviceKey(self, evt):
@@@ END
