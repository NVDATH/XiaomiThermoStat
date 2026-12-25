# Patch 35

@@@ PATCH 1/8 | addon/globalPlugins/XiaomiThermoStat/store.py | Window for the same memory record
@@@ OLD
_BATTERY_FILE = "battery.csv"
@@@ NEW
_BATTERY_FILE = "battery.csv"
# A record of the memory of a sensor that is imported again can get another time (the clock of the sensor was set
# or had drifted meanwhile). An imported row with the same values this close in time is that record.
_SAME_RECORD_SECONDS = 1800.0
@@@ END

@@@ PATCH 2/8 | addon/globalPlugins/XiaomiThermoStat/store.py | Docstring
@@@ OLD
		storage interval has no reading yet. The month files
@@@ NEW
		storage interval has no reading yet, and that were not imported before with a somewhat other time. The month files
@@@ END

@@@ PATCH 3/8 | addon/globalPlugins/XiaomiThermoStat/store.py | Collect the rows imported earlier
@@@ OLD
				used = {int(when // interval) for when, line in rows}
@@@ NEW
				used = {int(when // interval) for when, line in rows}
				# (temperature, humidity, millivolts) -> times of the rows imported earlier (they have no battery percent)
				imported: Dict[tuple, list] = {}
				for when, line in rows:
					parts = line.split(",")
					if not parts[4]:
						imported.setdefault((parts[2], parts[3], parts[5]), []).append(when)
@@@ END

@@@ PATCH 4/8 | addon/globalPlugins/XiaomiThermoStat/store.py | Skip a record that is stored already
@@@ OLD
					if bucket in used:
						continue
@@@ NEW
					if bucket in used:
						continue
					key = ("%.2f" % temperature, "%.2f" % humidity, str(millivolts))
					if any(abs(when - other) <= _SAME_RECORD_SECONDS for other in imported.get(key, ())):
						continue
@@@ END

@@@ PATCH 5/8 | addon/globalPlugins/XiaomiThermoStat/stats.py | Shortest listed gap
@@@ OLD
STABLE_RANGE = 0.3  # degrees Celsius: a smaller change of the average is "stable"
@@@ NEW
STABLE_RANGE = 0.3  # degrees Celsius: a smaller change of the average is "stable"
LISTED_GAP_SECONDS = 600.0  # the list of gaps leaves out shorter pauses
@@@ END

@@@ PATCH 6/8 | addon/globalPlugins/XiaomiThermoStat/stats.py | Docstring
@@@ OLD
sensors that existed then). A gap is a pause longer than GAP_FACTOR usual spacings, as in the summary. The others
	are sensors
@@@ NEW
sensors that existed then). Listed are pauses longer than GAP_FACTOR usual spacings and than LISTED_GAP_SECONDS:
	short losses of reception, and records of the memory 5 or 10 minutes apart, would fill the list. The others
	are sensors
@@@ END

@@@ PATCH 7/8 | addon/globalPlugins/XiaomiThermoStat/stats.py | List only longer gaps
@@@ OLD
	cap = spacingOf(samples, spacing) * GAP_FACTOR
	rows = []
@@@ NEW
	cap = max(spacingOf(samples, spacing) * GAP_FACTOR, LISTED_GAP_SECONDS)
	rows = []
@@@ END

@@@ PATCH 8/8 | tests/test_importer.py | Test the repeated import
@@@ OLD
def test_a_compressed_month_can_be_filled(tmp_path):
@@@ NEW
def test_a_record_imported_again_with_another_time_is_not_added_twice(tmp_path):
	store = ReadingStore(str(tmp_path))
	records = [(NOW, 30.0, 50.0, 3000), (NOW + 4500, 30.1, 51.0, 3000)]
	assert store.merge(A1, records, 60) == 2
	for shift in (15, 911, -911):
		assert store.merge(A1, [(when + shift, t, h, mv) for when, t, h, mv in records], 60) == 0
	assert store.merge(A1, [(NOW + 7200, 30.0, 50.0, 3000)], 60) == 1  # the same values much later are another record


def test_a_compressed_month_can_be_filled(tmp_path):
@@@ END

