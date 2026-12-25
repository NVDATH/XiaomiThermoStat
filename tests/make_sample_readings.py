"""Makes a readings.csv with invented data, to try the statistics window with several sensors.

Not part of the add-on. Usage:  python make_sample_readings.py readings-sample.csv [days] [sensors]

The file has the format of the add-on's readings.csv: one row every 10 minutes for each sensor, a daily cycle of
temperature and humidity with some noise, a pause of a few hours now and then (the computer was off), and a
battery that falls slowly and is replaced once. To look at it, copy it over readings.csv in the data folder
(folder XiaomiThermoStat in the NVDA configuration folder) while NVDA is not running, after saving a copy of the real file.
"""
import math
import random
import sys
from datetime import datetime, timedelta

HEADER = "time,device,temperature,humidity,battery_pct,battery_mv"


def make(path, days=120, sensors=3, seed=1):
	rng = random.Random(seed)
	end = datetime.now().astimezone().replace(second=0, microsecond=0)
	start = end - timedelta(days=days)
	rows = []
	for number in range(sensors):
		address = "AA:BB:CC:DD:EE:%02X" % (number + 1)
		base, swing = 24.0 + number * 3, 2.0 + number
		battery = 100.0
		moment = start
		pause = None
		while moment <= end:
			if pause is None and rng.random() < 0.0008:
				pause = moment + timedelta(hours=rng.randint(2, 14))
			if pause is not None and moment >= pause:
				pause = None
			if pause is None:
				hour = moment.hour + moment.minute / 60
				temperature = base + swing * math.sin((hour - 9) / 24 * 2 * math.pi) + rng.gauss(0, 0.2)
				humidity = 55 - 8 * math.sin((hour - 9) / 24 * 2 * math.pi) + number * 4 + rng.gauss(0, 1.5)
				battery -= 0.35 / 144  # about a third of a point a day
				if moment == start + timedelta(days=days * 2 // 3):
					battery = 100.0  # a new battery
				pct = int(round(battery))
				rows.append((moment, "%s,%s,%.2f,%.2f,%d," % (moment.isoformat(timespec="seconds"), address, temperature, min(max(humidity, 5), 95), pct)))
			moment += timedelta(minutes=10)
	rows.sort(key=lambda item: item[0])
	with open(path, "w", encoding="utf-8", newline="") as f:
		f.write(HEADER + "\n")
		for moment, line in rows:
			f.write(line + "\n")
	return len(rows)


if __name__ == "__main__":
	if len(sys.argv) < 2:
		raise SystemExit(__doc__)
	count = make(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 120, int(sys.argv[3]) if len(sys.argv) > 3 else 3)
	print("%d rows written" % count)
