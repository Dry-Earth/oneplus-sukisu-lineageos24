#!/usr/bin/env python3
"""Emit shell assignments for every `enable_*` workflow input.

The scheduled full build uses this instead of a hand-maintained list:

    eval "$(python3 scripts/full_profile.py .github/workflows/build.yml)"

Every new boolean input named `enable_<feature>` is automatically included in
the full profile. Inputs are expected to follow the existing convention:

    enable_nftables:
      type: boolean
      default: false
"""

from __future__ import annotations

import pathlib
import re
import sys

INPUT_RE = re.compile(r"^      (enable_[a-z0-9_]+):\s*$", re.M)
DISPATCH_RE = re.compile(r"^  workflow_dispatch:\n(.*?)(?=^  [a-z]|\Z)", re.M | re.S)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: full_profile.py <build-workflow.yml>", file=sys.stderr)
        return 2

    path = pathlib.Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    match = DISPATCH_RE.search(text)
    if not match:
        print("workflow_dispatch inputs block not found", file=sys.stderr)
        return 1

    keys = INPUT_RE.findall(match.group(1))
    if not keys:
        print("no enable_* inputs found", file=sys.stderr)
        return 1

    seen = set()
    for key in keys:
        if key in seen:
            continue
        seen.add(key)
        print(f"ENABLE_{key[len('enable_'):].upper()}=true")

    print(
        f"full profile: {len(seen)} enable_* switches -> true",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
