# Neuronte Atlas 1.0.0

A local collection of 48 families for Neuronte v2.7.0. Each one has 410 characters, a native drawing, a desktop font and a web font. The collection adds one Regular cut per family. All of the type samples are live text or renders of the resulting files.

Open `index.html` in the built package · [Native sheet](Neuronte-Atlas.png) · [Specimen book](Neuronte-Atlas.pdf) · [Family list](CATALOGUE.md) · [Characters](CHARACTERS.txt) · [Sources and checks](PROVENANCE.md)

## Start with the lettering

Open **index.html** in a modern browser. It works offline. Type one line to try it across every family. Use **ABC** for capitals, adjust the size, or narrow the results by collection and search. A star saves a family. **Saved** shows the shortlist and **Export list** saves a copy. Starred choices and the light or dark theme stay in this browser where local storage is available.

Select a specimen to try more text, step through the results and see the alphabet. Expand the character inventory, then choose a character to insert at the cursor. The download links point to the files in this folder. Keep the built package together. Its web fonts are also embedded in the tester so the previews work without a server.

| For | Try | Sample |
| --- | --- | --- |
| Gothic titles | Neuronte Belfry | Bell Tower |
| Fast brush lettering | Neuronte Shinobi | NIGHT RUN |
| Western posters | Neuronte Sundown | HIGH NOON |
| Fine engraving | Neuronte Bonanza | GOLD RUSH |
| Code | Neuronte Switch | Il1 O0 rn m {} |
| Tabular numbers | Neuronte Ledger | Total 1,238.90 |
| Compact menus | Neuronte Pocket | File Edit View |

Bonanza, Lariat and Quasar need room for their interior lines. Start at 72, 64 and 56 pixels respectively. Use larger sizes for printing. Try Pocket at 11 pixels or a multiple of 11. Screen scaling and rasterization affect small text. Use the printed specimen or native sheet to see the differences between the styles.

## Set up the Linux add-on

From this built package, run the commands below with Python 3.10 or later as your normal user. The first command checks the files and the install destinations.

```sh
python3 install.py --check
python3 install.py
```

The installer places the add-on under `~/.local/gpu_terminal/runtimes/neuronte-atlas/1.0.0` and links the command in `~/.local/bin`. It registers the 48 TrueType files in the user data directory under `fonts/neuronte-atlas` and installs a **Neuronte Type Atlas** applications menu entry. The default user data directory is `~/.local/share`. It honors `XDG_DATA_HOME` when set. The fonts appear under names starting with **Neuronte**. Reopen a font menu or relaunch an application if it cached the old list.

The installer leaves the system font defaults, OS weight selection and running applications alone. Selecting **Neuronte Switch**, **Neuronte Ledger** or **Neuronte Pocket** in an application that supports fixed-width desktop fonts is a separate choice. Programs with fixed built-in lists need explicit integration to expose new models.

If your shell does not include `~/.local/bin` on its search path, use `~/.local/bin/neuronte-atlas`. The same command is available at `bin/neuronte-atlas` in the built package. Python can run this file directly if your file manager omitted its executable bit.

## Render the native models

The studio uses the Neuronte C renderer. Choose a family, edit the text, set its size, adjust the ink and paper, then save a PNG. **Compare all** opens the offline tester. A secondary **Preview and export with Neuronte** menu action opens the studio on desktops that display application actions.

```sh
neuronte-atlas --gallery
neuronte-atlas --studio Shinobi
neuronte-atlas --list
neuronte-atlas --verify
neuronte-atlas Belfry "Bell Tower" -s 96 -o tower.png
neuronte-atlas Shinobi "NIGHT RUN" --ink F6EBDC --paper 171918 -s 124 -o night.png
neuronte-atlas Sundown "HIGH NOON" -s 112 -o noon.png
neuronte-atlas --weights Bonanza
neuronte-atlas --ttf Switch
neuronte-atlas --woff2 Harbor
```

