"""Alerts: the settings, the rules that decide when an alert is due, and the texts of the messages.

Pure Python apart from the translation hook: no NVDA and no wx modules, so everything here can be tested
anywhere. The times that the engine gets are seconds of a monotonic clock, given by the caller.

An alert is due when a value has been beyond a limit for the hold time. After that the same alert is not
repeated for the quiet time (cooldown), also when the value moves back and forth around the limit. The value is
"back to normal" only when it is a margin inside the limit, so a value that stays near a limit does not make
a new alert every few seconds.
"""

import threading
from typing import Dict, List, NamedTuple, Optional, Tuple

import addonHandler

from . import formatter
from .devices import MODE_DEFAULT, MODE_OFF, MODE_OWN, Device, Limits

addonHandler.initTranslation()

CONDITIONS = ("tempHigh", "tempLow", "humHigh", "humLow")
# The events that can have a sound file of their own.
SOUND_EVENTS = ("tempHigh", "tempLow", "humHigh", "humLow", "normal", "silent")
MIN_TEMPERATURE, MAX_TEMPERATURE = -40.0, 100.0
DEFAULT_VALUES = Limits(30.0, 18.0, 70.0, 30.0)

_LIMIT_KEYS = (
	("tempHigh", "alertTempHigh"),
	("tempLow", "alertTempLow"),
	("humHigh", "alertHumHigh"),
	("humLow", "alertHumLow"),
)


def _soundKey(event: str) -> str:
	return "alertSound" + event[0].upper() + event[1:]


CONFIG_SPEC = {
	"alertsEnabled": "boolean(default=False)",
	"alertTempHighOn": "boolean(default=False)",
	"alertTempHigh": "float(default=30.0, min=-40.0, max=100.0)",
	"alertTempLowOn": "boolean(default=False)",
	"alertTempLow": "float(default=18.0, min=-40.0, max=100.0)",
	"alertHumHighOn": "boolean(default=False)",
	"alertHumHigh": "float(default=70.0, min=0.0, max=100.0)",
	"alertHumLowOn": "boolean(default=False)",
	"alertHumLow": "float(default=30.0, min=0.0, max=100.0)",
	"alertSilentOn": "boolean(default=False)",
	"alertSilentMinutes": "integer(default=15, min=1, max=1440)",
	"alertNotifyNormal": "boolean(default=False)",
	"alertSpeak": "boolean(default=True)",
	"alertBeep": "boolean(default=True)",
	"alertPlaySounds": "boolean(default=False)",
	"alertHoldSeconds": "integer(default=60, min=0, max=3600)",
	"alertTempMargin": "float(default=0.5, min=0.0, max=20.0)",
	"alertHumMargin": "float(default=3.0, min=0.0, max=50.0)",
	"alertCooldownMinutes": "integer(default=30, min=0, max=1440)",
	"alertReminderMinutes": "integer(default=0, min=0, max=1440)",
}
# The sound file of each event: the name of a file in the sounds folder, or empty (a double beep).
CONFIG_SPEC.update({_soundKey(event): "string(default='')" for event in SOUND_EVENTS})


# Units ---------------------------------------------------------------------------------------

def toDisplay(celsius: float, fahrenheit: bool) -> float:
	return celsius * 9 / 5 + 32 if fahrenheit else celsius


def fromDisplay(value: float, fahrenheit: bool) -> float:
	"""A temperature typed in the display unit, in degrees Celsius with two decimals."""
	return round((value - 32) * 5 / 9 if fahrenheit else value, 2)


def deltaToDisplay(celsius: float, fahrenheit: bool) -> float:
	return celsius * 9 / 5 if fahrenheit else celsius


def deltaFromDisplay(value: float, fahrenheit: bool) -> float:
	return round(value * 5 / 9 if fahrenheit else value, 2)


# Settings ------------------------------------------------------------------------------------

