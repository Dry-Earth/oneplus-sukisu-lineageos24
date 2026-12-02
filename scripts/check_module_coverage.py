#!/usr/bin/env python3
"""Check device-tree module load lists against our device module snapshot.

Inputs:
  --device    config/device-modules.txt        # 593 modules seen on the device
  --baseline  config/device-tree-modules.txt   # 439 modules from the pinned device tree
  --vendor    modules.load                     # fetched from the device tree
  --system    modules.load.system_dlkm         # fetched from the device tree

Fails when the device tree adds/removes a module (baseline drift) or expects a
module that is not present in our snapshot.  Modules present on the device but
not in the load list are reported, not fatal (they are optional/permanent).
"""

from __future__ import annotations

import argparse
import sys


def read_list(path: str) -> list[str]:
    items: list[str] = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.split("#", 1)[0].strip()
            if line:
                items.append(line)
    return sorted(set(items))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--vendor", required=True)
    parser.add_argument("--system", required=True)
    args = parser.parse_args()

    device = set(read_list(args.device))
    baseline = set(read_list(args.baseline))
    current = set(read_list(args.vendor)) | set(read_list(args.system))

    added = sorted(current - baseline)
    removed = sorted(baseline - current)
    missing = sorted(current - device)
    extra = sorted(device - current)

    print(f"device modules: {len(device)}")
    print(f"device-tree baseline: {len(baseline)}")
    print(f"device-tree current: {len(current)}")
    print(f"device-tree added: {len(added)}")
    for name in added[:20]:
        print("  +", name)
    print(f"device-tree removed: {len(removed)}")
    for name in removed[:20]:
        print("  -", name)
    print(f"expected by device tree but missing on device: {len(missing)}")
    for name in missing[:20]:
        print("  !", name)
    print(f"on device but not in device-tree load list: {len(extra)} (allowed)")
    for name in extra[:10]:
        print("  .", name)

    if added or removed or missing:
        print(
            "::error::module coverage changed; update config/device-tree-modules.txt "
            "and re-run the CRC test"
        )
        return 1
    print("module coverage OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
