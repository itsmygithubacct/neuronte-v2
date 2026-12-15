"""Build the standalone Atlas package from the checked-in fonts and local C libraries."""

import hashlib
import json
import shutil
import struct
import tempfile
from pathlib import Path

from install import manifest, verify
from viewer.gallery import tester

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / "build"
OUTPUT = BUILD / "atlas"
EXTRA = "extras/libneuronte-48.so"
ENGINE = (
    "LICENSE",
    "VERSION",
    "include/neuronte.h",
    "include/neuronte_cells.h",
    "src/neuronte.c",
    "src/utf8.c",
    "src/video.c",
    "src/bits.c",
    "src/cells.c",
    "src/rgba.c",
    "src/rgba.h",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def copy(source, destination, expected=None):
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"Expected a regular source file at {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    executable = destination.name in ("install.py", "neuronte-atlas")
    destination.chmod(0o755 if executable else 0o644)
    if expected and digest(destination) != expected:
        raise ValueError(f"Wrong checksum for {source.name}")


def member(path):
    with path.open("rb") as stream:
        head = stream.read(48)
    if (
        head[:8] != b"NEURONTE"
        or struct.unpack_from("<3I", head, 8) != (5, 2, 32)
        or head[32:40] != b"NEURONTE"
        or struct.unpack_from("<I", head, 40)[0] != 2
    ):
        raise ValueError(f"Expected a routed drawing at {path}")
    return struct.unpack_from("<I", head, 20)[0], struct.unpack_from("<I", head, 44)[0]


def assemble(out):
    data = read("catalogue.json")
    extended = read("extras/bonanza.json")
    faces = data["families"]
    if len(faces) != 48 or len(data["characters"]) != 410 or len({f["name"] for f in faces}) != 48:
        raise ValueError("Incomplete Atlas catalogue")
    for i, f in enumerate(faces, 1):
        if f["id"] != f"{i:02d}" or f["trained"] != len(data["characters"]):
            raise ValueError("Unexpected family or character count")
        paths = {
            "model": "weights/neuronte-atlas-" + f["name"].lower() + "-v1.nrt",
            "ttf": "fonts/" + f["postscript"] + ".ttf",
            "woff2": "web/" + f["postscript"] + ".woff2",
        }
        for kind, path in paths.items():
            if (
                f[kind] != path
                or Path(path).parent.name not in ("weights", "fonts", "web")
                or len(Path(path).parts) != 2
            ):
                raise ValueError(f"Unexpected {kind} path in family {i}")
            key = "weights" if kind == "model" else kind
            copy(HERE / path, out / path, f[key + "_sha256"])
        if member(out / f["model"])[0] > 32 * 1024**2:
            raise ValueError(f"Drawing for {f['name']} needs a larger reader")

    base = next(f for f in faces if f["name"] == "Bonanza")
    model = "extras/neuronte-atlas-bonanza-full-v1.nrt"
    if extended["model"] != model or extended["standard_sha256"] != base["weights_sha256"]:
        raise ValueError("Mismatched Bonanza drawings")
    copy(HERE / model, out / model, extended["weights_sha256"])
    for version, path in [("standard", base["model"]), ("full", model)]:
        if member(out / path) != (
            extended[version + "_member_bytes"],
            extended[version + "_networks"],
        ):
            raise ValueError(f"Unexpected {version} drawing dimensions")
    if not 32 * 1024**2 < extended["full_member_bytes"] <= 48 * 1024**2:
        raise ValueError("Unexpected full bundle size")

    for name in (
        "bin/neuronte-atlas",
        "bin/atlas_studio.py",
        "install.py",
        "web/atlas.css",
        "catalogue.json",
        "checks.json",
        "CHARACTERS.txt",
        "CATALOGUE.md",
        "PROVENANCE.md",
        "Neuronte-Atlas.png",
        "Neuronte-Atlas.pdf",
        "examples/atlas.c",
        "extras/README.md",
    ):
        copy(HERE / name, out / name)
    copy(HERE / "USAGE.md", out / "README.md")
    for name in ENGINE:
        copy(ROOT / name, out / "extras/engine" / name)
    copy(BUILD / "libneuronte.so", out / "lib/libneuronte.so")
    copy(BUILD / "libneuronte-48.so", out / EXTRA)
    extended.update(library=EXTRA, library_sha256=digest(out / EXTRA))
    (out / "extras/extended.json").write_text(json.dumps(extended, indent=2) + "\n")
    tester(out)

    files = sorted(p for p in out.rglob("*") if p.is_file())
    checks = (f"{digest(p)}  {p.relative_to(out).as_posix()}\n" for p in files)
    (out / "SHA256SUMS").write_text("".join(checks), encoding="utf-8")


def main():
    # Build separately so a failed checksum never leaves a half-written package.
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        package = Path(tmp) / "package"
        assemble(package)
        previous = Path(tmp) / "previous"
        if OUTPUT.exists() or OUTPUT.is_symlink():
            # Protect local files and edits, including unexpected directories.
            if OUTPUT.is_symlink():
                raise ValueError("Refusing to replace a symlink at build/atlas")
            old, _ = manifest(OUTPUT)
            verify(OUTPUT, old, True)
            OUTPUT.rename(previous)
        try:
            package.rename(OUTPUT)
        except OSError:
            if previous.exists():
                previous.rename(OUTPUT)
            raise
    print("Built build/atlas. Open index.html or run build/atlas/bin/neuronte-atlas --list.")


if __name__ == "__main__":
    main()
