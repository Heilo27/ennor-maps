import struct
import sys
from pathlib import Path

def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    return struct.unpack(">II", data[16:24])


def main(iconset, out):
    sources = {
        16: "icon_16x16.png",
        32: "icon_32x32.png",
        64: "icon_32x32@2x.png",
        128: "icon_128x128.png",
        256: "icon_256x256.png",
    }
    entries = []
    for size, name in sources.items():
        data = (Path(iconset) / name).read_bytes()
        width, height = png_size(data)
        if width != size or height != size:
            raise ValueError(f"{name} is {width}x{height}, expected {size}")
        entries.append((size, data))
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = b""
    for size, data in entries:
        dim = 0 if size >= 256 else size
        directory += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    Path(out).write_bytes(header + directory + b"".join(data for _, data in entries))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: make_ico.py ICONSET_DIR OUT.ico")
    main(sys.argv[1], sys.argv[2])
