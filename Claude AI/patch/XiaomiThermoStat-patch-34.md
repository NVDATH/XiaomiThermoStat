# XiaomiThermoStat patch 34: the list of gaps in the statistics, the clock first in the advanced settings

Files to open: stats.py, statswindow.py, advdialog.py, test_stats.py, test_advanced.py

@@@ PATCH 1/12 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Take the clock group from the end
@@@ OLD
		# Translators: Label of a read-only field in the advanced settings of a sensor: how far its clock is from this computer.
		self.clockEdit = _readOnly(self, sHelper, _("Clock of the sensor compared with this computer:"), (360, -1))
		# Translators: Label of a button that would set the clock of the sensor to the time of this computer.
		self.clockButton = sHelper.addItem(wx.Button(self, label=_("Set the c&lock to the time of this computer")))
		self.clockButton.Bind(wx.EVT_BUTTON, self.onSetClock)
		self.clockCorrectionEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: how many seconds a day are added
			# to its clock (negative: the clock is slowed down).
			_("Cloc&k correction, seconds per day:"), min=-170.0, max=170.0, initial=0.0, inc=0.1,
		)
		self.clockCorrectionEdit.SetDigits(2)
		# Translators: Label of a button that suggests the clock correction from how far the clock went wrong.
		self.suggestClockButton = sHelper.addItem(wx.Button(self, label=_("Suggest the clock correction...")))
		self.suggestClockButton.Bind(wx.EVT_BUTTON, self.onSuggestClock)

@@@ NEW

@@@ END

@@@ PATCH 2/12 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Put it first
@@@ OLD
		# The controls are in the order in which they are likely to be changed, the most often first.
@@@ NEW
		# The clock comes first: it drifts, so it is the value that is looked at most often.
		# Translators: Label of a read-only field in the advanced settings of a sensor: how far its clock is from this computer.
		self.clockEdit = _readOnly(self, sHelper, _("Clock of the sensor compared with this computer:"), (360, -1))
		# Translators: Label of a button that would set the clock of the sensor to the time of this computer.
		self.clockButton = sHelper.addItem(wx.Button(self, label=_("Set the c&lock to the time of this computer")))
		self.clockButton.Bind(wx.EVT_BUTTON, self.onSetClock)
		self.clockCorrectionEdit = _addSpin(
			self, sHelper,
			# Translators: Label of a number field in the advanced settings of a sensor: how many seconds a day are added
			# to its clock (negative: the clock is slowed down).
			_("Cloc&k correction, seconds per day:"), min=-170.0, max=170.0, initial=0.0, inc=0.1,
		)
		self.clockCorrectionEdit.SetDigits(2)
		# Translators: Label of a button that suggests the clock correction from how far the clock went wrong.
		self.suggestClockButton = sHelper.addItem(wx.Button(self, label=_("Suggest the clock correction...")))
		self.suggestClockButton.Bind(wx.EVT_BUTTON, self.onSuggestClock)
		# The other controls are in the order in which they are likely to be changed, the most often first.
@@@ END

@@@ PATCH 3/12 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Focus the clock after a reading
@@@ OLD
(self.statusEdit if codes else self.advertisingEdit).SetFocus()
@@@ NEW
(self.statusEdit if codes else self.clockEdit).SetFocus()
@@@ END

@@@ PATCH 4/12 | addon/globalPlugins/XiaomiThermoStat/advdialog.py | Module text
@@@ OLD
The values are in the order in which they are likely to be changed, the most often first.
@@@ NEW
The clock is first, then the values in the order in which they are likely to be changed, the most often first.
@@@ END

@@@ PATCH 5/12 | tests/test_advanced.py | Test: focus
@@@ OLD
d.advertisingEdit.enabled and d.advertisingEdit.focused
@@@ NEW
d.advertisingEdit.enabled and d.clockEdit.focused
@@@ END

@@@ PATCH 6/12 | addon/globalPlugins/XiaomiThermoStat/stats.py | Views
@@@ OLD
VIEWS = ("readings", "day", "hour", "month")
@@@ NEW
VIEWS = ("readings", "day", "hour", "month", "gaps")
@@@ END

@@@ PATCH 7/12 | addon/globalPlugins/XiaomiThermoStat/stats.py | Columns of the gaps
@@@ OLD
def detailColumns(view: str):
	return readingColumns() if view == "readings" else periodColumns(view)
@@@ NEW
def gapColumns():
	return (
		# Translators: Column header of the list of gaps in the statistics window.
		("sensor", _("Sensor"), 150),
		# Translators: Column header of the list of gaps: when the sensor was last heard before the gap.
		("from", _("Last reading before"), 150),
		# Translators: Column header of the list of gaps: when the sensor was heard again.
		("to", _("Heard again at"), 150),
		# Translators: Column header of the list of gaps: how long it was not heard.
		("length", _("Length"), 110),
		# Translators: Column header of the list of gaps: whether the other sensors were silent too.
		("also", _("Other sensors"), 190),
	)


def gapDetailHeaders():
	return (
		# Translators: Extra column header of the exports of the gaps.
		_("Address"),
		# Translators: Extra column header of the exports of the gaps.
		_("Last reading before (ISO 8601)"),
		# Translators: Extra column header of the exports of the gaps.
		_("Heard again at (ISO 8601)"),
		# Translators: Extra column header of the exports of the gaps.
		_("Length (s)"),
		# Translators: Extra column header of the exports of the gaps: how many of the other sensors had no readings.
		_("Other sensors silent (number)"),
		# Translators: Extra column header of the exports of the gaps: how many other sensors there were then.
		_("Other sensors (number)"),
	)


