# Mithermo patch 09: battery voltage (mV) from the separate BTHome battery packets

Apply the set once, in Notepad++, with the files below open. One NEW FILE (a test) is a separate attachment.

@@@ PATCH 1/16 | addon/globalPlugins/mithermo/decoder.py | decoder: the BTHome objects 0x10 and 0x11 (one byte, not used)
@@@ OLD
	0x0F: (1, False, 1, None),  # generic boolean
@@@ NEW
	0x0F: (1, False, 1, None),  # generic boolean
	0x10: (1, False, 1, None),  # power (boolean)
	0x11: (1, False, 1, None),  # opening (boolean)
@@@ END

@@@ PATCH 2/16 | addon/globalPlugins/mithermo/decoder.py | decoder: the parsing of the objects is a function of its own
@@@ OLD
def decodeBtHome(data: bytes) -> Optional[Reading]:
	"""Decode the service data of UUID 0xFCD2 (the bytes after the UUID)."""
	if not data:
		return None
@@@ NEW
def _parseBtHome(data: bytes) -> Optional[Dict[str, float]]:
	"""The values of the objects of BTHome v2 service data (the bytes after the UUID), or None if it is not a
	plain BTHome v2 packet."""
	if not data:
		return None
@@@ END

@@@ PATCH 3/16 | addon/globalPlugins/mithermo/decoder.py | decoder: decodeBtHome uses the parsed values
@@@ OLD
	if "temperature" not in values or "humidity" not in values:
		return None
	batteryPct = int(values["batteryPct"]) if "batteryPct" in values else None
@@@ NEW
	return values


def decodeBtHome(data: bytes) -> Optional[Reading]:
	"""Decode the service data of UUID 0xFCD2 (the bytes after the UUID)."""
	values = _parseBtHome(data)
	if values is None or "temperature" not in values or "humidity" not in values:
		return None
	batteryPct = int(values["batteryPct"]) if "batteryPct" in values else None
@@@ END

@@@ PATCH 4/16 | addon/globalPlugins/mithermo/decoder.py | decoder: the battery voltage of the packets that have no temperature
@@@ OLD
	data = serviceData.get(ATC_UUID)
	if data is not None:
		return decodeAtc1441(bytes(data))
	return None
@@@ NEW
	data = serviceData.get(ATC_UUID)
	if data is not None:
		return decodeAtc1441(bytes(data))
	return None


def decodeBatteryVoltage(serviceData: Dict[str, bytes]) -> Optional[int]:
	"""The battery voltage in millivolts of a BTHome v2 packet that carries it, or None.

	A sensor in BTHome mode sends the voltage in a packet of its own, between the packets with the
	temperature and the humidity, for example 40 00 9a 0c a4 0b 10 00 11 01: packet id, 2980 mV, two flags."""
	data = serviceData.get(BTHOME_UUID)
	if data is None:
		return None
	values = _parseBtHome(bytes(data))
	if values is None or "voltage" not in values:
		return None
	millivolts = int(round(values["voltage"] * 1000))
	return millivolts if _MIN_MV <= millivolts <= _MAX_MV else None
@@@ END

@@@ PATCH 5/16 | addon/globalPlugins/mithermo/decoder.py | decoder: plausible battery voltages
@@@ OLD
_BTHOME_FLAG_ENCRYPTED = 0x01
@@@ NEW
# A coin cell measured by the sensor: anything outside this is not a battery voltage.
_MIN_MV, _MAX_MV = 1500, 4500

_BTHOME_FLAG_ENCRYPTED = 0x01
@@@ END

@@@ PATCH 6/16 | addon/globalPlugins/mithermo/__init__.py | plugin: how long a heard battery voltage is used
@@@ OLD
_MAX_SEEN_SENSORS = 50
@@@ NEW
_MAX_SEEN_SENSORS = 50
# A battery voltage heard in a packet of its own is added to the readings of the next hour at most.
_BATTERY_MAX_AGE = 3600.0
@@@ END

@@@ PATCH 7/16 | addon/globalPlugins/mithermo/__init__.py | plugin: state of the battery voltages
@@@ OLD
		self._failureLogged = False
		# The followed sensors; the tuple is replaced as a whole, so the scanner thread can read it safely.
