"""The settings of a sensor as a person edits them, and what changing them would send to the sensor.

From the answers of a sensor (devicecfg) this makes a Snapshot: the values in the form that the advanced window shows.
From a Snapshot and the edited values it builds the commands that would be written. NOTHING IS SENT FROM HERE: the
commands are only shown in a preview, to be compared with the web page of the firmware.

The device configuration is written as the command 0x55 followed by the eleven bytes after the version byte (the
bytes of the answer without its first byte and without its last one), as the web page does (its log shows for
example 5507B00A065105A931C80AB4). The sensor settings (command 0x25) are written as the command followed by the
twelve bytes of the coefficients: the two slopes (four bytes each) and the two zero offsets (two bytes each); the rest
of the answer (the identifier, the address and the type of the chip) is not written. Both are as the firmware reads
them (cmd_parser.c: the request is copied into the configuration, at most as many bytes as it has).

Pure Python apart from the translation hook: no NVDA, no wx and no BLE modules.
"""

import os
from datetime import datetime
from typing import Dict, List, NamedTuple, Optional, Tuple

import addonHandler

from . import devicecfg

addonHandler.initTranslation()

# The sensor chip that the sensors of the author have converts with these numbers (hundredths): temperature = -45 +
# 175 * x and humidity = 100 * x. With them the "usual" zero offsets are known and an offset is shown as the change
# from them; for another chip the zero offsets as they were read count as no change.
USUAL_SLOPES = (17500, 10000)
USUAL_ZEROS = (-4500, 0)
ADVERTISING_STEP = 62.5
MIN_ADVERTISING_MS, MAX_ADVERTISING_MS = 125.0, 10000.0  # what the window offers (the byte can hold more)
MIN_FACTOR, MAX_FACTOR = 2, 25
MAX_NAME = 11
_BIT_SCREEN_OFF, _BIT_BT5 = 7, 5  # in the second flags byte


class Snapshot(NamedTuple):
	config: devicecfg.Config
	sensor: Optional[devicecfg.SensorConfig]
	name: str
	baseTemp: int  # hundredths: the zero offset of the temperature that counts as "no change"
	baseHum: int
	clock: Optional[int]  # the clock of the sensor, if it was set
	clockSetAt: Optional[int] = None  # when the clock was last set, by the clock of the sensor
	clockDelta: Optional[int] = None  # the correction of its speed, in ticks; None: the sensor did not say

	@property
	def writable(self) -> bool:
		"""Whether the layout of the write is the one that was checked (firmware 5)."""
		return self.config.major >= 5 and len(self.config.raw) >= devicecfg.CONFIG_LENGTH


class Edits(NamedTuple):
	advertisingMs: float
	measureFactor: int
	averaging: int
	tempOffset: float  # degrees, from the base
	humOffset: float  # percent, from the base
	screenOff: bool
	txPower: int  # raw code
	bt5phy: bool
	name: str
	clockCorrection: float = 0.0  # seconds per day


def snapshotFrom(replies: Dict[int, bytes]) -> Optional[Snapshot]:
	"""The values that were read, or None when the sensor did not send its configuration."""
	data = replies.get(devicecfg.CMD_CONFIG, replies.get(devicecfg.CMD_CONFIG_ALT))
	config = devicecfg.parseConfig(data) if data is not None else None
	if config is None:
		return None
	sensor = devicecfg.parseSensorConfig(replies[devicecfg.CMD_SENSOR]) if devicecfg.CMD_SENSOR in replies else None
	if sensor is None:
		baseTemp = baseHum = 0
	elif (sensor.tempSlope, sensor.humSlope) == USUAL_SLOPES:
		baseTemp, baseHum = USUAL_ZEROS
	else:
		baseTemp, baseHum = sensor.tempZero, sensor.humZero
	name = replies.get(devicecfg.CMD_NAME)
	clock = replies.get(devicecfg.CMD_TIME)
	seconds = int.from_bytes(clock[:4], "little") if clock is not None and len(clock) >= 4 else None
	return Snapshot(
		config,
		sensor,
		name.decode("utf-8", errors="replace").rstrip("\x00") if name is not None else "",
		baseTemp,
		baseHum,
		seconds if seconds is not None and seconds >= 946684800 else None,
		int.from_bytes(clock[4:8], "little") if clock is not None and len(clock) >= 8 else None,
		devicecfg.parseClockDelta(replies.get(devicecfg.CMD_TADJUST, b"")),
	)


def _correction(delta: int) -> float:
	return round(devicecfg.secondsPerDay(delta), 2) + 0.0


