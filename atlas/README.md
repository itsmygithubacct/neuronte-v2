# Neuronte Atlas 1.0.0

Each of the 48 families has one Regular cut and the same 410 characters. Choose **Belfry** for Gothic blackletter, **Shinobi** for a quick brush stroke or **Sundown** for Western wood type. **Switch**, **Ledger** and **Pocket** have fixed advances.

[All 48 families](CATALOGUE.md) · [Specimen book](Neuronte-Atlas.pdf) · [Characters](CHARACTERS.txt) · [User guide](USAGE.md) · [Training and export](https://github.com/itsmygithubacct/neuronte/tree/3fa2efb05f2c520b488ca48e8b1e29b123acc5ea/atlas/lab)

![Native samples of all 48 Neuronte Atlas families](Neuronte-Atlas.png)

## Choose a format

| Format | Files | How to use them |
| --- | --- | --- |
| Native | [weights](weights) | Load a drawing with the Neuronte C API. Each file holds the networks, character routing and advances. |
| Desktop | [fonts](fonts) | Open or install the TrueType files in a desktop font manager. |
| Web | [web](web) | Serve the WOFF2 files beside [atlas.css](web/atlas.css). Keep the rules for the families you use. |

The native drawings work with the reader in this repository and with Neuronte v2.7.0. The collection and the reader have independent version numbers. The [extra Bonanza drawing](extras/README.md) uses the optional larger reader. All desktop and web exports use the standard drawings.

## Draw text with Neuronte 2

From the repository root, try the native C demo with any short name in the catalogue. It needs only Make and a C11 compiler.

```sh
make demo-atlas
build/neuronte-say --atlas Belfry -s 24 "Bell Tower"
build/neuronte-say --atlas Shinobi -s 28 "NIGHT RUN"
build/neuronte-say --atlas Sundown -s 32 -o west.pgm "High Noon"
```

For your own program, open a file such as `atlas/weights/neuronte-atlas-belfry-v1.nrt` with `neuronte_open_file()`. Measure with `neuronte_text_width_exact()` and draw with `neuronte_draw_text_exact()` to preserve fractional spacing. The [C example](examples/atlas.c) takes a model path and writes a PPM.

## Build the portable collection on Linux

From the repository root, use Make, a C11 compiler and Python 3.10 or later. The build uses the supplied models and fonts. It runs offline on a CPU.

```sh
make atlas
build/atlas/bin/neuronte-atlas --list
build/atlas/bin/neuronte-atlas --gallery
build/atlas/bin/neuronte-atlas Shinobi "NIGHT RUN" -s 96 -o night.png
build/atlas/bin/neuronte-atlas --extended --studio Bonanza
```

Open `build/atlas/index.html` directly for the browser tester. The native studio needs Python's Tk module. In the studio, compare the two Bonanza drawings at the same size. The default has 91 networks and the full version has 107.

The build writes a self-contained package under `build/atlas`. For optional per-user installation, run `python3 build/atlas/install.py --check` first, then `python3 build/atlas/install.py`. Read the [user guide](USAGE.md) for the destinations and removal command. If a different copy is already installed at the same version, the installer leaves it in place.

## Verify the collection

```sh
make test-atlas
(cd build/atlas && sha256sum -c SHA256SUMS)
```

The tests need NumPy and Pillow. They check the 145 font files, render all 410 characters in every drawing, exercise the C demo and CLI, compare both Bonanza drawings with an independently compiled reader and check the 32 and 48 MiB limits. The smaller `make test-atlas-runtime` check needs only NumPy in addition to the build tools and Python.

The optional interface checks use Chromium, Tk, Xvfb, xauth and fontconfig. Use a new output directory for each run. The installer test creates an isolated home with symlinked application and font directories, then checks conflicts, rollback, repeat installation, font matches and removal.

```sh
python3 -B atlas/tests/test_gallery.py build/atlas build/atlas-browser
ATLAS_ISOLATED_DISPLAY=yes xvfb-run -a -s '-screen 0 1366x768x24 -nolisten tcp' \
  python3 -B atlas/tests/test_studio.py build/atlas --library build/libneuronte.so --out build/atlas-studio
python3 -B atlas/tests/test_install.py build/atlas --tmp build --library build/libneuronte.so
```

The [provenance notes](PROVENANCE.md) explain how the designs were made and measured. The [per-family measurements](checks.json) list characters whose connected regions or holes differ from the training target. Check thin details at the size you plan to use.
