"""Storage of the readings: a folder for each sensor, a CSV file for each month.

    <data folder>/readings/<address with dashes>/2026-12.csv        the month that is being written
    <data folder>/readings/<address with dashes>/2026-11.csv.gz     a month that is over, compressed
    <data folder>/readings/<address with dashes>/battery.csv        one battery value for each hour

A row has the time (ISO 8601 with UTC offset), the device, temperature, humidity, battery_pct and battery_mv. Plain
text, and a crash can at worst damage the last row, which the reader skips. Only the months that a statistics
period needs are read, and they are kept in memory as columns of numbers (about 15 bytes a reading, where a Python
object for each reading takes about 460), so a year of readings of several sensors stays small.
"""

import csv
import gzip
import os
import threading
from array import array
from bisect import bisect_left
from datetime import datetime
from typing import Dict, Iterable, Iterator, List, NamedTuple, Optional

from .decoder import Reading

HEADER = ["time", "device", "temperature", "humidity", "battery_pct", "battery_mv"]
BATTERY_HEADER = ["time", "battery_pct", "battery_mv"]
_HEADER_LINE = ",".join(HEADER)
_TAIL_BYTES = 8192
_MAX_TAIL_BYTES = 8 * 1024 * 1024
_RECENT_ROWS = 2000  # how many of the newest readings tell the usual spacing of a sensor
_BATTERY_FILE = "battery.csv"
# A record of the memory of a sensor that is imported again can get another time (the clock of the sensor was set
# or had drifted meanwhile). An imported row with the same values this close in time is that record.
_SAME_RECORD_SECONDS = 1800.0


class Record(NamedTuple):
	when: datetime
	device: str
	reading: Reading


class Sample(NamedTuple):
	"""A stored reading with the time as epoch seconds."""

	when: float
	device: str
	temperature: float
	humidity: float
	batteryPct: Optional[int] = None
	batteryMv: Optional[int] = None


def _parseSample(line: str) -> Optional[Sample]:
	parts = line.split(",")
	if len(parts) != len(HEADER) or parts[0] == HEADER[0]:
		return None
	try:
		return Sample(
			datetime.fromisoformat(parts[0]).timestamp(),
			parts[1],
			float(parts[2]),
			float(parts[3]),
			int(parts[4]) if parts[4] else None,
			int(parts[5]) if parts[5] else None,
		)
	except ValueError:
		return None


def _parseLine(line: str) -> Optional[Record]:
	row = next(csv.reader([line]), None)
	if row is None or len(row) != len(HEADER) or row[0] == HEADER[0]:
		return None
	try:
		return Record(
			datetime.fromisoformat(row[0]),
			row[1],
			Reading(
				float(row[2]),
				float(row[3]),
				int(row[4]) if row[4] else None,
				int(row[5]) if row[5] else None,
			),
		)
	except ValueError:
		return None


# Names ---------------------------------------------------------------------------------------

def folderName(address: str) -> str:
	"""The folder of a sensor: its address without the colons, which a file name cannot have."""
	return address.upper().replace(":", "-")


def addressOf(folder: str) -> str:
	parts = folder.upper().split("-")
	if len(parts) == 6 and all(len(part) == 2 for part in parts):
		return ":".join(parts)
	return folder.upper()


def monthKey(when) -> str:
	"""The month of a time (a datetime, or epoch seconds in the local time) as 2026-12."""
	if not isinstance(when, datetime):
		when = datetime.fromtimestamp(when)
	return when.strftime("%Y-%m")


def _month(name: str) -> Optional[str]:
	"""The month of a file name such as 2026-12.csv or 2026-12.csv.gz, or None."""
	for ending in (".csv.gz", ".csv"):
		if name.endswith(ending):
			stem = name[:-len(ending)]
			if len(stem) == 7 and stem[4] == "-" and stem[:4].isdigit() and stem[5:].isdigit():
				return stem
	return None


# Columns -------------------------------------------------------------------------------------

