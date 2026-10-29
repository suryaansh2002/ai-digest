"""Generates placeholder pixel-house icons (no dependencies). Replace freely."""
import struct, zlib, sys

BG = (0x2A, 0x21, 0x45); WALL = (0xF3, 0xEE, 0xFF); ROOF = (0xE8, 0x52, 0x7A)
DOOR = (0xFF, 0xD8, 0x6B)
# 16x16 pixel house; 0=bg 1=roof 2=wall 3=door
ART = [
 "0000000110000000","0000001111000000","0000011111100000","0000111111110000",
 "0001111111111000","0011111111111100","0111111111111110","1111111111111111",
 "0022222222222200","0022222222222200","0022223333222200","0022223333222200",
 "0022223333222200","0022223333222200","0022223333222200","0000000000000000"]
PAL = {"0": BG, "1": ROOF, "2": WALL, "3": DOOR}

def png(path, size, pad):
    inner = size - 2 * pad; scale = inner // 16; off = (size - 16 * scale) // 2
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            ax, ay = (x - off) // scale, (y - off) // scale
            c = PAL[ART[ay][ax]] if 0 <= ax < 16 and 0 <= ay < 16 else BG
            row += bytes(c)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b""))

out = sys.argv[1]
png(f"{out}/icon-192.png", 192, 12); png(f"{out}/icon-512.png", 512, 32)
png(f"{out}/maskable-512.png", 512, 96)  # extra padding = safe zone
png(f"{out}/apple-touch-icon.png", 180, 12)
