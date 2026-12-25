"""The battery voltage that a sensor in BTHome mode sends in a packet of its own."""
from stubs import CONF, UI  # noqa: E402
import XiaomiThermoStat  # noqa: E402
from XiaomiThermoStat import decoder, stats  # noqa: E402
from XiaomiThermoStat.devices import Device  # noqa: E402
from XiaomiThermoStat.store import Sample  # noqa: E402

from test_plugin_smoke import A1, A2, plugin  # noqa: E402,F401

# Captured from a LYWSD03MMC with pvvx firmware 5.9 in BTHome v2 mode.
DATA = {decoder.BTHOME_UUID: bytes.fromhex("40 00 97 01 61 02 32 0c 03 be 1e")}  # 97 %, 31.22 C, 78.70 %
BATTERY = {decoder.BTHOME_UUID: bytes.fromhex("40 00 9a 0c a4 0b 10 00 11 01")}  # 2980 mV, then two flags


def rows(plugin):
	return plugin._store.lines()


def test_decoding_of_the_two_packets():
	reading = decoder.decodeServiceData(DATA)
	assert (reading.temperature, reading.humidity, reading.batteryPct, reading.batteryMv) == (31.22, 78.7, 97, None)
	assert decoder.decodeServiceData(BATTERY) is None  # no temperature: not a reading
	assert decoder.decodeBatteryVoltage(BATTERY) == 2980
	assert decoder.decodeBatteryVoltage(DATA) is None


def test_other_packets_have_no_battery_voltage():
	assert decoder.decodeBatteryVoltage({}) is None
	assert decoder.decodeBatteryVoltage({decoder.ATC_UUID: b"x" * 13}) is None
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("41 00 9a 0c a4 0b")}) is None  # encrypted
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("40 00 9a 0c 10 00")}) is None  # 16 mV
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("40 00 9a 0c ff ff")}) is None  # 65 V
	assert decoder.decodeBatteryVoltage({decoder.BTHOME_UUID: bytes.fromhex("40 0c a4 0b")}) == 2980


def test_the_voltage_of_the_battery_packet_goes_into_the_next_rows(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A1, BATTERY, -60)
	assert rows(plugin) == [] if plugin.store.hasData() else True  # a battery packet alone stores nothing
	plugin._onAdvertisement(A1, DATA, -60)
	assert rows(plugin)[0].endswith(",97,2980")
	UI.clear()
	CONF["conf"]["XiaomiThermoStat"]["template"] = "$battery $mv"  # the battery is part of the template, not a command
	plugin.script_speakLatest(None)
	assert UI == ["97 2980"]


def test_an_old_voltage_is_not_used(plugin, monkeypatch):
	plugin.setDevices([Device(A1, "Kitchen")])
	clock = [1000.0]
	monkeypatch.setattr(XiaomiThermoStat.time, "monotonic", lambda: clock[0])
	plugin._onAdvertisement(A1, BATTERY, -60)
	clock[0] += XiaomiThermoStat._BATTERY_MAX_AGE + 1
	plugin._onAdvertisement(A1, DATA, -60)
	assert rows(plugin)[0].endswith(",97,")


def test_a_battery_packet_does_not_choose_or_follow_a_sensor(plugin):
	plugin._onAdvertisement(A1, BATTERY, -60)
	assert plugin.devices == [] and plugin.detectedSensors() == []
	plugin.setDevices([Device(A1, "Kitchen")])
	plugin._onAdvertisement(A2, BATTERY, -60)  # another sensor, not followed
	plugin._onAdvertisement(A2, DATA, -60)
	assert not plugin.store.hasData()


def test_the_voltages_are_kept_for_each_sensor(plugin):
	plugin.setDevices([Device(A1, "Kitchen"), Device(A2, "Hall")])
	plugin._onAdvertisement(A1, BATTERY, -60)
	plugin._onAdvertisement(A2, {decoder.BTHOME_UUID: bytes.fromhex("40 00 01 0c 90 0b")}, -60)  # 2960 mV
	plugin._onAdvertisement(A2, DATA, -60)
	plugin._onAdvertisement(A1, DATA, -60)
	assert sorted(row.split(",")[1] + row.split(",")[-1] for row in rows(plugin)) == [A1 + "2980", A2 + "2960"]


def test_the_statistics_show_the_latest_voltage():
	base = 1.8e9
	samples = [Sample(base + i * 600, A1, 20.0, 50.0, 97, 2980 - i) for i in range(30)]
	r = stats.compute(samples, [(A1, "K")], None, "24h", None, "readings", stats.Fmt(), True, base + 30 * 600)
	ids = [c[0] for c in stats.summaryColumns()]
	assert r.summary.cells(0)[ids.index("voltage")] == "2951 mV"
	assert r.summary.detail(0)[stats.summaryDetailHeaders().index("Battery voltage (mV)")] == 2951
	assert "mv" not in stats.READING_HIDDEN
