#!/usr/bin/env python3
"""Extract exported symbol CRCs from an unstripped vmlinux.

With CONFIG_MODVERSIONS=y, genksyms emits __crc_<symbol> symbols that point
into the __kcrctab* sections.  This script reads them and prints:

    <symbol>\t0x<crc32>

That is the same CRC a module's __versions entry must match.
"""

from __future__ import annotations

import struct
import sys

SHN_UNDEF = 0
SHN_ABS = 0xFFF1


def main(path: str) -> int:
    with open(path, "rb") as handle:
        data = handle.read()

    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise SystemExit("vmlinux is not ELF64 little-endian")

    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", data, 0x3A)[0]
    e_shnum = struct.unpack_from("<H", data, 0x3C)[0]
    e_shstrndx = struct.unpack_from("<H", data, 0x3E)[0]
    if not e_shoff or not e_shnum:
        raise SystemExit("no section headers")

    def section(index: int):
        off = e_shoff + index * e_shentsize
        return {
            "name_off": struct.unpack_from("<I", data, off)[0],
            "type": struct.unpack_from("<I", data, off + 4)[0],
            "flags": struct.unpack_from("<Q", data, off + 8)[0],
            "addr": struct.unpack_from("<Q", data, off + 0x10)[0],
            "offset": struct.unpack_from("<Q", data, off + 0x18)[0],
            "size": struct.unpack_from("<Q", data, off + 0x20)[0],
            "link": struct.unpack_from("<I", data, off + 0x28)[0],
            "entsize": struct.unpack_from("<Q", data, off + 0x38)[0],
        }

    sections = [section(i) for i in range(e_shnum)]

    def read_cstr(sec, offset: int) -> str:
        start = sec["offset"] + offset
        end = data.find(b"\0", start)
        if end < 0:
            return ""
        return data[start:end].decode("latin1")

    shstr = sections[e_shstrndx]
    for sec in sections:
        sec["name"] = read_cstr(shstr, sec["name_off"])

    symtab = next((s for s in sections if s["name"] == ".symtab"), None)
    if symtab is None:
        raise SystemExit("no .symtab section")

    strtab = sections[symtab["link"]]
    entsize = symtab["entsize"] or 24
    count = symtab["size"] // entsize
    found = {}
    candidates = 0
    for i in range(count):
        off = symtab["offset"] + i * entsize
        st_name = struct.unpack_from("<I", data, off)[0]
        st_info = data[off + 4]
        st_shndx = struct.unpack_from("<H", data, off + 6)[0]
        st_value = struct.unpack_from("<Q", data, off + 8)[0]
        if st_shndx == SHN_UNDEF:
            continue
        name = read_cstr(strtab, st_name)
        if name.startswith("__crc_"):
            candidates += 1
        if not name.startswith("__crc_") or len(name) <= 6:
            continue
        target = name[6:]
        if st_shndx == SHN_ABS:
            # genksyms emits __crc_<sym> as an absolute symbol holding the CRC
            crc = st_value & 0xFFFFFFFF
        else:
            sec = sections[st_shndx]
            file_off = sec["offset"] + (st_value - sec["addr"])
            if file_off + 4 > len(data):
                continue
            crc = struct.unpack_from("<I", data, file_off)[0]
        found[target] = crc

    for name in sorted(found):
        print(f"{name}\t0x{found[name]:08x}")
    print(
        f"extracted {len(found)} exported symbol CRCs (candidates {candidates})",
        file=sys.stderr,
    )
    return 0 if found else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} <vmlinux>")
    sys.exit(main(sys.argv[1]))
