# Patch 11: fix the import error (filecmp), TEMP log of advertisements

Files to open before applying: __init__.py, alertsounds.py, test_alerts.py

@@@ PATCH 1/8 | addon/globalPlugins/mithermo/alertsounds.py | change 1
@@@ OLD
import filecmp
import os
import shutil
import threading
import time
import wave
@@@ NEW
import os
import threading
import time
@@@ END

@@@ PATCH 2/8 | addon/globalPlugins/mithermo/alertsounds.py | change 2
@@@ OLD
	"""None if the file is a WAV sound that can be used for an alert, otherwise the reason why not."""
@@@ NEW
	"""None if the file is a WAV sound that can be used for an alert, otherwise the reason why not."""
	try:
		import wave  # not every Python of NVDA has every module of the standard library: only here, and guarded
	except ImportError:
		return None
@@@ END

@@@ PATCH 3/8 | addon/globalPlugins/mithermo/alertsounds.py | change 3
@@@ OLD

def install(source: str, folder: str) -> str:
@@@ NEW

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
@@@ END

@@@ PATCH 4/8 | addon/globalPlugins/mithermo/alertsounds.py | change 4
@@@ OLD
			shutil.copyfile(source, target)
			return name
		if filecmp.cmp(source, target, shallow=False):
@@@ NEW
			_copy(source, target)
			return name
		if _sameContent(source, target):
@@@ END

@@@ PATCH 5/8 | addon/globalPlugins/mithermo/__init__.py | change 5
@@@ OLD
		self._failureLogged = False
		# The latest battery voltage of each sensor, heard in a packet of its own: address -> (mV, time heard).
@@@ NEW
		self._failureLogged = False
		self._tempSeen = set()  # TEMP diagnostic: the kinds of advertisement that were logged already
		# The latest battery voltage of each sensor, heard in a packet of its own: address -> (mV, time heard).
@@@ END

@@@ PATCH 6/8 | addon/globalPlugins/mithermo/__init__.py | change 6
@@@ OLD
			address = address.upper()
@@@ NEW
			address = address.upper()
			self._tempLog(address, serviceData, name)
@@@ END

@@@ PATCH 7/8 | addon/globalPlugins/mithermo/__init__.py | change 7
@@@ OLD
				log.error("Mithermo: error while handling an advertisement", exc_info=True)
@@@ NEW
				log.error("Mithermo: error while handling an advertisement", exc_info=True)

	def _tempLog(self, address: str, serviceData: Dict[str, bytes], name: Optional[str]) -> None:
		"""TEMP diagnostic: each kind of advertisement with service data is logged once, to see what a sensor that
		is not found really sends."""
		key = (address, tuple(sorted(serviceData)), tuple(len(serviceData[uuid]) for uuid in sorted(serviceData)))
		if key in self._tempSeen or len(self._tempSeen) >= 300:
			return
		self._tempSeen.add(key)
		log.info("Mithermo: TEMP address=%s name=%s service=%s" % (
			address, name, {uuid[4:8]: bytes(data).hex() for uuid, data in serviceData.items()}))
@@@ END

@@@ PATCH 8/8 | tests/test_alerts.py | change 8
@@@ OLD
	assert WAVES == [path] and len(BEEPS) == 6

@@@ NEW
	assert WAVES == [path] and len(BEEPS) == 6


def test_the_modules_import_only_the_standard_library_modules_that_are_known_to_exist_in_nvda():
	"""NVDA's Python has a cut-down standard library (filecmp is missing): a module-level import of any other
	module could stop the whole add-on from loading, so it must be added here after it was seen to work."""
	import ast
	import os
	import sys
	allowed = {
		"asyncio", "bisect", "csv", "datetime", "functools", "heapq", "html", "io", "json", "math", "operator", "os",
		"re", "statistics", "string", "tempfile", "threading", "time", "typing",
	}
	folder = os.path.join(os.path.dirname(__file__), "..", "addon", "globalPlugins", "mithermo")
	for name in sorted(os.listdir(folder)):
		if not name.endswith(".py"):
			continue
		with open(os.path.join(folder, name), encoding="utf-8") as f:
			tree = ast.parse(f.read())
		for node in tree.body:
			modules = [a.name for a in node.names] if isinstance(node, ast.Import) else (
				[node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
			for module in modules:
				root = module.split(".")[0]
				assert root not in sys.stdlib_module_names or root in allowed, (name, module)


def test_the_sound_copy_works_without_filecmp_and_shutil(tmp_path):
	source = tmp_path / "a.wav"
	source.write_bytes(b"x" * 200000)
	other = tmp_path / "b.wav"
	other.write_bytes(b"x" * 199999 + b"y")
	assert alertsounds._sameContent(str(source), str(source)) and not alertsounds._sameContent(str(source), str(other))
	assert not alertsounds._sameContent(str(source), str(tmp_path / "none.wav"))
	target = tmp_path / "copy.wav"
	alertsounds._copy(str(source), str(target))
	assert target.read_bytes() == source.read_bytes()

@@@ END
