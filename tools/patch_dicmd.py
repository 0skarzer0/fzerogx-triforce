#!/usr/bin/env python3
"""Parche experimental: hace que un juego de GameCube hable con la media board de Triforce.

Los juegos de Triforce mandan los comandos del lector (DICMDBUF0-2) cifrados: el opcode va en el
byte bajo de CMDBUF0 con una semilla en los 16 bits altos, y las tres palabras van XOR con las claves
que hay en 0x80000000/4/8 (los 12 primeros bytes de la cabecera del disco). Con semilla 1 las claves
no cambian nunca. Este script sustituye cada 'stw rS,0x1C(rDI)' (arranque de comando) por un salto
a una rutina en 0x80001800 que cifra los tres registros y luego lanza el comando.

Uso: python -I patch_dicmd.py imagen.gcm 0x80016cc0 0x800170a8 ...   (modifica la imagen)
"""
import struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dolutil import load  # noqa: E402

CAVE = 0x80002000  # 0x80001800 es el gancho HBReload de Dolphin


def D(op, rs, ra, d): return (op << 26) | (rs << 21) | (ra << 16) | (d & 0xFFFF)
def stw(rs, d, ra): return D(36, rs, ra, d)
def lwz(rd, d, ra): return D(32, rd, ra, d)
def stwu(rs, d, ra): return D(37, rs, ra, d)
def addi(rd, ra, v): return D(14, rd, ra, v)
def lis(rd, v): return D(15, rd, 0, v)
def oris(ra, rs, v): return D(25, rs, ra, v)
def xor(ra, rs, rb): return (31 << 26) | (rs << 21) | (ra << 16) | (rb << 11) | (316 << 1)
def mr(ra, rs): return (31 << 26) | (rs << 21) | (ra << 16) | (rs << 11) | (444 << 1)
def srwi(ra, rs, n): return (21 << 26) | (rs << 21) | (ra << 16) | ((32 - n) << 11) | (n << 6) | (31 << 1)
def b(src, dst): return (18 << 26) | ((dst - src) & 0x3FFFFFC)


def mfcr(rd): return (31 << 26) | (rd << 21) | (19 << 1)
def mtcrf(fxm, rs): return (31 << 26) | (rs << 21) | (fxm << 12) | (144 << 1)
def cmpwi(ra, v): return (11 << 26) | (ra << 16) | (v & 0xFFFF)
def bne(off): return (16 << 26) | (4 << 21) | (2 << 16) | (off & 0xFFFC)


def stub(addr, site, orig):
    """Seek (0xAB) en GameCube = Execute en la media board: se cambia por Inquiry (0x12)."""
    rs, rb = (orig >> 21) & 31, (orig >> 16) & 31
    code = [stwu(1, -0x20, 1), stw(3, 8, 1), stw(4, 0xC, 1), stw(5, 0x10, 1), stw(6, 0x14, 1),
            mfcr(5), stw(5, 0x18, 1),
            mr(6, rb), lis(5, 0x8000),
            lwz(3, 8, 6), srwi(3, 3, 24), cmpwi(3, 0xAB), bne(8), addi(3, 0, 0x12),
            oris(3, 3, 1), lwz(4, 0, 5), xor(3, 3, 4), stw(3, 8, 6),
            lwz(3, 0xC, 6), lwz(4, 4, 5), xor(3, 3, 4), stw(3, 0xC, 6),
            lwz(3, 0x10, 6), lwz(4, 8, 5), xor(3, 3, 4), stw(3, 0x10, 6),
            lwz(5, 0x18, 1), mtcrf(0xFF, 5),
            lwz(3, 8, 1), lwz(4, 0xC, 1), lwz(5, 0x10, 1), lwz(6, 0x14, 1), addi(1, 1, 0x20),
            orig]
    code.append(b(addr + 4 * len(code), site + 4))
    return code


def main():
    img = Path(sys.argv[1])
    sites = [int(x, 0) for x in sys.argv[2:]]
    dol_off, secs = load(img)
    with open(img, "r+b") as f:
        f.seek(dol_off)
        hdr = bytearray(f.read(0x100))
        offs = list(struct.unpack(">18I", hdr[0:72]))
        addrs = list(struct.unpack(">18I", hdr[72:144]))
        sizes = list(struct.unpack(">18I", hdr[144:216]))
        free = next(i for i in range(7) if sizes[i] == 0)

        def foff(a):
            for i, sa, data, fo in secs:
                if sa <= a < sa + len(data):
                    return fo + (a - sa)
            raise ValueError(hex(a))

        cave = []
        for s in sites:
            f.seek(foff(s)); orig = struct.unpack(">I", f.read(4))[0]
            if (orig >> 26) != 36 or (orig & 0xFFFF) != 0x1C:
                sys.exit(f"{s:08x}: no es stw ...,0x1C(rX): {orig:08x}")
            entry = CAVE + 4 * len(cave)
            cave += stub(entry, s, orig)
            f.seek(foff(s)); f.write(struct.pack(">I", b(s, entry)))
            print(f"{s:08x}: {orig:08x} -> b {entry:08x}")
        blob = b"".join(struct.pack(">I", w) for w in cave)
        blob += b"\0" * (-len(blob) % 0x20)
        f.seek(0, 2); end = f.tell()
        pos = (end + 0x1F) & ~0x1F
        f.write(b"\0" * (pos - end)); f.write(blob)
        offs[free], addrs[free], sizes[free] = pos - dol_off, CAVE, len(blob)
        hdr[0:72] = struct.pack(">18I", *offs); hdr[72:144] = struct.pack(">18I", *addrs)
        hdr[144:216] = struct.pack(">18I", *sizes)
        f.seek(dol_off); f.write(hdr)
        print(f"rutina: seccion de texto {free}, {len(blob)} bytes en 0x{CAVE:08x} (fichero 0x{pos:X})")


if __name__ == "__main__":
    main()
