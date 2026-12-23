"""The list of followed sensors, kept in a small JSON file next to the readings.

Pure Python: no NVDA imports. The address is the key everywhere (it is what the readings file
stores); the nickname is only for speaking and may be changed at any time.
"""

import json
import math
import os
from typing import List, NamedTuple, Optional, Tuple

# How a sensor takes part in the alerts: with the default limits of the settings, with limits of its own, or not at all.
MODE_DEFAULT, MODE_OWN, MODE_OFF = 0, 1, 2
_MODE_NAMES = ("default", "own", "off")


class Limits(NamedTuple):
	"""The limits of the alerts. None: no alert for that value. Temperatures are in degrees Celsius."""

	tempHigh: Optional[float] = None
	tempLow: Optional[float] = None
	humHigh: Optional[float] = None
	humLow: Optional[float] = None

	def active(self) -> bool:
		return any(value is not None for value in self)


class Device(NamedTuple):
	address: str  # Bluetooth address, upper case
	name: str = ""  # nickname chosen by the user, for example the room; empty: a default name is used
	bleName: str = ""  # the name the sensor advertises, shown in lists only
	interval: int = 0  # seconds between two stored readings of this sensor; 0: the interval of the settings
	alertMode: int = MODE_DEFAULT  # MODE_DEFAULT, MODE_OWN or MODE_OFF
	limits: Limits = Limits()  # the limits that are used when alertMode is MODE_OWN
	info: Tuple[Tuple[str, int], ...] = ()  # numbers read from the sensor itself (see advanced.makeInfo), sorted by name
	importMemory: bool = False  # fill gaps from the memory of the sensor when NVDA starts

	def infoValue(self, name: str) -> Optional[int]:
		return dict(self.info).get(name)


def _number(value) -> Optional[float]:
	if isinstance(value, bool):
		return None
	try:
		number = float(value)
	except (TypeError, ValueError):
		return None
	return number if math.isfinite(number) else None


def _loadAlerts(item) -> tuple:
	"""(mode, limits) from the "alerts" entry of a sensor; anything that is not understood means the default."""
	raw = item.get("alerts")
	if not isinstance(raw, dict):
		return MODE_DEFAULT, Limits()
	mode = _MODE_NAMES.index(raw["mode"]) if raw.get("mode") in _MODE_NAMES else MODE_DEFAULT
	return mode, Limits(*(_number(raw.get(field)) for field in Limits._fields))


def _loadInfo(item) -> Tuple[Tuple[str, int], ...]:
	raw = item.get("info")
	if not isinstance(raw, dict):
		return ()
	return tuple(sorted(
		(str(key), int(value)) for key, value in raw.items()
		if isinstance(value, int) and not isinstance(value, bool)
	))


def load(path: str) -> List[Device]:
	"""The saved devices in their saved order. A missing or damaged file gives an empty list."""
	try:
		with open(path, encoding="utf-8") as f:
			data = json.load(f)
	except (OSError, ValueError):
		return []
	items = data.get("devices") if isinstance(data, dict) else None
	result: List[Device] = []
	seen = set()
	for item in items if isinstance(items, list) else []:
		if not isinstance(item, dict):
			continue
		address = str(item.get("address", "")).strip().upper()
		if not address or address in seen:
			continue
		seen.add(address)
		try:
			interval = max(0, int(item.get("interval", 0)))
		except (TypeError, ValueError):
			interval = 0
		mode, limits = _loadAlerts(item)
		result.append(Device(
			address, str(item.get("name", "")), str(item.get("bleName", "")), interval, mode, limits, _loadInfo(item),
			item.get("import") is True
		))
	return result


def _saveAlerts(device: Device) -> dict:
	data = {"mode": _MODE_NAMES[device.alertMode if 0 <= device.alertMode < len(_MODE_NAMES) else 0]}
	data.update({field: value for field, value in device.limits._asdict().items() if value is not None})
	return data


def save(path: str, devices: List[Device]) -> None:
	folder = os.path.dirname(path)
	if folder:
		os.makedirs(folder, exist_ok=True)
	data = {
		"devices": [
			{
				"address": d.address,
				"name": d.name,
				"bleName": d.bleName,
				"interval": d.interval,
				"alerts": _saveAlerts(d),
				**({"info": dict(d.info)} if d.info else {}),
				**({"import": True} if d.importMemory else {}),
			}
			for d in devices
		]
	}
	temporary = path + ".tmp"
	with open(temporary, "w", encoding="utf-8") as f:
		json.dump(data, f, ensure_ascii=False, indent=2)
	os.replace(temporary, path)