def editsOf(snapshot: Snapshot) -> Edits:
	"""The values as they are now in the sensor."""
	c, s = snapshot.config, snapshot.sensor
	return Edits(
		advertisingMs=c.advertisingMs,
		measureFactor=c.measureFactor,
		averaging=c.averaging,
		tempOffset=round((s.tempZero - snapshot.baseTemp) / 100.0, 2) if s else 0.0,
		humOffset=round((s.humZero - snapshot.baseHum) / 100.0, 2) if s else 0.0,
		screenOff=bool(c.flg2 >> _BIT_SCREEN_OFF & 1),
		txPower=c.txPower,
		bt5phy=bool(c.flg2 >> _BIT_BT5 & 1),
		name=snapshot.name,
		clockCorrection=0.0 if snapshot.clockDelta is None else _correction(snapshot.clockDelta),
	)


def txChoices(current: int) -> List[Tuple[int, str]]:
	"""(raw code, text) of the transmit powers, the strongest first. A code that is not in the table is added."""
	table = dict(devicecfg.TX_POWER)
	items = sorted(table.items(), key=lambda item: -float(item[1]))
	choices = [(code, "%s dBm" % text) for code, text in items]
	if current not in table:
		choices.insert(0, (current, "? (raw %d)" % current))
	return choices


def _byte(value: float, low: int, high: int, what: str) -> int:
	number = int(round(value))
	if not low <= number <= high:
		raise ValueError("%s out of range: %s" % (what, value))
	return number


def configCommand(snapshot: Snapshot, edits: Edits) -> bytes:
	"""The command that would write the device configuration: 0x55 and the eleven bytes after the version."""
	b = bytearray(snapshot.config.raw)
	b[5] = _byte(edits.advertisingMs / ADVERTISING_STEP, 1, 255, "advertising interval")
	b[6] = _byte(edits.measureFactor, MIN_FACTOR, MAX_FACTOR, "measure interval factor")
	b[7] = _byte(edits.txPower, 0, 255, "transmit power")
	b[11] = _byte(edits.averaging, 0, 255, "recording")
	flags2 = b[2] & ~(1 << _BIT_SCREEN_OFF | 1 << _BIT_BT5) & 255
	if edits.screenOff:
		flags2 |= 1 << _BIT_SCREEN_OFF
	if edits.bt5phy:
		flags2 |= 1 << _BIT_BT5
	b[2] = flags2
	return bytes([devicecfg.CMD_CONFIG]) + bytes(b[1:devicecfg.CONFIG_LENGTH])


def sensorCommand(snapshot: Snapshot, edits: Edits) -> Optional[bytes]:
	"""The command with the sensor settings and the new zero offsets, or None when they do not change."""
	sensor = snapshot.sensor
	if sensor is None:
		return None
	tempZero = snapshot.baseTemp + int(round(edits.tempOffset * 100))
	humZero = snapshot.baseHum + int(round(edits.humOffset * 100))
	if (tempZero, humZero) == (sensor.tempZero, sensor.humZero):
		return None
	b = bytearray(sensor.raw[:devicecfg.COEFFICIENTS_LENGTH])
	b[8:10] = tempZero.to_bytes(2, "little", signed=True)
	b[10:12] = humZero.to_bytes(2, "little", signed=True)
	return bytes([devicecfg.CMD_SENSOR]) + bytes(b)


def normalized(edits: Edits) -> Edits:
	"""The edited values as the sensor can hold them: the advertising interval in its steps and a name that fits."""
	name = edits.name.strip().encode("utf-8")[:MAX_NAME].decode("utf-8", errors="ignore").strip()
	return edits._replace(
		advertisingMs=round(edits.advertisingMs / ADVERTISING_STEP) * ADVERTISING_STEP, name=name,
		clockCorrection=_correction(devicecfg.clockDeltaFor(edits.clockCorrection)),
	)


def correctionCommand(snapshot: Snapshot, edits: Edits) -> Optional[bytes]:
	if snapshot.clockDelta is None or edits.clockCorrection == _correction(snapshot.clockDelta):
		return None
	delta = devicecfg.clockDeltaFor(edits.clockCorrection)
	if not -32768 <= delta <= 32767:
		raise ValueError("clock correction out of range: %s" % edits.clockCorrection)
	return bytes([devicecfg.CMD_TADJUST]) + delta.to_bytes(2, "little", signed=True)


# The shortest time since the clock was set from which a correction is suggested: the difference is only known to
# about a second.
MIN_DRIFT_SECONDS = 12 * 3600


