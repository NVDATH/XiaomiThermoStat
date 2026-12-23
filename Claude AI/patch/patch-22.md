# Patch 22: hardware name of B1.5 and a test with the real configuration of MyThermo2

Files to open in Notepad++ before applying: devicecfg.py, test_devicecfg.py

@@@ PATCH 1/2 | addon/globalPlugins/XiaomiThermoStat/devicecfg.py | Raw 10 is B1.5 (the web page says so for MyThermo2)
@@@ OLD
9: "MJWSD05MMC", 14: "LYWSD03MMC B1.1",
@@@ NEW
9: "MJWSD05MMC", 10: "LYWSD03MMC B1.5", 14: "LYWSD03MMC B1.1",
@@@ END

@@@ PATCH 2/2 | tests/test_devicecfg.py | Test: the real configuration and clock of MyThermo2
@@@ OLD
def test_a_clock_that_was_never_set_is_said_so():
@@@ NEW
def test_the_real_configuration_and_clock_of_mythermo2_match_its_web_page():
	# The page showed: screen off, delay 10, duplicates 6, advertising 5062.5, measure 5, LCD 10.00, recording 180,
	# B1.5; its log said that the clock was set at 09:12:04 (local time).
	c = devicecfg.parseConfig(bytes.fromhex("59 07 B0 0A 06 51 05 A9 31 C8 0A B4 00"))
	text = "\n".join(devicecfg.configLines(c))
	for line in (
		"Hardware: LYWSD03MMC B1.5 (raw 10)", "Screen off: on (raw flags2 bit 7)", "Advertising interval: 5062.5 ms (raw 81)",
		"Screen update step: 10 s (raw 200)", "Memory recording: 4556.25 s between recordings (raw 180)",
	):
		assert line in text, line
	lines = devicecfg.describeTime(bytes.fromhex("05 4B 26 6B 64 4A 26 6B"), 1797671685.0 - 25200.0, 25200.0)
	assert lines[0].startswith("Clock of the sensor: 2026-12-19 09:14:45 UTC")
	assert lines[2] == "Difference to the local time of this computer: 0 s"
	assert lines[3].startswith("Clock was set at: 2026-12-19 09:12:04 UTC")


def test_a_clock_that_was_never_set_is_said_so():
@@@ END
