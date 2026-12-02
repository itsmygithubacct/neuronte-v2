"""The RGBA net form: reference forward pass, reference drawing and scores.

NumPy only. train/rgba.py trains the nets; this file is what they are
checked against, and what the C library's RGBA draw is compared with.

A drawing of the form is a premultiplied RGBA image of a square cell
(1 x 1 design units, x right, y down). Its targets are pictures placed in
the cell by a box (left, top, right, bottom, in cell units); outside the
box, and where the picture is clear, the cell is clear.

The net (form G, "grid") has, for each scalar it draws, a grid of G x G
latent vectors of C floats, node (i, j) at x = i / (G - 1), y = j / (G - 1).
A point's features are the bilinear blend of the four nodes around it,
followed by x * 2 - 1, y * 2 - 1, then sin and cos of 2 pi 2^o x and y for
o in 0 .. L - 1 (x terms then y terms within each pair, as below). Two
hidden ReLU layers of H, then four outputs: premultiplied R, G, B, A,
each clamped to 0 .. 1, then R, G, B clamped to at most A.

A pixel is the mean of ss x ss points at the centres of an even grid
inside it.
"""
import json
import math
import pathlib

import numpy as np
from PIL import Image

DARK = np.array([38, 52, 70], np.float64) / 255
LIGHT = np.array([236, 230, 218], np.float64) / 255
SIZES = (12, 18, 24, 36, 48, 64, 96, 128)


def load_targets(root):
    """targets.json and its pictures, premultiplied float32 (h, w, 4)."""
    root = pathlib.Path(root)
    doc = json.loads((root / "targets.json").read_text())
    out = []
    for r in doc["poses"]:
        a = np.asarray(Image.open(root / r["pose"]).convert("RGBA"), np.float32) / 255
        a[..., :3] *= a[..., 3:]
        f = np.asarray(Image.open(root / r["frame64"]).convert("RGBA"), np.float32) / 255
        f[..., :3] *= f[..., 3:]
        out.append({**r, "pixels": a, "frame": f})
    return out


def lookup(t, x, y):
    """The target's premultiplied colour at points (x, y): nearest pixel."""
    x0, y0, x1, y1 = t["box"]
    h, w = t["pixels"].shape[:2]
    u = (x - x0) / (x1 - x0) * w
    v = (y - y0) / (y1 - y0) * h
    inside = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    ui = np.clip(u.astype(np.int64), 0, w - 1)
    vi = np.clip(v.astype(np.int64), 0, h - 1)
    out = t["pixels"][vi, ui]
    out[~inside] = 0
    return out


def sample_points(n, ss):
    """Point centres of an n x n cell with ss x ss points a pixel: (n*ss,) axis."""
    return (np.arange(n * ss, dtype=np.float64) + 0.5) / (n * ss)


def draw(fn, n, ss):
    """Mean of fn over ss x ss points a pixel. fn(x, y) -> (..., 4)."""
    ax = sample_points(n, ss)
    rows = []
    for j in range(n):
        yy = ax[j * ss:(j + 1) * ss]
        X, Y = np.meshgrid(ax, yy)
        v = fn(X.ravel(), Y.ravel()).reshape(ss, n, ss, 4)
        rows.append(v.mean(axis=(0, 2)))
    return np.stack(rows).astype(np.float32)


def reference(t, n):
    ss = min(32, max(8, math.ceil(512 / n)))
    return draw(lambda x, y: lookup(t, x, y), n, ss)


def resample(frame, n, how):
    """The 64 px frame at n px, premultiplied, channel by channel."""
    f = {"nearest": Image.Resampling.NEAREST, "bilinear": Image.Resampling.BILINEAR,
         "lanczos": Image.Resampling.LANCZOS}[how]
    chans = [np.asarray(Image.fromarray(frame[..., c]).resize((n, n), f), np.float32) for c in range(4)]
    out = np.clip(np.stack(chans, -1), 0, 1)
    out[..., :3] = np.minimum(out[..., :3], out[..., 3:])
    return out


def error(a, b):
    """Mean absolute error, 0..255, over the figure (pixels where either has
    alpha), composited on the dark and the light ground, averaged."""
    region = (a[..., 3] > 1e-3) | (b[..., 3] > 1e-3)
    if not region.any():
        return 0.0
    e = 0.0
    for g in (DARK, LIGHT):
        ca = a[..., :3] + (1 - a[..., 3:]) * g
        cb = b[..., :3] + (1 - b[..., 3:]) * g
        e += np.abs(ca - cb)[region].mean()
    return float(e / 2 * 255)


def auto_ss(n):
    return min(8, max(2, math.ceil(256 / n)))


# --- form G -------------------------------------------------------------------

def features(grid, octaves, x, y):
    """grid (G, G, C) float32; x, y (M,) -> (M, C + 2 + 4 * octaves) float32."""
    g = grid.shape[0]
    u = np.clip(x, 0, 1) * (g - 1)
    v = np.clip(y, 0, 1) * (g - 1)
    i0 = np.minimum(np.floor(u).astype(np.int64), g - 2)
    j0 = np.minimum(np.floor(v).astype(np.int64), g - 2)
    fu = (u - i0).astype(np.float32)[:, None]
    fv = (v - j0).astype(np.float32)[:, None]
    lat = (grid[j0, i0] * (1 - fu) * (1 - fv) + grid[j0, i0 + 1] * fu * (1 - fv) +
           grid[j0 + 1, i0] * (1 - fu) * fv + grid[j0 + 1, i0 + 1] * fu * fv)
    x32 = x.astype(np.float32)[:, None]
    y32 = y.astype(np.float32)[:, None]
    f = [lat, x32 * 2 - 1, y32 * 2 - 1]
    for o in range(octaves):
        w = np.float32(2 * math.pi * 2 ** o)
        f += [np.sin(w * x32), np.sin(w * y32), np.cos(w * x32), np.cos(w * y32)]
    return np.concatenate(f, 1).astype(np.float32)


def forward(net, index, x, y):
    """net: dict of arrays (grids (P, G, G, C), w1, b1, w2, b2, w3, b3, octaves)."""
    h = features(net["grids"][index], int(net["octaves"]), x, y)
    h = np.maximum(h @ net["w1"].T + net["b1"], 0)
    h = np.maximum(h @ net["w2"].T + net["b2"], 0)
    o = np.clip(h @ net["w3"].T + net["b3"], 0, 1)
    o[:, :3] = np.minimum(o[:, :3], o[:, 3:])
    return o


def net_draw(net, index, n, ss=None):
    return draw(lambda x, y: forward(net, index, x, y), n, ss or auto_ss(n))


def score(targets, drawers, sizes=SIZES):
    """drawers: {name: fn(index, target, n) -> image}. Returns
    {name: {n: mean error over targets}} and the references used."""
    out = {name: {} for name in drawers}
    for n in sizes:
        refs = [reference(t, n) for t in targets]
        for name, fn in drawers.items():
            out[name][n] = float(np.mean([error(fn(i, t, n), refs[i]) for i, t in enumerate(targets)]))
    return out


def pixel_table_drawers():
    return {f"table-{how}": (lambda how: lambda i, t, n: resample(t["frame"], n, how))(how)
            for how in ("nearest", "bilinear", "lanczos")}
