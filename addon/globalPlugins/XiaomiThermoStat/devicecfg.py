"""What a sensor with the pvvx firmware tells about its own configuration, as text for people.

The sensor answers a command (one byte) written to its characteristic 0x1F1F with a notification that starts with
the same byte. This module decodes the answers; it reads nothing and writes nothing. The layout of the device
configuration (command 0x55) is the one of the python-interface of the pvvx repository for firmware 4.3 and later;
the layout of the sensor configuration (command 0x25) was confirmed against the web page of the firmware for two sensors. Every value is
shown together with its raw number or bytes, so that it can be compared with the web page of the firmware.

Pure Python apart from the translation hook: no NVDA, no wx and no BLE modules.
"""

from datetime import datetime, timezone
from typing import Dict, List, NamedTuple, Optional

import addonHandler

addonHandler.initTranslation()

CMD_NAME = 0x01
CMD_TIME = 0x23
CMD_CFG_DEFAULT = 0x56  # sets the device configuration to the defaults of the firmware and saves it
CMD_SENSOR_DEFAULT = 0x26  # sets the sensor settings to the defaults, in RAM only: 0x25 saves them afterwards
# The command that reads back what a command wrote (these two are not read with their own number).
ANSWER = {CMD_CFG_DEFAULT: 0x55}  # the answer of 0x56 is the configuration, as for a write of 0x55
READ_BACK = {CMD_CFG_DEFAULT: 0x55, CMD_SENSOR_DEFAULT: 0x25}
CMD_TADJUST = 0x24  # the correction of the speed of the clock
TICKS_PER_SECOND = 16000000  # ticks of the timer that make a second of the clock, without correction
CMD_SENSOR = 0x25
CMD_CONFIG = 0x55
CMD_MEMORY = 0x35  # reads the records that the sensor keeps in its flash memory (it deletes nothing)
CMD_CONFIG_ALT = 0x5A  # the same without saving to the flash; tried when 0x55 gets no answer
# The commands that are read. None of them changes anything in the sensor.
READ_COMMANDS = (CMD_CONFIG, CMD_SENSOR, CMD_TIME, CMD_NAME, CMD_TADJUST)
CONFIG_LENGTH = 12
RECORD_LENGTH = 10
SENSOR_LENGTH = 18
COEFFICIENTS_LENGTH = 12  # the part of the sensor settings that can be written

# Raw value of the transmit power -> dBm (python-interface of the pvvx repository).
TX_POWER = {
	23: "+3.23", 25: "+3.94", 27: "+4.57", 29: "+5.13", 31: "+5.65", 33: "+6.14", 35: "+6.60", 37: "+7.02",
	39: "+7.41", 41: "+7.79", 43: "+8.13", 45: "+8.44", 47: "+8.73", 49: "+8.97", 51: "+9.24", 53: "+9.48",
	56: "+9.81", 58: "+10.01", 61: "+10.29", 63: "+10.46", 128: "-50", 130: "-25.18", 132: "-19.27",
	134: "-15.88", 136: "-13.29", 138: "-11.4", 140: "-9.89", 142: "-8.65", 144: "-7.65", 146: "-6.67",
	148: "-5.81", 150: "-5.03", 152: "-4.26", 154: "-3.61", 156: "-3.03", 158: "-2.48", 160: "-1.89",
	162: "-1.42", 164: "-0.97", 168: "-0.14", 169: "+0.04", 172: "+0.58", 174: "+0.90", 176: "+1.17",
	178: "+1.45", 180: "+1.73", 182: "+1.99", 185: "+2.39", 187: "+2.61", 189: "+2.81", 191: "+3.01",
	255: "-30",
}
HARDWARE = {
	0: "LYWSD03MMC B1.4", 1: "MHO-C401", 2: "CGG1-M", 3: "LYWSD03MMC B1.9", 4: "LYWSD03MMC B1.6",
	5: "LYWSD03MMC B1.7", 6: "CGDK2", 7: "CGG1-M-2022", 8: "MHO-C401-2022", 9: "MJWSD05MMC", 10: "LYWSD03MMC B1.5", 14: "LYWSD03MMC B1.1",
}
ADVERTISING_TYPES = {0: "ATC1441", 1: "custom (pvvx)", 2: "Mi", 3: "BTHome v2"}


