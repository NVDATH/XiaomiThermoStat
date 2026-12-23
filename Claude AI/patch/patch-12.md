# Patch 12: remove the TEMP advertisement log

File to open before applying: __init__.py

@@@ PATCH 1/3 | addon/globalPlugins/mithermo/__init__.py | change 1
@@@ OLD
		self._failureLogged = False
		self._tempSeen = set()  # TEMP diagnostic: the kinds of advertisement that were logged already
@@@ NEW
		self._failureLogged = False
@@@ END

@@@ PATCH 2/3 | addon/globalPlugins/mithermo/__init__.py | change 2
@@@ OLD
			address = address.upper()
			self._tempLog(address, serviceData, name)
@@@ NEW
			address = address.upper()
@@@ END

@@@ PATCH 3/3 | addon/globalPlugins/mithermo/__init__.py | change 3
@@@ OLD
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
@@@ NEW
				log.error("Mithermo: error while handling an advertisement", exc_info=True)
@@@ END
