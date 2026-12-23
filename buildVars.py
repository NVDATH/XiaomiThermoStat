# Build customizations
# Change this file instead of sconstruct or manifest files, whenever possible.

from site_scons.site_tools.NVDATool.typings import AddonInfo, BrailleTables, SymbolDictionaries, SpeechDictionaries

# Since some strings in `addon_info` are translatable,
# we need to include them in the .po files.
# Gettext recognizes only strings given as parameters to the `_` function.
# To avoid initializing translations in this module we simply import a "fake" `_` function
# which returns whatever is given to it as an argument.
from site_scons.site_tools.NVDATool.utils import _


# Add-on information variables
addon_info = AddonInfo(
	# add-on Name/identifier, internal for NVDA
	addon_name="btBatterytics",
	# Add-on summary/title, usually the user visible name of the add-on
	# Translators: Summary/title for this add-on
	# to be shown on installation and add-on information found in add-on store
	addon_summary=_("BT-Batterytics"),
	# Add-on description
	# Translators: Long description to be shown for this add-on on add-on information from add-on store
	addon_description=_(
		"BT-Batterytics reports the battery level of your Bluetooth devices, remembers how long each device lasts between two recharges, and shows statistics about it. It is a modified version of BlueToothBatteryReport by haitun001 and cary-rowen.\n"
		"\n"
		"Battery report\n"
		"Press NVDA+Alt+B (NVDA+Shift+B on a computer with no battery, such as a desktop PC) to hear the battery level of every Bluetooth device that Windows can read it from. Press twice to copy the report, three times to open the settings. You choose which devices are reported and whether the connection type, the connection time and the audio volume are included.\n"
		"\n"
		"Statistics\n"
		"The add-on measures how long each device is connected between two recharges. The statistics window shows, for every device and every cycle, the connected time, the battery used, the drain rate, the average volume, the estimated runtime on a full charge, the trend and the estimated time left. You can name devices, write notes for cycles, choose the columns, and export to the clipboard or a file (text, Markdown, CSV, JSON, HTML) with notes that explain the values. Open it from the settings, or assign a key to it in the Input Gestures dialog.\n"
		"\n"
		"Alerts\n"
		"Each device can have its own alerts: low battery, battery level drops, connects and disconnects, and the charging case of true wireless earbuds. They can be spoken, played as a beep, or played as sound files that you can replace.\n"
		"\n"
		"For your own analysis, the battery level and volume of each device can also be recorded in a file of its own. Everything is set in NVDA settings, in the BT-Batterytics category. The data stays on your computer, in the NVDA configuration folder.\n"
		"\n"
		"Credits: the ideas and the testing with NVDA are by NVDATH. All the code modifications were written by Claude, an AI assistant made by Anthropic, following the instructions of NVDATH.",
	),
	# version
	addon_version="2.0.0",
	# Brief changelog for this version
	# Translators: what's new content for the add-on version to be shown in the add-on store
	addon_changelog=_(
		# CHANGELOG-START
        """This version brings together everything since 1.0.0: a data folder, optional detailed readings, the audio volume of the devices, notes at the end of the exports, a faster report, and many improvements of the statistics window.

### Data and detailed readings

- All the data is now in a folder of its own, `btBatterytics`, in the NVDA configuration folder. The records file of version 1.0.0 is moved into it (as `usage.json`) the first time the add-on runs. The file saved under the former name of the add-on is still copied, and left as it is.
- Optional detailed readings (off by default): the battery level of each device is written to a file of its own, in JSON Lines, in the `readings` folder. The file is named after the device as you see it (the name you gave it, else the name Windows gave), and follows the device when it is renamed. A line is written when the level or the connection status changes, when a recharge is detected, or after half an hour with no change, so the files stay small. Readings older than a number of days are deleted (90 by default, 0 keeps them all). Deleting a device in the statistics deletes its file too.
- The settings have a check box for the readings, the number of days, the space the readings use, and a button that opens the data folder.

### Audio volume

- The volume of the audio output of each device (headphones, speakers) and whether it is muted are read in the background and matched to the device by its name. Nothing has to be installed: NVDA brings what is needed.
- A new option, Show the audio volume of devices, says the volume in the report (off by default).
- The average volume of each cycle is kept, and shown in the new Volume (avg) column of both statistics lists. The lowest and the highest volume of each cycle are kept for the exports with detailed values. The detailed readings hold the volume and the mute state too.

### Statistics and exports

- Exports end with notes that explain how the values were measured and what they cannot tell, so that the people and the AI tools that analyse them know the conditions. They can be turned off in the Export menu (Include notes about the values).
- Export: Control+E exports the current device and Control+Shift+E all the rows of the list. The Export menu opens with the choice of the key checked, and the current device is the default in the context menu.
- A recharge is now detected when the battery rises at least 22 points above the lowest level of the cycle (it was 15), so that a level that jumps up by 20 points for a while and comes back does not split a cycle in two.
- A finished cycle can be moved with Control+Shift+Up and Control+Shift+Down whatever the sort of the cycles. The sort becomes Manual by itself and keeps the order that was shown, for every device. Choosing Manual in the Sort menu also keeps the order in use for the cycles. Devices still need the manual sort of the devices.
- Notes for cycles: Cycle note... in the context menu of the cycle list, or Control+Shift+N, writes a note for a finished cycle or for the cycle in progress. The notes are shown in a new Note column, which is added the first time a note is written, and they are copied and exported with the other columns.
- The estimates are steadier: the cycle in progress is estimated only after the battery went down by 20 points (10 for the finished cycles), and the full charge estimate and the trend count each cycle in proportion to the battery points it used.
- A dip of the reported level that comes back at once (for example 70%, 60%, 70%) no longer counts as the lowest level of the cycle: a lower level counts when it is read twice in a row, or just before a recharge.

### Alerts

- The sounds of alerts that come close wait for each other, and the speech of an alert that opens a window is given after the window, so that the window does not cancel it. With the logging level Debug, each alert adds a line to the NVDA log.

### Speed

- The report is faster. The check in the background (every few minutes) makes the list of the devices of Windows, which takes most of the time of a scan, and the report uses it again: the battery levels and the connection status are always read again. A Classic device that is paired or removed is noticed at once, but a Bluetooth LE device that was just paired can be missing from the report until the next check.
- The report reads the volume again only when it says the volume. The names of the audio outputs are kept for ten minutes.
- The checks of the connections (every few seconds) no longer read the volumes or the list of devices again.
- The interval of the background check of the battery levels can be set in the settings, from 1 to 10 minutes (5 by default).""",
        # CHANGELOG-END
	),
	# Author(s)
	addon_author="NVDATH, based on BlueToothBatteryReport by haitun001 and cary-rowen",
	# URL for the add-on documentation support
	addon_url="https://github.com/NVDATH/BT-Batterytics",
	# URL for the add-on repository where the source code can be found
	addon_sourceURL="https://github.com/NVDATH/BT-Batterytics",
	# Documentation file name
	addon_docFileName="readme.html",
	# Minimum NVDA version supported (e.g. "2019.3.0", minor version is optional)
	addon_minimumNVDAVersion="2025.1.0",
	# Last NVDA version supported/tested (e.g. "2024.4.0", ideally more recent than minimum version)
	addon_lastTestedNVDAVersion="2026.3.2",
	# Add-on update channel (default is None, denoting stable releases,
	# and for development releases, use "dev".)
	# Do not change unless you know what you are doing!
	addon_updateChannel=None,
	# Add-on license such as GPL 2
	addon_license="GPL 2",
	# URL for the license document the ad-on is licensed under
	addon_licenseURL="https://www.gnu.org/licenses/old-licenses/gpl-2.0.html",
)

