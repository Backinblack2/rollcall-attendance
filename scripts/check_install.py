"""Check pinned packages without importing the model or contacting the network."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parent.parent


def missing_packages():
    missing = []
    if sys.version_info[:2] != (3, 11) or struct.calcsize("P") != 8:
        missing.append("64-bit Python 3.11")
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([\w-]+)(?:\[[\w,.-]+\])?==([^\s]+)", line.strip())
        if not match:
            continue
        package, wanted = match.groups()
        try:
            installed = version(package)
        except PackageNotFoundError:
            installed = None
        if installed != wanted:
            missing.append(f"{package}=={wanted}")
    return missing


if __name__ == "__main__":
    missing = missing_packages()
    if missing:
        print("Setup needed: " + ", ".join(missing))
        sys.exit(1)
    print("Python and application packages are ready.")
