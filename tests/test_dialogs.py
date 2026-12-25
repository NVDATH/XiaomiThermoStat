from XiaomiThermoStat import dialogs


def test_order_columns_puts_shown_first_and_skips_required():
	columns = [("sensor", "S", 1), ("a", "A", 1), ("b", "B", 1), ("c", "C", 1)]
	assert dialogs.orderColumns(columns, ["c", "sensor", "x", "c"], ("sensor",)) == (["c", "a", "b"], 1)
	assert dialogs.orderColumns(columns, [], ("sensor",)) == (["a", "b", "c"], 0)


def test_chosen_columns_keep_required_first_and_follow_the_list_order():
	columns = [("sensor", "S", 1), ("a", "A", 1), ("b", "B", 1)]
	assert dialogs.chosenColumns(columns, ["b", "a"], {0}, ("sensor",)) == ["sensor", "b"]
	assert dialogs.chosenColumns(columns, ["b", "a"], {0, 1}, ("sensor",)) == ["sensor", "b", "a"]


def test_custom_range_problem():
	d = dialogs.CustomRangeDialog.__new__(dialogs.CustomRangeDialog)

	class Edit:
		def __init__(self, v):
			self.v = v

		def GetValue(self):
			return self.v

	d.firstEdit, d.lastEdit = Edit("2026-12-01"), Edit("2026-12-03")
	assert d.problem() is None and d.chosen() == ("2026-12-01", "2026-12-03")
	d.lastEdit = Edit("2026-11-30")
	assert d.problem()[1] is d.lastEdit
	d.firstEdit = Edit("nope")
	assert d.problem()[1] is d.firstEdit
