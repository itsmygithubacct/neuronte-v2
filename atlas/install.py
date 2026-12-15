#!/usr/bin/env python3
"""Per-user Linux setup and removal for the Neuronte Atlas add-on."""

import argparse
import contextlib
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

SOURCE = Path(__file__).resolve().parent
VERSION = "1.0.0"
HOME = Path.home()
DATA = Path(os.getenv("XDG_DATA_HOME") or HOME / ".local/share")
ROOT = HOME / ".local/gpu_terminal/runtimes/neuronte-atlas" / VERSION
FONTS = DATA / "fonts" / "neuronte-atlas"
LINK = HOME / ".local/bin/neuronte-atlas"
MENU = DATA / "applications" / "neuronte-atlas.desktop"


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fail(msg):
    raise ValueError(msg)


def exists(p):
    return p.exists() or p.is_symlink()


def manifest(source):
    checks = source / "SHA256SUMS"
    if not checks.is_file() or checks.is_symlink():
        fail("Missing checksum list.")
    entries = {}
    for line in checks.read_text().splitlines():
        h, rel = line.split("  ", 1)
        k = PurePosixPath(rel)
        if (
            k.is_absolute()
            or ".." in k.parts
            or rel != k.as_posix()
            or rel in entries
            or len(h) != 64
        ):
            fail("Invalid checksum entry.")
        entries[rel] = h
    entries["SHA256SUMS"] = digest(checks)
    if not {"bin/neuronte-atlas", "catalogue.json", "install.py", "index.html"} <= set(entries):
        fail("Incomplete add-on.")
    fonts = {k[6:]: v for k, v in entries.items() if k.startswith("fonts/") and k.endswith(".ttf")}
    if len(fonts) != 48:
        fail("Expected 48 TrueType fonts.")
    return entries, fonts


def verify(path, items, strict):
    if not path.is_dir() or path.is_symlink():
        fail("Expected a plain directory at " + str(path))
    for rel, h in items.items():
        p = path / rel
        for parent in PurePosixPath(rel).parents:
            if (path / parent).is_symlink():
                fail("Unexpected directory link " + str(path / parent))
        if p.is_symlink() or not p.is_file() or digest(p) != h:
            fail("Missing or changed file " + str(p))
    if strict:
        expected = set(items)
        expected.update(d.as_posix() for k in items for d in PurePosixPath(k).parents)
        for child in path.rglob("*"):
            if child.relative_to(path).as_posix() not in expected:
                fail("Unrecognized file or directory " + str(child))


def entry():
    # Use the absolute, quoted launcher so menu launch works with a minimal PATH.
    cmd = str(LINK)
    if any(c in cmd for c in "\r\n"):
        fail("Unsupported launcher path.")
    cmd = cmd.replace("%", "%%")
    for c in ["\\", '"', "$", "\x60"]:
        cmd = cmd.replace(c, "\\" + c)
    cmd = cmd.replace("\\", "\\\\")
    return (
        "[Desktop Entry]\nVersion=1.0\nType=Application\nName=Neuronte Type Atlas\n"
        "Comment=Compare 48 local Neuronte fonts\nIcon=preferences-desktop-font\n"
        'Exec="' + cmd + '" --gallery\nTerminal=false\nCategories=Graphics;Viewer;\n'
        "Keywords=Font;Type;Lettering;Preview;\nActions=Studio;Bonanza;\n\n"
        "[Desktop Action Studio]\nName=Preview and export with Neuronte\n"
        'Exec="' + cmd + '" --studio\n\n'
        "[Desktop Action Bonanza]\nName=Try the full Bonanza model (48 MiB)\n"
        'Exec="' + cmd + '" --extended --studio Bonanza\n'
    )


def preflight(entries, fonts):
    if exists(ROOT):
        verify(ROOT, entries, True)
    if exists(FONTS):
        verify(FONTS, fonts, True)
    if exists(LINK) and (
        not LINK.is_symlink() or os.readlink(LINK) != str(ROOT / "bin/neuronte-atlas")
    ):
        fail("Existing command differs at " + str(LINK))
    if exists(MENU) and (MENU.is_symlink() or not MENU.is_file() or MENU.read_text() != entry()):
        fail("Existing menu entry differs at " + str(MENU))


def copy_set(path, src, items):
    if exists(path):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".atlas-", dir=path.parent))
    try:
        for k in items:
            f = tmp / k
            f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src / k, f)
            f.chmod(0o755 if k in ("install.py", "bin/neuronte-atlas") else 0o644)
        verify(tmp, items, True)
        if exists(path):
            fail("Installation destination appeared during setup.")
        tmp.rename(path)
        return True
    finally:
        if tmp.is_dir():
            shutil.rmtree(tmp)


def delete_set(path, items):
    if not exists(path):
        return
    verify(path, items, True)
    for k in items:
        (path / k).unlink()
    dirs = {d for k in items for d in (path / k).parents if d != path and path in d.parents}
    for d in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        d.rmdir()
    path.rmdir()


def cache(path):
    if path.is_dir() and shutil.which("fc-cache"):
        subprocess.run(["fc-cache", "-f", str(path)], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument(
        "--remove", action="store_true", help="Remove the matching, unmodified add-on for this user"
    )
    modes.add_argument(
        "--check",
        action="store_true",
        help="Verify this distribution and inspect destinations without writing",
    )
    args = p.parse_args()
    if not DATA.is_absolute():
        fail("XDG_DATA_HOME must be absolute.")
    entries, fonts = manifest(SOURCE)
    verify(SOURCE, entries, False)
    preflight(entries, fonts)
    if args.check:
        print("Verified the package and checked destinations.")
        for item in (ROOT, FONTS, LINK, MENU):
            print("present" if exists(item) else "available", item)
        return
    if args.remove:
        if exists(MENU):
            MENU.unlink()
        if exists(LINK):
            LINK.unlink()
        if exists(FONTS):
            delete_set(FONTS, fonts)
            cache(FONTS.parent)
        if exists(ROOT):
            delete_set(ROOT, entries)
        print("Removed Neuronte Atlas " + VERSION)
        return
    rollback = []
    try:
        if copy_set(ROOT, SOURCE, entries):
            rollback.append(lambda: delete_set(ROOT, entries))
        if copy_set(FONTS, SOURCE / "fonts", fonts):
            rollback.append(lambda: delete_set(FONTS, fonts))
        if not exists(LINK):
            LINK.parent.mkdir(parents=True, exist_ok=True)
            LINK.symlink_to(ROOT / "bin/neuronte-atlas")
            rollback.append(LINK.unlink)
        if not exists(MENU):
            MENU.parent.mkdir(parents=True, exist_ok=True)
            with MENU.open("x") as f:
                rollback.append(MENU.unlink)
                f.write(entry())
            if shutil.which("desktop-file-validate"):
                subprocess.run(["desktop-file-validate", str(MENU)], check=True)
        preflight(entries, fonts)
        cache(FONTS)
    except BaseException:
        for action in reversed(rollback):
            with contextlib.suppress(Exception):
                action()
        raise
    print("Installed 48 families for this user. Open Neuronte Type Atlas in the applications menu.")
    print("Gallery", ROOT / "index.html")
    print("Fonts", FONTS)
    print("Command", LINK)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Atlas setup: {exc}", file=sys.stderr)
        sys.exit(1)