class Columns:
	"""The readings of one sensor as columns of numbers. Temperature and humidity are kept in hundredths, as the
	files have two decimals. A missing battery value is -1."""

	__slots__ = ("device", "when", "temp", "hum", "pct", "mv")

	def __init__(self, device: str):
		self.device = device
		self.when = array("d")
		self.temp = array("h")
		self.hum = array("H")
		self.pct = array("h")
		self.mv = array("h")

	def __len__(self) -> int:
		return len(self.when)

	def add(self, sample: Sample) -> bool:
		"""Adds a reading. False (and nothing added) if a value does not fit, which a plausible reading does."""
		try:
			temp = int(round(sample.temperature * 100))
			hum = int(round(sample.humidity * 100))
			pct = -1 if sample.batteryPct is None else sample.batteryPct
			mv = -1 if sample.batteryMv is None else sample.batteryMv
			# All the arrays are checked before the first one grows.
			array("h", (temp, pct, mv)), array("H", (hum,))
		except (OverflowError, ValueError):
			return False
		self.when.append(sample.when)
		self.temp.append(temp)
		self.hum.append(hum)
		self.pct.append(pct)
		self.mv.append(mv)
		return True

	def sample(self, index: int) -> Sample:
		pct, mv = self.pct[index], self.mv[index]
		return Sample(
			self.when[index],
			self.device,
			self.temp[index] / 100,
			self.hum[index] / 100,
			None if pct < 0 else pct,
			None if mv < 0 else mv,
		)

	def extend(self, other: "Columns", start: int = 0, stop: Optional[int] = None) -> None:
		stop = len(other) if stop is None else stop
		for name in ("when", "temp", "hum", "pct", "mv"):
			getattr(self, name).extend(getattr(other, name)[start:stop])

	def sortByTime(self) -> None:
		order = sorted(range(len(self.when)), key=self.when.__getitem__)
		for name in ("when", "temp", "hum", "pct", "mv"):
			column = getattr(self, name)
			column[:] = array(column.typecode, (column[i] for i in order))

	def isSorted(self, start: int = 0) -> bool:
		when = self.when
		return all(when[i - 1] <= when[i] for i in range(max(start, 1), len(when)))


class Series:
	"""A run of the readings of one sensor, sorted by time: rows [first, stop) of some Columns. It behaves like a
	list of Sample; a Sample is made only when it is asked for, so a long run costs no memory. The columns give the
	numbers of the whole run at once, for the calculations."""

	def __init__(self, columns: Columns, first: int = 0, stop: Optional[int] = None):
		self._columns = columns
		self._first = first
		self._stop = len(columns) if stop is None else stop

	def __len__(self) -> int:
		return self._stop - self._first

	def __bool__(self) -> bool:
		return self._stop > self._first

	def __getitem__(self, index):
		if isinstance(index, slice):
			start, stop, step = index.indices(len(self))
			if step != 1:
				return [self[i] for i in range(start, stop, step)]
			return Series(self._columns, self._first + start, self._first + max(start, stop))
		if index < 0:
			index += len(self)
		if not 0 <= index < len(self):
			raise IndexError("Series index out of range")
		return self._columns.sample(self._first + index)

	def __iter__(self) -> Iterator[Sample]:
		columns = self._columns
		for index in range(self._first, self._stop):
			yield columns.sample(index)

	def whens(self):
		return self._columns.when[self._first:self._stop]

	def temps(self) -> List[float]:
		return [value / 100 for value in self._columns.temp[self._first:self._stop]]

	def hums(self) -> List[float]:
		return [value / 100 for value in self._columns.hum[self._first:self._stop]]

	def pcts(self) -> List[Optional[int]]:
		return [None if value < 0 else value for value in self._columns.pct[self._first:self._stop]]

	def mvs(self) -> List[Optional[int]]:
		return [None if value < 0 else value for value in self._columns.mv[self._first:self._stop]]


def _concatenate(parts: List[Columns]) -> Columns:
	merged = Columns(parts[0].device)
	for part in parts:
		merged.extend(part)
	if not merged.isSorted():
		merged.sortByTime()
	return merged


class _Month:
	__slots__ = ("path", "columns", "offset")

	def __init__(self, path: str, device: str):
		self.path = path
		self.columns = Columns(device)
		self.offset = 0  # bytes of a plain file that were read


def _readBytes(path: str, offset: int = 0) -> bytes:
	if path.endswith(".gz"):
		with gzip.open(path, "rb") as f:
			return f.read()
	with open(path, "rb") as f:
		f.seek(offset)
		return f.read()


def _lines(path: str) -> List[str]:
	return _readBytes(path).decode("utf-8", errors="replace").splitlines()