class Config(NamedTuple):
	"""The device configuration (command 0x55) as the numbers that the sensor holds."""

	raw: bytes
	major: int
	minor: int
	flg: int
	flg2: int
	tempOffset: float  # degrees, from a signed byte of tenths
	humOffset: float  # percent, from a signed byte of tenths
	advertisingMs: float  # the byte times 62.5
	measureFactor: int  # the measure interval is this many advertising intervals
	txPower: int  # raw code
	connectLatency: float  # seconds
	lcdStep: float  # seconds
	hwCfg: int
	averaging: int  # the recording step of the memory, in measure intervals; 0: no recording
	extra: bytes  # bytes after the known ones (a newer firmware may send more)

	@property
	def measureSeconds(self) -> float:
		return self.advertisingMs * self.measureFactor / 1000.0

	@property
	def recordSeconds(self) -> float:
		return self.measureSeconds * self.averaging


class WriteRefused(Exception):
	"""A write that is not made. The text says why, for the person."""


def parseClockDelta(payload: bytes) -> Optional[int]:
	"""How many ticks are added to a second of the clock (positive: the clock runs slower), from the answer, which
	holds the ticks of one second."""
	if len(payload) < 4:
		return None
	return int.from_bytes(payload[:4], "little") - TICKS_PER_SECOND


def secondsPerDay(delta: int) -> float:
	"""The correction as seconds that the clock gains in a day (negative: it is slowed down)."""
	return -delta * 86400.0 / TICKS_PER_SECOND


def clockDeltaFor(correction: float) -> int:
	return int(round(-correction * TICKS_PER_SECOND / 86400.0))


def _signed(value: int) -> int:
	return value - 256 if value > 127 else value


def parseConfig(payload: bytes) -> Optional[Config]:
	"""The configuration from the bytes after the command byte, or None when there are too few of them."""
	if len(payload) < CONFIG_LENGTH:
		return None
	b = payload
	return Config(
		raw=bytes(payload),
		major=b[0] >> 4,
		minor=b[0] & 15,
		flg=b[1],
		flg2=b[2],
		tempOffset=_signed(b[3]) / 10.0,
		humOffset=_signed(b[4]) / 10.0,
		advertisingMs=b[5] * 62.5,
		measureFactor=b[6],
		txPower=b[7],
		connectLatency=(b[8] + 1) * 0.02,
		lcdStep=b[9] * 0.05,
		hwCfg=b[10],
		averaging=b[11],
		extra=bytes(payload[CONFIG_LENGTH:]),
	)


class SensorConfig(NamedTuple):
	"""The sensor settings (command 0x25): the conversion of the readings of the sensor chip. Slopes and zero
	offsets are in hundredths (the web page shows 175.00 and -45.00 for a temperature that is not calibrated)."""

	raw: bytes
	tempSlope: int
	humSlope: int
	tempZero: int
	humZero: int
	sensorId: int
	i2cAddress: int
	kind: int
	extra: bytes


def parseSensorConfig(payload: bytes) -> Optional[SensorConfig]:
	"""The sensor settings from the bytes after the command byte, or None when there are too few of them. Layout:
	four bytes each for the two slopes, two bytes each for the two zero offsets, four bytes for the identifier of
	the chip, the I2C address and a type code (read from MyThermo2 and Bedroom, and equal to the web page)."""
	if len(payload) < SENSOR_LENGTH:
		return None
	b = bytes(payload)
	return SensorConfig(
		raw=b,
		tempSlope=int.from_bytes(b[0:4], "little", signed=True),
		humSlope=int.from_bytes(b[4:8], "little", signed=True),
		tempZero=int.from_bytes(b[8:10], "little", signed=True),
		humZero=int.from_bytes(b[10:12], "little", signed=True),
		sensorId=int.from_bytes(b[12:16], "little"),
		i2cAddress=b[16],
		kind=b[17],
		extra=b[SENSOR_LENGTH:],
	)


