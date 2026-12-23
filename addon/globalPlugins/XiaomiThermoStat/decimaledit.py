"""A field for a number with decimals, as a text field.

wx.SpinCtrlDouble is not used: on Windows it is built from several windows, and NVDA does not find the label that is
written before it, so the field is read without its name. A text field gets its label like every other one, and the
keys Up, Down, Page Up and Page Down change the number by a step, as in a spin field, and say the new number.
"""

import math
from typing import Optional

import ui
import wx


class DecimalModel:
	"""The number of a DecimalEdit: its limits, its step, its decimals, and how it is read from and written as text."""

	def __init__(self, minimum: float = 0.0, maximum: float = 100.0, initial: float = 0.0, step: float = 1.0, digits: int = 2):
		self.minimum, self.maximum, self.step, self.digits = minimum, maximum, step, digits
		self.value = self.clamp(initial)

	def clamp(self, number: float) -> float:
		return min(max(number, self.minimum), self.maximum)

	def format(self, number: Optional[float] = None) -> str:
		return "%.*f" % (self.digits, self.value if number is None else number)

	@staticmethod
	def parse(text: str) -> Optional[float]:
		"""The number in a text (a comma or a point for the decimals, a minus sign or the sign of Unicode), or None."""
		try:
			number = float(text.strip().replace(",", ".").replace("\u2212", "-"))
		except ValueError:
			return None
		return number if math.isfinite(number) else None

	def read(self, text: str) -> float:
		"""The number of a text, within the limits; a text that is not a number leaves the last number."""
		number = self.parse(text)
		if number is not None:
			self.value = self.clamp(number)
		return self.value

	def moved(self, direction: int, big: bool = False) -> float:
		"""The number one step up (1) or down (-1), or ten steps with big, rounded to the decimals of the field."""
		number = self.value + direction * self.step * (10 if big else 1)
		self.value = self.clamp(round(number, self.digits + 2))
		return self.value


class DecimalEdit(wx.TextCtrl):
	"""A text field with a number. GetValue and SetValue use floats."""

	def __init__(self, parent, min=0.0, max=100.0, initial=0.0, inc=1.0, digits=2):
		super().__init__(parent)
		self._model = DecimalModel(min, max, initial, inc, digits)
		self.ChangeValue(self._model.format())
		self.Bind(wx.EVT_KEY_DOWN, self._onKeyDown)
		self.Bind(wx.EVT_KILL_FOCUS, self._onKillFocus)
		self.Bind(wx.EVT_SET_FOCUS, self._onSetFocus)

	def GetValue(self) -> float:
		return self._model.read(super().GetValue())

	def SetValue(self, number: float) -> None:
		self._model.value = self._model.clamp(float(number))
		super().SetValue(self._model.format())

	def SetDigits(self, digits: int) -> None:
		self._model.digits = digits
		self.ChangeValue(self._model.format())

	def SetRange(self, minimum: float, maximum: float) -> None:
		self._model.minimum, self._model.maximum = minimum, maximum
		self.ChangeValue(self._model.format(self._model.clamp(self._model.value)))

	def _onKeyDown(self, evt):
		keyCode = evt.GetKeyCode()
		if keyCode in (wx.WXK_UP, wx.WXK_DOWN, wx.WXK_PAGEUP, wx.WXK_PAGEDOWN) and not evt.HasAnyModifiers():
			self._model.read(super().GetValue())
			number = self._model.moved(1 if keyCode in (wx.WXK_UP, wx.WXK_PAGEUP) else -1, keyCode in (wx.WXK_PAGEUP, wx.WXK_PAGEDOWN))
			super().SetValue(self._model.format(number))
			ui.message(self._model.format(number))
			return
		evt.Skip()

	def _onKillFocus(self, evt):
		self.ChangeValue(self._model.format(self._model.read(super().GetValue())))
		evt.Skip()

	def _onSetFocus(self, evt):
		evt.Skip()
		wx.CallAfter(self._selectAll)

	def _selectAll(self) -> None:
		try:
			self.SelectAll()
		except RuntimeError:
			pass  # the field is gone already
