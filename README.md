# Xiaomi Thermo Stat for NVDA

An NVDA add-on that monitors Bluetooth Low Energy (BLE) thermometers in the background, logs their readings, and speaks the latest temperature and humidity on demand.

## Features

- **Background BLE Monitoring:** Listens for passive BLE advertisements without needing to pair or drain the thermometer's battery.
- **Open Protocol Support:** Compatible with thermometers broadcasting **BTHome v2** and **ATC1441** formats (such as the Xiaomi Mijia LYWSD03MMC with custom firmware).
- **On-Demand Speech:** Hear the latest temperature, humidity, and battery readings anytime via a customizable keyboard shortcut.
- **Reading History:** Stores temperature and humidity readings locally for tracking over time.

## Requirements

- **NVDA:** Version 2026.1 or later (tested with NVDA 2026.3.2)
- **OS:** Windows 10 / 11 with Bluetooth Low Energy (BLE) hardware support
- **Hardware:** A BLE thermometer broadcasting unencrypted **BTHome v2** or **ATC1441** advertisements

## Installation

1. Download the `.nvda-addon` package from the [Releases](https://github.com) page.
2. Open the downloaded file while NVDA is running.
3. Confirm the installation prompt and restart NVDA when asked.

## Usage & Shortcuts

Assign your preferred keyboard shortcuts in **NVDA Menu -> Preferences -> Input Gestures...** under the **Xiaomi Thermo Stat** category to:

- Speak the latest temperature and humidity readings
- Open the thermometer status and history window

## License

This project is licensed under the GNU General Public License v2.0 (GPL-2.0) — see the `LICENSE` file for details.
