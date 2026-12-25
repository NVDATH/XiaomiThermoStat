# Mithermo: project notes

## 1. Project facts

- Add-on: name/ID `mithermo`, a global plugin (`addon/globalPlugins/mithermo/`). Reads BLE thermometer advertisements in the background, stores readings, speaks the latest on demand. Goal: own use first; maybe NVDA Add-on Store later.
- Target: NVDA 2026.1 minimum (64-bit only, Python 3.13), tested on 2026.3.2. User's device: Xiaomi Mi Thermometer 2 with pvvx custom firmware (v5.4, upgrading to v5.9), which offers BTHome v2.
- Dependencies: none shipped. Uses the `bleak` that NVDA bundles (import checked in NVDA's Python console, 2026.3.2). `requests` is also bundled by NVDA (user's statement), only needed for the optional remote export. `sqlite3` is NOT available in NVDA (user's statement), so storage is plain CSV.
- Layout: `addon/manifest.ini`, `addon/globalPlugins/mithermo/{__init__,decoder,scanner,store}.py`, `tests/` (pytest, stub NVDA modules in `tests/stubs.py`, loaded by `conftest.py`), `build.py` (makes the `.nvda-addon`).
- Modules: `decoder` pure (BTHome v2 unencrypted + ATC1441 13-byte); `scanner` thread + asyncio loop + `BleakScanner`, imports bleak inside the thread; `store` append-only CSV, reads only the file end; `__init__` plugin, scripts, config.
- Storage: `<NVDA config path>/mithermo/readings.csv`, columns `time,device,temperature,humidity,battery_pct,battery_mv`, time ISO 8601 with UTC offset. Default one row per 10 minutes. Old AHK log format is not migrated (a separate tool later, outside the add-on).
- Config section `mithermo`: `deviceAddress` (empty = first valid sensor seen is selected and remembered), `autoStart` (default True), `storeIntervalMinutes` (default 10).
- Scripts (no default gestures): toggle scanning, speak latest, speak battery, forget sensor. Input Gestures category "Mithermo".
- Run tests: `PYTHONPATH=addon/globalPlugins python3 -m pytest tests`. Build: `python3 build.py`.
- Code style: tabs, English strings with `# Translators:` comments directly above each `_()` / `ngettext()` line.

## 2. Decisions and failed approaches

- No SQLite: about 42k rows per year at 10-minute interval (about 1.2 MB as text), so a text file is fast enough and needs no dependency.
- Live reads are slow, so "speak latest" uses the last value (in memory, or the last stored row after a restart) and says how old it is.
- BTHome v2 chosen as the main format (open standard, selectable in pvvx firmware, extends to other sensors); ATC1441 kept as fallback. pvvx "custom" 15-byte format is not supported.
- Ranges accepted: temperature -40..100 C, humidity 0..100 %, battery 0..100 %.
- BTHome objects decoded: 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x0C, 0x0F, 0x2E; the parser stops at an unknown id as the spec requires. Object 0x0C (voltage) and the "MAC included" flag (0x02) were written from memory of the spec, not yet confirmed against a real packet.
- Not decided yet: Telegram / Google Sheets export (optional, later), alerts, history dialog, Fahrenheit.

## 3. Current handoff

- Goal: phase 1 (core without UI), then phase 2 (settings panel + device picker dialog).
- Delivered: full project skeleton (new files, not patches) and `mithermo-0.1.0.nvda-addon`. Status: not tested in NVDA yet.
- Source files changed in this chat: all (new project). Upload the source again in the next chat.
- Temporary diagnostics still in `__init__.py` (search `Mithermo: TEMP`, comments `# TEMP`): `scanning started`, `scanning stopped`, `selected address=`, `first reading`, `stored t=`, `undecoded address=`; also the attributes `_firstLogged`, `_undecoded` and the constant `_MAX_UNDECODED_LOGGED`.
- Next steps: user tests phase 1 in NVDA and reports the TEMP lines; confirm the real BTHome payload from the device; then phase 2.
- Tests still to run in NVDA: see the manual test list of the last reply.
