"""Decoders for the BLE advertisement payloads of the supported thermometers.

Pure Python: no NVDA and no BLE imports, so everything here can be tested anywhere.
Supported: BTHome v2 (unencrypted, service data UUID 0xFCD2) and the ATC1441 format
(13 bytes, service data UUID 0x181A) of the ATC / pvvx custom firmware.
"""

from typing import Dict, NamedTuple, Optional

BTHOME_UUID = "0000fcd2-0000-1000-8000-00805f9b34fb"
ATC_UUID = "0000181a-0000-1000-8000-00805f9b34fb"


class Reading(NamedTuple):
	temperature: float  # degrees Celsius
	humidity: float  # percent
	batteryPct: Optional[int] = None
	batteryMv: Optional[int] = None
	fmt: str = ""  # which format was decoded, for diagnostics


# BTHome v2 object id -> (data length in bytes, signed, factor, value name or None to skip).
# The ids of one advertisement are sorted ascending; a parser must stop at an id it does not
# know, because it cannot tell how long that object is.
_BTHOME_OBJECTS = {
	0x00: (1, False, 1, None),  # packet id
	0x01: (1, False, 1, "batteryPct"),
	0x02: (2, True, 0.01, "temperature"),
	0x03: (2, False, 0.01, "humidity"),
	0x04: (3, False, 0.01, None),  # pressure
	0x05: (3, False, 0.01, None),  # illuminance
	0x0C: (2, False, 0.001, "voltage"),  # volts
	0x0F: (1, False, 1, None),  # generic boolean
	0x10: (1, False, 1, None),  # power (boolean)
	0x11: (1, False, 1, None),  # opening (boolean)
	0x2E: (1, False, 1, "humidity"),  # humidity, 1 % resolution
}

# A coin cell measured by the sensor: anything outside this is not a battery voltage.
_MIN_MV, _MAX_MV = 1500, 4500

_BTHOME_FLAG_ENCRYPTED = 0x01
_BTHOME_FLAG_MAC_INCLUDED = 0x02


def _plausible(temperature: float, humidity: float, batteryPct: Optional[int]) -> bool:
	if not -40.0 <= temperature <= 100.0:
		return False
	if not 0.0 <= humidity <= 100.0:
		return False
	return batteryPct is None or 0 <= batteryPct <= 100


def _parseBtHome(data: bytes) -> Optional[Dict[str, float]]:
	"""The values of the objects of BTHome v2 service data (the bytes after the UUID), or None if it is not a
	plain BTHome v2 packet."""
	if not data:
		return None
	info = data[0]
	if info & _BTHOME_FLAG_ENCRYPTED or (info >> 5) != 2:
		return None
	pos = 1
	if info & _BTHOME_FLAG_MAC_INCLUDED:
		pos += 6
	values: Dict[str, float] = {}
	while pos < len(data):
		spec = _BTHOME_OBJECTS.get(data[pos])
		if spec is None:
			break
		length, signed, factor, name = spec
		raw = data[pos + 1:pos + 1 + length]
		if len(raw) < length:
			break
		if name is not None:
			values.setdefault(name, round(int.from_bytes(raw, "little", signed=signed) * factor, 3))
		pos += 1 + length
	return values


def decodeBtHome(data: bytes) -> Optional[Reading]:
	"""Decode the service data of UUID 0xFCD2 (the bytes after the UUID)."""
	values = _parseBtHome(data)
	if values is None or "temperature" not in values or "humidity" not in values:
		return None
	batteryPct = int(values["batteryPct"]) if "batteryPct" in values else None
	batteryMv = int(round(values["voltage"] * 1000)) if "voltage" in values else None
	if not _plausible(values["temperature"], values["humidity"], batteryPct):
		return None
	return Reading(values["temperature"], values["humidity"], batteryPct, batteryMv, "BTHome v2")


def decodeAtc1441(data: bytes) -> Optional[Reading]:
	"""Decode the 13 byte ATC1441 frame (big-endian, temperature in 0.1 degree)."""
	if len(data) != 13:
		return None
	temperature = int.from_bytes(data[6:8], "big", signed=True) / 10.0
	humidity = data[8]
	batteryPct = data[9]
	batteryMv = int.from_bytes(data[10:12], "big")
	if not _plausible(temperature, humidity, batteryPct):
		return None
	return Reading(temperature, float(humidity), batteryPct, batteryMv, "ATC1441")


def decodeServiceData(serviceData: Dict[str, bytes]) -> Optional[Reading]:
	"""Decode the service data dictionary of one advertisement (keys: lowercase 128-bit UUIDs)."""
	data = serviceData.get(BTHOME_UUID)
	if data is not None:
		reading = decodeBtHome(bytes(data))
		if reading is not None:
			return reading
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
