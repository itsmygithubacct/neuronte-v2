"""Check the version 9 RGBA pictures in the C library against the reference.

usage: python3 tests/check_rgba.py LIBNEURONTE.so FILE.nrt

1. The library opens FILE, reports its picture count and every scalar.
2. neuronte_rgba() matches train/rgba_ref.py (on the file's own arrays,
   unpacked by train/pack_rgba.py) at several cell sizes and sample counts:
   no channel off by more than 1e-4.
3. neuronte_draw_rgba() composites what neuronte_rgba() gives, source
   over, onto a buffer: every pixel within one 8-bit step of the float
   composite, clipped at the buffer's edges, nothing written outside it.
4. Damaged files are refused: every truncation length of the header and
   some later lengths, one byte too many, each header field out of range,
   a NaN in the grids and in the decoder, a non-zero pad byte, scalars out
   of order. A file that opens must draw.
"""
import ctypes
import math
import pathlib
import random
import struct
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "train"))
import pack_rgba  # noqa: E402
import rgba_ref  # noqa: E402

lib = ctypes.CDLL(sys.argv[1])
data = pathlib.Path(sys.argv[2]).read_bytes()
P = ctypes.c_void_p
lib.neuronte_open.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(P)]
lib.neuronte_close.argtypes = [P]
lib.neuronte_rgba_pictures.argtypes = [P]
lib.neuronte_rgba_has.argtypes = [P, ctypes.c_uint32]
lib.neuronte_rgba.argtypes = [P, ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              ctypes.POINTER(ctypes.c_float)]
lib.neuronte_draw_rgba.argtypes = [P, ctypes.POINTER(ctypes.c_uint32), ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_uint32]
failures = []


def fail(msg):
    failures.append(msg)
    print("FAIL", msg)


def open_bytes(b):
    h = P()
    rc = lib.neuronte_open(b, len(b), ctypes.byref(h))
    return rc, h


def c_draw(h, scalar, w, hh, ss):
    buf = (ctypes.c_float * (w * hh * 4))()
    rc = lib.neuronte_rgba(h, scalar, w, hh, ss, buf)
    return rc, np.frombuffer(buf, np.float32).reshape(hh, w, 4).copy()


net = pack_rgba.unpack(data)
rc, h = open_bytes(data)
if rc != 0:
    raise SystemExit(f"FAIL the file does not open: {rc}")
count = lib.neuronte_rgba_pictures(h)
if count != len(net["scalars"]):
    fail(f"pictures {count}, expected {len(net['scalars'])}")
for s in net["scalars"]:
    if lib.neuronte_rgba_has(h, int(s)) != 1:
        fail(f"has U+{int(s):X} is not 1")
for s in (0x41, int(net["scalars"][0]) - 1, int(net["scalars"][-1]) + 1):
    if lib.neuronte_rgba_has(h, s) != 0:
        fail(f"has U+{s:X} is not 0")
    if c_draw(h, s, 8, 8, 1)[0] != -1:
        fail(f"drawing U+{s:X}, not a picture, is not NEURONTE_ERR_ARG")

# 2. exactness against the reference
worst = 0.0
cases = [(12, 12, 0), (24, 24, 0), (37, 37, 3), (64, 64, 1), (96, 96, 2), (20, 33, 2), (128, 128, 0)]
big_case = (260, 260, 0)  # automatic sampling: ceil(256 / 260) = 1, floored to 2
rng = random.Random(9)
picks = sorted(rng.sample(range(count), min(6, count)))
for w, hh, ss in cases:
    eff = ss or min(8, max(2, math.ceil(256 / min(w, hh))))
    for i in picks:
        s = int(net["scalars"][i])
        rc2, got = c_draw(h, s, w, hh, ss)
        if rc2 != 0:
            fail(f"neuronte_rgba U+{s:X} {w}x{hh}: {rc2}")
            continue
        ax_x = rgba_ref.sample_points(w, eff)
        ax_y = rgba_ref.sample_points(hh, eff)
        X, Y = np.meshgrid(ax_x, ax_y)
        v = rgba_ref.forward(net, i, X.ravel(), Y.ravel()).reshape(hh, eff, w, eff, 4)
        want = v.mean(axis=(1, 3))
        d = float(np.abs(got - want).max())
        worst = max(worst, d)
        if d > 1e-4:
            fail(f"U+{s:X} {w}x{hh} ss {eff}: off by {d:.2e}")