@@@ NEW
		self._failureLogged = False
		# The latest battery voltage of each sensor, heard in a packet of its own: address -> (mV, time heard).
		self._battery: Dict[str, Tuple[int, float]] = {}
		# The followed sensors; the tuple is replaced as a whole, so the scanner thread can read it safely.
@@@ END

@@@ PATCH 8/16 | addon/globalPlugins/mithermo/__init__.py | plugin: use the battery voltage of its own packets
@@@ OLD
			reading = decoder.decodeServiceData(serviceData)
			if reading is None:
				return
			address = address.upper()
			record = Record(datetime.now().astimezone(), address, reading)
@@@ NEW
			address = address.upper()
			reading = decoder.decodeServiceData(serviceData)
			if reading is None:
				# A sensor in BTHome mode sends the battery voltage in a packet of its own: keep it for the
				# readings that come next.
				millivolts = decoder.decodeBatteryVoltage(serviceData)
				if millivolts is not None and (address in self._battery or len(self._battery) < _MAX_SEEN_SENSORS):
					self._battery[address] = (millivolts, time.monotonic())
				return
			known = self._battery.get(address)
			if reading.batteryMv is None and known is not None and time.monotonic() - known[1] <= _BATTERY_MAX_AGE:
				reading = reading._replace(batteryMv=known[0])
			record = Record(datetime.now().astimezone(), address, reading)
@@@ END

@@@ PATCH 9/16 | addon/globalPlugins/mithermo/stats.py | stats: the battery voltage in the summary
@@@ OLD
	battery: Optional[int] = None
	drain: Optional[float] = None
@@@ NEW
	battery: Optional[int] = None
	batteryMv: Optional[int] = None
	drain: Optional[float] = None
@@@ END

@@@ PATCH 10/16 | addon/globalPlugins/mithermo/stats.py | stats: latest battery voltage of the period
@@@ OLD
	battery, drain, daysLeft = batteryEstimate(samples if batterySamples is None else batterySamples)
@@@ NEW
	battery, drain, daysLeft = batteryEstimate(samples if batterySamples is None else batterySamples)
	voltages = [s.batteryMv for s in samples if s.batteryMv is not None]
@@@ END

@@@ PATCH 11/16 | addon/globalPlugins/mithermo/stats.py | stats: the voltage goes into the summary
@@@ OLD
		battery=battery,
@@@ NEW
		battery=battery,
		batteryMv=voltages[-1] if voltages else None,
@@@ END

@@@ PATCH 12/16 | addon/globalPlugins/mithermo/stats.py | stats: the voltage is shown by default in the readings
@@@ OLD
READING_HIDDEN = ("mv",)
@@@ NEW
READING_HIDDEN = ()
@@@ END

@@@ PATCH 13/16 | addon/globalPlugins/mithermo/stats.py | stats: column of the battery voltage
@@@ OLD
		("battery", _("Battery"), 80),
		# Translators: Column header of the summary list of the statistics window.
		("drain", _("Battery use"), 100),
@@@ NEW
		("battery", _("Battery"), 80),
		# Translators: Column header of the summary list of the statistics window.
		("voltage", _("Battery voltage"), 110),
		# Translators: Column header of the summary list of the statistics window.
		("drain", _("Battery use"), 100),
@@@ END

@@@ PATCH 14/16 | addon/globalPlugins/mithermo/stats.py | stats: cell of the battery voltage
@@@ OLD
		"battery": "" if s.battery is None else "%d%%" % s.battery,
@@@ NEW
		"battery": "" if s.battery is None else "%d%%" % s.battery,
		"voltage": "" if s.batteryMv is None else "%d mV" % s.batteryMv,
@@@ END

@@@ PATCH 15/16 | addon/globalPlugins/mithermo/stats.py | stats: header of the battery voltage in the detailed export
@@@ OLD
		_("Battery (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery use (points/day)"),
@@@ NEW
		_("Battery (%)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery voltage (mV)"),
		# Translators: Extra column header of the exports of the summary with detailed values. C is degrees Celsius.
		_("Battery use (points/day)"),
@@@ END

@@@ PATCH 16/16 | addon/globalPlugins/mithermo/stats.py | stats: value of the battery voltage in the detailed export
@@@ OLD
		s.battery,
		_round(s.drain),
@@@ NEW
		s.battery,
		s.batteryMv,
		_round(s.drain),
@@@ END
