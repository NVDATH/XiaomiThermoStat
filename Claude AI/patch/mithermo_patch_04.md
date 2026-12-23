# Mithermo patch set 4: scanner passes the advertised name (the other files of this set are whole-file replacements)

@@@ PATCH 1/4 | scanner.py | Pass the advertised name
@@@ OLD
		onAdvertisement: Callable[[str, Dict[str, bytes], Optional[int]], None],
@@@ NEW
		onAdvertisement: Callable[[str, Dict[str, bytes], Optional[int], Optional[str]], None],
@@@ END

@@@ PATCH 2/4 | scanner.py | Pass the advertised name (2)
@@@ OLD
			self._onAdvertisement(device.address, advertisementData.service_data, advertisementData.rssi)
@@@ NEW
			self._onAdvertisement(
				device.address,
				advertisementData.service_data,
				advertisementData.rssi,
				getattr(advertisementData, "local_name", None),
			)
@@@ END

@@@ PATCH 3/4 | test_scanner.py | Fake advertisement with a name
@@@ OLD
SimpleNamespace(service_data={"u": b"\x01"}, rssi=-50))
@@@ NEW
SimpleNamespace(service_data={"u": b"\x01"}, rssi=-50, local_name="ATC_1"))
@@@ END

@@@ PATCH 4/4 | test_scanner.py | Expect the name
@@@ OLD
assert got == [("AA:BB", {"u": b"\x01"}, -50)] and failures == []
@@@ NEW
assert got == [("AA:BB", {"u": b"\x01"}, -50, "ATC_1")] and failures == []
@@@ END
