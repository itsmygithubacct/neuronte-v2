"""Check both drawing limits with valid bundles at and just above each limit."""
import ctypes as ct
import os
from pathlib import Path
import struct
import sys
import tempfile

MIB = 1024 * 1024
MAGIC = b"NEURONTE"


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def drawing(path, count, width, ranges):
    # The same constant field in each network, with one route per range.
    header = MAGIC + words(1, 6, 64, width, 3) + struct.pack("<f", 0.05) + words(*range(1, 44))
    net = header + bytes(4 * (2 * width**2 + 94 * width + 1))
    directory = MAGIC + words(2, count, ranges, 0, 0) + words(*([len(net)] * count))
    routing = b"".join(words(i, i, i % count) for i in range(ranges))
    size = len(directory) + len(routing) + count * len(net)
    with path.open("wb") as dest:
        dest.write(MAGIC + words(5, 1, 24, size))
        dest.write(directory)
        dest.write(routing)
        for _ in range(count):
            dest.write(net)
    return size


def reader(path):
    lib = ct.CDLL(os.fspath(Path(path).resolve()))
    lib.neuronte_open_file.argtypes = [ct.c_char_p, ct.POINTER(ct.c_void_p)]
    lib.neuronte_open.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(ct.c_void_p)]
    lib.neuronte_close.argtypes = [ct.c_void_p]
    lib.neuronte_close.restype = None
    return lib


def check(lib, path, expected):
    image = path.read_bytes()
    for func, args in [(lib.neuronte_open_file, (os.fsencode(path),)),
                       (lib.neuronte_open, (image, len(image)))]:
        handle = ct.c_void_p()
        rc = func(*args, ct.byref(handle))
        if handle:
            lib.neuronte_close(handle)
        if rc != expected or bool(handle) != (rc == 0):
            raise AssertionError((lib._name, func.__name__, len(image), rc, expected))


def main():
    standard, extended = map(reader, sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "drawing.nrt"
        # Net count, width and route count chosen to hit the exact byte lengths.
        for size, count, width, ranges in [
            (32 * MIB, 20, 435, 247),
            (32 * MIB + 4, 16, 489, 142),
            (48 * MIB, 28, 451, 1311),
            (48 * MIB + 4, 10, 770, 192),
        ]:
            if drawing(path, count, width, ranges) != size:
                raise AssertionError("Wrong fixture size")
            check(standard, path, 0 if size <= 32 * MIB else -2)
            check(extended, path, 0 if size <= 48 * MIB else -2)
    print("Both drawing limits passed in memory and on disk.")


if __name__ == "__main__":
    main()
