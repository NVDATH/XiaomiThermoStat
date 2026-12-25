import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "addon", "globalPlugins"))

import stubs  # noqa: E402,F401  (installs the stub NVDA modules before any test imports the add-on)
