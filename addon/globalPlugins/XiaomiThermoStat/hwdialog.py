"""The base of the windows that connect to one sensor and read it, and the texts that they share."""

import threading

import addonHandler
import tones
import ui
import wx
from logHandler import log

from . import deviceclient, devicecfg

addonHandler.initTranslation()

# Milliseconds between two beeps while the connection is tried.
_BEEP_MS = 1500

def errorText(result: deviceclient.ReadResult) -> str:
	if result.error == deviceclient.REFUSED:
		return result.detail
	if result.written:
		# Translators: Shown when the connection failed after a write was started. {detail} is the technical reason.
		return _(
			"The connection failed while writing ({detail}). The sensor may or may not have the new value. "
			"Read again to see what it holds."
		).format(detail=result.detail)
	if result.error == deviceclient.BUSY:
		# Translators: Shown when a sensor is read while another reading is still going on.
		return _("Another reading of a sensor is still going on. Wait a few seconds and read again.")
	if result.error == deviceclient.UNAVAILABLE:
		# Translators: Shown when the Bluetooth library of NVDA cannot be loaded.
		return _("The Bluetooth library of NVDA could not be loaded.")
	# Translators: Shown when a sensor could not be read. {detail} is the technical reason.
	return _(
		"The sensor could not be read ({detail}).\n"
		"Make sure that it is in range, that its battery is not low (a sensor with less than about 40 percent of "
		"battery often refuses a connection), that Bluetooth audio (speakers, headphones) is disconnected, and that "
		"no other program, for example the PVVX web page, is connected to it. Then read again."
	).format(detail=result.detail)


def connectingText() -> str:
	# Translators: Shown while a sensor is being connected to.
	return _(
		"Connecting to the sensor. This can take up to three minutes: a beep sounds every second and a half while "
		"it is tried. Close this window to stop. Disconnect Bluetooth audio (speakers, headphones) first: it slows "
		"the connection down a lot, and may stop it. While it is connected the sensor does not send readings."
	)


class ReadingDialog(wx.Dialog):
	"""A window that connects to one sensor and reads it. The connection is tried again and again (up to three
	minutes), a beep sounds meanwhile, and closing the window stops it. The window that derives from this one shows
	what was read: it makes setStatus, showResult and showError."""

	def __init__(self, parent, title, address, plugin=None):
		super().__init__(parent, title=title)
		self._address = address
		self._plugin = plugin
		self._cancel = threading.Event()
		self._timer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self.onBeepTimer, self._timer)
		self._closed = False
		self._busy = False
		self._records = 0
		self._writing = False
		self._written = ()
		self._token = 0

	def setStatus(self, text: str) -> None:
		raise NotImplementedError

	def showResult(self, result) -> None:
		raise NotImplementedError

	def showError(self, text: str) -> None:
		raise NotImplementedError

	def _start(self, records: int = 0, write=None) -> None:
		if self._busy:
			# Translators: Spoken when the sensor is read again while it is still being read.
			ui.message(_("Still reading the sensor"))
			return
		self._busy = True
		self._token += 1
		token = self._token
		self._cancel = threading.Event()
		self._records = records
		self._writing = write is not None
		self._written = ()
		self._timer.Start(_BEEP_MS)  # a beep tells that the connection is still being tried
		self.setStatus(connectingText())
		deviceclient.read(
			self._address,
			lambda result: wx.CallAfter(self._onResult, token, result),
			(devicecfg.CMD_TIME,) if records else devicecfg.READ_COMMANDS,
			cancel=self._cancel,
			log=getattr(self._plugin, "diagnostic", None),
			device=self._plugin.bleDevice(self._address) if hasattr(self._plugin, "bleDevice") else None,
			records=records,
			**({"write": write} if write is not None else {}),
		)

	def onBeepTimer(self, evt):
		if self._busy and not self._closed:
			tones.beep(660, 40)

	def _onResult(self, token, result) -> None:
		if self._closed or token != self._token:
			return
		try:
			self._busy = False
			self._timer.Stop()
			self._written = result.written
			if result.error:
				log.info("XiaomiThermoStat: TEMP sensor read failed: %s %s" % (result.error, result.detail))
				self.showError(errorText(result))
				if self._writing:
					# Translators: Spoken when a value could not be written to a sensor.
					message = _("Writing failed")
				else:
					# Translators: Spoken when a sensor could not be read.
					message = _("Reading failed")
			else:
				spoken = self.showResult(result)
				# Translators: Spoken when the settings of a sensor were read.
				message = spoken or _("Reading finished")
			ui.message(message)
		except RuntimeError as e:
			if "deleted" not in str(e):
				raise

	def EndModal(self, code):
		self._closed = True
		self._cancel.set()
		self._timer.Stop()
		super().EndModal(code)
