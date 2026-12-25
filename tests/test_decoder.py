from XiaomiThermoStat import decoder
from XiaomiThermoStat.decoder import ATC_UUID, BTHOME_UUID, Reading

# info 0x40 (BTHome v2, plain), packet id 5, battery 95 %, 22.50 C, 50.55 %, 3083 mV
BTHOME_FULL = bytes.fromhex("40 00 05 01 5f 02 ca 08 03 bf 13 0c 0b 0c")
# ATC1441: mac, 21.0 C, 42 %, 88 %, 2900 mV, counter
ATC_FRAME = bytes.fromhex("a4c1388c4193 00d2 2a 58 0b54 07")


def test_bthome_full():
	r = decoder.decodeBtHome(BTHOME_FULL)
	assert r == Reading(22.5, 50.55, 95, 3083, "BTHome v2")


def test_bthome_real_pvvx_packet_has_no_voltage():
	# Captured from a LYWSD03MMC with pvvx firmware 5.9: packet id, battery, temperature, humidity.
	r = decoder.decodeBtHome(bytes.fromhex("40 00 bc 01 64 02 1d 0c 03 b0 1e"))
	assert r == Reading(31.01, 78.56, 100, None, "BTHome v2")


def test_bthome_without_voltage_and_negative_temperature():
	r = decoder.decodeBtHome(bytes.fromhex("40 01 64 02 9c ff 03 10 27"))
	assert r.temperature == -1.0 and r.humidity == 100.0 and r.batteryPct == 100 and r.batteryMv is None


def test_bthome_short_humidity_object():
	r = decoder.decodeBtHome(bytes.fromhex("40 02 c4 09 2e 37"))
	assert r.temperature == 25.0 and r.humidity == 55.0


def test_bthome_stops_at_unknown_object_and_keeps_earlier_values():
	r = decoder.decodeBtHome(bytes.fromhex("40 02 ca 08 03 bf 13 ee 01 02 03"))
	assert r.temperature == 22.5 and r.humidity == 50.55


def test_bthome_rejects_encrypted_wrong_version_truncated_empty():
	assert decoder.decodeBtHome(b"") is None
	assert decoder.decodeBtHome(bytes.fromhex("41 02 ca 08 03 bf 13")) is None
	assert decoder.decodeBtHome(bytes.fromhex("20 02 ca 08 03 bf 13")) is None
	assert decoder.decodeBtHome(bytes.fromhex("40 02 ca 08 03 bf")) is None
	assert decoder.decodeBtHome(bytes.fromhex("40 02 ca 08")) is None


def test_bthome_skips_embedded_mac():
	r = decoder.decodeBtHome(bytes.fromhex("42 112233445566 02 ca 08 03 bf 13"))
	assert r.temperature == 22.5


def test_bthome_rejects_implausible_values():
	assert decoder.decodeBtHome(bytes.fromhex("40 02 ff 7f 03 bf 13")) is None  # 327.67 C


def test_atc1441():
	assert decoder.decodeAtc1441(ATC_FRAME) == Reading(21.0, 42.0, 88, 2900, "ATC1441")


def test_atc1441_negative_and_bad_length():
	frame = bytearray(ATC_FRAME)
	frame[6:8] = (-55 & 0xFFFF).to_bytes(2, "big")
	assert decoder.decodeAtc1441(bytes(frame)).temperature == -5.5
	assert decoder.decodeAtc1441(ATC_FRAME[:12]) is None
	assert decoder.decodeAtc1441(ATC_FRAME + b"\x00\x00") is None


def test_service_data_prefers_bthome_and_falls_back():
	assert decoder.decodeServiceData({BTHOME_UUID: BTHOME_FULL, ATC_UUID: ATC_FRAME}).fmt == "BTHome v2"
	assert decoder.decodeServiceData({ATC_UUID: ATC_FRAME}).fmt == "ATC1441"
	assert decoder.decodeServiceData({BTHOME_UUID: b"\x41", ATC_UUID: ATC_FRAME}).fmt == "ATC1441"
	assert decoder.decodeServiceData({"0000fe9f-0000-1000-8000-00805f9b34fb": b"x"}) is None
	assert decoder.decodeServiceData({}) is None
