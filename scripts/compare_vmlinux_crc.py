#!/usr/bin/env python3
"""Compare a vmlinux CRC list against module __versions sections.

Usage:
    compare_vmlinux_crc.py <vmlinux-crc.txt> <modules-root>

vmlinux-crc.txt comes from scripts/extract_vmlinux_crc.py.
modules-root is a directory tree containing .ko files pulled from the device
(/vendor_dlkm/lib/modules and /system_dlkm/lib/modules).
"""

from __future__ import annotations

import os
import struct
import sys


def read_versions(path: str) -> list[tuple[str, int]]:
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return []

    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", data, 0x3A)[0]
    e_shnum = struct.unpack_from("<H", data, 0x3C)[0]
    e_shstrndx = struct.unpack_from("<H", data, 0x3E)[0]
    if not e_shoff or not e_shnum:
        return []

    base = e_shoff + e_shstrndx * e_shentsize
    shstr_off = struct.unpack_from("<Q", data, base + 0x18)[0]
    shstr_size = struct.unpack_from("<Q", data, base + 0x20)[0]
    shstr = data[shstr_off:shstr_off + shstr_size]

    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        name_off = struct.unpack_from("<I", data, off)[0]
        end = shstr.find(b"\0", name_off)
        name = shstr[name_off:end].decode("latin1") if end >= 0 else ""
        if name != "__versions":
            continue

        sh_offset = struct.unpack_from("<Q", data, off + 0x18)[0]
        sh_size = struct.unpack_from("<Q", data, off + 0x20)[0]
        out: list[tuple[str, int]] = []
        record = 64  # unsigned long crc + char name[56] on 64-bit
        for pos in range(sh_offset, sh_offset + sh_size - record + 1, record):
            crc = struct.unpack_from("<Q", data, pos)[0]
            sym = data[pos + 8:pos + 64].split(b"\0", 1)[0].decode("latin1")
            if sym:
                out.append((sym, crc))
        return out

    return []


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit(f"usage: {sys.argv[0]} <vmlinux-crc.txt> <modules-root>")

    crc: dict[str, int] = {}
    with open(sys.argv[1], encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            try:
                crc[parts[0]] = int(parts[1], 16)
            except ValueError:
                pass

    modules: list[tuple[str, list[tuple[str, int]]]] = []
    for dirpath, _, filenames in os.walk(sys.argv[2]):
        for name in filenames:
            if name.endswith(".ko"):
                path = os.path.join(dirpath, name)
                try:
                    versions = read_versions(path)
                except Exception:
                    versions = []
                modules.append((path, versions))

    bad_modules = []
    total_bad = total_checked = missing = 0
    for path, versions in modules:
        bad = []
        for sym, expected in versions:
            if sym not in crc:
                missing += 1
                continue
            total_checked += 1
            if crc[sym] != expected:
                bad.append((sym, expected, crc[sym]))
        if bad:
            total_bad += len(bad)
            bad_modules.append((path, bad))

    print(f"vmlinux CRCs: {len(crc)}")
    print(f"modules: {len(modules)} checked: {total_checked} not_in_vmlinux: {missing}")
    print(f"modules_with_mismatch: {len(bad_modules)} total_mismatch_entries: {total_bad}")

    for path, bad in sorted(bad_modules, key=lambda item: -len(item[1]))[:25]:
        print(f"  {os.path.basename(path)}: {len(bad)}")
        for sym, expected, got in bad[:4]:
            print(f"      {sym}: module=0x{expected:08x} kernel=0x{got:08x}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
