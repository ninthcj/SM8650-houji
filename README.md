# SM8650-houji

**ROM-agnostic** pure **GKI 2.0** (`6.18`, `6.12`, & `6.1` LTS) rootless kernel bringup, purified out-of-tree DDK techpacks, single-pass Device Tree compiler & parity auditor, and 6-gate image verifier for **Snapdragon 8 Gen 3 (`SM8650` / `pineapple`, Xiaomi 14 `houji` / `houjiin`)**.

> **Decoupled from Userspace ROM:** This repository contains **zero ROM patches or AOSP manifests** and is consumable by **any** Android 17 ROM (YAAP, LineageOS, AOSP, etc.) via `--rom-dir` / `--target-files`. For the reference **YAAP 17** BYOF ROM adaptation, auditor, and installer, see **[`ninthcj/yaap-houji`](https://github.com/ninthcj/yaap-houji)**.

## Branches

| Branch | Kernel Baseline | Vendor Modules & DT | Status |
| :--- | :--- | :--- | :--- |
| **[`6.18`](../../tree/6.18)** *(Default)* | Pure **GKI 2.0 Linux `6.18.67`** (`android17-6.18-lts`, **`0` patches to `kernel/common`**, rootless) | **Full out-of-tree DDK sources** (`300` purified `.ko` + `49` `system_dlkm`, `sched-walt.ko`, `133`-file single-pass `6.18` DT/DTBO, 6-gate + QEMU `kCFI`) | Active mainline |
| **[`6.12`](../../tree/6.12)** | Pure **GKI 2.0 Linux `6.12.81`** (`android16-6.12`, **`0` patches to `kernel/common`**) | Full out-of-tree DDK sources (`322` purified `.ko` + `54` `system_dlkm`, single-pass `6.12` DT/DTBO, 5-gate + QEMU `kCFI`) | Verified stable |
| **[`6.1`](../../tree/6.1)** | `android14-6.1` LTS (`6.1.182`, single DRM CWB revert) | Prebuilt `OS3.0.307.0` stock vendor DLKM (`654` `.ko`, `73` Ring-0 modules blocklisted) | Maintained LTS |

> **Note:** Personal engineering repository shared **as-is** (native rolling Arch host builds, FOSS-first). **Never relock your bootloader** when running custom-signed builds on Xiaomi hardware.

## Highlights (`6.18` Pure GKI 2.0 Branch)

- **Zero Modifications to Upstream Google `kernel/common`**:
  - Runs strictly against unmodified Google GKI 2.0 `android17-6.18-lts` (verified on `3a182c7628ca`, `6.18.67-android17-6-g3a182c7628ca-4k`, `KMI_GENERATION=6`, `CLANG_VERSION=r596125`, `RUSTC_VERSION=1.91.1.p4`, full **`CONFIG_AUTOFDO_CLANG=y`** + **`CONFIG_ARM64_BTI_KERNEL=y`** + strict **`CONFIG_CFI=y`** + `FORTIFY_SOURCE` + `UBSAN_BOUNDS`).
  - Orthogonal SoC platform enablement, Linux `6.13..6.18` driver API migrations, `sched-walt` vendor-hook updates (**including `android_vh_rust_binder_{set,restore}_priority` VIP/low-latency inheritance for Android 17 `Rust Binder`**), **64KB SMMU Stage-1 Contiguous PTEs (`CONFIG_IOMMU_IO_PGTABLE_CONTIG_HINT=y`)**, **Best-Fit CMA (`CONFIG_CMA_BEST_FIT=y` + `mem-hooks.c` exact-fit fix)**, Kleaf `genrule` patching of `qcom-pm8008`, and the `qcom_arm_lpae_unmap_pages()` `iommu_iotlb_gather_add_range()` SMMU IOTLB invalidation fix live cleanly under `patches-soc-repo/`.
- **Purified Full Out-of-Tree Source Stack**:
  - **10 Multimedia & DSP Techpacks** (`techpacks-mm/src/`: `camera-kernel`, `display-drivers`, `dsp-kernel`, `eva-kernel`, `graphics-kernel`, `mm-drivers`, `mmrm-driver`, `mm-sys-kernel`, `synx-kernel`, `video-driver`).
  - **8 Connectivity, Audio & Security Techpacks** (`techpacks-conn/src/`: `audio-kernel` pruned to `houji`-only `WCD939x` + `WSA884x`/`WSA883x` + `CS35L41` SoundWire + USB-C DP `hdmi_dlkm` codecs without foreign `WCD937x`/`WCD9378`/`WCD938x` codecs, `bt-kernel` without foreign `RTC6226` I2C FM radio while retaining `bt_fm_slim` for `WCN7850` Slimbus audio offload, `dataipa` with SM8650 20KB `IPA_5_5` SRAM partition & `IPA_DMA` low-latency `rmnet_ctl` alignment, `datarmnet`, `datarmnet-ext`, `securemsm-kernel` without `tz_log` / unit-test bloat, `spu-kernel`, `wlan` PCIe `kiwi_v2` only without foreign `icnss2`).
  - **10 Xiaomi `houji` Hardware BSP Modules** (`xiaomi-modules/src/`: `xiaomi_touch`, `synaptics_tcm2` without factory production-line self-test bloat, `goodix_fod`, `qti_battery_charger`, `qcom-hv-haptics`, `mi_thermal_interface`, `nxp-nci`, `ir-spi`, `hwid`, `xiaomi_wifi_gpio`) — completely free of `miev`, `dump_display`, duplicate `cs35l41`/`swr-haptics` copies, and `mi_md_kmsg` BlackBox crash dumpers (crash logs are handled natively by built-in GKI `CONFIG_PSTORE_RAM=y` `console=ramoops`).
  - **Deep Ring-0 & Module Purification**: 50+ debug, hardware-trace, telemetry, emulation, and foreign-SoC Kconfigs (`CORESIGHT*`, `STM*`, `QCOM_EUD`, `MSM_RDBG`, `QCOM_DCC_V2`, `USB_F_QDSS`, `SM_DEBUGCC_PINEAPPLE`, `MSM_BOOT_STATS`, `MSM_CORE_HANG_DETECT`, `QTI_CPUCP_LOG`, `QTI_CHARGER_ULOG_GLINK`, `QTI_PMIC_PON_LOG`, `QCOM_SYSMON_SUBSYSTEM_STATS`, `NOP_USB_XCEIV`, `USB_QCOM_EMU_PHY`, `PHY_QCOM_UFS_QRBTC_SDM845`, `QCOM_DYNAMIC_RAMOOPS`, `POWER_RESET_QCOM_DOWNLOAD_MODE`, etc.) disabled at build time (`= "n"`) alongside removal of legacy `pinctrl-spmi-mpp` and 40+ foreign-SoC `soc-repo` driver hunks; unused VM/PC/KUnit/CoreSight/Thunderbolt `system_dlkm` drivers pruned (`300` purified vendor `.ko` modules with `sched-walt` retained + `49` GKI `system_dlkm` `.ko` modules: `34` boot-loaded + `15` hotplug-only OTG/`rust_binder`, with `tipc`, `tipc_diag`, and `hci_uart` retained; **rootless** boot chain with zero KernelSU).
- **Exact-Closure Single-Pass `6.18` Device Tree & Hardware Parity (`devicetree-houji/`)**:
  - Pruned to the exact `133`-file transitive `.dts`/`.dtsi`/`.h` closure (`2,952` foreign-SoC DT files removed with bit-for-bit identical `dtb.img` & `dtbo.img`), compiled via single-pass `cpp + dtc -@ + fdtoverlaymerge + ufdt_apply_overlay` (`build_dt.py`) and verified by `audit_dt.py`.
  - Hardware validated on-device under `SELinux = Enforcing`: 120Hz LTPO TCL CSOT N3 OLED (`mi,panel-id` + CWB under-display ambient light + 0 ESD `HandlePanelDead` resets), all 4 CPU clusters governed by `walt`, Wi-Fi 7 (`kiwi_v2` + IPA uC WDI3 offload), Bluetooth (`WCN785x`), Dual-SIM 5G/LTE WWAN & IMS VoLTE/VoNR (`MPSS` + `IPA 5.5` uC + `TIPC`), all 4 physical cameras (`9` Camera2 HAL physical + multi-cam logical IDs, root-bus 64-bit `qcom,cam_smmu` preserving full `60 GiB` `cb:icp` / `64 GiB` `cb:ife` 36-bit IOVA windows for SAT lens switching, dynamically resolved `gpiolib` shared camera GPIOs), dual `CS35L41` + `WCD939x` SoundWire audio, EVA (`evass.mbn`), native wired USB3/ADB & Type-C UCSI (`ssusb@a600000` decoupled from disabled `eud` with strict SMMU IOTLB invalidation), NFC, IR, FOD, RichTap haptics, ThermalHAL AIDL, 90W fast charge + 80% PMIC bypass charging (`night_charging`) + 10W PowerShare, and built-in `console=ramoops` `pstore`.
- **6-Gate Offline + Protected-Symbol + IPA SRAM + ARM64 QEMU `kCFI` Verification (`assemble-images-6.18.py`)**:
  - Automated topological `depmod`/`softdep` stage-1/recovery/stage-2 closure, EROFS (`lz4hc,9`) dynamic DLKM generation (including top-level `/system_dlkm/lib/modules/modules.*` indices for early-init `kcmdlinemodprobe` `binder.impl=rust`), RSA-4096 `avbtool verify_image` descriptor chain check (`vbmeta_system` `flags=0`; top-level `vbmeta` `flags=3` matching Xiaomi custom-ROM `BOARD_AVB_MAKE_VBMETA_IMAGE_ARGS` & stock rootless `init_boot`), AOSP `checkvintf`, full ELF64 `vermagic` + `23,415`-symbol shipped KMI CRC & `abi_symbollist` protected-symbol parity (`26,201` pre-pruning across Kleaf build), ELF64 SM8650 `IPA_5_5` 20KB SRAM & `rmnet_ctl` endpoint audit, and live ARM64 `qemu-system-aarch64` `BTI` + `kCFI` smoke module-loading (`qemu/`).

## Repository Layout

- `patches-soc-repo/` — Orthogonal `soc-repo` (`kernel.lnx.6.12.r69-rel` -> `6.18`) diff and `pineapple` Kleaf platform files.
- `docs/GKI_LTS_MIGRATION_GUIDE.md` — `6.1 -> 6.12 -> 6.18` root-cause postmortem, SM8650 module-purification boundaries, and the mandatory `6.18 -> Next GKI LTS` pre-flight `git diff` checklist.
- `devicetree-houji/` — 6.18 `pineapple` + `houji` `.dts`/`.dtsi` sources, `build_dt.py`, and `audit_dt.py`.
- `techpacks-mm/src/` — Full multimedia & DSP out-of-tree DDK techpack sources.
- `techpacks-conn/src/` — Full connectivity, audio, IPA/RMNet, WLAN, and security out-of-tree DDK techpack sources.
- `xiaomi-modules/` — Xiaomi 14 BSP module sources (`src/`) and `MODULE_MAP.json`.
- `build-kernel-6.18.py` — End-to-end AOSP `common-android17-6.18` + `soc-repo` sync, patching, symlink wiring, Kleaf `bazel` build, and ELF64 KMI / protected-symbol verifier.
- `assemble-images-6.18.py`, `flash-images-6.18.py` & `qemu/` — 6-gate ROM-agnostic rootless image assembler (`boot`, `dtbo`, `init_boot`, `vendor_boot`, `recovery`, `system_dlkm`, `vendor_dlkm`, `vbmeta*`), portable cross-platform active-slot flasher, and ARM64 QEMU `kCFI` harness.

## Reproducing the Build (`6.18`)

Recommended sibling workspace layout:

```text
houji/
├── SM8650-houji/   # This kernel repo (6.18, 6.12, or 6.1)
├── yaap-houji/     # Companion built Android 17 ROM tree (host tools + target-files)
└── keys/           # Shared offline AVB/signing keys (never committed)
```

### 1. Sync `android17-6.18-lts` + `soc-repo`, build purified GKI 2.0 `6.18.67` + OOT `.ko` & DTBs

```bash
# First run: pass --sync-kp6 to fetch AOSP android17-6.18-lts + Qualcomm soc-repo
# (subsequent LTS bumps only need --sync-common; optional AOSP_BASE / CLO_BASE env vars override mirrors),
# verify common/ 0 dirty, apply soc-repo patches (0001..0005), compile 300 purified vendor .ko + GKI system_dlkm + Image,
# and audit all ELF KMI CRCs & protected ABI symbols:
python3 -B ./build-kernel-6.18.py --sync-kp6 --kp6-dir ./kp6 --staged-dir ./out-6.18/staged-modules

# Build & verify 6.18 base DTBs + houji DTBO overlays (points --rom-dir at any ROM tree with host tools/stock DT):
python3 -B ./devicetree-houji/build_dt.py --kp6-dir ./kp6 --rom-dir ../yaap-houji/yaap
python3 -B ./devicetree-houji/audit_dt.py --rom-dir ../yaap-houji/yaap --kp6-dir ./kp6
```

### 2. Assemble 6.18 kernel/DLKM images for ANY Android 17 ROM & run all 6 gates

```bash
python3 -B ./assemble-images-6.18.py \
  --mode staged \
  --rom-dir ../yaap-houji/yaap \
  --kp6-dir ./kp6 \
  --staged-dir ./out-6.18/staged-modules \
  --dt-dir ./devicetree-houji/out \
  --keys-dir ../keys \
  --out-dir ./out-6.18/images
```

Check `./out-6.18/images/ASSEMBLY_VERIFICATION.json` (`status == "PASS"` across AVB descriptor chain, VINTF, stage-1 closure, KMI/vermagic/protected-ABI, SM8650 IPA 5.5 SRAM/endpoint tables, and QEMU ARM64 `kCFI`). `--fingerprint` is auto-detected from `<target_files>/{VENDOR,SYSTEM}/build.prop` unless overridden, and `--target-files` / `--template-dir` accept outputs from non-YAAP Android 17 ROM builds as well.

### 3. Flash onto Active Slot (Post-ROM Install)

After installing your Android 17 ROM OTA on an unlocked device on matching HyperOS 3 (`OS3.0.x`) firmware, run `./flash-images-6.18.py` (defaults to `--images-dir ./out-6.18/images` assembled against that same ROM's `--rom-dir` / `--target-files` so `recovery`, `init_boot`, and `vbmeta` descriptors match your installed ROM) or flash manually:

```bash
python3 -B ./flash-images-6.18.py --images-dir ./out-6.18/images
```

Or step-by-step via `fastboot`:

```bash
# 1. Bootloader fastboot (physical partitions on active slot, including clean rootless init_boot):
for p in boot dtbo init_boot vendor_boot recovery vbmeta_system vbmeta; do
  fastboot --disable-super-optimization flash "$p" ./out-6.18/images/"$p".img
done

# 2. Enter userspace fastbootd (logical DLKM partitions on active slot):
fastboot reboot fastboot
for p in system_dlkm vendor_dlkm vbmeta_system vbmeta; do
  fastboot --disable-super-optimization flash "$p" ./out-6.18/images/"$p".img
done
fastboot reboot
```
