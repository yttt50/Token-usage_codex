"""Build the unsigned Windows x64 portable package and its release checksum."""

import argparse
import hashlib
import os
import platform
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
VERSION = "1.2.0"
EXE = "Token usage_codex.exe"
PACKAGE = f"Token-usage_codex-v{VERSION}-windows-x64.zip"
NOTICES = ("PYTHON-LICENSE.txt", "PYTHON-ZSTANDARD-LICENSE.txt", "ZSTD-LICENSE.txt")


def package():
    """Package only the final executable and explicitly listed notices."""
    files = [DIST / EXE, ROOT / "LICENSE", *(ROOT / "licenses" / n for n in NOTICES)]
    archive = DIST / PACKAGE
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for file in files:
            z.write(file, arcname=file.name)
    with ZipFile(archive) as z:
        if z.testzip() or z.namelist() != [file.name for file in files]:
            raise ValueError("Invalid release archive")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS.txt").write_text(
        f"{digest}  {archive.name}\n", encoding="ascii", newline="\n"
    )
    print(f"Built {archive.name} ({archive.stat().st_size:,} bytes)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--package-only",
        action="store_true",
        help="Repackage an existing dist executable, e.g. after external code signing.",
    )
    args = parser.parse_args()
    if (
        sys.platform != "win32"
        or platform.machine().lower() not in ("amd64", "x86_64")
        or sys.maxsize < 2**32
    ):
        raise SystemExit("Use 64-bit Python on Windows x64.")
    if (
        os.getenv("GITHUB_REF_TYPE") == "tag"
        and os.getenv("GITHUB_REF_NAME") != f"v{VERSION}"
    ):
        raise SystemExit("Release tag and package version disagree")
    if not args.package_only:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--clean",
                "--log-level",
                "WARN",
                "Token-usage_codex.spec",
            ],
            cwd=ROOT,
            check=True,
        )
    package()


if __name__ == "__main__":
    main()
