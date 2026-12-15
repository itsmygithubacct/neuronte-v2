"""Exercise the Linux per-user installer in a temporary home directory."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def test(src, temp, lib):
    names = json.loads((src / "catalogue.json").read_text())["families"]
    assert len(names) == 48
    home = temp / "isolated demo user"
    home.mkdir()
    store = temp / "data"
    home.joinpath(".local").mkdir()
    store.mkdir()
    # Exercise the symlink layout on a relocated runtime and font directory.
    for d in ["gpu_terminal", "share"]:
        (store / d).mkdir()
        (home / ".local" / d).symlink_to(store / d, target_is_directory=True)
    root = home / ".local/gpu_terminal/runtimes/neuronte-atlas/1.0.0"
    link = home / ".local/bin/neuronte-atlas"
    fonts = home / ".local/share/fonts/neuronte-atlas"
    menu = home / ".local/share/applications/neuronte-atlas.desktop"
    things = (root, link, fonts, menu)
    env = {
        **os.environ,
        "HOME": str(home),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_STATE_HOME": str(home / ".local/state"),
        "TMPDIR": str(temp),
        "PYTHONDONTWRITEBYTECODE": "1",
        "NEURONTE_LIBRARY": str(lib),
    }
    for k in ("FONTCONFIG_FILE", "FONTCONFIG_PATH", "NEURONTE_ATLAS_48_LIBRARY"):
        env.pop(k, None)

    def run(*args, fail=False, extra=None):
        p = subprocess.run(
            list(map(str, args)),
            env=env if not extra else {**env, **extra},
            check=False,
            capture_output=True,
            text=True,
            timeout=150,
        )
        assert bool(p.returncode) == fail, (args, p.returncode, p.stdout, p.stderr)
        assert "Traceback" not in p.stderr, p.stderr
        return (p.stderr if fail else p.stdout).strip()

    def setup(*args, local=False, **kwargs):
        return run(sys.executable, (root if local else src) / "install.py", *args, **kwargs)

    def assert_absent():
        for f in things:
            assert not (f.exists() or f.is_symlink()), f

    def default_families():
        return {
            g: run("fc-match", "-f", "%{family}", g)
            for g in ["sans-serif", "serif", "monospace", "system-ui"]
        }

    def found():
        for item in names:
            q = item["family"]
            family, path, spacing = run(
                "fc-match", "--format", "%{family}|%{file}|%{spacing}", q
            ).split("|")
            path = Path(path)
            assert family == q and path.samefile(fonts / Path(item["ttf"]).name), (q, family, path)
            assert (spacing == "100") == item["monospace"], (q, spacing)
            assert digest(path) == item["ttf_sha256"]

    defaults = default_families()
    print("Isolated initial fonts", defaults, flush=True)
    assert setup("--check").count("available") == 4
    assert_absent()
    link.parent.mkdir(exist_ok=True)
    link.write_text("existing command\n")
    assert "Existing command differs" in setup(fail=True)
    assert link.read_text() == "existing command\n"
    link.unlink()
    link.symlink_to(temp / "missing")
    assert "Existing command differs" in setup(fail=True)
    assert link.is_symlink()
    link.unlink()
    assert_absent()
    badbin = temp / "fail-cache"
    badbin.mkdir()
    stub = badbin / "fc-cache"
    stub.write_text("#!/bin/sh\nexit 19\n")
    stub.chmod(0o755)
    assert "19" in setup(fail=True, extra={"PATH": str(badbin) + os.pathsep + env["PATH"]})
    assert_absent()
    print("Conflicts and simulated failed setup left the destinations untouched.", flush=True)
    setup()
    for f in things:
        assert f.exists(), f
    assert (
        link.is_symlink()
        and link.samefile(root / "bin/neuronte-atlas")
        and os.access(link, os.X_OK)
    )
    assert setup("--check", local=True).count("present") == 4
    if shutil.which("desktop-file-validate"):
        run("desktop-file-validate", menu)
    assert "[Desktop Action Studio]" in menu.read_text()
    for flag in ("--gallery", "--studio", "--extended --studio Bonanza"):
        assert 'Exec="' + str(link) + '" ' + flag + "\n" in menu.read_text()
    if shutil.which("gio"):
        assert 'Exec="' in menu.read_text()
    assert "410 trained" in run(link, "--verify", "Shinobi")
    # The installed copy must also work on a system with no other Neuronte runtime.
    del env["NEURONTE_LIBRARY"]
    assert (root / "lib/libneuronte.so").is_file()
    assert "19,680" in run(link, "--verify")
    assert "19,680" in run(link, "--verify", "--extended")
    assert len(run(link, "--list").splitlines()) == 48
    found()
    assert defaults == default_families()
    original = [p.lstat().st_ino for p in things]
    setup()
    assert [p.lstat().st_ino for p in things] == original
    print("Setup, repeat setup, menu, command and 48 fontconfig matches passed.", flush=True)
    note = fonts / "notes.txt"
    note.write_text("Keep this\n")
    assert "Unrecognized" in setup("--remove", fail=True)
    assert note.read_text() == "Keep this\n" and all(p.exists() for p in things)
    note.unlink()
    target = next(fonts.glob("*.ttf"))
    backup = target.read_bytes()
    target.write_bytes(b"changed")
    assert "changed file" in setup("--remove", fail=True)
    assert target.read_bytes() == b"changed" and all(p.exists() for p in things)
    target.write_bytes(backup)
    backup = menu.read_text()
    menu.write_text(backup + "# changed\n")
    assert "menu entry differs" in setup("--remove", fail=True)
    assert menu.read_text().endswith("# changed\n") and all(p.exists() for p in things)
    menu.write_text(backup)
    setup("--remove", local=True)
    assert_absent()
    assert defaults == default_families()
    for f in names:
        assert run("fc-match", "-f", "%{family}", f["family"]) != f["family"]
    setup("--remove")
    assert_absent()
    print("Protected changes and removed the add-on cleanly. No residual font matches.", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("--library", type=Path, required=True)
    ap.add_argument("--tmp", type=Path, required=True)
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="atlas-test-", dir=a.tmp) as d:
        test(a.source.resolve(), Path(d).resolve(), a.library.resolve())