w, hh, ss = big_case
s = int(net["scalars"][picks[0]])
rc2, got = c_draw(h, s, w, hh, ss)
X, Y = np.meshgrid(rgba_ref.sample_points(w, 2), rgba_ref.sample_points(hh, 2))
want = rgba_ref.forward(net, picks[0], X.ravel(), Y.ravel()).reshape(hh, 2, w, 2, 4).mean(axis=(1, 3))
if rc2 != 0 or float(np.abs(got - want).max()) > 1e-4:
    fail(f"260 px automatic sampling differs from 2 x 2")
print(f"exactness: {len(cases) * len(picks)} drawings, worst difference {worst:.2e}")

# 3. compositing and clipping
W, H = 50, 40
for x, y, cw in ((5, 4, 24), (-10, -6, 30), (40, 30, 24), (0, 0, 64)):
    s = int(net["scalars"][picks[0]])
    base = np.random.default_rng(x + 100).integers(0, 1 << 32, (H, W), dtype=np.uint64).astype(np.uint32)
    stride = W + 3
    full = np.zeros((H, stride), np.uint32)
    full[:, :W] = base
    sentinel = np.uint32(0x12345678)
    full[:, W:] = sentinel
    buf = full.copy()
    rc3 = lib.neuronte_draw_rgba(h, buf.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)), stride, W, H,
                                 x, y, cw, cw, s)
    if rc3 != 0:
        fail(f"draw_rgba {x},{y}: {rc3}")
        continue
    if np.any(buf[:, W:] != sentinel):
        fail(f"draw_rgba {x},{y} wrote outside width")
    _, src = c_draw(h, s, cw, cw, 0)
    want = full[:, :W].copy()
    for j in range(cw):
        for i in range(cw):
            px, py = x + i, y + j
            if not (0 <= px < W and 0 <= py < H) or src[j, i, 3] <= 0:
                continue
            d = int(want[py, px])
            k = 1 - src[j, i, 3]
            chans = [(d >> 16) & 255, (d >> 8) & 255, d & 255]
            out = 0
            for c, sh in zip(range(3), (16, 8, 0)):
                out |= min(255, int(src[j, i, c] * 255 + chans[c] * k + 0.5)) << sh
            out |= min(255, int(src[j, i, 3] * 255 + (d >> 24) * k + 0.5)) << 24
            want[py, px] = out
    got = buf[:, :W]
    diff = max(abs(((got >> sh) & 255).astype(int) - ((want >> sh) & 255).astype(int)).max()
               for sh in (0, 8, 16, 24))
    if diff > 1:
        fail(f"draw_rgba at {x},{y}: a channel off by {diff}")
print("compositing: 4 placements checked")
lib.neuronte_close(h)

# 4. damaged files
refused = 0


def expect_refused(b, why):
    global refused
    rc4, h4 = open_bytes(bytes(b))
    if rc4 == 0:
        fail(f"opened a damaged file: {why}")
        lib.neuronte_close(h4)
    else:
        refused += 1


