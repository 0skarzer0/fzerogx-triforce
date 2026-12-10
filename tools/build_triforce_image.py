#!/usr/bin/env python3
"""Construye una imagen Triforce compacta (<= ~495 MB, cabe en la DIMM de 512 MB) a partir de una
imagen de GameCube:

- reempaqueta todos los ficheros seguidos (alineados a 32 bytes) detras de un FST nuevo;
- los ficheros que casan con --alias PATRON=DESTINO no ocupan sitio: su entrada del FST apunta a los
  datos de DESTINO (que es un fichero valido del propio disco, del mismo tipo);
- anade boot.id en la raiz (para que Dolphin/SegaBoot la traten como Triforce);
- parchea el DOL: cada arranque de comando del lector (stw rS,0x1C(rDI)) salta a una rutina en
  0x80001800 que cifra DICMDBUF0-2 como lo hace la libreria DVD de Triforce (ver patch_dicmd.py).

Uso: python -I build_triforce_image.py origen.gcm destino.bin --sites 0x80016cc0,... \
        --alias "/movie/*.sfd=/movie/story06B.sfd" --alias "/movie/ending/*=/movie/story06B.sfd" ...
"""
import argparse, fnmatch, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patch_dicmd import stub, b, CAVE  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent / "v13"))
from package_triforce_netboot import make_boot_id  # noqa: E402

LIMIT = 0x1EFF8000  # primera direccion especial de la media board (AllNetSettings)


def al(v, a=0x20):
    return (v + a - 1) & ~(a - 1)


def read_fst(f):
    f.seek(0); h = f.read(0x440)
    dol_off, fst_off, fst_size = struct.unpack(">III", h[0x420:0x42C])
    f.seek(fst_off); fst = f.read(fst_size)
    n = struct.unpack(">I", fst[8:12])[0]
    ents = [list(struct.unpack(">III", fst[i * 12:i * 12 + 12])) for i in range(n)]
    st = fst[n * 12:]
    names, paths, dirs = [""] * n, [""] * n, []
    for i in range(1, n):
        o = ents[i][0] & 0xFFFFFF
        names[i] = st[o:st.index(b"\0", o)].decode("latin1")
        while dirs and i >= dirs[-1][0]:
            dirs.pop()
        paths[i] = (dirs[-1][1] if dirs else "") + "/" + names[i]
        if ents[i][0] >> 24:
            dirs.append((ents[i][2], paths[i]))
    return dol_off, ents, names, paths


def dol_size(f, dol_off):
    f.seek(dol_off); d = f.read(0x100)
    offs = struct.unpack(">18I", d[0:72]); sizes = struct.unpack(">18I", d[144:216])
    return max(o + s for o, s in zip(offs, sizes) if s)