def suggestCorrection(snapshot: Snapshot, readAt: float, localOffset: float) -> Optional[float]:
	"""The correction that would have kept the clock right since it was set, or None when that is too recent or not
	known. readAt: the time of this computer when the clock was read."""
	clock, setAt = snapshot.clock, snapshot.clockSetAt
	if snapshot.clockDelta is None or clock is None or setAt is None or setAt < 946684800:
		return None
	elapsed = clock - setAt
	if elapsed < MIN_DRIFT_SECONDS:
		return None
	drift = (clock - readAt - localOffset) * 86400.0 / elapsed
	return round(_correction(snapshot.clockDelta) - drift, 2)


def writeCommands(shown: Snapshot, edits: Edits) -> List[bytes]:
	"""The commands that write what differs from the shown values. The name comes last: the sensor restarts after
	it. Raises ValueError for a value that is out of range."""
	commands = []
	sensor = sensorCommand(shown, edits)
	if sensor is not None:
		commands.append(sensor)
	config = configCommand(shown, edits)
	if config != configCommand(shown, editsOf(shown)):
		commands.append(config)
	correction = correctionCommand(shown, edits)
	if correction is not None:
		commands.append(correction)
	name = nameCommand(shown, edits)
	if name is not None:
		commands.append(name)
	return commands


def checkFresh(shown: Snapshot, commands: List[bytes], replies: Dict[int, bytes]) -> None:
	"""Makes sure that what is going to be overwritten is still what the form showed. replies are the answers just
	read from the sensor. Raises devicecfg.WriteRefused."""
	for command in commands:
		code = command[0]
		data = replies.get(code)
		if data is None:
			# Translators: Why a value was not written to a sensor.
			raise devicecfg.WriteRefused(_("Nothing was written: the sensor did not send its settings. Try again."))
		if code == devicecfg.CMD_SENSOR:
			length = devicecfg.COEFFICIENTS_LENGTH
			same = shown.sensor is not None and data[:length] == shown.sensor.raw[:length]
		elif code == devicecfg.CMD_CONFIG:
			length = devicecfg.CONFIG_LENGTH
			same = data[:length] == shown.config.raw[:length]
		elif code == devicecfg.CMD_TADJUST:
			same = devicecfg.parseClockDelta(data) == shown.clockDelta
		else:
			same = data.decode("utf-8", errors="replace").rstrip("\x00") == shown.name
		if not same:
			# Translators: Why a value was not written to a sensor.
			raise devicecfg.WriteRefused(_(
				"Nothing was written: the settings of the sensor changed since they were read. Read again, then write."
			))


def clockCommand(now: float, localOffset: float) -> bytes:
	"""Sets the clock: the local time counted as if it were UTC, as the web page of the firmware does."""
	return bytes([devicecfg.CMD_TIME]) + int(round(now + localOffset)).to_bytes(4, "little")


def clockDifference(replies: Dict[int, bytes], now: float, localOffset: float) -> Optional[int]:
	"""How many seconds the clock of the sensor is ahead of this computer; None when it is not known or not set."""
	data = replies.get(devicecfg.CMD_TIME)
	if data is None or len(data) < 4:
		return None
	seconds = int.from_bytes(data[:4], "little")
	return int(round(seconds - now - localOffset)) if seconds >= 946684800 else None


def appendBackup(path: str, address: str, name: str, replies: Dict[int, bytes], commands: List[bytes]) -> None:
	"""Adds the settings as they were before a write to a text file. Raises OSError."""
	parts = [datetime.now().astimezone().isoformat(timespec="seconds"), address, name]
	for code in (devicecfg.CMD_CONFIG, devicecfg.CMD_SENSOR, devicecfg.CMD_NAME):
		if code in replies:
			parts.append("before 0x%02X: %s" % (code, _hex(replies[code])))
	parts.extend("write: %s" % _hex(command) for command in commands)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "a", encoding="utf-8") as f:
		f.write("; ".join(parts) + "\n")


def nameCommand(snapshot: Snapshot, edits: Edits) -> Optional[bytes]:
	name = edits.name.strip()
	if not name or name == snapshot.name:
		return None
	return bytes([devicecfg.CMD_NAME]) + name.encode("utf-8")[:MAX_NAME]


def _hex(data: bytes) -> str:
	return data.hex(" ").upper()


def _number(value: float) -> str:
	return ("%.3f" % value).rstrip("0").rstrip(".")


