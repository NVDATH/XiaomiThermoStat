"""The sounds of the alerts: checking a sound file, keeping a copy of it in the data folder, and playing.

The files chosen by the user are copied into the folder "sounds" next to the readings and referred to by their
file name, so an alert still has its sound when the original file is moved or deleted. A sound plays in a thread
of its own, one at a time, so the scanner thread and NVDA's main thread never wait for it. An event that has no
file, or whose file cannot be played, gets a double beep.
"""

import os
import threading
import time
from typing import Dict, Iterable, Optional

import addonHandler
import nvwave
import tones
from logHandler import log

addonHandler.initTranslation()

# A longer sound would hold the next alert back.
MAX_SECONDS = 30.0


def check(path: str) -> Optional[str]:
	"""None if the file is a WAV sound that can be used for an alert, otherwise the reason why not."""
	try:
		import wave  # not every Python of NVDA has every module of the standard library: only here, and guarded
	except ImportError:
		return None
	try:
		with wave.open(path, "rb") as sound:
			frames, rate = sound.getnframes(), sound.getframerate()
	except (OSError, EOFError, wave.Error):
		# Translators: Error when a file chosen as the sound of an alert cannot be used.
		return _("This is not a WAV sound file that can be played.")
	if rate <= 0 or frames / rate > MAX_SECONDS:
		# Translators: Error when a file chosen as the sound of an alert is too long. {seconds} is a number.
		return _("The sound is longer than {seconds} seconds.").format(seconds=int(MAX_SECONDS))
	return None


def isStored(value: str) -> bool:
	"""Whether a value is the name of a file in the sounds folder (otherwise it is the path of a file to copy)."""
	return bool(value) and os.path.basename(value) == value


def soundPath(folder: str, name: str) -> str:
	return os.path.join(folder, os.path.basename(name))


def _sameContent(first: str, second: str) -> bool:
	try:
		if os.path.getsize(first) != os.path.getsize(second):
			return False
		with open(first, "rb") as a, open(second, "rb") as b:
			while True:
				chunk = a.read(65536)
				if chunk != b.read(65536):
					return False
				if not chunk:
					return True
	except OSError:
		return False


def _copy(source: str, target: str) -> None:
	with open(source, "rb") as a, open(target, "wb") as b:
		while True:
			chunk = a.read(65536)
			if not chunk:
				return
			b.write(chunk)


def install(source: str, folder: str) -> str:
	"""Copies a sound file into the folder and returns its name there. The same file is not copied twice, and a
	different file with the same name gets a number."""
	os.makedirs(folder, exist_ok=True)
	base = os.path.basename(source)
	stem, extension = os.path.splitext(base)
	name, number = base, 1
	while True:
		target = os.path.join(folder, name)
		if not os.path.exists(target):
			_copy(source, target)
			return name
		if _sameContent(source, target):
			return name
		number += 1
		name = "%s-%d%s" % (stem, number, extension)


def installAll(files: Dict[str, str], folder: str) -> Dict[str, str]:
	"""Every file that is still a path is copied into the folder; the result refers to names only. A file that
	cannot be copied is left out (the event gets a beep)."""
	result = {}
	for event, value in files.items():
		if isStored(value):
			result[event] = value
			continue
		try:
			result[event] = install(value, folder)
		except OSError:
			log.error("XiaomiThermoStat: could not copy the sound file %s" % value, exc_info=True)
	return result


def removeUnused(folder: str, names: Iterable[str]) -> None:
	"""Deletes files of the folder that no event uses any more."""
	for name in names:
		if not isStored(name):
			continue
		try:
			os.remove(os.path.join(folder, name))
		except OSError:
			pass


class AlertPlayer:
	def __init__(self):
		self._lock = threading.Lock()
		self._closed = False
		self._reported = set()

	def close(self) -> None:
		self._closed = True

	def play(self, path: Optional[str] = None) -> None:
		"""Plays a sound file, or a double beep when there is no file. Returns at once."""
		if self._closed:
			return
		threading.Thread(target=self._run, args=(path,), name="XiaomiThermoStatAlertSound", daemon=True).start()

	def _run(self, path: Optional[str]) -> None:
		with self._lock:  # NVDA stops the wave that is playing when another one starts: one sound at a time
			if self._closed:
				return
			if path:
				try:
					if not os.path.isfile(path):
						raise FileNotFoundError(path)
					nvwave.playWaveFile(path, asynchronous=False)
					return
				except Exception:
					if path not in self._reported:
						self._reported.add(path)
						log.warning("XiaomiThermoStat: could not play the alert sound %s" % path, exc_info=True)
			self._beep()

	@staticmethod
	def _beep() -> None:
		try:
			tones.beep(880, 100)
			time.sleep(0.15)
			tones.beep(1175, 100)
		except Exception:
			log.error("XiaomiThermoStat: could not play the alert beep", exc_info=True)
