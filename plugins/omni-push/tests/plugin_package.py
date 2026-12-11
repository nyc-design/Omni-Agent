"""Loads the plugin directory as the Python package `omni_push`.

The directory is named `omni-push` because Hermes uses the directory name as the plugin name,
and a hyphen is not valid in a Python import statement.
"""

import importlib.util
import sys
from pathlib import Path

PLUGIN_DIRECTORY = Path(__file__).resolve().parent.parent
PACKAGE_NAME = "omni_push"

if PACKAGE_NAME not in sys.modules:
    specification = importlib.util.spec_from_file_location(
        PACKAGE_NAME, PLUGIN_DIRECTORY / "__init__.py", submodule_search_locations=[str(PLUGIN_DIRECTORY)]
    )
    package = importlib.util.module_from_spec(specification)
    sys.modules[PACKAGE_NAME] = package
    specification.loader.exec_module(package)
