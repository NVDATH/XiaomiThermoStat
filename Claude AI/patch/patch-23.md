# Patch 23: a line in reception-log.txt for every attempt to connect to a sensor

Files to open in Notepad++ before applying: __init__.py

@@@ PATCH 1/1 | addon/globalPlugins/XiaomiThermoStat/__init__.py | The windows that connect to a sensor can write to the diagnostic file
@@@ OLD
	def pauseScanning(self) -> bool:
@@@ NEW
	def diagnostic(self, text: str) -> None:
		"""A line of text in reception-log.txt (an event), for the windows that connect to a sensor."""
		self._diag.write("event " + text)

	def pauseScanning(self) -> bool:
@@@ END
