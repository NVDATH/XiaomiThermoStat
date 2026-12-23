"""A diagnostic log in a text file of the data folder.

NVDA's own log is hard to filter when something has to be watched for days, so the lines about the reception of the
sensors go into a file of their own, which can be renamed and sent as it is. The file is kept short: when it gets
too long its older half is dropped. Pure standard library; nothing else of the add-on depends on it.
"""

import os
import threading
from datetime import datetime

FILE_NAME = "reception-log.txt"
MAX_BYTES = 400000


class DiagnosticLog:
	def __init__(self, path: str, maxBytes: int = MAX_BYTES):
		self._path = path
		self._maxBytes = maxBytes
		self._lock = threading.Lock()

	@property
	def path(self) -> str:
		return self._path

	def write(self, text: str) -> None:
		"""Adds a line that starts with the date and time. A problem with the file is never a problem of the add-on."""
		line = "%s %s\n" % (datetime.now().astimezone().isoformat(timespec="seconds"), text)
		with self._lock:
			try:
				folder = os.path.dirname(self._path)
				if folder:
					os.makedirs(folder, exist_ok=True)
				with open(self._path, "a", encoding="utf-8", newline="") as f:
					f.write(line)
				if os.path.getsize(self._path) > self._maxBytes:
					self._trim()
			except OSError:
				pass

	def _trim(self) -> None:
		with open(self._path, "rb") as f:
			data = f.read()
		kept = data[len(data) // 2:]
		cut = kept.find(b"\n")
		kept = kept[cut + 1:] if cut >= 0 else b""  # the first line of the kept half may be cut
		temporary = self._path + ".tmp"
		with open(temporary, "wb") as f:
			f.write(kept)
		os.replace(temporary, self._path)
