"""Check the optional drawing, stock compatibility and rebuilt C reader."""

import argparse
import ctypes as ct
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from atlas_reader import Face, library


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def inspect(path, engine):
    handle = ct.c_void_p()
    result = engine.neuronte_open_file(os.fsencode(path), ct.byref(handle))
    if not result:
        engine.neuronte_close(handle)
    return result


def verify(root, stock, dest):
    extra = root / "extras"
    info = json.loads((extra / "extended.json").read_text())
    data = json.loads((root / "catalogue.json").read_text())
    item = next(f for f in data["families"] if f["name"] == "Bonanza")
    normal = root / item["model"]
    complete = root / info["model"]
    reader = root / info["library"]
    assert sha(normal) == info["standard_sha256"] and sha(complete) == info["weights_sha256"]
    assert sha(reader) == info["library_sha256"]
    a = library(stock)
    b = library(reader)
    assert inspect(normal, a) == 0 and inspect(complete, a) == -2
    assert inspect(normal, b) == 0 and inspect(complete, b) == 0
    assert info["standard_member_bytes"] <= 32 * 1024**2 < info["full_member_bytes"] <= 48 * 1024**2
    output = dest / "reader.so"
    sources = ["src/" + n + ".c" for n in ("neuronte", "utf8", "video", "bits", "cells", "rgba")]
    subprocess.run(
        [
            "cc",
            "-DNEURONTE_LARGE_DRAWING_BUNDLE",
            "-O3",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-fPIC",
            "-shared",
            "-Iinclude",
            *sources,
            "-lm",
            "-o",
            str(output),
        ],
        cwd=extra / "engine",
        check=True,
    )
    c = library(output)
    assert inspect(normal, c) == 0 and inspect(complete, c) == 0
    changed = []
    with (
        Face(normal, a) as std,
        Face(normal, b) as same,
        Face(complete, b) as full,
        Face(complete, c) as rebuild,
    ):
        assert all(f.count() == 410 for f in [std, same, full, rebuild])
        for ch in data["characters"]:
            cp = ord(ch)
            assert len({f.advance(cp) for f in (std, same, full, rebuild)}) == 1
            assert not any(f.unknown(cp) for f in (std, same, full, rebuild))
            normal_pixels = std.glyph(cp, 24)
            extended_pixels = full.glyph(cp, 24)
            assert np.array_equal(normal_pixels, same.glyph(cp, 24))
            assert np.array_equal(extended_pixels, rebuild.glyph(cp, 24))
            if not np.array_equal(normal_pixels, extended_pixels):
                changed.append(ch)
    assert len(changed) <= info["full_revisions"] - info["standard_revisions"] and len(changed) > 0
    assert not set("ÆæŒœßÞþð") & set(changed)
    print(
        "Original and rebuilt readers match on all 410 characters. Differences between editions",
        len(changed),
        "".join(changed),
    )
    exe = root / "bin/neuronte-atlas"

    def call(*args):
        done = subprocess.run(
            [str(exe), *map(str, args)],
            check=False,
            text=True,
            capture_output=True,
            env={**os.environ, "NEURONTE_LIBRARY": str(stock)},
        )
        assert done.returncode == 0, (args, done.stderr)
        return done.stdout.strip()

    assert Path(call("--weights", "24")).samefile(normal)
    assert Path(call("--extended", "--weights", "Bonanza")).samefile(complete)
    for options, member, networks in [
        ([], info["standard_member_bytes"], 91),
        (["--extended"], info["full_member_bytes"], 107),
    ]:
        message = call(*options, "--verify", "Bonanza")
        assert "Verified 1 family with 410 trained character entries." in message
        assert (
            f"Bundle · Bonanza · {member:,} bytes ({member / 1048576:.2f} MiB) · {networks} networks"
            in message
        )
    assert "410 trained" in call("--extended", "--library", output, "--verify", "Bonanza")
    for label, opts in [
        ("stock", []),
        ("extended", ["--extended"]),
        ("rebuilt", ["--extended", "--library", output]),
    ]:
        call(*opts, "Bonanza", "BRASS & IRON", "-s", 84, "-o", dest / (label + ".png"))
    assert sha(dest / "stock.png") != sha(dest / "extended.png") == sha(dest / "rebuilt.png")
    if len(data["families"]) == 48:
        message = call("--extended", "--verify")
        assert "19,680 trained" in message
        assert "Largest bundle · Bonanza · 39,304,916 bytes (37.48 MiB) · 107 networks" in message
        assert "19,680 trained" in call("--verify")
    print(
        "Opt-in selection, library rebuild, all model loads, advances and native rendering passed."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--library", type=Path, required=True)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    if a.output:
        a.output.mkdir(parents=True, exist_ok=False)
        verify(a.root.resolve(), a.library.resolve(), a.output.resolve())
    else:
        with tempfile.TemporaryDirectory() as d:
            verify(a.root.resolve(), a.library.resolve(), Path(d))
