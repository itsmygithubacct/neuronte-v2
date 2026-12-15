"""Check the shipped Atlas files and all their characters using the v2 library."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from atlas_reader import Face, library

ROOT = Path(__file__).resolve().parents[1]


def verify(path, digest):
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Atlas checksum mismatch: {path.name}")


def drawing(path, lib, characters):
    with Face(path, lib) as face:
        if face.count() != len(characters) or not face.unknown(0x1F30D):
            raise ValueError(f"Unexpected character coverage in {path.name}")
        widths = []
        for ch in characters:
            cp = ord(ch)
            width = face.advance(cp)
            if face.unknown(cp) or width <= 0:
                raise ValueError(f"{path.name}: missing character or advance at U+{cp:04X}")
            pixels = face.glyph(cp, 24)
            if not np.all((0 <= pixels) & (pixels <= 1)):
                raise ValueError(f"{path.name}: invalid pixels for U+{cp:04X}")
            if bool(pixels.any()) == (ch in (" ", "\u00a0")):
                raise ValueError(f"{path.name}: unexpected ink for U+{cp:04X}")
            widths.append(width)
    return widths


def demo(command, families):
    def run(*args, accept=True):
        result = subprocess.run(
            [command, *args], cwd=ROOT.parent, capture_output=True, check=False, timeout=30
        )
        if accept:
            if result.returncode or not result.stdout.strip():
                raise ValueError(f"Could not draw {args}: {result.stderr!r}")
        elif result.returncode <= 0 or result.stdout:
            raise ValueError(f"Expected the demo to refuse {args}")
        return result.stdout

    samples = {run("--atlas", f["name"], "-s", "24", "Atlas 09") for f in families}
    if len(samples) != len(families):
        raise ValueError("Two Atlas families gave identical terminal output")
    if run("-d", ROOT / "weights", "--atlas", "sHiNoBi", "Café") != run(
        "--atlas", "Shinobi", "Café"
    ):
        raise ValueError("Atlas directory override or case folding failed")
    run("--atlas", "Shinobi", "-i", "X", accept=False)
    run("--atlas", "../Shinobi", "X", accept=False)
    run("--atlas", "NoSuchFace", "X", accept=False)
    run("--atlas", "Shinobi", "🌍", accept=False)
    run("--atlas", accept=False)


def check(stock, extended, command):
    catalogue = json.loads((ROOT / "catalogue.json").read_text(encoding="utf-8"))
    families = catalogue["families"]
    characters = catalogue["characters"]
    if len(families) != 48 or len({f["name"] for f in families}) != 48:
        raise ValueError("Expected 48 different Atlas families")
    if len(characters) != 410 or len(set(characters)) != 410:
        raise ValueError("Expected 410 different Atlas characters")
    css = (ROOT / "web/atlas.css").read_text(encoding="utf-8")
    for key, pattern, checksum in [
        ("model", "weights/*.nrt", "weights_sha256"),
        ("ttf", "fonts/*.ttf", "ttf_sha256"),
        ("woff2", "web/*.woff2", "woff2_sha256"),
    ]:
        expected = {ROOT / f[key] for f in families}
        if len(expected) != 48 or set(ROOT.glob(pattern)) != expected:
            raise ValueError(f"Atlas inventory differs from the catalogue: {pattern}")
        for f in families:
            verify(ROOT / f[key], f[checksum])

    web = re.findall(r"font-family:\s*'([^']+)';\s*src:\s*url\('([^']+)'\)", css)
    if sorted(web) != sorted((f["family"], Path(f["woff2"]).name) for f in families):
        raise ValueError("Web font declarations differ from the catalogue")

    widths = {}
    for f in families:
        name = f["name"]
        if f["trained"] != len(characters):
            raise ValueError(f"Wrong character count for {name}")
        widths[name] = drawing(ROOT / f["model"], stock, characters)
        if (len(set(widths[name])) == 1) != f["monospace"]:
            raise ValueError(f"Unexpected spacing for {name}")

    info = json.loads((ROOT / "extras/bonanza.json").read_text(encoding="utf-8"))
    full = ROOT / info["model"]
    if set(ROOT.glob("extras/*.nrt")) != {full}:
        raise ValueError("Expected only the extra full Bonanza drawing")
    verify(full, info["weights_sha256"])
    if drawing(full, extended, characters) != widths["Bonanza"]:
        raise ValueError("Bonanza advances differ between the two drawings")
    demo(command, families)
    print("Atlas: 48 terminal samples, 145 font files and 20,090 native character checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("extended", type=Path)
    parser.add_argument("demo", type=Path)
    args = parser.parse_args()
    check(library(args.stock.resolve()), library(args.extended.resolve()), args.demo.resolve())
