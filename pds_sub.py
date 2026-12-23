#!/usr/bin/env python3
"""
pds_sub.py - list and patch movie subtitles in Azel: Panzer Dragoon RPG (Saturn, JP).
Python 3.8+, no dependencies. Never modifies the source image.

  python3 pds_sub.py dump  02082.img
      -> subtitles.html : every movie subtitle, drawn with the disc's own fonts
  python3 pds_sub.py patch 02082.img --movie EVT000_1 --line 3 --text "ALL OK"
      -> patched.img + patched.cue

Format (from the yaz0r/Azel decompilation, which targets the Western release):
  MOVIE.DAT  loaded at 0x00250000. One list per movie of 8-byte big-endian records
             {s16 start_frame, s16 end_frame, u32 string_ptr}; negative start = end.
             Western file: records first, then strings. Japanese file: strings first.
  Strings    NUL-terminated. Byte 0x10-0x7F = 1-byte glyph; byte >= 0x80 starts a
             2-byte code 0x8000 + glyph.
  Glyphs     0x00-0xFF: shared font inside 1ST_READ.PRG. 0x100+: the movie's .FNT.
  .FNT       16-byte header, then 32 bytes per 16x16 1bpp glyph.
"""
import argparse, base64, html, os, re, shutil, struct, sys, zlib

SECTOR, HDR, DATA = 2352, 16, 2048
DEFAULT_BASE = 0x00250000
MAX_GLYPHS = 19          # 38 cells wide, 2 cells per glyph

# Movies with subtitles, in MOVIE.DAT order (the k-th list belongs to the k-th name).
MOVIES = """EVT000_1 EVT000_2 EVT000_3 EVT000_4 EVT000_5 EVT002 EVT004_2 EVT008 EVT016_1
EVT016_2 EVT016_3 EVT029 EVT040 EVT041 EVT043 EVT054 EVT060_1 EVT060_2 EVT067 EVT068_1
EVT068_2 EVT068_3 EVT072 EVT089 EVT117 EVT122_1 EVT122_2 EVT122_3 EVT122_4 EVT127_1
EVT127_2 EVT134_1 EVT134_2 EVT134_3 EVT135 EVT137 EVT144 EVT152 EVT155_1 EVT155_2
EVT155_3 EVT155_4 EVT155_5 EVT160_1 EVT160_2 EVT161_1 EVT161_2""".split()

# Shared font, glyphs 0x00-0xFC (0xFD "BP", 0xFE "EXP", 0xFF unused).
SHARED = (
    "※ 0123456789あいうえ" "おかきくけこさしすせそたちつてと"
    "なにぬねのはひふへほまみむめもや" "ゆよらりるれろわをん…()『』!"
    "?ー+。「」、・ヲァィゥェォャュ" "ョッ－アイウエオカキクケコサシス"
    "セソタチツテトナニヌネノハヒフヘ" "ホマミムメモヤユヨラリルレロワン"
    "ヴ×/ガギグゲゴザジズゼゾダヂヅ" "デドパピプペポバビブベボがぎぐげ"
    "ござじずぜぞだぢづでどぱぴぷぺぽ" "ばびぶべぼぁぃぅぇぉゃゅょっAB"
    "CDEFGHIJKLMNOPQR" "STUVWXYZ%威覚機技却究極"
    "型形撃御攻更国示銃準心性生素装体" "態着帝動売備標表物変防無力")
assert len(SHARED) == 0xFD
CODE = {c: i for i, c in enumerate(SHARED)}
CODE.update({",": CODE["、"], ".": CODE["。"], "-": CODE["ー"], "　": 1})


def die(msg):
    sys.exit("ERROR: " + msg)


# ---------------------------------------------------------------- CD sectors
EDC = []
for i in range(256):
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    EDC.append(e)
F = [((i << 1) ^ (0x11D if i & 0x80 else 0)) & 0xFF for i in range(256)]
B = [0] * 256
for i in range(256):
    B[i ^ F[i]] = i


def ecc_block(sec, major_n, minor_n, major_mul, minor_inc, dest):
    size = major_n * minor_n
    for major in range(major_n):
        idx = (major >> 1) * major_mul + (major & 1)
        a = b = 0
        for _ in range(minor_n):
            t = sec[12 + idx]
            idx += minor_inc
            if idx >= size:
                idx -= size
            a = F[a ^ t]
            b ^= t
        a = B[F[a] ^ b]
        sec[dest + major] = a
        sec[dest + major + major_n] = a ^ b