class StoredSensor:
	"""The stored readings of one sensor, for the statistics (see stats.ListData for what a sensor offers)."""

	def __init__(self, store: "ReadingStore", address: str):
		self._store = store
		self.address = address

	@property
	def first(self) -> Optional[float]:
		"""When the sensor was first stored."""
		return self._store._firstOf(self.address)

	def recent(self) -> Series:
		"""The newest readings: they tell the usual spacing of the sensor."""
		return self._store._recent(self.address)

	def between(self, start: Optional[float], end: Optional[float]) -> Series:
		"""The readings from start (included) to end (not), or all of them when start is None."""
		return self._store._between(self.address, start, end)

	def batteryUpTo(self, end: float) -> List[Sample]:
		"""One reading with a battery value for each hour up to a time: what the battery estimate needs."""
		return self._store._battery(self.address, end)


class ReadingStore:
	def __init__(self, folder: str):
		self._folder = folder
		self._root = os.path.join(folder, "readings")
		# The months read so far, for the statistics: (address, month) -> _Month. A month that is being written is
		# read again from where it ended last time.
		self._lock = threading.Lock()
		# Appending a row, compressing a month and deleting a sensor never happen together.
		self._fileLock = threading.Lock()
		self._months: Dict[tuple, _Month] = {}
		self._firsts: Dict[str, float] = {}
		self._batteryHours: Dict[str, int] = {}

	@property
	def folder(self) -> str:
		return self._folder

	# Files -------------------------------------------------------------------------------------

	def _sensorFolder(self, address: str) -> str:
		return os.path.join(self._root, folderName(address))

	def _addresses(self) -> List[str]:
		try:
			names = sorted(os.listdir(self._root))
		except OSError:
			return []
		return [addressOf(name) for name in names if os.path.isdir(os.path.join(self._root, name))]

	def _monthFiles(self, address: str) -> Dict[str, str]:
		"""{month: path} of the files of a sensor. A plain file wins over a compressed one of the same month."""
		folder = self._sensorFolder(address)
		try:
			names = os.listdir(folder)
		except OSError:
			return {}
		found: Dict[str, str] = {}
		for name in sorted(names):
			month = _month(name)
			if month is not None and (name.endswith(".csv") or month not in found):
				found[month] = os.path.join(folder, name)
		return found

	def files(self, address: Optional[str] = None) -> List[str]:
		"""The files of the readings, oldest month first. For tools and tests."""
		addresses = [address.upper()] if address else self._addresses()
		return [path for a in addresses for month, path in sorted(self._monthFiles(a).items())]

	def lines(self, address: Optional[str] = None) -> List[str]:
		"""Every stored row as text, without the header lines. For tools and tests."""
		return [
			line for path in self.files(address) for line in _lines(path) if line and not line.startswith(HEADER[0] + ",")
		]

	def hasData(self) -> bool:
		"""Whether any reading is stored."""
		for address in self._addresses():
			for path in self._monthFiles(address).values():
				try:
					if path.endswith(".gz") or os.path.getsize(path) > len(_HEADER_LINE) + 1:
						return True
				except OSError:
					continue
		return False

	def sensors(self) -> Dict[str, StoredSensor]:
		"""The sensors that have stored readings: address -> StoredSensor."""
		return {address: StoredSensor(self, address) for address in self._addresses() if self._monthFiles(address)}

	def release(self) -> None:
		"""Lets go of what the statistics read, except the newest month of each sensor."""
		with self._lock:
			newest = {}
			for address, month in self._months:
				newest[address] = max(newest.get(address, month), month)
			for key in [key for key in self._months if key[1] != newest[key[0]]]:
				del self._months[key]

	# Writing -----------------------------------------------------------------------------------

	def append(self, record: Record) -> None:
		with self._fileLock:
			self._append(record)
			self._noteBattery(record)

	def _append(self, record: Record) -> None:
		folder = self._sensorFolder(record.device)
		os.makedirs(folder, exist_ok=True)
		path = os.path.join(folder, monthKey(record.when) + ".csv")
		if not os.path.exists(path) and os.path.exists(path + ".gz"):
			self._unarchive(path)  # a reading for a month that was compressed: the month is written again
		try:
			size = os.path.getsize(path)
		except OSError:
			size = 0
		needNewline = False
		if size > 0:
			with open(path, "rb") as f:
				f.seek(-1, os.SEEK_END)
				needNewline = f.read(1) != b"\n"
		reading = record.reading
		with open(path, "a", encoding="utf-8", newline="") as f:
			if needNewline:
				f.write("\n")
			writer = csv.writer(f, lineterminator="\n")
			if size == 0:
				writer.writerow(HEADER)
			writer.writerow([
				record.when.isoformat(timespec="seconds"),
				record.device,
				"%.2f" % reading.temperature,
				"%.2f" % reading.humidity,
				"" if reading.batteryPct is None else reading.batteryPct,
				"" if reading.batteryMv is None else reading.batteryMv,
			])

	def _noteBattery(self, record: Record) -> None:
		"""One battery value for each hour goes into battery.csv, which the battery estimate reads instead of every
		reading of a year."""
		reading = record.reading
		if reading.batteryPct is None and reading.batteryMv is None:
			return
		address = record.device.upper()
		hour = int(record.when.timestamp() // 3600)
		if address not in self._batteryHours:
			last = self._lastBatteryPoint(address)
			self._batteryHours[address] = int(last.when // 3600) if last is not None else -1
		if hour <= self._batteryHours[address]:
			return
		self._batteryHours[address] = hour
		path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
		new = not os.path.exists(path) or os.path.getsize(path) == 0
		with open(path, "a", encoding="utf-8", newline="") as f:
			writer = csv.writer(f, lineterminator="\n")
			if new:
				writer.writerow(BATTERY_HEADER)
			writer.writerow([
				record.when.isoformat(timespec="seconds"),
				"" if reading.batteryPct is None else reading.batteryPct,
				"" if reading.batteryMv is None else reading.batteryMv,
			])

	def _lastBatteryPoint(self, address: str) -> Optional[Sample]:
		points = self._readBatteryFile(address)
		return points[-1] if points else None

	def _readBatteryFile(self, address: str) -> List[Sample]:
		path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
		try:
			lines = _lines(path)
		except OSError:
			return []
		points = []
		for line in lines:
			parts = line.split(",")
			if len(parts) != 3 or parts[0] == BATTERY_HEADER[0]:
				continue
			try:
				points.append(Sample(
					datetime.fromisoformat(parts[0]).timestamp(), address, 0.0, 0.0,
					int(parts[1]) if parts[1] else None, int(parts[2]) if parts[2] else None))
			except ValueError:
				continue
		return points

	def _battery(self, address: str, end: float) -> List[Sample]:
		path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
		if not os.path.exists(path) and self._monthFiles(address):
			self._rebuildBattery(address)
		return [point for point in self._readBatteryFile(address) if point.when < end]

	def _rebuildBattery(self, address: str) -> None:
		"""Makes battery.csv again from the readings (it was deleted, or the readings were copied here)."""
		with self._fileLock:
			path = os.path.join(self._sensorFolder(address), _BATTERY_FILE)
			hour, rows = -1, []
			for month, source in sorted(self._monthFiles(address).items()):
				for line in _lines(source):
					sample = _parseSample(line)
					if sample is None or (sample.batteryPct is None and sample.batteryMv is None):
						continue
					if int(sample.when // 3600) > hour:
						hour = int(sample.when // 3600)
						parts = line.split(",")
						rows.append([parts[0], parts[4], parts[5]])
			temporary = path + ".tmp"
			with open(temporary, "w", encoding="utf-8", newline="") as f:
				writer = csv.writer(f, lineterminator="\n")
				writer.writerow(BATTERY_HEADER)
				writer.writerows(rows)
			os.replace(temporary, path)
			self._batteryHours.pop(address, None)

	def _unarchive(self, path: str) -> None:
		with gzip.open(path + ".gz", "rb") as source, open(path, "wb") as target:
			while True:
				chunk = source.read(1 << 20)
				if not chunk:
					break
				target.write(chunk)
		os.remove(path + ".gz")

	def merge(self, address: str, samples, interval: float) -> int:
		"""Adds readings of the past: samples of (time, temperature, humidity, millivolts). Only those are added whose
		storage interval has no reading yet, and that were not imported before with a somewhat other time. The month files are rewritten in time order, because the newest reading is
		taken from the end of a file. Returns how many were added. Raises OSError."""
		address = address.upper()
		months: Dict[str, list] = {}
		for sample in sorted(samples):
			months.setdefault(monthKey(sample[0]), []).append(sample)
		added = 0
		with self._fileLock:
			folder = self._sensorFolder(address)
			os.makedirs(folder, exist_ok=True)
			for month, items in months.items():
				path = os.path.join(folder, month + ".csv")
				if not os.path.exists(path) and os.path.exists(path + ".gz"):
					self._unarchive(path)
				rows = []
				for line in _lines(path) if os.path.exists(path) else []:
					sample = _parseSample(line)
					if sample is not None:
						rows.append((sample.when, line))
				used = {int(when // interval) for when, line in rows}
				# (temperature, humidity, millivolts) -> times of the rows imported earlier (they have no battery percent)
				imported: Dict[tuple, list] = {}
				for when, line in rows:
					parts = line.split(",")
					if not parts[4]:
						imported.setdefault((parts[2], parts[3], parts[5]), []).append(when)
				new = 0
				for when, temperature, humidity, millivolts in items:
					bucket = int(when // interval)
					if bucket in used:
						continue
					key = ("%.2f" % temperature, "%.2f" % humidity, str(millivolts))
					if any(abs(when - other) <= _SAME_RECORD_SECONDS for other in imported.get(key, ())):
						continue
					used.add(bucket)
					new += 1
					rows.append((when, ",".join([
						datetime.fromtimestamp(when).astimezone().isoformat(timespec="seconds"), address,
						"%.2f" % temperature, "%.2f" % humidity, "", str(millivolts),
					])))
				if not new:
					continue
				rows.sort(key=lambda row: row[0])
				with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
					f.write("".join(line + "\n" for line in [_HEADER_LINE] + [row[1] for row in rows]))
				os.replace(path + ".tmp", path)
				with self._lock:
					self._months.pop((address, month), None)
					self._firsts.pop(address, None)
				added += new
		return added

	def archive(self, now: Optional[datetime] = None) -> int:
		"""Compresses every month that is over. Returns how many files were compressed. Meant for a thread of its
		own: a large month takes a few seconds."""
		current = monthKey(now or datetime.now())
		count = 0
		for address in self._addresses():
			for month, path in sorted(self._monthFiles(address).items()):
				if month < current and path.endswith(".csv"):
					try:
						self._compress(path)
						count += 1
					except OSError:
						pass
		return count

	def _compress(self, path: str) -> None:
		with self._fileLock:
			temporary = path + ".gz.tmp"
			with open(path, "rb") as source, gzip.open(temporary, "wb", compresslevel=6) as target:
				while True:
					chunk = source.read(1 << 20)
					if not chunk:
						break
					target.write(chunk)
			os.replace(temporary, path + ".gz")
			os.remove(path)

	def deleteDevice(self, device: str) -> int:
		"""Deletes every stored reading of a sensor. Returns how many readings were deleted."""
		address = device.upper()
		with self._fileLock:
			files = self._monthFiles(address)
			count = 0
			for path in files.values():
				try:
					count += sum(1 for line in _lines(path) if line and not line.startswith(HEADER[0] + ","))
				except OSError:
					pass
			folder = self._sensorFolder(address)
			try:
				names = os.listdir(folder)
			except OSError:
				return 0
			for name in names:
				try:
					os.remove(os.path.join(folder, name))
				except OSError:
					pass
			try:
				os.rmdir(folder)
			except OSError:
				pass
			with self._lock:
				for key in [key for key in self._months if key[0] == address]:
					del self._months[key]
				self._firsts.pop(address, None)
			self._batteryHours.pop(address, None)
			return count

	# Reading -----------------------------------------------------------------------------------

	def last(self, device: Optional[str] = None) -> Optional[Record]:
		"""The newest record, of the given device if one is given."""
		if device:
			return self._lastOf(device.upper())
		best = None
		for address in self._addresses():
			record = self._lastOf(address)
			if record is not None and (best is None or record.when > best.when):
				best = record
		return best

	def _lastOf(self, address: str) -> Optional[Record]:
		for month, path in sorted(self._monthFiles(address).items(), reverse=True):
			try:
				record = self._lastInFile(path)
			except OSError:
				continue
			if record is not None:
				return record
		return None

	@staticmethod
	def _lastInFile(path: str) -> Optional[Record]:
		if path.endswith(".gz"):
			for line in reversed(_lines(path)):
				record = _parseLine(line)
				if record is not None:
					return record
			return None
		size = os.path.getsize(path)
		window = _TAIL_BYTES
		while True:
			start = max(0, size - window)
			with open(path, "rb") as f:
				f.seek(start)
				chunk = f.read(size - start)
			lines = chunk.decode("utf-8", errors="replace").splitlines()
			if start > 0 and lines:
				lines = lines[1:]  # the first line may be cut off
			for line in reversed(lines):
				record = _parseLine(line)
				if record is not None:
					return record
			if start == 0 or window >= _MAX_TAIL_BYTES:
				return None
			window *= 4

	def _firstOf(self, address: str) -> Optional[float]:
		with self._lock:
			if address in self._firsts:
				return self._firsts[address]
		first = None
		for month, path in sorted(self._monthFiles(address).items()):
			try:
				for line in _lines(path) if path.endswith(".gz") else self._head(path):
					sample = _parseSample(line)
					if sample is not None:
						first = sample.when
						break
			except OSError:
				continue
			if first is not None:
				break
		if first is not None:
			with self._lock:
				self._firsts[address] = first
		return first

	@staticmethod
	def _head(path: str, count: int = 50) -> List[str]:
		with open(path, "rb") as f:
			return [line.decode("utf-8", errors="replace").rstrip("\r\n") for line in f.readlines(8192)][:count]

	def _columns(self, address: str, month: str) -> Optional[Columns]:
		"""The columns of one month of a sensor: read now, or the rows that were added since the last time."""
		for attempt in range(2):
			path = self._monthFiles(address).get(month)
			if path is None:
				return None
			try:
				return self._load(address, month, path)
			except FileNotFoundError:
				continue  # the month was compressed right now: look again
			except OSError:
				return None
		return None

	def _load(self, address: str, month: str, path: str) -> Columns:
		with self._lock:
			entry = self._months.get((address, month))
			if entry is None or entry.path != path:
				entry = self._months[(address, month)] = _Month(path, address)
			columns = entry.columns
			if path.endswith(".gz"):
				if len(columns):
					return columns  # a month that is over does not change
				data = _readBytes(path)
				complete = data
			else:
				size = os.path.getsize(path)
				if size < entry.offset:
					entry.columns = columns = Columns(address)
					entry.offset = 0
				if size == entry.offset:
					return columns
				data = _readBytes(path, entry.offset)
				end = data.rfind(b"\n")
				if end < 0:
					return columns  # a row that is still being written
				entry.offset += end + 1
				complete = data[:end + 1]
			before = len(columns)
			for line in complete.decode("utf-8", errors="replace").splitlines():
				sample = _parseSample(line)
				if sample is not None:
					columns.add(sample)
			if not columns.isSorted(before):
				columns.sortByTime()
			return columns

	def _between(self, address: str, start: Optional[float], end: Optional[float]) -> Series:
		months = sorted(self._monthFiles(address))
		if start is not None:
			months = [month for month in months if month >= monthKey(start)]
		if end is not None:
			months = [month for month in months if month <= monthKey(end - 0.001)]  # end itself is not included
		parts = [columns for columns in (self._columns(address, month) for month in months) if columns is not None]
		parts = [part for part in parts if len(part)]
		if not parts:
			return Series(Columns(address))
		columns = parts[0] if len(parts) == 1 else _concatenate(parts)
		first = 0 if start is None else bisect_left(columns.when, start)
		stop = len(columns) if end is None else bisect_left(columns.when, end)
		return Series(columns, first, max(first, stop))

	def _recent(self, address: str) -> Series:
		months = sorted(self._monthFiles(address), reverse=True)
		parts: List[Columns] = []
		total = 0
		for month in months:
			columns = self._columns(address, month)
			if columns is not None and len(columns):
				parts.insert(0, columns)
				total += len(columns)
			if total >= _RECENT_ROWS:
				break
		if not parts:
			return Series(Columns(address))
		columns = parts[0] if len(parts) == 1 else _concatenate(parts)
		return Series(columns, max(0, len(columns) - _RECENT_ROWS))

	def samples(self) -> List[Sample]:
		"""Every stored reading of every sensor as a list, sorted by time. A year of several sensors makes a list that
		takes a lot of memory, so this is for tools and tests: the statistics use sensors()."""
		merged: List[Sample] = []
		for sensor in self.sensors().values():
			merged.extend(sensor.between(None, None))
		merged.sort(key=lambda sample: sample.when)
		return merged
