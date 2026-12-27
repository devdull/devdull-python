"""Execute externally installed Ruff without choosing lint policy."""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from dev.dull.wruff.common.constants import (
    ARGUMENT_SEPARATOR, DIAGNOSTIC_END_LOCATION, DIAGNOSTIC_FILENAME,
    DIAGNOSTIC_LOCATION, DIAGNOSTIC_MESSAGE, LOCATION_COLUMN, LOCATION_ROW,
    RUFF_EXECUTABLE, TEXT_ENCODING, VERSION_OPTION, VERSION_TIMEOUT_SECONDS,
)

  RUFF_CHECK_COMMAND = "check"    