def seal(sec):
    """Recompute EDC/ECC of a raw Mode 1 sector (bytearray, in place)."""
    e = 0
    for x in sec[:2064]:
        e = (e >> 8) ^ EDC[(e ^ x) & 0xFF]
    struct.pack_into("<I", sec, 2064, e)
    sec[2068:2076] = bytes(8)
    ecc_block(sec, 86, 24, 2, 86, 2076)            # P parity
    ecc_block(sec, 52, 43, 86, 88, 2248)           # Q parity


class Disc:
    def __init__(self, path):
        self.f = open(path, "rb")
        if self.f.read(12) != b"\0" + b"\xff" * 10 + b"\0":
            die("not a raw 2352-byte/sector image. Use the .img/.bin, not a converted .iso.")
        if self.raw(16)[15] != 1:
            die("data track is not Mode 1; this tool does not handle it.")
        pvd = self.data(16)
        if pvd[1:6] != b"CD001":
            die("no ISO 9660 volume found at sector 16.")
        lba, size = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
        self.files = {}
        self._walk(lba, size, set())

    def raw(self, lba):
        self.f.seek(lba * SECTOR)
        s = self.f.read(SECTOR)
        if len(s) != SECTOR:
            die("image ends early at sector %d" % lba)
        return s

    def data(self, lba):
        return self.raw(lba)[HDR:HDR + DATA]

    def _walk(self, lba, size, seen):
        if lba in seen:
            return
        seen.add(lba)
        for s in range((size + DATA - 1) // DATA):
            d, p = self.data(lba + s), 0
            while p < DATA and d[p]:
                name = d[p + 33:p + 33 + d[p + 32]]
                flba, fsize = struct.unpack_from("<I", d, p + 2)[0], struct.unpack_from("<I", d, p + 10)[0]
                if d[p + 25] & 2:
                    if name not in (b"\0", b"\1"):
                        self._walk(flba, fsize, seen)
                else:
                    self.files.setdefault(name.decode("latin1").split(";")[0].upper(), (flba, fsize))
                p += d[p]

    def read(self, name):
        if name not in self.files:
            return None
        lba, size = self.files[name]
        return b"".join(self.data(lba + i) for i in range((size + DATA - 1) // DATA))[:size]


# ---------------------------------------------------------------- subtitles
def parse_lists(dat, base):
    """Return the list-of-lists of (record_offset, start, end, string_offset), or None."""
    lists, cur, off, first = [], [], 0, len(dat)
    while off + 8 <= first:
        start, end, ptr = struct.unpack_from(">hhI", dat, off)
        if start < 0:
            lists.append(cur)
            cur = []
        else:
            so = ptr - base
            if not 0 < so < len(dat):
                return None
            first = min(first, so)
            cur.append((off, start, end, so))
        off += 8
    return lists if lists and not cur else None


def text_strings(dat):
    """Offsets of the run of 2-byte-coded strings at the start of the file."""
    out, off = [], 0
    while off < len(dat):
        s = cstr(dat, off)
        if not s or len(s) % 2 or any(not 0x80 <= c <= 0x8F for c in s[::2]):
            break
        out.append(off)
        off += len(s) + 1
    return out, off


def find_table(dat, offs):
    """Japanese layout: records come after the strings. Locate them by looking for three
    records whose pointers are spaced like the first three strings."""
    if len(offs) < 3:
        return None
    u32 = lambda o: struct.unpack_from(">I", dat, o)[0]
    for t in range(4, len(dat) - 20, 2):
        base = u32(t)
        if u32(t + 8) - base != offs[1] or u32(t + 16) - base != offs[2]:
            continue
        lists, cur, off = [], [], t - 4
        while off + 2 <= len(dat):
            start = struct.unpack_from(">h", dat, off)[0]
            if start < 0:
                if cur:
                    lists.append(cur)
                cur = []
                off += 8
                continue
            if off + 8 > len(dat):
                break
            _, end, ptr = struct.unpack_from(">hhI", dat, off)
            if not (0 <= ptr - base < len(dat) and end >= start):
                break
            cur.append((off, start, end, ptr - base))
            off += 8
        if cur:
            lists.append(cur)
        return lists, base
    return None


def load_lists(dat):
    """Return (lists, base). base is None when only the strings could be read."""
    lists = parse_lists(dat, DEFAULT_BASE)
    if lists:
        return lists, DEFAULT_BASE
    offs, end = text_strings(dat)
    found = find_table(dat, offs)
    if found:
        return found
    if len(offs) < 3:
        die("MOVIE.DAT does not have the expected layout. First bytes: " + dat[:64].hex(" "))
    print("NOTE: timing records not found, so lines are listed in file order as movie STRINGS.")
    print("      Kanji may be drawn wrong after the first movie. %d strings, ending at 0x%X." % (len(offs), end))
    print("      Bytes there: " + dat[end:end + 64].hex(" "))
    return [[(0, 0, 0, o) for o in offs]], None


def codes_of(s):
    """Split a raw string into glyph codes; control bytes come back negative."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c >= 0x80 and i + 1 < len(s):
            out.append(((c << 8) | s[i + 1]) - 0x8000)
            i += 2
        else:
            out.append(c if c >= 0x10 else -c)
            i += 1
    return out


def cstr(dat, off):
    """String at off. A 2-byte code may contain a zero byte (81 00), so step code by code."""
    end = off
    while end < len(dat) and dat[end]:
        end += 2 if dat[end] >= 0x80 else 1
    return dat[off:end]


def to_text(codes):
    out = ""
    for c in codes:
        if c < 0:
            out += "\n" if c == -10 else "{%02X}" % -c
        elif c < len(SHARED):
            out += SHARED[c]
        else:
            out += "[%04X]" % (0x8000 + c)
    return out


def encode(text):
    out = b""
    for ch in text.upper():
        if ch not in CODE:
            die("character %r is not in the shared font (A-Z, 0-9, kana, ! ? , . - + / %% ( ) are)." % ch)
        out += struct.pack(">H", 0x8000 + CODE[ch])     # the disc uses 2-byte codes throughout
    return out


def shared_font(disc):
    prg = disc.read("1ST_READ.PRG")
    if prg is None:                      # boot file can have another name
        prg = b"".join(disc.read(n) for n in disc.files if n.endswith((".PRG", ".BIN")) and disc.files[n][1] < 1 << 20)
    i = prg.find(bytes.fromhex("01000005") + bytes(12))
    return prg[i + 16:i + 16 + 256 * 32] if i >= 0 else None


def png(codes, shared, fnt):
    local, first = None, 0x100
    if fnt:
        local = fnt[16:]
        if struct.unpack_from(">H", fnt, 2)[0] != 4:
            first = 0
    w = max(1, len(codes)) * 16
    rows = [bytearray(w) for _ in range(16)]
    for n, c in enumerate(codes):
        if c < 0:
            continue
        src, idx = (shared, c) if c < 0x80 or c < first else (local, c - first)
        g = src[idx * 32:idx * 32 + 32] if src else b""
        for y in range(16):
            bits = struct.unpack_from(">H", g, y * 2)[0] if len(g) == 32 else (0xFFFF if y in (0, 15) else 0x8001)
            for x in range(16):
                rows[y][n * 16 + x] = 255 if bits >> (15 - x) & 1 else 0

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, 16, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(r) for r in rows))) + chunk(b"IEND", b""))


def open_disc(path):
    disc = Disc(path)
    dat = disc.read("MOVIE.DAT")
    if dat is None:
        die("MOVIE.DAT not found. Files on disc: " + " ".join(sorted(disc.files)[:60]))
    lists, base = load_lists(dat)
    strings = [cstr(dat, r[3]) for l in lists for r in l]
    ascii_n = sum(bool(s) and all(0x0A <= c < 0x80 for c in s) and any(97 <= c <= 122 for c in s) for s in strings)
    if ascii_n > len(strings) / 2:
        die("the subtitles on this disc are plain ASCII (first: %r).\n"
            "This looks like a Western release, not the Japanese one." % strings[0].decode("latin1"))
    if base is None:
        return disc, dat, lists, base, ["STRINGS"]
    if len(lists) != len(MOVIES):
        print("WARNING: found %d movie lists, expected %d; movie names may be shifted." % (len(lists), len(MOVIES)))
    names = [MOVIES[i] if i < len(MOVIES) else "LIST%d" % i for i in range(len(lists))]
    return disc, dat, lists, base, names


def cmd_dump(a):
    disc, dat, lists, base, names = open_disc(a.image)
    shared = shared_font(disc)
    if shared is None:
        print("WARNING: shared font not found; its glyphs are drawn as empty boxes.")
    out = ["<!doctype html><meta charset=utf-8><title>Movie subtitles</title><style>"
           "body{background:#111;color:#ccc;font:14px sans-serif;margin:24px}td{padding:4px 12px 4px 0;vertical-align:middle}"
           "img{height:32px;image-rendering:pixelated;display:block}h2{color:#fff;margin:28px 0 6px}</style>"
           "<p>Use the movie name and line number with: patch --movie NAME --line N. "
           "Bracketed codes are kanji from the movie's own font.</p>"]
    total = 0
    for name, recs in zip(names, lists):
        fnt = disc.read((name if base is not None else "EVT000_1") + ".FNT")
        out.append("<h2>%s</h2>%s<table>" % (name, "" if fnt else "<p>(%s.FNT is not on this disc)</p>" % name))
        for n, (_, start, end, so) in enumerate(recs):
            s = cstr(dat, so)
            codes = codes_of(s)
            out.append("<tr><td>%d<td>frames %d-%d<td>%d bytes<td><img src='data:image/png;base64,%s'><td>%s" % (
                n, start, end, len(s), base64.b64encode(png(codes, shared, fnt)).decode(), html.escape(to_text(codes))))
            total += 1
            if a.find and a.find in to_text(codes):
                print("MATCH  --movie %s --line %d  (%d bytes)  %s" % (name, n, len(s), to_text(codes)))
        out.append("</table>")
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("MOVIE.DAT: %d bytes at sector %d, base %s" % (
        len(dat), disc.files["MOVIE.DAT"][0], "unknown" if base is None else "0x%08X" % base))
    print("Wrote %s (%d subtitles in %d movies)" % (a.out, total, len(lists)))


def cmd_patch(a):
    disc, dat, lists, base, names = open_disc(a.image)
    if a.movie.upper() not in names:
        die("unknown movie %s. Known: %s" % (a.movie, " ".join(names)))
    recs = lists[names.index(a.movie.upper())]
    if not 0 <= a.line < len(recs):
        die("%s has lines 0-%d" % (a.movie, len(recs) - 1))
    if os.path.exists(a.out):
        die("%s already exists; delete it or use --out." % a.out)
    so = recs[a.line][3]
    old, new = cstr(dat, so), encode(a.text)
    if not new:
        die("the new text is empty.")
    if len(new) > len(old):
        die("new text needs %d bytes but this line only has %d. Each character costs 2 bytes, so %d fit."
            % (len(new), len(old), len(old) // 2))
    if len(a.text) > MAX_GLYPHS:
        die("more than %d characters will not fit on screen." % MAX_GLYPHS)
    users = sum(r[3] == so for l in lists for r in l)
    if users > 1:
        print("NOTE: %d subtitles share this string; all of them will change." % users)
    print("Old: %s\nNew: %s" % (to_text(codes_of(old)), to_text(codes_of(new))))

    payload = new.ljust(len(old), b"\0")
    lba = disc.files["MOVIE.DAT"][0]
    sectors = {}
    for i, byte in enumerate(payload):
        n, p = divmod(so + i, DATA)
        if n not in sectors:
            orig = disc.raw(lba + n)
            sec = bytearray(orig)
            seal(sec)
            if bytes(sec) != orig:
                print("WARNING: sector %d had non-standard error correction before patching." % (lba + n))
            sectors[n] = sec
        sectors[n][HDR + p] = byte
    shutil.copyfile(a.image, a.out)
    with open(a.out, "r+b") as f:
        for n, sec in sectors.items():
            seal(sec)
            f.seek((lba + n) * SECTOR)
            f.write(sec)
    if cstr(Disc(a.out).read("MOVIE.DAT"), so) != new:
        die("read-back check failed.")
    print("Wrote %s (%d sector(s) changed)" % (a.out, len(sectors)))

    cue = os.path.splitext(a.image)[0] + ".cue"
    if os.path.exists(cue):
        with open(cue, encoding="latin1") as f:
            text = f.read()
        if len(re.findall(r"^\s*FILE\s", text, re.M | re.I)) == 1:
            line = 'FILE "%s" BINARY' % os.path.basename(a.out)
            text = re.sub(r"^\s*FILE\s.*$", lambda m: line, text, flags=re.M | re.I)
            newcue = os.path.splitext(a.out)[0] + ".cue"
            with open(newcue, "w", encoding="latin1") as f:
                f.write(text)
            print("Wrote %s - load this one in the emulator" % newcue)
        else:
            print("NOTE: the .cue lists several files; copy it and change the first FILE line by hand.")


def main():
    p = argparse.ArgumentParser(description="List and patch Azel: Panzer Dragoon RPG movie subtitles")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("image")
    d.add_argument("--find", help="print lines containing this kana text")
    d.add_argument("--out", default="subtitles.html")
    d.set_defaults(fn=cmd_dump)
    t = sub.add_parser("patch")
    t.add_argument("image")
    t.add_argument("--movie", required=True)
    t.add_argument("--line", type=int, required=True)
    t.add_argument("--text", required=True)
    t.add_argument("--out", default="patched.img")
    t.set_defaults(fn=cmd_patch)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