for n in list(range(0, 40)) + [len(data) // 3, len(data) // 2, len(data) - 4, len(data) - 1]:
    expect_refused(data[:n], f"cut to {n} bytes")
expect_refused(data + b"\0", "one byte too many")
for off, fmt, bad in ((12, "<I", 0), (12, "<I", 65537), (16, "<H", 1), (16, "<H", 257), (18, "<H", 0),
                      (18, "<H", 65), (20, "<H", 0), (20, "<H", 1025), (22, "<H", 17), (24, "<I", 0),
                      (24, "<I", 2), (8, "<I", 10)):
    b = bytearray(data)
    struct.pack_into(fmt, b, off, bad)
    expect_refused(b, f"field at {off} = {bad}")
p = len(net["scalars"])
g, c = net["grids"].shape[1], net["grids"].shape[3]
grid_at = 28 + 4 * p
b = bytearray(data)
struct.pack_into("<H", b, grid_at + 2 * 17, 0x7E00)  # half NaN
expect_refused(b, "NaN in a grid")
b = bytearray(data)
struct.pack_into("<f", b, len(data) - 4, float("nan"))
expect_refused(b, "NaN in b3")
pad = grid_at + 2 * p * g * g * c
if pad % 4:
    b = bytearray(data)
    b[pad] = 1
    expect_refused(b, "a non-zero pad byte")
if p >= 2:
    b = bytearray(data)
    struct.pack_into("<I", b, 28, int(net["scalars"][1]))
    expect_refused(b, "scalars not increasing")
    b = bytearray(data)
    struct.pack_into("<I", b, 28, 0xD800)
    expect_refused(b, "a surrogate scalar")


def synthetic(p, g, c, h, octaves, seed=3):
    """A small random net with the given shape, as a version 9 image."""
    r = np.random.default_rng(seed)
    f = c + 2 + 4 * octaves
    w = {"scalars": np.arange(0xF0000, 0xF0000 + p, dtype=np.uint32),
         "grids": r.normal(0, 0.5, (p, g, g, c)).astype(np.float32), "octaves": octaves,
         "w1": r.normal(0, 0.3, (h, f)), "b1": r.normal(0, 0.1, h), "w2": r.normal(0, 0.3, (h, h)),
         "b2": r.normal(0, 0.1, h), "w3": r.normal(0, 0.3, (4, h)), "b3": r.normal(0.3, 0.1, 4)}
    return pack_rgba.image(w)


# Right length, field out of range: the bound itself must refuse it.
for shape, why in (((1, 2, 1, 1, 17), "17 octaves"), ((1, 257, 1, 1, 0), "grid side 257"),
                   ((1, 2, 65, 1, 0), "65 channels"), ((1, 2, 1, 1025, 0), "hidden width 1025")):
    expect_refused(synthetic(*shape), why)
# A file with pad bytes: 3 x 3 x 3 x 1 halves is 54 bytes.
small = synthetic(3, 3, 1, 4, 2)
rc7, h7 = open_bytes(small)
if rc7 != 0:
    fail(f"the small synthetic file does not open: {rc7}")
else:
    sn = pack_rgba.unpack(small)
    for w_, hh_, ss_ in ((7, 7, 3), (5, 9, 2)):
        for i in range(3):
            rc8, got = c_draw(h7, 0xF0000 + i, w_, hh_, ss_)
            X, Y = np.meshgrid(rgba_ref.sample_points(w_, ss_), rgba_ref.sample_points(hh_, ss_))
            want = rgba_ref.forward(sn, i, X.ravel(), Y.ravel()).reshape(hh_, ss_, w_, ss_, 4).mean(axis=(1, 3))
            if rc8 != 0 or float(np.abs(got - want).max()) > 1e-4:
                fail(f"small file picture {i} {w_}x{hh_} differs")
    lib.neuronte_close(h7)
pad_at = 28 + 4 * 3 + 2 * 27
for k in (pad_at, pad_at + 1):
    b = bytearray(small)
    b[k] = 1
    expect_refused(b, f"pad byte {k - pad_at} not zero")
print(f"damaged files: {refused} refused")

# A file that opens draws: random byte flips in the decoder and the grids.
rng2 = random.Random(5)
opened = 0
for _ in range(200):
    b = bytearray(data)
    k = rng2.randrange(grid_at, len(b))
    b[k] ^= 1 << rng2.randrange(8)
    rc5, h5 = open_bytes(bytes(b))
    if rc5 == 0:
        opened += 1
        rc6, _ = c_draw(h5, int(net["scalars"][0]), 16, 16, 2)
        if rc6 != 0:
            fail(f"a file that opened did not draw: {rc6}")
        lib.neuronte_close(h5)
print(f"flipped files: {opened} of 200 opened and drew")
print("OK" if not failures else f"{len(failures)} FAILURES")
sys.exit(1 if failures else 0)