def sensorLines(sensor: SensorConfig) -> List[str]:
	"""The lines that describe the sensor settings."""
	lines = [
		# Translators: A line of the window that shows the settings of a sensor: a factor of the temperature.
		_row(_("Temperature slope factor"), "%.2f" % (sensor.tempSlope / 100.0), str(sensor.tempSlope)),
		# Translators: A line of the window that shows the settings of a sensor: a zero offset of the temperature.
		_row(_("Temperature zero offset"), "%.2f" % (sensor.tempZero / 100.0), str(sensor.tempZero)),
		# Translators: A line of the window that shows the settings of a sensor: a factor of the humidity.
		_row(_("Humidity slope factor"), "%.2f" % (sensor.humSlope / 100.0), str(sensor.humSlope)),
		# Translators: A line of the window that shows the settings of a sensor: a zero offset of the humidity.
		_row(_("Humidity zero offset"), "%.2f" % (sensor.humZero / 100.0), str(sensor.humZero)),
		# Translators: A line of the window that shows the settings of a sensor: the identifier of the sensor chip.
		_row(_("Sensor chip identifier"), "%08X" % sensor.sensorId),
		# Translators: A line of the window that shows the settings of a sensor: the address of the sensor chip.
		_row(_("I2C address"), "0x%02X" % sensor.i2cAddress),
		# Translators: A line of the window that shows the settings of a sensor: a code for the type of sensor chip.
		_row(_("Sensor type code"), str(sensor.kind)),
	]
	if sensor.extra:
		# Translators: A line of the window that shows the settings of a sensor: bytes that this add-on does not know.
		lines.append(_row(_("Further bytes (not decoded)"), _hex(sensor.extra)))
	return lines


class MemoryRecord(NamedTuple):
	"""One record of the memory of the sensor. index 1 is the newest."""

	index: int
	time: int  # seconds of the clock of the sensor; 0xFFFFFFFE when the clock was not set
	temperature: float
	humidity: float
	millivolts: int
	raw: bytes


def parseRecord(data: bytes) -> Optional[MemoryRecord]:
	"""A record from the bytes of a notification after the command byte: the index (two bytes) and ten bytes of
	data: time (four bytes), temperature and humidity in hundredths and the battery in mV (two bytes each). The order
	was checked with the records of a real sensor (3211, 7253 and 3043 are 32.11 degrees, 72.53 percent and 3043 mV)."""
	if len(data) < 2 + RECORD_LENGTH:
		return None
	b = bytes(data)
	return MemoryRecord(
		index=b[0] | b[1] << 8,
		time=int.from_bytes(b[2:6], "little"),
		temperature=int.from_bytes(b[6:8], "little", signed=True) / 100.0,
		humidity=int.from_bytes(b[8:10], "little") / 100.0,
		millivolts=int.from_bytes(b[10:12], "little"),
		raw=b,
	)


def _hex(data: bytes) -> str:
	return data.hex(" ").upper() if data else "-"


def _onOff(flag: bool) -> str:
	# Translators: The state of a setting of the sensor that is switched on, in the window that shows its settings.
	return _("on") if flag else _("off")


def _row(label: str, value: str, raw: Optional[str] = None) -> str:
	if raw is None:
		return "%s: %s" % (label, value)
	# Translators: A value read from the sensor followed by its raw number. {label} is the name of the setting,
	# {value} its meaning and {raw} the number that the sensor holds.
	return _("{label}: {value} (raw {raw})").format(label=label, value=value, raw=raw)


def _seconds(value: float) -> str:
	return ("%.3f" % value).rstrip("0").rstrip(".")


