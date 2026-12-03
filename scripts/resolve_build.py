#!/usr/bin/env python3
"""Resolve a LineageOS hummer build and the exact kernel/modules/devicetrees commits.

Resolution order:
  1. --manifest-url (or MANIFEST_URL env): use that build-manifest.xml
  2. --build-date (or BUILD_DATE env): https://mirrorbits.lineageos.org/full/hummer/YYYYMMDD/
  3. otherwise: the latest LineageOS 24.0 nightly from the public download API

The script writes GitHub Actions outputs (KEY=VALUE) to $GITHUB_OUTPUT.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

DEVICE = "hummer"
LOS_VERSION = "24.0"
MIRROR = "https://mirrorbits.lineageos.org/full"
USTC_MIRROR = "https://mirrors.ustc.edu.cn/lineageos/full"
API = "https://download.lineageos.org/api/v2/devices/{device}/builds"
KERNEL_PROJECT = "LineageOS/android_kernel_oneplus_sm8750"
USER_AGENT = "hummer-sukisu-ci/1.0"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last: Exception | None = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 - retry any transport error
            last = exc
    raise SystemExit(f"cannot download {url}: {last}")


def fetch_manifest(url: str) -> bytes:
    """mirrorbits occasionally 403s runners; fall back to the USTC mirror."""
    urls = [url]
    if "mirrorbits.lineageos.org" in url:
        urls.append(url.replace("https://mirrorbits.lineageos.org", USTC_MIRROR))
    errors = []
    for candidate in urls:
        try:
            return fetch(candidate)
        except SystemExit as exc:
            errors.append(str(exc))
    raise SystemExit("cannot download manifest:\n" + "\n".join(errors))


def api_builds(device: str) -> list[dict]:
    data = json.loads(fetch(API.format(device=device)))
    if not isinstance(data, list):
        raise SystemExit("unexpected LineageOS API response")
    return data


def latest_build(device: str, version: str) -> tuple[dict, dict[str, dict]]:
    builds = [b for b in api_builds(device) if str(b.get("version")) == version]
    builds.sort(key=lambda b: str(b.get("date", "")), reverse=True)
    for build in builds:
        files = {f.get("filename"): f for f in build.get("files", [])}
        if "build-manifest.xml" in files and "boot.img" in files:
            return build, files
    raise SystemExit(f"no LineageOS {version} build with manifest+boot found for {device}")


def normalize_date(value: object) -> str:
    return str(value or "").replace("-", "")


def boot_sha_from_api(device: str, date: str) -> str:
    try:
        for build in api_builds(device):
            if normalize_date(build.get("date")) != date:
                continue
            for f in build.get("files", []):
                if f.get("filename") == "boot.img":
                    return str(f.get("sha256") or "")
    except Exception:
        pass
    return ""


def parse_manifest(data: bytes) -> tuple[str, str, str]:
    root = ET.fromstring(data)
    revisions: dict[str, str] = {}
    for project in root.findall("project"):
        name = project.get("name") or ""
        if name == KERNEL_PROJECT or name.startswith(KERNEL_PROJECT + "-"):
            revisions[name[len(KERNEL_PROJECT) :]] = project.get("revision") or ""

    required = {"": "kernel", "-modules": "modules", "-devicetrees": "devicetrees"}
    values = []
    for suffix, label in required.items():
        rev = revisions.get(suffix, "")
        if not re.fullmatch(r"[0-9a-f]{40}", rev):
            raise SystemExit(f"manifest has no valid {label} revision for {KERNEL_PROJECT}{suffix}")
        values.append(rev)
    return values[0], values[1], values[2]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest-url", default=os.environ.get("MANIFEST_URL", ""))
    parser.add_argument("--boot-img-url", default=os.environ.get("BOOT_IMG_URL", ""))
    parser.add_argument("--build-date", default=os.environ.get("BUILD_DATE", ""))
    parser.add_argument("--device", default=os.environ.get("DEVICE", DEVICE))
    parser.add_argument("--version", default=os.environ.get("LOS_VERSION", LOS_VERSION))
    parser.add_argument("--susfs", default=os.environ.get("ENABLE_SUSFS", "true"))
    parser.add_argument("--droidspaces", default=os.environ.get("ENABLE_DROIDSPACES", "false"))
    parser.add_argument("--cgroup-limits", default=os.environ.get("ENABLE_CGROUP_LIMITS", "false"))
    parser.add_argument("--ntsync", default=os.environ.get("ENABLE_NTSYNC", "true"))
    parser.add_argument("--extras", default=os.environ.get("ENABLE_EXTRAS", "true"))
    parser.add_argument("--usb-serial", default=os.environ.get("ENABLE_USB_SERIAL", "false"))
    parser.add_argument("--bbr-default", default=os.environ.get("ENABLE_BBR_DEFAULT", "false"))
    parser.add_argument("--nftables", default=os.environ.get("ENABLE_NFTABLES", "false"))
    parser.add_argument("--nomount", default=os.environ.get("ENABLE_NOMOUNT", "true"))
    parser.add_argument("--tag-suffix", default=os.environ.get("TAG_SUFFIX", ""))
    parser.add_argument("--out", default=os.environ.get("GITHUB_OUTPUT", ""))
    args = parser.parse_args()

    device = args.device
    version = args.version
    boot_sha = ""
    susfs = str(args.susfs).strip().lower() in ("1", "true", "yes", "on")
    droidspaces = str(args.droidspaces).strip().lower() in ("1", "true", "yes", "on")
    cgroup_limits = str(args.cgroup_limits).strip().lower() in ("1", "true", "yes", "on")
    ntsync = str(args.ntsync).strip().lower() in ("1", "true", "yes", "on")
    extras = str(args.extras).strip().lower() in ("1", "true", "yes", "on")
    usb_serial = str(args.usb_serial).strip().lower() in ("1", "true", "yes", "on")
    bbr_default = str(args.bbr_default).strip().lower() in ("1", "true", "yes", "on")
    nftables = str(args.nftables).strip().lower() in ("1", "true", "yes", "on")
    nomount = str(args.nomount).strip().lower() in ("1", "true", "yes", "on")
    variant = "sukisu-susfs" if susfs else "sukisu"

    if args.boot_img_url:
        # 手动给官方 boot.img 链接：优先用它，并尽量反推出日期 / manifest
        boot_url = args.boot_img_url.strip()
        url_match = re.search(r"/full/([^/]+)/(\d{8})/", boot_url)
        if args.manifest_url:
            manifest_url = args.manifest_url
            match = re.search(r"/full/([^/]+)/(\d{8})/build-manifest\.xml", manifest_url)
            if match:
                device, date = match.group(1), match.group(2)
            elif url_match:
                device, date = url_match.group(1), url_match.group(2)
            else:
                date = args.build_date
        elif url_match:
            device, date = url_match.group(1), url_match.group(2)
            manifest_url = re.sub(r"boot\.img.*$", "build-manifest.xml", boot_url)
        elif args.build_date:
            date = args.build_date
            manifest_url = f"{MIRROR}/{device}/{date}/build-manifest.xml"
        else:
            raise SystemExit(
                "boot_img_url is not a standard LineageOS URL; "
                "also pass build_date or manifest_url"
            )
        if not re.fullmatch(r"\d{8}", date or ""):
            raise SystemExit("cannot derive build date from boot_img_url; pass build_date too")
        boot_sha = boot_sha_from_api(device, date)
    elif args.manifest_url:
        match = re.search(r"/full/([^/]+)/(\d{8})/build-manifest\.xml", args.manifest_url)
        if not match:
            raise SystemExit(
                "manifest URL must look like "
                "https://mirrorbits.lineageos.org/full/hummer/YYYYMMDD/build-manifest.xml"
            )
        device, date = match.group(1), match.group(2)
        manifest_url = args.manifest_url
        boot_url = re.sub(r"build-manifest\.xml.*$", "boot.img", manifest_url)
        boot_sha = boot_sha_from_api(device, date)
    elif args.build_date:
        if not re.fullmatch(r"\d{8}", args.build_date):
            raise SystemExit("build date must be YYYYMMDD")
        date = args.build_date
        manifest_url = f"{MIRROR}/{device}/{date}/build-manifest.xml"
        boot_url = f"{MIRROR}/{device}/{date}/boot.img"
        boot_sha = boot_sha_from_api(device, date)
    else:
        build, files = latest_build(device, version)
        date = normalize_date(build["date"])
        manifest_url = str(files["build-manifest.xml"]["url"])
        boot_url = str(files["boot.img"]["url"])
        boot_sha = str(files["boot.img"].get("sha256") or "")

    manifest = fetch_manifest(manifest_url)
    kernel_sha, modules_sha, devicetrees_sha = parse_manifest(manifest)
    manifest_text = manifest.decode("utf-8", "replace") if isinstance(manifest, bytes) else manifest

    # Follow the toolchain pinned by the official ROM manifest.  The clang
    # archive version itself is resolved later from the official boot.img
    # kernel banner ("based on rXXXXXX").
    clang_sha = os.environ.get("CLANG_SHA", "")
    clang_match = re.search(
        r'<project\s+name="platform/prebuilts/clang/host/linux-x86"[^>]*revision="([0-9a-f]{40})"',
        manifest_text,
    )
    if clang_match:
        clang_sha = clang_match.group(1)

    suffix = args.tag_suffix.strip()
    if suffix and not re.fullmatch(r"[-A-Za-z0-9._]+", suffix):
        raise SystemExit("tag suffix may only contain letters, digits, '-', '_' and '.'")
    tag = f"lineage-{version}-{date}-{device}-{variant}{suffix}"
    values = {
        "device": device,
        "date": date,
        "variant": variant,
        "tag": tag,
        "susfs": "true" if susfs else "false",
        "droidspaces": "true" if droidspaces else "false",
        "cgroup_limits": "true" if cgroup_limits else "false",
        "ntsync": "true" if ntsync else "false",
        "extras": "true" if extras else "false",
        "usb_serial": "true" if usb_serial else "false",
        "bbr_default": "true" if bbr_default else "false",
        "nftables": "true" if nftables else "false",
        "nomount": "true" if nomount else "false",
        "tag_suffix": suffix,
        "clang_sha": clang_sha,
        "manifest_url": manifest_url,
        "boot_url": boot_url,
        "boot_sha256": boot_sha,
        "kernel_sha": kernel_sha,
        "modules_sha": modules_sha,
        "devicetrees_sha": devicetrees_sha,
    }

    lines = [f"{key}={value}" for key, value in values.items()]
    print("\n".join(lines))
    if args.out:
        with open(args.out, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