class AlertSettings(NamedTuple):
	enabled: bool = False
	limits: Limits = Limits()  # the default limits that are on
	values: Limits = DEFAULT_VALUES  # the numbers of all four limits, also of those that are off (remembered)
	silentOn: bool = False
	silentMinutes: int = 15
	notifyNormal: bool = False
	speak: bool = True
	beep: bool = True
	sounds: bool = False
	holdSeconds: int = 60
	tempMargin: float = 0.5  # degrees Celsius
	humMargin: float = 3.0  # percent
	cooldownMinutes: int = 30
	reminderMinutes: int = 0  # 0: never
	soundFiles: Tuple[Tuple[str, str], ...] = ()  # (event, file) of the events that have a file

	def soundFile(self, event: str) -> str:
		return dict(self.soundFiles).get(event, "")


def loadSettings(section) -> AlertSettings:
	"""The settings from the configuration section (anything that supports section["key"])."""
	on = {name: bool(section[prefix + "On"]) for name, prefix in _LIMIT_KEYS}
	numbers = {name: float(section[prefix]) for name, prefix in _LIMIT_KEYS}
	return AlertSettings(
		enabled=bool(section["alertsEnabled"]),
		limits=Limits(**{name: numbers[name] if on[name] else None for name in numbers}),
		values=Limits(**numbers),
		silentOn=bool(section["alertSilentOn"]),
		silentMinutes=int(section["alertSilentMinutes"]),
		notifyNormal=bool(section["alertNotifyNormal"]),
		speak=bool(section["alertSpeak"]),
		beep=bool(section["alertBeep"]),
		sounds=bool(section["alertPlaySounds"]),
		holdSeconds=int(section["alertHoldSeconds"]),
		tempMargin=float(section["alertTempMargin"]),
		humMargin=float(section["alertHumMargin"]),
		cooldownMinutes=int(section["alertCooldownMinutes"]),
		reminderMinutes=int(section["alertReminderMinutes"]),
		soundFiles=tuple((event, section[_soundKey(event)]) for event in SOUND_EVENTS if section[_soundKey(event)]),
	)


def saveSettings(section, settings: AlertSettings) -> None:
	section["alertsEnabled"] = settings.enabled
	for name, prefix in _LIMIT_KEYS:
		section[prefix + "On"] = getattr(settings.limits, name) is not None
		section[prefix] = float(getattr(settings.values, name))
	section["alertSilentOn"] = settings.silentOn
	section["alertSilentMinutes"] = settings.silentMinutes
	section["alertNotifyNormal"] = settings.notifyNormal
	section["alertSpeak"] = settings.speak
	section["alertBeep"] = settings.beep
	section["alertPlaySounds"] = settings.sounds
	section["alertHoldSeconds"] = settings.holdSeconds
	section["alertTempMargin"] = float(settings.tempMargin)
	section["alertHumMargin"] = float(settings.humMargin)
	section["alertCooldownMinutes"] = settings.cooldownMinutes
	section["alertReminderMinutes"] = settings.reminderMinutes
	files = dict(settings.soundFiles)
	for event in SOUND_EVENTS:
		section[_soundKey(event)] = files.get(event, "")


def limitsOf(device: Device, settings: AlertSettings) -> Limits:
	"""The limits that count for a sensor: the default ones, its own, or none."""
	if device.alertMode == MODE_OFF:
		return Limits()
	if device.alertMode == MODE_OWN:
		return device.limits
	return settings.limits


def isOutside(temperature: float, humidity: float, limits: Limits) -> bool:
	"""Whether a reading is beyond one of the limits."""
	return bool(
		(limits.tempHigh is not None and temperature > limits.tempHigh)
		or (limits.tempLow is not None and temperature < limits.tempLow)
		or (limits.humHigh is not None and humidity > limits.humHigh)
		or (limits.humLow is not None and humidity < limits.humLow)
	)


# The rules -----------------------------------------------------------------------------------

class Event(NamedTuple):
	"""Something to tell the user. kind: "alert", "reminder" or "normal"."""

	address: str
	condition: str  # one of CONDITIONS, or "silent"
	kind: str
	value: Optional[float] = None  # Celsius or percent; for "silent" the seconds without a reading

	@property
	def soundKey(self) -> str:
		return "normal" if self.kind == "normal" else self.condition


_OK, _PENDING, _ACTIVE = 0, 1, 2


class _State:
	__slots__ = ("phase", "since", "lastNotice", "announced")

	def __init__(self):
		self.phase = _OK
		self.since = 0.0
		self.lastNotice = 0.0
		self.announced = False