def detailColumns(view: str):
	if view == "gaps":
		return gapColumns()
	return readingColumns() if view == "readings" else periodColumns(view)
@@@ END

@@@ PATCH 8/12 | addon/globalPlugins/XiaomiThermoStat/stats.py | Rows of the gaps
@@@ OLD
# Columns ------------------------------------------------------------------------------------
# A column is
@@@ NEW
def gapRows(samples: Sequence[Sample], spacing: float, others: Sequence[object]) -> List[Tuple[float, float, int, int]]:
	"""The gaps of one sensor, newest first: (last reading before, heard again at, other sensors silent in it, other
	sensors that existed then). A gap is a pause longer than GAP_FACTOR usual spacings, as in the summary. The others
	are sensors as the statistics get them (first, between)."""
	whens = _whens(samples)
	cap = spacingOf(samples, spacing) * GAP_FACTOR
	rows = []
	for a, b in zip(whens, whens[1:]):
		if b - a <= cap:
			continue
		total = silent = 0
		for other in others:
			first = other.first
			if first is None or first > a:
				continue
			total += 1
			if not len(other.between(a + 0.001, b)):
				silent += 1
		rows.append((a, b, silent, total))
	rows.reverse()
	return rows


def _alsoText(silent: int, total: int) -> str:
	if not total:
		return ""
	if silent == total:
		# Translators: In the list of gaps: no other sensor was heard in the gap either (the computer was off or the
		# radio was blocked).
		return _("All other sensors were silent too")
	if not silent:
		# Translators: In the list of gaps: the other sensors were heard in the gap (a problem of this sensor).
		return _("This sensor only")
	# Translators: In the list of gaps. {silent} and {total} are numbers of sensors.
	return _("{silent} of {total} other sensors were silent").format(silent=silent, total=total)


# Columns ------------------------------------------------------------------------------------
# A column is
@@@ END

@@@ PATCH 9/12 | addon/globalPlugins/XiaomiThermoStat/stats.py | View of the gaps
@@@ OLD
	else:
		rows, details, devicesOfRows = [], [], []
		for address, name, inRange, first, spacing in perDevice:
			for row in periodRows(
@@@ NEW
	elif view == "gaps":
		rows, details, devicesOfRows = [], [], []
		for address, name, inRange, first, spacing in perDevice:
			others = [data[a] for a, n in followed if a != address and a in data]
			for start, stop, silent, total in gapRows(inRange, spacing, others):
				rows.append((name, _clock(start), _clock(stop), formatDuration(stop - start), _alsoText(silent, total)))
				details.append((address, _iso(start), _iso(stop), int(round(stop - start)), silent, total))
				devicesOfRows.append(address)
		detail = ListTable(rows, details, devicesOfRows, gapDetailHeaders())
	else:
		rows, details, devicesOfRows = [], [], []
		for address, name, inRange, first, spacing in perDevice:
			for row in periodRows(
@@@ END

@@@ PATCH 10/12 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | Choice
@@@ OLD
		("month", _("Months")),
	)
@@@ NEW
		("month", _("Months")),
		# Translators: Choice of what the second list shows: the pauses in the readings of each sensor.
		("gaps", _("Gaps")),
	)
@@@ END

@@@ PATCH 11/12 | addon/globalPlugins/XiaomiThermoStat/statswindow.py | Export title and kind
@@@ OLD
				"month": _("Months"),
			}
			title, name = titles.get(self._view, ""), self._view
			kind = "readings" if self._view == "readings" else "periods"
@@@ NEW
				"month": _("Months"),
				# Translators: Title of an export of the list of gaps.
				"gaps": _("Gaps"),
			}
			title, name = titles.get(self._view, ""), self._view
			kind = {"readings": "readings", "gaps": "gaps"}.get(self._view, "periods")
@@@ END

@@@ PATCH 12/12 | tests/test_stats.py | Test of the gaps
@@@ OLD
def test_fahrenheit_display_and_celsius_detail():
@@@ NEW
def test_the_gaps_say_whether_the_other_sensors_were_silent_too():
	a = series(30) + series(30, start=BASE + 30 * 600 + 3 * 3600)  # a pause of three hours in the first sensor
	b = series(30, device=A2) + series(30, device=A2, start=BASE + 30 * 600 + 3 * 3600)  # and in the second
	c = series(80, device="AA:BB:CC:DD:EE:03")  # heard all the time
	samples = sorted(a + b + c, key=lambda s: s.when)
	devices = [(A1, "K"), (A2, "H"), ("AA:BB:CC:DD:EE:03", "C")]
	r = stats.compute(samples, devices, A1, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert len(r.detail) == 1 and r.detail.cells(0)[0] == "K" and r.detail.cells(0)[3] == "3 hr 10 min"
	assert r.detail.cells(0)[4] == "1 of 2 other sensors were silent" and len(r.detail.cells(0)) == len(stats.gapColumns())
	assert r.detail.detail(0)[3:] == (11400, 1, 2) and len(r.detail.detail(0)) == len(stats.gapDetailHeaders())
	only = stats.compute(a, [(A1, "K")], None, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert only.detail.cells(0)[4] == ""  # no other sensor: nothing to compare
	whole = stats.compute(samples, devices, None, "all", None, "gaps", Fmt(), True, BASE + DAY)
	assert [row for row in range(len(whole.detail))] == [0, 1] and whole.detail.device(1) == A2


def test_fahrenheit_display_and_celsius_detail():
@@@ END
