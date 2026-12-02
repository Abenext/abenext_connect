"""Private document transfer validation shared by ShareFile and portal.

No HTTP, file access, provider credentials or external side effects.
The adapter must separately enforce ACLs and validate trusted provider IDs.
"""
from dataclasses import dataclass
import hashlib
import re
import unicodedata

MAX_BYTES = 25 * 1024 * 1024


def safe_name(name):
    if not isinstance(name, str):
        raise ValueError("Invalid filename")
    name = unicodedata.normalize("NFC", name)
    if (not 1 <= len(name.encode("utf-8")) <= 240 or name in (".", "..")
            or name != name.strip() or name.endswith(".")
            or any(c in name for c in '/\\<>:"|?*')
            or any(unicodedata.category(c).startswith("C") for c in name)):
        raise ValueError("Unsafe filename")
    stem = name.split(".", 1)[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL", *("COM"+str(i) for i in range(1, 10)), *("LPT"+str(i) for i in range(1, 10))}:
        raise ValueError("Reserved filename")
    return name


@dataclass(frozen=True)
class FileCopy:
    filename: str
    size: int
    digest: str

    def __post_init__(self):
        if self.filename != safe_name(self.filename):
            raise ValueError("Noncanonical filename")
        if type(self.size) is not int or not 0 <= self.size <= MAX_BYTES:
            raise ValueError("File too large")
        if not isinstance(self.digest, str) or not re.fullmatch(r"[a-f0-9]{64}", self.digest):
            raise ValueError("Invalid file checksum")


def manifest(filename, data):
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise ValueError("Expected bounded binary file")
    return FileCopy(safe_name(filename), len(data), hashlib.sha256(data).hexdigest())


def verify(expected, data):
    if not isinstance(expected, FileCopy):
        raise ValueError("Trusted manifest required")
    return manifest(expected.filename, data) == expected
