#!/usr/bin/env python3
"""Portable one-command flasher for verified Pure GKI 6.18 rootless image bundles."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_IMAGES_DIR = SCRIPT_DIR if (SCRIPT_DIR / "SHA256SUMS").is_file() else SCRIPT_DIR / "out-6.18/images"
FORBIDDEN_SUBSTRINGS = ("userdata", "persist", "misc", "metadata", "modem", "fsg", "fsc", "frp")

PHYSICAL_IMAGES = (
    ("boot", "boot.img"),
    ("dtbo", "dtbo.img"),
    ("init_boot", "init_boot.img"),
    ("recovery", "recovery.img"),
    ("vendor_boot", "vendor_boot.img"),
    ("vbmeta_system", "vbmeta_system.img"),
    ("vbmeta", "vbmeta.img"),
)
LOGICAL_IMAGES = (
    ("system_dlkm", "system_dlkm.img"),
    ("vendor_dlkm", "vendor_dlkm.img"),
    ("vbmeta_system", "vbmeta_system.img"),
    ("vbmeta", "vbmeta.img"),
)


def find_tool(name: str, images_dir: Path) -> str:
    hit = shutil.which(name)
    if hit:
        return hit
    exe = f"{name}.exe" if os.name == "nt" else name
    for rel in (
        images_dir / "platform-tools" / exe,
        SCRIPT_DIR / "platform-tools" / exe,
    ):
        if rel.is_file():
            return str(rel)
    return name


def serial_args(serial: str | None) -> list[str]:
    return ["-s", serial] if serial else []


def fb_cmd(fb_bin: str, serial: str | None, *args: str, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [fb_bin, "--disable-super-optimization", *serial_args(serial), *args],
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def fb_getvar(fb_bin: str, serial: str | None, var: str) -> str:
    try:
        p = fb_cmd(fb_bin, serial, "getvar", var, timeout=10)
    except subprocess.TimeoutExpired:
        return ""
    for line in (p.stdout + "\n" + p.stderr).splitlines():
        line = line.replace("(bootloader) ", "").strip()
        if line.startswith(f"{var}:"):
            return line.split(":", 1)[1].strip()
    return ""


def has_fastboot(fb_bin: str, serial: str | None) -> bool:
    p = subprocess.run([fb_bin, "devices"], text=True, capture_output=True)
    lines = [ln.strip() for ln in p.stdout.splitlines() if ln.strip()]
    if not lines:
        return False
    if serial:
        return any(ln.split()[0] == serial for ln in lines)
    return True


def wait_fb_mode(fb_bin: str, serial: str | None, want_userspace: str, timeout_s: int = 90) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        if has_fastboot(fb_bin, serial):
            time.sleep(1.0)
            u = fb_getvar(fb_bin, serial, "is-userspace")
            if u == want_userspace or (want_userspace == "no" and u == "" and has_fastboot(fb_bin, serial)):
                return
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for fastboot is-userspace={want_userspace}")


def flash_part(fb_bin: str, serial: str | None, part: str, img: Path) -> None:
    for bad in FORBIDDEN_SUBSTRINGS:
        assert bad not in part, f"Refusing protected partition: {part}"
    print(f"[FLASH] {part} <- {img.name}...", flush=True)
    try:
        p = fb_cmd(fb_bin, serial, "flash", part, str(img), timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"Timed out flashing {part} after 180s. On Xiaomi ABL bootloader over Linux xHCI, "
            "USB endpoints can wedge before writing: replug the USB cable (prefer a USB 2.0 / native SoC port) "
            "or use default fastbootd-first mode without --abl-physical."
        ) from exc
    out = p.stdout + "\n" + p.stderr
    if p.returncode != 0 or not any(f"Writing '{part}'" in ln and "OKAY" in ln for ln in out.splitlines()):
        raise RuntimeError(f"Failed flashing {part}:\n{out}")


def verify_sha256sums(manifest_path: Path) -> None:
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing SHA256SUMS manifest: {manifest_path}")
    lines = [ln.strip() for ln in manifest_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    if not lines:
        raise RuntimeError(f"Empty checksum manifest: {manifest_path}")
    for line in lines:
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise RuntimeError(f"Malformed SHA256SUMS entry: {line!r}")
        expected_hex, rel_name = parts[0].lower(), parts[1].lstrip("*").strip()
        target = manifest_path.parent / rel_name
        if not target.is_file():
            raise FileNotFoundError(f"Missing image referenced in SHA256SUMS: {target}")
        h = hashlib.sha256()
        with target.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        actual_hex = h.hexdigest().lower()
        if actual_hex != expected_hex:
            raise RuntimeError(f"SHA-256 mismatch for {rel_name}: expected {expected_hex}, got {actual_hex}")
        print(f"  {rel_name}: OK", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images-dir", type=Path, default=DEFAULT_IMAGES_DIR, help="Directory containing SHA256SUMS and the 9 assembled .img files")
    parser.add_argument("-s", "--serial", default=os.environ.get("ANDROID_SERIAL"), help="Target device serial (defaults to ANDROID_SERIAL or single connected device)")
    parser.add_argument("--slot", choices=["a", "b"], default=None, help="Require specific active slot ('a' or 'b'); defaults to current active slot")
    parser.add_argument("--abl-physical", action="store_true", help="Flash physical partitions in ABL bootloader before entering fastbootd (legacy two-phase mode; default flashes all partitions in fastbootd to avoid Xiaomi ABL Linux xHCI USB hangs)")
    parser.add_argument("--verify-only", action="store_true", help="Verify image SHA-256 digests without touching any connected device")
    args = parser.parse_args()

    images_dir = args.images_dir.resolve()
    print(f"[1/4] Verifying image SHA256SUMS in {images_dir}...", flush=True)
    verify_sha256sums(images_dir / "SHA256SUMS")
    if args.verify_only:
        return 0

    adb_bin = find_tool("adb", images_dir)
    fb_bin = find_tool("fastboot", images_dir)

    subprocess.run([adb_bin, "start-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    adb_up = subprocess.run([adb_bin, *serial_args(args.serial), "get-state"], capture_output=True, text=True).returncode == 0

    if not args.abl_physical:
        if adb_up:
            print("[2/4] Rebooting device via ADB -> fastbootd (Linux USB gadget)...", flush=True)
            subprocess.run([adb_bin, *serial_args(args.serial), "reboot", "fastboot"], check=True)
            time.sleep(4.5)
        elif has_fastboot(fb_bin, args.serial) and fb_getvar(fb_bin, args.serial, "is-userspace") != "yes":
            print("[2/4] Rebooting ABL bootloader -> fastbootd...", flush=True)
            p_rf = fb_cmd(fb_bin, args.serial, "reboot", "fastboot", timeout=60)
            if p_rf.returncode != 0:
                raise RuntimeError(f"Failed rebooting to fastbootd:\n{p_rf.stdout}\n{p_rf.stderr}")
            time.sleep(3.0)

        wait_fb_mode(fb_bin, args.serial, "yes", timeout_s=90)
        slot = fb_getvar(fb_bin, args.serial, "current-slot").lstrip("_")
        if slot not in ("a", "b"):
            raise RuntimeError(f"Could not determine active slot (got {slot!r})")
        if args.slot and slot != args.slot:
            raise RuntimeError(f"Expected active slot _{args.slot}, got _{slot}")

        fb_cmd(fb_bin, args.serial, "set_active", slot, timeout=30)
        print(f"[3/4] Flashing physical + logical partitions in fastbootd to active slot _{slot}...", flush=True)
        for base_part, fname in PHYSICAL_IMAGES:
            if base_part in ("vbmeta_system", "vbmeta"):
                continue
            flash_part(fb_bin, args.serial, f"{base_part}_{slot}", images_dir / fname)
        for base_part, fname in LOGICAL_IMAGES:
            flash_part(fb_bin, args.serial, f"{base_part}_{slot}", images_dir / fname)
        print("[4/4] All partitions flashed cleanly via fastbootd.", flush=True)
    else:
        if adb_up:
            print("[2/4] Rebooting device via ADB -> bootloader...", flush=True)
            subprocess.run([adb_bin, *serial_args(args.serial), "reboot", "bootloader"], check=True)
            time.sleep(4.5)
        elif has_fastboot(fb_bin, args.serial) and fb_getvar(fb_bin, args.serial, "is-userspace") == "yes":
            print("[2/4] Rebooting fastbootd -> bootloader...", flush=True)
            fb_cmd(fb_bin, args.serial, "reboot", "bootloader", timeout=30)
            time.sleep(4.5)

        wait_fb_mode(fb_bin, args.serial, "no", timeout_s=60)
        slot = fb_getvar(fb_bin, args.serial, "current-slot").lstrip("_")
        if slot not in ("a", "b"):
            raise RuntimeError(f"Could not determine active slot (got {slot!r})")
        if args.slot and slot != args.slot:
            raise RuntimeError(f"Expected active slot _{args.slot}, got _{slot}")

        fb_cmd(fb_bin, args.serial, "set_active", slot, timeout=30)
        print(f"[3/4] Flashing physical partitions to active slot _{slot}...", flush=True)
        for base_part, fname in PHYSICAL_IMAGES:
            flash_part(fb_bin, args.serial, f"{base_part}_{slot}", images_dir / fname)

        print(f"[4/4] Entering fastbootd for logical DLKM partitions on slot _{slot}...", flush=True)
        p_rf = fb_cmd(fb_bin, args.serial, "reboot", "fastboot", timeout=90)
        if p_rf.returncode != 0:
            raise RuntimeError(f"Failed rebooting to fastbootd:\n{p_rf.stdout}\n{p_rf.stderr}")
        time.sleep(2.0)
        wait_fb_mode(fb_bin, args.serial, "yes", timeout_s=90)
        for base_part, fname in LOGICAL_IMAGES:
            flash_part(fb_bin, args.serial, f"{base_part}_{slot}", images_dir / fname)

    print("[DONE] Rebooting to Pure GKI 6.18 rootless system...", flush=True)
    p_rb = fb_cmd(fb_bin, args.serial, "reboot", timeout=30)
    if p_rb.returncode != 0:
        raise RuntimeError(f"Failed rebooting system:\n{p_rb.stdout}\n{p_rb.stderr}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