def configLines(config: Config) -> List[str]:
	"""The lines that describe a device configuration."""
	flg, flg2 = config.flg, config.flg2
	bit = lambda value, number: bool(value >> number & 1)  # noqa: E731
	adv = flg & 3
	hwver = config.hwCfg & 15
	tx = TX_POWER.get(config.txPower)
	record = (
		# Translators: The memory of the sensor does not record readings.
		_("not recording")
		if config.averaging == 0
		# Translators: A time between two recordings of the memory of the sensor. {seconds} is a number.
		else _("{seconds} s between recordings").format(seconds=_seconds(config.recordSeconds))
	)
	lines = [
		# Translators: A line of the window that shows the settings of a sensor: the version of its firmware.
		_row(_("Firmware version"), "%d.%d" % (config.major, config.minor), "0x%02X" % config.raw[0]),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Hardware"), HARDWARE.get(hwver, "?"), str(hwver)),
		# Translators: A line of the window that shows the settings of a sensor: the type of its temperature sensor chip.
		_row(_("Sensor chip"), "SHTC3" if bit(config.hwCfg, 7) else "SHT4x"),
		# Translators: A line of the window that shows the settings of a sensor. ms is milliseconds.
		_row(_("Advertising interval"), "%s ms" % _seconds(config.advertisingMs), str(config.raw[5])),
		# Translators: A line of the window that shows the settings of a sensor: the factor of the measure interval.
		_row(_("Measure interval factor"), str(config.measureFactor)),
		# Translators: A line of the window that shows the settings of a sensor: the time between two measurements.
		_row(_("Measure interval"), "%s s" % _seconds(config.measureSeconds)),
		# Translators: A line of the window that shows the settings of a sensor. dBm is a unit of power.
		_row(_("Transmit power"), "%s dBm" % tx if tx else "?", str(config.txPower)),
		# Translators: A line of the window that shows the settings of a sensor: the memory that records readings.
		_row(_("Memory recording"), record, str(config.averaging)),
		# Translators: A line of the window that shows the settings of a sensor: the connection latency.
		_row(_("Connection latency"), "%s s" % _seconds(config.connectLatency), str(config.raw[8])),
		# Translators: A line of the window that shows the settings of a sensor: how often the screen is updated.
		_row(_("Screen update step"), "%s s" % _seconds(config.lcdStep), str(config.raw[9])),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Advertising type"), ADVERTISING_TYPES.get(adv, "?"), str(adv)),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Screen off"), _onOff(bit(flg2, 7)), "flags2 bit 7"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Long range"), _onOff(bit(flg2, 6)), "flags2 bit 6"),
		# Translators: A line of the window that shows the settings of a sensor: Bluetooth 5 physical layers.
		_row(_("BT5.0 PHY"), _onOff(bit(flg2, 5)), "flags2 bit 5"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Advertising flags"), _onOff(bit(flg2, 4)), "flags2 bit 4"),
		# Translators: A line of the window that shows the settings of a sensor: encrypted beacon.
		_row(_("Encrypted beacon"), _onOff(bit(flg2, 3)), "flags2 bit 3"),
		# Translators: A line of the window that shows the settings of a sensor: which smiley the screen shows.
		_row(_("Smiley mode"), str(flg2 & 7), "flags2 bits 0 to 2"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Low power measurements"), _onOff(bit(flg, 7)), "flags bit 7"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Send all measurements while connected"), _onOff(bit(flg, 6)), "flags bit 6"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Show the battery"), _onOff(bit(flg, 5)), "flags bit 5"),
		# Translators: A line of the window that shows the settings of a sensor: the unit of the screen.
		_row(_("Screen unit"), "F" if bit(flg, 4) else "C", "flags bit 4"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Blinking time instead of the smiley"), _onOff(bit(flg, 3)), "flags bit 3"),
		# Translators: A line of the window that shows the settings of a sensor.
		_row(_("Comfort smiley"), _onOff(bit(flg, 2)), "flags bit 2"),
	]
	if config.major >= 5:
		# From firmware 5 the two bytes hold the random delay of the advertising and the number of duplicates of an
		# event beacon (the web page of the firmware shows them so); the offsets are in the sensor settings.
		lines[3:3] = [
			# Translators: A line of the window that shows the settings of a sensor: a random delay added to the
			# advertising interval. ms is milliseconds.
			_row(_("Random delay of the advertising"), "%s ms" % _seconds(config.raw[3] * 0.625), str(config.raw[3])),
			# Translators: A line of the window that shows the settings of a sensor: how many times an event
			# beacon is sent.
			_row(_("Duplicates of an event beacon"), str(config.raw[4])),
		]
	else:
		lines[3:3] = [
			# Translators: A line of the window that shows the settings of a sensor.
			_row(_("Temperature offset"), "%.1f" % config.tempOffset, str(_signed(config.raw[3]))),
			# Translators: A line of the window that shows the settings of a sensor.
			_row(_("Humidity offset"), "%.1f" % config.humOffset, str(_signed(config.raw[4]))),
		]
	if config.extra:
		# Translators: A line of the window that shows the settings of a sensor: bytes that this add-on does not know.
		lines.append(_row(_("Further bytes (not decoded)"), _hex(config.extra)))
	return lines


_YEAR_2000 = 946684800


def _utc(seconds: int) -> str:
	try:
		return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
	except (OverflowError, OSError, ValueError):
		return "?"


def describeTime(payload: bytes, now: float, localOffset: float = 0.0) -> List[str]:
	"""The clock of the sensor (seconds in the first four bytes, the moment it was set in the next four) and how
	far it is from this computer's clock: from the real UTC time and from the local time counted as if it were UTC
	(the web page sets the clock that way)."""
	if len(payload) < 4:
		return []
	seconds = int.from_bytes(payload[:4], "little")
	if seconds < _YEAR_2000:
		# Translators: A line of the window that shows the settings of a sensor: its clock counts from zero, it was
		# never set. {seconds} is the number that it holds.
		return [_("The clock of the sensor was not set (it holds {seconds} s).").format(seconds=seconds)]
	lines = [
		# Translators: A line of the window that shows the settings of a sensor: its clock.
		_row(_("Clock of the sensor"), _utc(seconds), str(seconds)),
		# Translators: A line of the window that shows the settings of a sensor: how far its clock is from the
		# clock of this computer. {seconds} is a number that can be negative.
		_row(_("Difference to UTC of this computer"), _("{seconds} s").format(seconds=int(round(seconds - now)))),
		# Translators: A line of the window that shows the settings of a sensor: how far its clock is from the
		# local time of this computer. {seconds} is a number that can be negative.
		_row(
			_("Difference to the local time of this computer"),
			_("{seconds} s").format(seconds=int(round(seconds - now - localOffset))),
		),
	]
	if len(payload) >= 8:
		setAt = int.from_bytes(payload[4:8], "little")
		# Translators: A line of the window that shows the settings of a sensor: when its clock was last set.
		lines.append(_row(_("Clock was set at"), _utc(setAt), str(setAt)))
	return lines


def describeReplies(
	replies: Dict[int, bytes], now: float, localOffset: float = 0.0, others=()
) -> List[str]:
	"""All the lines of the window, from the answers of the sensor (command -> the bytes after the command)."""
	lines: List[str] = []
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Device configuration (command {command})").format(command="0x%02X" % CMD_CONFIG))
	configData = replies.get(CMD_CONFIG, replies.get(CMD_CONFIG_ALT))
	if configData is None:
		# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
		lines.append(_("No answer."))
	else:
		config = parseConfig(configData)
		if config is None:
			# Translators: A line of the window that shows the settings of a sensor. {count} is a number of bytes.
			lines.append(_("The answer has {count} bytes, which is too short to understand.").format(count=len(configData)))
		else:
			lines += configLines(config)
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Sensor settings (command {command})").format(command="0x%02X" % CMD_SENSOR))
	if CMD_SENSOR not in replies:
		# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
		lines.append(_("No answer."))
	else:
		sensorConfig = parseSensorConfig(replies[CMD_SENSOR])
		if sensorConfig is None:
			# Translators: A line of the window that shows the settings of a sensor. {count} is a number of bytes.
			lines.append(_("The answer has {count} bytes, which is too short to understand.").format(count=len(replies[CMD_SENSOR])))
		else:
			lines += sensorLines(sensorConfig)
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Clock (command {command})").format(command="0x%02X" % CMD_TIME))
	timeLines = describeTime(replies[CMD_TIME], now, localOffset) if CMD_TIME in replies else []
	# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
	lines += timeLines or [_("No answer.")]
	delta = parseClockDelta(replies.get(CMD_TADJUST, b""))
	if delta is not None:
		# Translators: A line of the window that shows the settings of a sensor. {value} is in seconds per day.
		lines.append(_row(_("Clock correction, seconds per day"), "%+.2f" % secondsPerDay(delta), str(delta)))
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor. {command} is a hexadecimal number.
	lines.append(_("Name (command {command})").format(command="0x%02X" % CMD_NAME))
	if CMD_NAME in replies:
		# Translators: A line of the window that shows the settings of a sensor: its name.
		lines.append(_row(_("Name"), replies[CMD_NAME].decode("utf-8", errors="replace").rstrip("\x00")))
	else:
		# Translators: A line of the window that shows the settings of a sensor, when the sensor did not answer.
		lines.append(_("No answer."))
	lines.append("")
	# Translators: A heading in the window that shows the settings of a sensor: the bytes as the sensor sent them.
	lines.append(_("Raw answers"))
	for command in READ_COMMANDS + (CMD_CONFIG_ALT,):
		# Translators: A line of the window that shows the raw bytes of an answer. {command} is a hexadecimal
		# number and {data} the bytes.
		lines.append(_("Command {command}: {data}").format(
			command="0x%02X" % command, data=_hex(replies[command]) if command in replies else "-"))
	for data in others:
		# Translators: A line of the window that shows the settings of a sensor: a notification that the sensor sent
		# although it was not asked for it. {data} are its bytes.
		lines.append(_("Other notification: {data}").format(data=_hex(data)))
	return lines


def _local(seconds: float) -> str:
	"""A time of the clock of the sensor (the local time counted as if it were UTC) as text."""
	try:
		return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
	except (OverflowError, OSError, ValueError):
		return "?"


def describeRecords(
	records, replies: Dict[int, bytes], now: float, localOffset: float = 0.0, wanted: int = 0
) -> List[str]:
	"""The lines that show the records read from the memory, newest first. The times are those of the clock of the
	sensor; when the clock could be read, the time by the clock of this computer is shown too."""
	parsed = [record for record in (parseRecord(data) for data in records) if record is not None]
	parsed.sort(key=lambda record: record.index)
	delta = None
	clock = replies.get(CMD_TIME)
	if clock is not None and len(clock) >= 4:
		sensorNow = int.from_bytes(clock[:4], "little")
		if sensorNow >= _YEAR_2000:
			delta = sensorNow - (now + localOffset)
	# Translators: A heading in the window that shows the records of the memory of a sensor. {command} is a
	# hexadecimal number.
	lines = [_("Memory records (command {command})").format(command="0x%02X" % CMD_MEMORY)]
	if not parsed:
		# Translators: A line of the window that shows the records of the memory of a sensor.
		lines.append(_("No records were received."))
		return lines
	# Translators: A line of the window that shows the records of the memory of a sensor. {count} is the number of
	# records read and {wanted} the number that was asked for. The newest record comes first.
	lines.append(_("{count} records read of {wanted} asked for, the newest first.").format(count=len(parsed), wanted=wanted))
	for record in parsed:
		if record.time < _YEAR_2000 or record.time >= 0xFFFFFFF0:
			# Translators: The time of a record of the memory of a sensor whose clock had not been set then.
			when = _("clock not set")
		elif delta is None:
			when = _local(record.time)
		else:
			# Translators: The time of a record of the memory of a sensor. {sensor} is by the clock of the sensor and
			# {computer} by the clock of this computer, which is corrected by the difference measured now.
			when = _("{sensor} by its clock, {computer} by this computer").format(
				sensor=_local(record.time), computer=_local(record.time - delta))
		# Translators: A record of the memory of a sensor. {index} is its number (1 is the newest), {when} its
		# time, {temperature} in degrees Celsius, {humidity} in percent and {voltage} the battery in millivolts.
		lines.append(_("{index}: {when}; {temperature} degrees, {humidity} percent, {voltage} mV").format(
			index=record.index, when=when, temperature="%.2f" % record.temperature,
			humidity="%.2f" % record.humidity, voltage=record.millivolts))
	# Translators: A line of the window that shows the records of the memory of a sensor: the bytes of the
	# newest record, as the sensor sent them. {data} are the bytes.
	lines.append(_("Bytes of the newest record: {data}").format(data=_hex(parsed[0].raw)))
	return lines