# Define the python files that are the sources of your add-on.
# You can either list every file (using ""/") as a path separator,
# or use glob expressions.
# For example to include all files with a ".py" extension from the "globalPlugins" dir of your add-on
# the list can be written as follows:
# pythonSources = ["addon/globalPlugins/*.py"]
# For more information on SCons Glob expressions please take a look at:
# https://scons.org/doc/production/HTML/scons-user/apd.html
# "**" matches any number of folders, so these patterns cover every shape of global plugin:
# a single file (globalPlugins/name.py), a package (globalPlugins/name/__init__.py) and the
# sub-packages inside it. Patterns that match nothing, such as installTasks.py when there is none, are harmless.
pythonSources: list[str] = [
	"addon/globalPlugins/**/*.py",
	"addon/installTasks.py",
]

# Files that contain strings for translation. Usually your python sources
i18nSources: list[str] = pythonSources + ["buildVars.py"]

# Files that will be ignored when building the nvda-addon file
# Paths are relative to the addon directory, not to the root directory of your addon sources.
# You can either list every file (using ""/") as a path separator,
# or use glob expressions.
excludedFiles: list[str] = [
	# A pattern is matched from the right end of the path, so these work at any depth of folders.
	"__pycache__/*",
	"*.py[co]",
	"Thumbs.db",
	"desktop.ini",
	".DS_Store",
]

# Base language for the NVDA add-on
# If your add-on is written in a language other than english, modify this variable.
# For example, set baseLanguage to "es" if your add-on is primarily written in spanish.
# You must also edit .gitignore file to specify base language files to be ignored.
baseLanguage: str = "en"

# Markdown extensions for add-on documentation
# Most add-ons do not require additional Markdown extensions.
# If you need to add support for markup such as tables, fill out the below list.
# Extensions string must be of the form "markdown.extensions.extensionName"
# e.g. "markdown.extensions.tables" to add tables.
markdownExtensions: list[str] = []

# Custom braille translation tables
# If your add-on includes custom braille tables (most will not), fill out this dictionary.
# Each key is a dictionary named according to braille table file name,
# with keys inside recording the following attributes:
# displayName (name of the table shown to users and translatable),
# contracted (contracted (True) or uncontracted (False) braille code),
# output (shown in output table list),
# input (shown in input table list).
brailleTables: BrailleTables = {}

# Custom speech symbol dictionaries
# Symbol dictionary files reside in the locale folder, e.g. `locale\en`, and are named `symbols-<name>.dic`.
# If your add-on includes custom speech symbol dictionaries (most will not), fill out this dictionary.
# Each key is the name of the dictionary,
# with keys inside recording the following attributes:
# displayName (name of the speech dictionary shown to users and translatable),
# mandatory (True when always enabled, False when not).
symbolDictionaries: SymbolDictionaries = {}

# Custom speech dictionaries (distinct from symbol dictionaries above)
# Speech dictionary files reside in the speechDicts folder and are named `name.dic`.
# If your add-on includes custom speech (pronunciation) dictionaries (most will not), fill out this dictionary.
# Each key is the name of the dictionary,
# with keys inside recording the following attributes:
# displayName (name of the speech dictionary shown to users and translatable),
# mandatory (True when always enabled, False when not).
speechDictionaries: SpeechDictionaries = {}
