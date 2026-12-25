"""The field for a number with decimals, and the rules that keep the Settings dialog readable by NVDA."""
import os
import re

import pytest

import XiaomiThermoStat
from XiaomiThermoStat.decimaledit import DecimalModel

FOLDER = os.path.dirname(XiaomiThermoStat.__file__)


def test_a_text_is_read_as_a_number_within_the_limits():
	m = DecimalModel(-10.0, 10.0, 0.0, 0.05, 2)
	assert m.read("1.5") == 1.5 and m.read(" -2,25 ") == -2.25 and m.read("\u22123.5") == -3.5
	assert m.read("99") == 10.0 and m.read("-99") == -10.0
	assert m.read("") == -10.0 and m.read("-") == -10.0 and m.read("abc") == -10.0 and m.read("nan") == -10.0  # the last number stays
	assert m.parse("inf") is None and m.parse("4.") == 4.0


def test_a_number_is_written_with_the_decimals_of_the_field():
	m = DecimalModel(0.0, 100.0, 12.3456, 1.0, 1)
	assert m.format() == "12.3" and m.format(5) == "5.0"
	m.digits = 0
	assert m.format() == "12"


def test_the_keys_move_the_number_by_one_step_or_by_ten_within_the_limits():
	m = DecimalModel(-0.2, 0.2, 0.0, 0.05, 2)
	assert m.moved(1) == 0.05 and m.moved(1) == 0.1 and m.moved(-1) == 0.05
	assert m.moved(1, True) == 0.2 and m.moved(-1, True) == -0.2  # ten steps: stopped by the limits
	assert DecimalModel(0.0, 10.0, 1.0, 0.1, 1).moved(1) == 1.1  # no 1.1000000000000001


def test_the_initial_number_is_kept_within_the_limits():
	assert DecimalModel(0.0, 10.0, 50.0).value == 10.0 and DecimalModel(1.0, 10.0, -5.0).value == 1.0


def test_no_window_of_the_add_on_uses_a_spin_field_with_decimals():
	"""NVDA does not find the label before a wx.SpinCtrlDouble (the offset fields were read without their names)."""
	for name in sorted(os.listdir(FOLDER)):
		if name.endswith(".py"):
			with open(os.path.join(FOLDER, name), encoding="utf-8") as f:
				code = [line for line in f.read().splitlines() if not line.strip().startswith(("#", '"""')) and "SpinCtrlDouble" in line]
			assert not [line for line in code if "wx.SpinCtrlDouble(" in line or "SpinCtrlDouble," in line], name


def test_the_panel_does_not_use_the_letters_that_the_settings_dialog_keeps():
	"""In the Settings dialog of NVDA the letter C belongs to the list of categories and A to the Apply button."""
	with open(os.path.join(FOLDER, "settings.py"), encoding="utf-8") as f:
		source = f.read()
	panel = source[source.index("class XiaomiThermoStatSettingsPanel"):]
	keys = [match.group(1).lower() for match in re.finditer(r'_\("[^"\n]*&([A-Za-z])', panel)]
	assert keys and "a" not in keys and "c" not in keys
	assert len(set(keys)) == len(keys)  # one shortcut key for each control of the panel
	assert 'label=_("S&ensors...")' in panel
