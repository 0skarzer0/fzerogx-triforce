#!/usr/bin/env python3
"""Ajustes de F-Zero GX para la Triforce real (sobre la imagen ya hecha con build_triforce_image + tf_type1).

1. Claves del lector: en la placa, SegaBoot deja en 0x80000000/4/8 la clave del proximo comando DI, pero
   esa zona no se conserva. Se pone un punto de entrada nuevo (0x80002620) que copia esas tres palabras a
   0x80002600 (direcciones fisicas si se entra en modo real, como hace la placa), vuelca la cache (dcbf) y
   salta a la entrada original. Las rutinas de cifrado (patch_dicmd) leen desde ahi.
2. Video: el monitor del mueble es de 31 kHz (DIP 6 de la placa en ON). Todas las tablas de modo de video
   (480i NTSC, PAL 50, MPAL, EURGB60) se sustituyen por la de 480p que ya trae el juego.

Uso: python -I tf_fzgx_hw.py imagen.bin      (modifica la imagen)
"""
import struct, sys
from pathlib import Path

KEYS = 0x80002600
HOOK = KEYS + 0x20


def ins(op, rs, ra, d): return (op << 26) | (rs << 21) | (ra << 16) | (d & 0xFFFF)


def main():
    p = Path(sys.argv[1])
    img = bytearray(p.read_bytes())
    dol = struct.unpack(">I", img[0x420:0x424])[0]
    h = img[dol:dol + 0x100]
    offs = list(struct.unpack(">18I", h[:72])); addrs = list(struct.unpack(">18I", h[72:144]))
    sizes = list(struct.unpack(">18I", h[144:216])); entry = struct.unpack(">I", h[224:228])[0]
    if entry == HOOK:
        sys.exit("ya aplicado")

    def fo(a):
        for o, s, n in zip(offs, addrs, sizes):
            if n and s <= a < s + n:
                return dol + o + (a - s)
        raise ValueError(hex(a))

    # 1a. rutinas de cifrado: lwz r4,0/4/8(r5) con r5=0x80000000  ->  0x2600/4/8
    cave = addrs.index(0x80002000); co = dol + offs[cave]; n = 0
    for i in range(co, co + sizes[cave], 4):
        w = struct.unpack(">I", img[i:i + 4])[0]
        for k in range(3):
            if w == ins(32, 4, 5, 4 * k):
                img[i:i + 4] = struct.pack(">I", ins(32, 4, 5, 0x2600 + 4 * k)); n += 1
    print(f"rutinas de cifrado: {n} lecturas de clave movidas a {KEYS:08x}")
    assert n and n % 3 == 0

    # 1b. punto de entrada nuevo
    code = [
        ins(15, 3, 0, 0x8000),            # lis r3,0x8000
        ins(15, 7, 0, 0x8000),            # lis r7,0x8000
        ins(24, 7, 7, KEYS & 0xFFFF),     # ori r7,r7,0x2600
        (31 << 26) | (9 << 21) | (83 << 1),       # mfmsr r9
        ins(28, 9, 9, 0x10),              # andi. r9,r9,0x10 (MSR[DR])
        (16 << 26) | (4 << 21) | (2 << 16) | 12,  # bne +12
        0x5463007E,                       # clrlwi r3,r3,1  (fisica)
        0x54E7007E,                       # clrlwi r7,r7,1
        ins(32, 4, 3, 0), ins(36, 4, 7, 0),
        ins(32, 4, 3, 4), ins(36, 4, 7, 4),
        ins(32, 4, 3, 8), ins(36, 4, 7, 8),
        (31 << 26) | (7 << 11) | (86 << 1),       # dcbf 0,r7
        0x7C0004AC,                       # sync
    ]
    here = HOOK + 4 * len(code)
    code.append((18 << 26) | ((entry - here) & 0x3FFFFFC))   # b entrada original
    blob = b"\0" * 0x20 + b"".join(struct.pack(">I", w) for w in code)
    blob += b"\0" * (-len(blob) % 0x20)
    free = next(i for i in range(7) if sizes[i] == 0)
    pos = (len(img) + 0x1F) & ~0x1F
    img += b"\0" * (pos - len(img)) + blob
    offs[free], addrs[free], sizes[free] = pos - dol, KEYS, len(blob)
    h[0:72] = struct.pack(">18I", *offs); h[72:144] = struct.pack(">18I", *addrs)
    h[144:216] = struct.pack(">18I", *sizes); h[224:228] = struct.pack(">I", HOOK)
    img[dol:dol + 0x100] = h
    print(f"entrada {entry:08x} -> {HOOK:08x} (seccion de texto {free}, fichero 0x{pos:X})")

    # 2. modos de video -> 480p
    tabs = []
    for a in range(0, len(img) - 0x3C, 4):
        if a >= len(img) - 0x3C:
            break
    d = bytes(img)
    for o, s, nn in zip(offs, addrs, sizes):
        if not nn or s < 0x80005000:
            continue
        base = dol + o
        for i in range(base, base + nn - 0x3C, 4):
            mode, w, eh, xh, xo, yo, vw, vh = struct.unpack(">IHHHHHHH", d[i:i + 18])
            if w == 640 and vw == 640 and eh in (480, 528) and xh == eh and xo == 40 and mode < 32:
                tabs.append((i, mode))
    prog = [i for i, m in tabs if m == 2]
    assert len(prog) == 1, tabs
    src = d[prog[0]:prog[0] + 0x3C]
    for i, m in tabs:
        if m != 2:
            img[i:i + 0x3C] = src
            print(f"modo de video {m:2d} en 0x{i:X} -> 480p")
    p.write_bytes(img)


if __name__ == "__main__":
    main()