class AlertEngine:
	"""Decides when an alert is due. It is used by the scanner thread and by the timer thread of the silent
	sensors, so every method takes the lock."""

	def __init__(self):
		self._lock = threading.Lock()
		self._states: Dict[Tuple[str, str], _State] = {}
		self._fired: Dict[Tuple[str, str], float] = {}  # when an alert was last announced
		self._heard: Dict[str, float] = {}
		self._silent: Dict[str, bool] = {}  # address -> whether the alert for it was announced
		self._startedAt: Optional[float] = None

	def reset(self, now: float) -> None:
		"""Forget everything: scanning started, or the settings changed. A silent sensor is counted from now."""
		with self._lock:
			self._states.clear()
			self._fired.clear()
			self._heard.clear()
			self._silent.clear()
			self._startedAt = now

	def forget(self, address: str) -> None:
		with self._lock:
			self._forget(address)

	def keep(self, addresses) -> None:
		"""Forget the sensors that are not in the collection."""
		wanted = set(addresses)
		with self._lock:
			known = {key[0] for key in self._states} | {key[0] for key in self._fired} | set(self._heard) | set(self._silent)
			for address in known - wanted:
				self._forget(address)

	def _forget(self, address: str) -> None:
		for table in (self._states, self._fired):
			for key in [key for key in table if key[0] == address]:
				del table[key]
		self._heard.pop(address, None)
		self._silent.pop(address, None)

	def evaluate(
		self, address: str, now: float, temperature: float, humidity: float, limits: Limits, settings: AlertSettings
	) -> List[Event]:
		"""A value was heard from a sensor: the events that are due."""
		events: List[Event] = []
		with self._lock:
			self._heard[address] = now
			announced = self._silent.pop(address, None)
			if announced and settings.notifyNormal:
				events.append(Event(address, "silent", "normal"))
			for condition, value in (
				("tempHigh", temperature), ("tempLow", temperature), ("humHigh", humidity), ("humLow", humidity),
			):
				event = self._step(address, condition, now, value, getattr(limits, condition), settings)
				if event is not None:
					events.append(event)
		return events

	def _step(self, address, condition, now, value, limit, settings) -> Optional[Event]:
		key = (address, condition)
		if limit is None:
			self._states.pop(key, None)
			return None
		high = condition.endswith("High")
		margin = settings.tempMargin if condition.startswith("temp") else settings.humMargin
		violated = value > limit if high else value < limit
		back = value <= limit - margin if high else value >= limit + margin
		state = self._states.get(key)
		if state is None:
			state = self._states[key] = _State()
		if state.phase == _OK:
			if not violated:
				return None
			state.phase, state.since = _PENDING, now
		if state.phase == _PENDING:
			if not violated:
				state.phase = _OK
				return None
			if now - state.since < settings.holdSeconds:
				return None
			state.phase = _ACTIVE
			last = self._fired.get(key)
			if last is not None and now - last < settings.cooldownMinutes * 60:
				state.announced, state.lastNotice = False, last
				return None
			self._fired[key] = now
			state.announced, state.lastNotice = True, now
			return Event(address, condition, "alert", value)
		if back:
			state.phase = _OK
			if state.announced and settings.notifyNormal:
				return Event(address, condition, "normal", value)
			return None
		if (
			violated and state.announced and settings.reminderMinutes
			and now - state.lastNotice >= settings.reminderMinutes * 60
		):
			state.lastNotice = now
			return Event(address, condition, "reminder", value)
		return None

	def checkSilent(self, now: float, addresses, settings: AlertSettings) -> List[Event]:
		"""The sensors that have not been heard for the silent time, if they were not reported already."""
		events: List[Event] = []
		limit = settings.silentMinutes * 60
		with self._lock:
			for address in addresses:
				if address in self._silent:
					continue
				reference = self._heard.get(address, self._startedAt)
				if reference is None or now - reference < limit:
					continue
				key = (address, "silent")
				last = self._fired.get(key)
				if last is not None and now - last < settings.cooldownMinutes * 60:
					self._silent[address] = False
					continue
				self._fired[key] = now
				self._silent[address] = True
				events.append(Event(address, "silent", "alert", now - reference))
		return events