The examples create new files. Pick a fresh filename for each render. The renderer accepts multiple lines in a quoted string and normalizes text to NFC. Use `--bold` for synthetic bold in Neuronte. The desktop and web files contain the Regular design. Unsupported code points are reported by the native tool and flagged by the tester. A browser may draw them with a fallback font.

The command uses the bundled `lib/libneuronte.so` by default. It also recognizes a Neuronte v2.7.0 runtime, the Plebian OS selection and the system library search path. Set `NEURONTE_LIBRARY` or pass `--library` to select a particular library. The studio also needs Python's Tk module. The native command uses the standard library and does not require PyTorch or a GPU.

### Full Bonanza drawing

Neuronte 2.7.0 allows up to 32 MiB for each part of a drawing file. The default collection fits that limit. The 48 MiB option uses a separate reader with room for all of Bonanza's refinements. It works within this program and leaves existing Neuronte installations unchanged. Both versions contain the same 410 characters.

Choose **Try the full Bonanza model (48 MiB)** in the application menu actions, or use the commands below. In this studio window, choose **Use standard** and **Use full model** to compare the same text at the same size. The status line shows 91 or 107 networks. Open Bonanza in the gallery and expand **Full Bonanza drawing** to get the larger model and a command for your own text. The preview in the browser uses the standard web font.

    neuronte-atlas --extended --studio Bonanza
    neuronte-atlas --extended Bonanza "GOLD RUSH" -s 160 -o gold.png
    neuronte-atlas --extended --weights Bonanza
    neuronte-atlas --extended --verify

Compare the two bundles without opening the studio. The first command should report 31.88 MiB and 91 networks. The second should report 37.48 MiB and 107 networks. These figures measure the routed bundle inside the file. The drawing header and the advance table occupy another 3,344 bytes.

    neuronte-atlas --verify Bonanza
    neuronte-atlas --extended --verify Bonanza

This build includes both shared libraries. See the [reader notes](extras/README.md) to rebuild the optional one. The gallery, TrueType files and web fonts use the standard models.

### C example

[examples/atlas.c](examples/atlas.c) loads a drawing, measures a sample, renders it into a pixel buffer and writes a PPM. From this package directory, compile the example into a temporary directory.

```sh
tmp=$(mktemp -d)
cc -O2 -std=c11 -Iextras/engine/include examples/atlas.c -Llib -lneuronte -lm -o "$tmp/example"
LD_LIBRARY_PATH="$PWD/lib" "$tmp/example" "$(bin/neuronte-atlas --weights Shinobi)" > "$tmp/sample.ppm"
```

### Web use

Copy `web/atlas.css` and the WOFF2 files you use together. For just one family, keep its matching rule in the stylesheet. The web fonts carry the same outlines and advances as the desktop fonts.

```html
<link rel="stylesheet" href="web/atlas.css">
<h1 style="font-family: 'Neuronte Sundown', serif; font-weight: 400">HIGH NOON</h1>
```

### Coverage and spacing

The shared inventory includes printable ASCII, Latin-1 from U+00A0 through U+00FF, Latin Extended-A, selected additional letters, typographic punctuation, currency signs, arrows, keyboard marks, shapes and math symbols. It has no general Greek, Cyrillic, CJK or emoji coverage. Use precomposed accented letters where possible. Applications can give the soft hyphen special line-breaking behavior.

Switch, Ledger and Pocket use one advance per character. Arcade, Relay and Dotcom also have fixed-width digits. Most proportional desktop families include pair positioning. Native Neuronte text uses its stored advances. Long lines can therefore end at different positions in the two renderers.

## Check or remove the add-on

`neuronte-atlas --verify` checks all three file hashes for every family and opens each model. To verify the complete built package on Linux, run `sha256sum -c SHA256SUMS` from the folder.

```sh
python3 "$HOME/.local/gpu_terminal/runtimes/neuronte-atlas/1.0.0/install.py" --remove
```

Removal checks the files first. If it detects changed files or an unexpected entry, it stops so you can preserve your work. The original build, personal PNGs and browser shortlist stay in place. Installation and removal only operate on the Atlas destinations above.
