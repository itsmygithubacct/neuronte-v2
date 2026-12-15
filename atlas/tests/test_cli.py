"""Exercise the installed command without opening the graphical desktop."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def run_tests(command, dir, lib):
    root = command.resolve().parent.parent
    info = json.loads((root / "catalogue.json").read_text())
    data = info["families"]
    env = {**os.environ, "NEURONTE_LIBRARY": str(lib), "PYTHONDONTWRITEBYTECODE": "1"}

    def run(*args, fail=False):
        p = subprocess.run(
            [command, *list(map(str, args))], env=env, capture_output=True, timeout=60, text=True
        )
        assert bool(p.returncode) == fail, (args, p.returncode, p.stdout, p.stderr)
        assert "Traceback" not in p.stderr, p.stderr
        return (p.stderr if fail else p.stdout).strip()

    assert len(run("--list").splitlines()) == len(data)
    label = "1 family" if len(data) == 1 else f"{len(data)} families"
    status = run("--verify", "--library", lib)
    assert f"Verified {label}" in status and "MiB)" in status and "networks" in status
    if len(data) == 48:
        assert "Largest bundle · Bonanza · 33,427,368 bytes (31.88 MiB) · 91 networks" in status
    assert "Verified 1 family with 410 trained" in run("--verify", data[0]["name"])
    for f in data:
        for key, opt, h in [
            ("ttf", "--ttf", "ttf"),
            ("model", "--weights", "weights"),
            ("woff2", "--woff2", "woff2"),
        ]:
            p = Path(run(opt, f["name"]))
            assert p.samefile(root / f[key]) and sha(p) == f[h + "_sha256"]
        sample = dir / (f["name"] + ".png")
        run(f["id"], "--size", 52, "-o", sample)
        with Image.open(sample) as im:
            assert im.mode == "RGB" and im.format == "PNG"
            arr = np.asarray(im)
            assert (
                arr.min() < 92 and np.all(arr[[0, -1], :] == 255) and np.all(arr[:, [0, -1]] == 255)
            ), f["name"]
    print(
        "All",
        len(data),
        "families passed model load, sample, colour, bounds and asset path tests.",
        flush=True,
    )
    a = dir / "ink.png"
    b = dir / "nfc.png"
    c = dir / "dash.png"
    args = ["--ink", "#03254b", "--paper", "fedcba", "--size", 78, "--bold"]
    run("01", "Été\nÇa va?", *args, "-o", a)
    run("Neuronte Belfry", "E\u0301te\u0301\r\nC\u0327a va?", *args, "-o", b)
    assert sha(a) == sha(b)
    with Image.open(a) as im:
        arr = np.asarray(im)
        paper = [254, 220, 186]
        ink = [3, 37, 75]
        assert np.all(arr[0] == paper) and np.all(arr[-1] == paper)
        assert np.any(np.all(arr == ink, axis=2))
        for half in np.array_split(arr, 2, axis=0):
            assert np.any(half[:, :, 0] < 50)
    before = sha(b)
    assert "already exists" in run("1", "-o", b, fail=True)
    assert before == sha(b)
    assert "U+1F30D" in run("Belfry", "🌍", "-o", c, fail=True)
    assert "Unknown face" in run("never-in-catalogue", "-o", c, fail=True)
    assert "size" in run("2", "-s", 0, "-o", c, fail=True)
    assert "24 megapixels" in run("2", "W" * 3000, "-s", 250, "-o", c, fail=True)
    assert "RGB" in run("2", "--paper", "xyz", "-o", c, fail=True)
    assert not c.exists()
    run("--size", "46", "-o", c, "--", "Shinobi", "--example")
    assert c.is_file()
    print(
        "Multiple lines, normalization, leading dash, unknown text, size limit and file protection passed.",
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", type=Path)
    p.add_argument("--tmp", type=Path, required=True)
    p.add_argument("--library", type=Path, required=True)
    a = p.parse_args()
    with tempfile.TemporaryDirectory(dir=a.tmp) as d:
        run_tests(a.command.absolute(), Path(d), a.library.absolute())
