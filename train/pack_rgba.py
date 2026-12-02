"""Pack an RGBA net (train/rgba.py's .npz) as a version 9 file.

usage: python3 train/pack_rgba.py WEIGHTS.npz OUT.nrt

The layout is the one src/rgba.c reads (see its opening comment). Grids
are stored as IEEE half floats, the decoder as float32. The pictures are
sorted by scalar; a net trained on unsorted scalars has its grids reordered
with them.
"""
import struct
import sys

import numpy as np


def image(w):
    scalars = np.asarray(w["scalars"], np.uint32)
    order = np.argsort(scalars, kind="stable")
    scalars = scalars[order]
    if len(set(scalars.tolist())) != len(scalars):
        raise SystemExit("a scalar is repeated")
    grids = np.asarray(w["grids"], np.float32)[order]
    p, g, g2, c = grids.shape
    if g != g2:
        raise SystemExit("grids must be square")
    w1 = np.asarray(w["w1"], np.float32)
    h, f = w1.shape
    octaves = int(w["octaves"])
    if f != c + 2 + 4 * octaves:
        raise SystemExit(f"w1 has {f} inputs, expected {c + 2 + 4 * octaves}")
    out = bytearray(b"NEURONTE")
    out += struct.pack("<II", 9, p)
    out += struct.pack("<4H", g, c, h, octaves)
    out += struct.pack("<I", 1)
    out += scalars.astype("<u4").tobytes()
    half = grids.astype("<f2")
    if not np.all(np.isfinite(half)):
        raise SystemExit("a grid value does not fit a half float")
    out += half.tobytes()
    out += b"\0" * (-len(out) % 4)
    for name, shape in (("w1", (h, f)), ("b1", (h,)), ("w2", (h, h)), ("b2", (h,)),
                        ("w3", (4, h)), ("b3", (4,))):
        a = np.asarray(w[name], np.float32)
        if a.shape != shape:
            raise SystemExit(f"{name} is {a.shape}, expected {shape}")
        out += a.astype("<f4").tobytes()
    return bytes(out)


def unpack(data):
    """The arrays back from a version 9 image, for checks."""
    assert data[:8] == b"NEURONTE" and struct.unpack_from("<I", data, 8)[0] == 9
    p, = struct.unpack_from("<I", data, 12)
    g, c, h, octaves = struct.unpack_from("<4H", data, 16)
    at = 28
    scalars = np.frombuffer(data, "<u4", p, at)
    at += 4 * p
    n = p * g * g * c
    grids = np.frombuffer(data, "<f2", n, at).astype(np.float32).reshape(p, g, g, c)
    at += 2 * n
    at += -at % 4
    f = c + 2 + 4 * octaves
    out = {"scalars": scalars, "grids": grids, "octaves": octaves}
    for name, shape in (("w1", (h, f)), ("b1", (h,)), ("w2", (h, h)), ("b2", (h,)),
                        ("w3", (4, h)), ("b3", (4,))):
        k = int(np.prod(shape))
        out[name] = np.frombuffer(data, "<f4", k, at).reshape(shape).copy()
        at += 4 * k
    assert at == len(data), (at, len(data))
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    data = image(np.load(sys.argv[1]))
    with open(sys.argv[2], "wb") as fh:
        fh.write(data)
    print(sys.argv[2], len(data), "bytes")
