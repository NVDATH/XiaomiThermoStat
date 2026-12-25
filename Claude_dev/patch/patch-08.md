# Mithermo patch 08: TEMP diagnostic of the raw payloads (to find where the battery voltage is sent)

Apply the set once, in Notepad++, with the files below open. One NEW FILE (a temporary test) is a separate attachment.

@@@ PATCH 1/3 | addon/globalPlugins/mithermo/__init__.py | TEMP diagnostic: state of the counters
@@@ OLD
		self._failureLogged = False
		# The followed sensors; the tuple is replaced as a whole, so the scanner thread can read it safely.
@@@ NEW
		self._failureLogged = False
		# TEMP diagnostic (remove later): how many payloads of each shape the sensors send.
		self._tempCounts: Dict[tuple, int] = {}
		self._tempLast = 0.0
		# The followed sensors; the tuple is replaced as a whole, so the scanner thread can read it safely.
@@@ END

@@@ PATCH 2/3 | addon/globalPlugins/mithermo/__init__.py | TEMP diagnostic: call it for every advertisement with service data
@@@ OLD
			if not serviceData:
				return
			reading = decoder.decodeServiceData(serviceData)
@@@ NEW
			if not serviceData:
				return
			self._tempDiagnostic(address, serviceData)
			reading = decoder.decodeServiceData(serviceData)
@@@ END

@@@ PATCH 3/3 | addon/globalPlugins/mithermo/__init__.py | TEMP diagnostic: the method
@@@ OLD
	def _onScannerFailure(self, error: BaseException) -> None:
@@@ NEW
	def _tempDiagnostic(self, address: str, serviceData: Dict[str, bytes]) -> None:
		"""TEMP (remove later): logs the first payloads of each shape and, every two minutes, how many of each
		shape were heard. A shape is the sensor, the service UUID, the length and the first byte."""
		counts = self._tempCounts
		for uuid, data in serviceData.items():
			data = bytes(data)
			shape = (address.upper(), uuid[4:8], len(data), data[:1].hex())
			counts[shape] = counts.get(shape, 0) + 1
			if counts[shape] <= 3:
				log.info("Mithermo: TEMP payload %s uuid %s: %s" % (shape[0], shape[1], data.hex(" ")))
		now = time.monotonic()
		if now - self._tempLast >= 120:
			self._tempLast = now
			log.info("Mithermo: TEMP counts " + "; ".join(
				"%s uuid %s length %d first byte %s: %d" % (key + (value,)) for key, value in sorted(counts.items())
			))

	def _onScannerFailure(self, error: BaseException) -> None:
@@@ END
