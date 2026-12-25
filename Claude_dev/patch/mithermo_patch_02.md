# Mithermo patch set 2: remove the temporary diagnostics, regression test with the real packet

@@@ PATCH 1/11 | __init__.py | Remove TEMP constants
@@@ OLD
_MAX_UNDECODED_LOGGED = 10  # TEMP
_MAX_SHAPES_LOGGED = 6  # TEMP
_MAX_SEEN_SENSORS = 50
@@@ NEW
_MAX_SEEN_SENSORS = 50
@@@ END

@@@ PATCH 2/11 | __init__.py | Remove TEMP state
@@@ OLD
		self._failureLogged = False
		self._firstLogged = False  # TEMP
		self._undecoded = set()  # TEMP
		self._shapes = set()  # TEMP
@@@ NEW
		self._failureLogged = False
@@@ END

@@@ PATCH 3/11 | __init__.py | Remove TEMP payload and undecoded logging
@@@ OLD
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
			if reading is None:
				# TEMP: show the raw payload once per device, to learn what the sensor really sends.
				for uuid in (decoder.BTHOME_UUID, decoder.ATC_UUID):
					if (
						uuid in serviceData
						and address not in self._undecoded
						and len(self._undecoded) < _MAX_UNDECODED_LOGGED
					):
						self._undecoded.add(address)
						log.info(
							f"Mithermo: TEMP undecoded address={address} uuid={uuid[4:8]} "
							f"data={bytes(serviceData[uuid]).hex()}"
						)
				return
@@@ NEW
			address = address.upper()
			if reading is None:
				return
@@@ END

@@@ PATCH 4/11 | __init__.py | Remove TEMP selected line
@@@ OLD
				self._deviceAddress = address
				log.info(f"Mithermo: TEMP selected address={address}")  # TEMP
@@@ NEW
				self._deviceAddress = address
@@@ END

@@@ PATCH 5/11 | __init__.py | Remove TEMP first reading line
@@@ OLD
			self._latest = record
			if not self._firstLogged:  # TEMP
				self._firstLogged = True
				log.info(
					f"Mithermo: TEMP first reading address={address} fmt={reading.fmt} rssi={rssi} "
					f"t={reading.temperature} h={reading.humidity} "
					f"batt={reading.batteryPct}% {reading.batteryMv}mV"
				)
@@@ NEW
			self._latest = record
@@@ END

@@@ PATCH 6/11 | __init__.py | Remove TEMP stored line
@@@ OLD
				self._store.append(record)
				log.info(f"Mithermo: TEMP stored t={reading.temperature} h={reading.humidity}")  # TEMP
@@@ NEW
				self._store.append(record)
@@@ END

@@@ PATCH 7/11 | __init__.py | Remove TEMP scanning started line
@@@ OLD
		self._scanner.start()
		log.info("Mithermo: TEMP scanning started")  # TEMP
@@@ NEW
		self._scanner.start()
@@@ END

@@@ PATCH 8/11 | __init__.py | Remove TEMP scanning stopped line
@@@ OLD
			self._scanner.stop()
			log.info("Mithermo: TEMP scanning stopped")  # TEMP
@@@ NEW
			self._scanner.stop()
@@@ END

@@@ PATCH 9/11 | test_plugin_smoke.py | Remove the TEMP undecoded test
@@@ OLD


def test_undecoded_payload_is_logged_once_with_hex(plugin):
	bad = {decoder.BTHOME_UUID: bytes.fromhex("41 aa bb")}
	plugin._onAdvertisement("AA:BB:CC:DD:EE:03", bad, -70)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:03", bad, -70)
	lines = [m for _, m in LOG if "TEMP undecoded" in m]
	assert len(lines) == 1 and "41aabb" in lines[0]
@@@ NEW
@@@ END

@@@ PATCH 10/11 | test_plugin_smoke.py | Remove the TEMP payload test
@@@ OLD


def test_payload_shapes_are_logged_once_per_shape_for_the_selected_sensor(plugin):
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", SD, -60)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:01", OTHER, -60)
	plugin._onAdvertisement("AA:BB:CC:DD:EE:02", SD, -50)
	lines = [m for _, m in LOG if "TEMP payload" in m]
	assert len(lines) == 2 and "decoded=True" in lines[0]
	assert "data=400005015f02ca0803bf130c0b0c" in lines[0]
@@@ NEW
@@@ END

@@@ PATCH 11/11 | test_decoder.py | Regression test with the real pvvx BTHome packet
@@@ OLD
	assert r == Reading(22.5, 50.55, 95, 3083, "BTHome v2")
@@@ NEW
	assert r == Reading(22.5, 50.55, 95, 3083, "BTHome v2")


def test_bthome_real_pvvx_packet_has_no_voltage():
	# Captured from a LYWSD03MMC with pvvx firmware 5.9: packet id, battery, temperature, humidity.
	r = decoder.decodeBtHome(bytes.fromhex("40 00 bc 01 64 02 1d 0c 03 b0 1e"))
	assert r == Reading(31.01, 78.56, 100, None, "BTHome v2")
@@@ END