def patch_dol(dol, sites):
    hdr = dol[:0x100]
    offs = list(struct.unpack(">18I", hdr[0:72])); addrs = list(struct.unpack(">18I", hdr[72:144]))
    sizes = list(struct.unpack(">18I", hdr[144:216]))

    def fo(a):
        for i in range(18):
            if sizes[i] and addrs[i] <= a < addrs[i] + sizes[i]:
                return offs[i] + a - addrs[i]
        raise ValueError(hex(a))
    cave = []
    for s in sites:
        orig = struct.unpack(">I", dol[fo(s):fo(s) + 4])[0]
        if (orig >> 26) != 36 or (orig & 0xFFFF) != 0x1C:
            sys.exit(f"{s:08x}: no es stw ...,0x1C(rX): {orig:08x}")
        entry = CAVE + 4 * len(cave)
        cave += stub(entry, s, orig)
        dol[fo(s):fo(s) + 4] = struct.pack(">I", b(s, entry))
    blob = b"".join(struct.pack(">I", w) for w in cave)
    blob += b"\0" * (-len(blob) % 0x20)
    free = next(i for i in range(7) if sizes[i] == 0)
    pos = al(len(dol))
    dol += b"\0" * (pos - len(dol)) + blob
    offs[free], addrs[free], sizes[free] = pos, CAVE, len(blob)
    dol[0:72] = struct.pack(">18I", *offs); dol[72:144] = struct.pack(">18I", *addrs)
    dol[144:216] = struct.pack(">18I", *sizes)
    return dol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path); ap.add_argument("dst", type=Path)
    ap.add_argument("--sites", default="")
    ap.add_argument("--alias", action="append", default=[])
    ap.add_argument("--title", default="F-ZERO GX")
    a = ap.parse_args()
    aliases = [x.split("=", 1) for x in a.alias]
    sites = [int(x, 0) for x in a.sites.split(",") if x]

    with open(a.src, "rb") as f:
        dol_off, ents, names, paths = read_fst(f)
        dsz = dol_size(f, dol_off)
        f.seek(0); sysarea = bytearray(f.read(dol_off))
        dol = bytearray(f.read(dsz))
        dol = patch_dol(dol, sites) if sites else dol
        n = len(ents)
        by_path = {paths[i]: i for i in range(1, n)}
        target = {}
        for i in range(1, n):
            if ents[i][0] >> 24:
                continue
            for pat, dst in aliases:
                if fnmatch.fnmatch(paths[i], pat) and paths[i] != dst:
                    target[i] = by_path[dst]
                    break

        # FST nuevo = original + boot.id al final de la raiz
        strtab = bytearray(b"\0")
        new = []
        for i in range(n):
            w0 = ents[i][0]
            if i:
                w0 = (w0 & 0xFF000000) | len(strtab); strtab += names[i].encode("latin1") + b"\0"
            new.append([w0, ents[i][1], ents[i][2]])
        bid_name = len(strtab); strtab += b"boot.id\0"
        bootid = make_boot_id("SBEY", a.title, "SEGA CORPORATION", 0x0C)
        new[0][2] = n + 1
        new.append([bid_name, 0, len(bootid)])
        fst_len = (n + 1) * 12 + len(strtab)

        dol_new_off = al(dol_off)
        fst_off = al(dol_new_off + len(dol))
        pos = al(fst_off + fst_len)
        new[n][1] = pos; pos = al(pos + len(bootid))
        layout = []  # (indice, offset nuevo)
        for i in range(1, n):
            if (new[i][0] >> 24) or i in target:
                continue
            new[i][1] = pos; layout.append(i); pos = al(pos + ents[i][2])
        for i, t in target.items():
            new[i][1], new[i][2] = new[t][1], new[t][2]
        total = pos
        saved = sum(ents[i][2] for i in target)
        print(f"{len(target)} ficheros con alias ({saved / 2**20:.1f} MiB ahorrados); imagen {total / 2**20:.1f} MiB")
        if total > LIMIT:
            sys.exit(f"NO CABE: {total / 2**20:.1f} MiB > {LIMIT / 2**20:.1f} MiB")

        struct.pack_into(">IIII", sysarea, 0x420, dol_new_off, fst_off, fst_len, fst_len)
        fst = b"".join(struct.pack(">III", *e) for e in new) + strtab
        with open(a.dst, "wb") as o:
            o.write(sysarea); o.write(b"\0" * (dol_new_off - len(sysarea))); o.write(dol)
            o.write(b"\0" * (fst_off - o.tell())); o.write(fst)
            o.write(b"\0" * (new[n][1] - o.tell())); o.write(bootid)
            for i in layout:
                o.write(b"\0" * (new[i][1] - o.tell()))
                f.seek(ents[i][1]); left = ents[i][2]
                while left:
                    chunk = f.read(min(left, 8 << 20)); o.write(chunk); left -= len(chunk)
            o.write(b"\0" * (total - o.tell()))
    print(f"escrita {a.dst} ({total} bytes); DOL 0x{dol_new_off:X}, FST 0x{fst_off:X}")


if __name__ == "__main__":
    main()
