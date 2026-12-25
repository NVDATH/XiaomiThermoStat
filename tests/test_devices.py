import json

from XiaomiThermoStat import devices
from XiaomiThermoStat.devices import Device


def test_missing_and_damaged_files_give_an_empty_list(tmp_path):
	assert devices.load(str(tmp_path / "none.json")) == []
	bad = tmp_path / "bad.json"
	bad.write_text("{not json", encoding="utf-8")
	assert devices.load(str(bad)) == []
	bad.write_text('["a"]', encoding="utf-8")
	assert devices.load(str(bad)) == []


def test_roundtrip_keeps_order_names_and_unicode(tmp_path):
	path = str(tmp_path / "sub" / "devices.json")
	items = [Device("AA:BB:CC:DD:EE:02", "ห้องนอน", "ATC_DDEE02"), Device("AA:BB:CC:DD:EE:01")]
	devices.save(path, items)
	assert devices.load(path) == items
	assert not (tmp_path / "sub" / "devices.json.tmp").exists()


def test_load_cleans_up_addresses_and_skips_duplicates_and_junk(tmp_path):
	path = tmp_path / "d.json"
	path.write_text(json.dumps({"devices": [
		{"address": "aa:bb", "name": "A"}, {"address": "AA:BB", "name": "again"}, {"address": ""}, 5,
		{"name": "no address"}]}), encoding="utf-8")
	assert devices.load(str(path)) == [Device("AA:BB", "A", "")]


def test_the_alerts_of_a_sensor_roundtrip_and_damaged_entries_mean_the_default(tmp_path):
	path = str(tmp_path / "d.json")
	items = [
		Device("AA:01", "A", "", 0, devices.MODE_OWN, devices.Limits(tempHigh=30.0, humLow=25.5)),
		Device("AA:02", "B", "", 0, devices.MODE_OFF),
		Device("AA:03"),
	]
	devices.save(path, items)
	assert devices.load(path) == items
	data = json.load(open(path, encoding="utf-8"))
	data["devices"][0]["alerts"] = {"mode": "sometimes", "tempHigh": "hot", "humLow": True, "humHigh": 70}
	data["devices"][1]["alerts"] = "off"
	del data["devices"][2]["alerts"]
	json.dump(data, open(path, "w", encoding="utf-8"))
	loaded = devices.load(path)
	assert loaded[0] == Device("AA:01", "A", "", 0, devices.MODE_DEFAULT, devices.Limits(humHigh=70.0))
	assert loaded[1] == Device("AA:02", "B") and loaded[2] == Device("AA:03")
