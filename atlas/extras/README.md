# Bonanza with all 107 networks

The two Bonanza drawings have the same 410 characters and advances. The full drawing retains additional refinements to the engraved outlines. Try **GOLD RUSH** and **BRASS & IRON** in the native studio. Select **Use standard** or **Use full model** to compare them.

| Drawing | Networks | Version 2 bundle | Reader |
| --- | ---: | ---: | --- |
| Standard | 91 | 33,427,368 bytes (31.88 MiB) | Either |
| Full | 107 | 39,304,916 bytes (37.48 MiB) | Optional |

The version 5 file contains a routed bundle and an advance table. The original 32 MiB limit applies to each member. It allowed room for a wide colour network with an edge table. The limit is independent of GPU memory.

The optional build accepts one version 2 bundle of up to 48 MiB (50,331,648 bytes) in a drawing. Its other members and individual networks retain the 32 MiB limit. A bundle can still hold at most 128 networks. Both builds use the same file format and public C API.

## Build and use

From the repository root, `make build/libneuronte-48.so` builds only the optional reader. Run `make atlas` for the complete local package. From inside `build/atlas`, run the following commands.

```sh
bin/neuronte-atlas --verify Bonanza
bin/neuronte-atlas --extended --verify Bonanza
bin/neuronte-atlas --extended --studio Bonanza
```

The `--extended` flag selects the full drawing and reader. Use `--library` or `NEURONTE_ATLAS_48_LIBRARY` to select another compatible build. The gallery, TrueType and WOFF2 files use the standard drawing.

The package contains the source files for both readers and the project's MIT notice under `extras/engine`. To rebuild the optional reader from that package, start in `build/atlas/extras`.

```sh
tmp=$(mktemp -d)
cc -O3 -std=c11 -fPIC -shared -DNEURONTE_LARGE_DRAWING_BUNDLE -Iengine/include \
  engine/src/neuronte.c engine/src/utf8.c engine/src/video.c \
  engine/src/bits.c engine/src/cells.c engine/src/rgba.c \
  -lm -o "$tmp/libneuronte-48.so"
../bin/neuronte-atlas --extended --library "$tmp/libneuronte-48.so" --verify
```