def changeLines(snapshot: Snapshot, edits: Edits) -> List[str]:
	"""One line for each value that differs from what the sensor holds."""
	old = editsOf(snapshot)
	lines = []

	def add(label: str, before: str, after: str) -> None:
		# Translators: A line of the preview of the changes. {label} is a setting, {before} its value in the sensor
		# and {after} the value that was chosen.
		lines.append(_("{label}: {before} to {after}").format(label=label, before=before, after=after))

	if edits.advertisingMs != old.advertisingMs:
		# Translators: A setting of the sensor in the preview of the changes. ms is milliseconds.
		add(_("Advertising interval"), "%s ms" % _number(old.advertisingMs), "%s ms" % _number(edits.advertisingMs))
	if edits.measureFactor != old.measureFactor:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Measure interval factor"), str(old.measureFactor), str(edits.measureFactor))
	if edits.averaging != old.averaging:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Measurements per record of the memory"), str(old.averaging), str(edits.averaging))
	if edits.tempOffset != old.tempOffset:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Temperature offset"), "%+.2f" % old.tempOffset, "%+.2f" % edits.tempOffset)
	if edits.humOffset != old.humOffset:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Humidity offset"), "%+.2f" % old.humOffset, "%+.2f" % edits.humOffset)
	if edits.screenOff != old.screenOff:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Screen off"), devicecfg._onOff(old.screenOff), devicecfg._onOff(edits.screenOff))
	if edits.txPower != old.txPower:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Transmit power"), str(old.txPower), str(edits.txPower))
	if edits.bt5phy != old.bt5phy:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("BT5.0 PHY"), devicecfg._onOff(old.bt5phy), devicecfg._onOff(edits.bt5phy))
	if edits.name.strip() != old.name:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Name"), old.name, edits.name.strip())
	if edits.clockCorrection != old.clockCorrection:
		# Translators: A setting of the sensor in the preview of the changes.
		add(_("Clock correction, seconds per day"), "%+.2f" % old.clockCorrection, "%+.2f" % edits.clockCorrection)
	return lines


def previewLines(snapshot: Snapshot, edits: Edits) -> List[str]:
	"""What would be changed and the bytes that would be sent. Nothing is sent."""
	lines = changeLines(snapshot, edits)
	if not lines:
		# Translators: The preview of the changes of a sensor when nothing was changed.
		return [_("Nothing was changed.")]
	# Translators: A line of the preview of the changes.
	lines.insert(0, _("Changes:"))
	lines.append("")
	if not snapshot.writable:
		# Translators: A line of the preview of the changes: the firmware of this sensor is not the one that was checked.
		lines.append(_("The firmware of this sensor is older than 5: writing its configuration was not checked."))
		return lines
	# Translators: A line of the preview of the changes.
	lines.append(_("Bytes that would be sent (nothing is sent now):"))
	command = configCommand(snapshot, edits)
	if command != bytes([devicecfg.CMD_CONFIG]) + snapshot.config.raw[1:devicecfg.CONFIG_LENGTH]:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal; the web page of the
		# firmware shows the same bytes in its log as "Custom config HEX string".
		lines.append(_("Device configuration: {data}").format(data=_hex(command)))
	sensor = sensorCommand(snapshot, edits)
	if sensor is not None:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal.
		lines.append(_("Sensor settings: {data}").format(data=_hex(sensor)))
	clock = correctionCommand(snapshot, edits)
	if clock is not None:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal.
		lines.append(_("Clock correction: {data}").format(data=_hex(clock)))
	name = nameCommand(snapshot, edits)
	if name is not None:
		# Translators: A line of the preview of the changes. {data} are bytes in hexadecimal.
		lines.append(_("Name (the sensor restarts after it): {data}").format(data=_hex(name)))
	return lines


# What is kept in the table of the sensors ----------------------------------------------------------------

def makeInfo(snapshot: Snapshot, now: float) -> Tuple[Tuple[str, int], ...]:
	"""The numbers kept in the table of the sensors (devices.json), sorted by name."""
	c, edits = snapshot.config, editsOf(snapshot)
	values = {
		"fw": c.raw[0],
		"hw": c.hwCfg & 15,
		"adv": c.raw[5],
		"factor": c.measureFactor,
		"averaging": c.averaging,
		"tx": c.txPower,
		"flags2": c.flg2,
		"tempOffset": int(round(edits.tempOffset * 100)),
		"humOffset": int(round(edits.humOffset * 100)),
		"readAt": int(now),
	}
	return tuple(sorted(values.items()))


def offsetsText(info) -> str:
	"""The offsets that were read, for the list of sensors; empty when the sensor was not read."""
	values = dict(info)
	if "tempOffset" not in values or "humOffset" not in values:
		return ""
	# Translators: The offsets of temperature (degrees) and humidity (percent) that were read from a sensor.
	return _("Temperature {temperature}, humidity {humidity}").format(
		temperature="%+.2f" % (values["tempOffset"] / 100.0), humidity="%+.2f" % (values["humOffset"] / 100.0)
	)