# Texts ---------------------------------------------------------------------------------------

def alertMessage(event: Event, name: str, fahrenheit: bool, temperatureDecimals: int, humidityDecimals: int) -> str:
	"""The spoken message of an event. name is the name of the sensor."""
	unit = "F" if fahrenheit else "C"
	value = event.value
	if event.condition == "silent":
		if event.kind == "normal":
			# Translators: Spoken when a sensor that was silent is heard again. {name} is the name of the sensor.
			return _("{name}: heard again").format(name=name)
		minutes = max(1, int(round((value or 0) / 60)))
		# Translators: Spoken alert when no reading of a sensor was heard for some time. {name} is the name of the
		# sensor and {count} the number of minutes.
		return ngettext(
			"{name}: no reading for {count} minute", "{name}: no reading for {count} minutes", minutes
		).format(name=name, count=minutes)
	if event.condition.startswith("temp"):
		text = formatter.formatNumber(toDisplay(value, fahrenheit), temperatureDecimals)
		if event.kind == "normal":
			# Translators: Spoken when the temperature is back to normal. {name} is the name of the sensor, {value}
			# the temperature and {unit} C or F.
			return _("{name}: temperature back to normal, {value} degrees {unit}").format(name=name, value=text, unit=unit)
		if event.condition == "tempHigh":
			# Translators: Spoken alert. {name} is the name of the sensor, {value} the temperature and {unit} C or F.
			return _("{name}: temperature high, {value} degrees {unit}").format(name=name, value=text, unit=unit)
		# Translators: Spoken alert. {name} is the name of the sensor, {value} the temperature and {unit} C or F.
		return _("{name}: temperature low, {value} degrees {unit}").format(name=name, value=text, unit=unit)
	text = formatter.formatNumber(value, humidityDecimals)
	if event.kind == "normal":
		# Translators: Spoken when the humidity is back to normal. {name} is the name of the sensor and {value} the
		# relative humidity in percent.
		return _("{name}: humidity back to normal, {value}%").format(name=name, value=text)
	if event.condition == "humHigh":
		# Translators: Spoken alert. {name} is the name of the sensor and {value} the relative humidity in percent.
		return _("{name}: humidity high, {value}%").format(name=name, value=text)
	# Translators: Spoken alert. {name} is the name of the sensor and {value} the relative humidity in percent.
	return _("{name}: humidity low, {value}%").format(name=name, value=text)


def soundEventLabels() -> List[Tuple[str, str]]:
	"""(event, name) of the events that can have a sound file."""
	return [
		# Translators: Name of an alert event in the list of sounds.
		("tempHigh", _("Temperature high")),
		# Translators: Name of an alert event in the list of sounds.
		("tempLow", _("Temperature low")),
		# Translators: Name of an alert event in the list of sounds.
		("humHigh", _("Humidity high")),
		# Translators: Name of an alert event in the list of sounds.
		("humLow", _("Humidity low")),
		# Translators: Name of an alert event in the list of sounds: a value is back inside its limits.
		("normal", _("Back to normal")),
		# Translators: Name of an alert event in the list of sounds: no reading of a sensor was heard for a while.
		("silent", _("Sensor silent")),
	]


def modeChoices() -> List[str]:
	"""The choices of the alerts of one sensor, in the order of MODE_DEFAULT, MODE_OWN and MODE_OFF."""
	return [
		# Translators: A choice of the alerts of one sensor: the limits of the settings are used.
		_("Use the default limits"),
		# Translators: A choice of the alerts of one sensor: the sensor has limits of its own.
		_("Use limits of my own"),
		# Translators: A choice of the alerts of one sensor: no alerts at all.
		_("No alerts for this sensor"),
	]


def modeColumn(mode: int) -> str:
	"""The text of the Alerts column in the list of sensors."""
	if mode == MODE_OWN:
		# Translators: In the list of followed sensors, the alerts of a sensor that has limits of its own.
		return _("Own limits")
	if mode == MODE_OFF:
		# Translators: In the list of followed sensors, the alerts of a sensor that has none.
		return _("Off")
	# Translators: In the list of followed sensors, the alerts of a sensor that uses the default limits.
	return _("Default")
