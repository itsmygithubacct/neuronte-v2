"""Load an Atlas drawing through the public Neuronte C API."""

import ctypes as ct
import os

import numpy as np


def library(path):
    h = ct.c_void_p
    u = ct.c_uint
    n = ct.c_int
    lib = ct.CDLL(str(path))
    for name, r, args in [
        ("open_file", n, [ct.c_char_p, ct.POINTER(h)]),
        ("close", None, [h]),
        ("untrained", n, [h, u]),
        ("advances", n, [h]),
        ("advance_milli", n, [h, u, n]),
        ("coverage", n, [h, u, n, n, n, ct.POINTER(ct.c_float)]),
    ]:
        f = getattr(lib, "neuronte_" + name)
        f.argtypes = args
        f.restype = r
    return lib


class Face:
    def __init__(self, path, lib):
        self.lib = lib
        self.h = ct.c_void_p()
        rc = lib.neuronte_open_file(os.fsencode(path), ct.byref(self.h))
        if rc:
            raise ValueError(f"{path} failed neuronte_open_file with error {rc}")

    def count(self):
        return self.lib.neuronte_advances(self.h)

    def advance(self, cp):
        return self.lib.neuronte_advance_milli(self.h, int(cp), 0)

    def unknown(self, cp):
        return self.lib.neuronte_untrained(self.h, int(cp))

    def glyph(self, cp, N, ss=1):
        a = np.empty((N * 2, N), dtype="f")
        rc = self.lib.neuronte_coverage(
            self.h, int(cp), N, 2 * N, ss, a.ctypes.data_as(ct.POINTER(ct.c_float))
        )
        if rc:
            raise ValueError(f"U+{cp:04X}, neuronte_coverage error {rc}")
        return a

    def close(self):
        if self.h:
            self.lib.neuronte_close(self.h)
        self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
