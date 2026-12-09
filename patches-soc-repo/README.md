# `soc-repo` & Kleaf Build-Glue Patches for Pure GKI 2.0 Linux `6.18` (`houji` / SM8650 `pineapple` v2)

## Upstream Baseline (Pure GKI 2.0)
- `kp6/common`: `android17-6.18-lts` (verified on `3a182c7628ca`, **0 modifications / clean git working tree**)
- `kp6/soc-repo` base HEAD: `d08fc445800a9ed9466ffed45620a3e69cb43e36` (`kernel.lnx.6.12.r69-rel`, `https://git.codelinaro.org/clo/la/kernel/qcom.git`)
- `kp6/build/kernel` base HEAD: `2bebe7c443d0e6d5d549fb2a2377dce980d1b15e` (`https://android.googlesource.com/kernel/build`)
- `kp6/build/bazel_common_rules` base HEAD: `17ed69d097b3ea08d86ee93d3c898f9b9cc304b4` (`https://git.codelinaro.org/clo/la/kernel_platform/build/bazel_common_rules.git`)
- `kp6/qcom/opensource/devicetree` base HEAD: `0e8fa33bcdcc121faa9b1160673031a1b586a5f3` (`https://git.codelinaro.org/clo/la/platform/vendor/qcom-opensource/devicetree.git`)
- Target release / vermagic: `6.18.67-android17-6-g3a182c7628ca-4k SMP preempt mod_unload modversions aarch64`

## Artifacts in This Directory
- `0001-houji-sm8650-soc-repo-purified-6.18.patch`: Unified diff covering all modified/deleted tracked `soc-repo` files for Linux `6.18` KMI/C-API compatibility, flagship 6.18 parity, and Ring-0 purification, including:
  - Linux `6.13..6.18` driver API migrations (`MODULE_IMPORT_NS("...")`, `platform_driver.remove`, `hrtimer_setup`, `timer_delete_sync`, `timer_container_of`, `sched-walt` `6.18` vendor hooks, `rq->donor` proxy-exec & `pick_task`, and `android_vh_rust_binder_{set,restore}_priority` VIP/low-latency inheritance).
  - Strict DMA SMMU IOTLB invalidation fix in `drivers/iommu/qcom-io-pgtable-arm.c` (`qcom_arm_lpae_unmap_pages` populates `iotlb_gather` via `iommu_iotlb_gather_add_range` for `6.18` `iommu_iotlb_sync()`), plus `mem-hooks.c` `CONFIG_CMA_BEST_FIT` exact-fit `*bitmap_no` dereference and `of_node_put` fixes.
  - Build-time `genrule` patching of `qcom-pm8008` in `common_sources.bzl` so `kp6/common` stays at `0` modifications.
  - SM8650 `pineapple` Kleaf platform enablement (`pinctrl-spmi-mpp` legacy PM8x MPP driver removed), purified `modules.list.msm.pineapple`, and zero-overhead `#else static inline` header stubs (`icc-debug.h` and `debug_symbol.h` without `kallsyms_lookup_name`).
- `0002-kleaf-ddk-disable-global-stack-protector.patch`: Appends `-fno-stack-protector` and `-fno-split-machine-functions` in `build/kernel` (`makefiles.bzl` + `kernel_env.bzl` `TOOL_ARGS` `CFLAGS_KERNEL`/`CFLAGS_MODULE`/`RUSTFLAGS_KERNEL`/`RUSTFLAGS_MODULE`) so `//common:kernel_aarch64` and all 411 `.ko` modules retain full `CONFIG_AUTOFDO_CLANG=y` sample-profile optimization while suppressing `LTO_NONE` Clang 22 `.cold` indirect `br x*` jumps that lack AArch64 BTI landing pads under `CONFIG_ARM64_BTI_KERNEL=y`.
- `0003-bazel-common-rules-rules-python-py-binary.patch`: Updates `copy_to_dist_dir` in `build/bazel_common_rules` to load `py_binary` from `@rules_python//python:defs.bzl` for Bazel 8 compatibility.
- `0004-qcom-devicetree-pineapple-pmic-spmi-tz.patch`: Updates `qcom/pineapple-pmic-overlay.dtsi` in `qcom/opensource/devicetree` for Linux `6.18` `&spmi_bus` / `&thermal_zones` DTB compilation in `//soc-repo:pineapple_perf_dist`.
- `0005-soc-repo-6.18.67-lts-mac80211-michael-mic-and-geni.patch`: Incremental `android17-6.18-lts` (`6.18.67+`) compatibility patch applied idempotently on top of `0001`: tracks upstream `net/mac80211/michael.{c,h}` -> `net/wireless/michael-mic.c` move in `common_sources.bzl` & `net/{mac80211,wireless}/modules.bzl`, and guards `SE_HW_PARAM_2` against redefinition in `qcom-geni-se-common.h` and `msm_geni_serial.c`.
- `untracked/`: Added `pineapple` / Xiaomi support files in `soc-repo`:
  - `configs/pineapple_perf.bzl` (`CONFIG_IOMMU_IO_PGTABLE_CONTIG_HINT=y`, `CONFIG_CMA_BEST_FIT=y`, and 50+ debug/trace/telemetry/emulation/foreign-SoC Kconfigs disabled = `"n"`), `configs/pineapple_consolidate.bzl`
  - `kleaf-scripts/targets/pineapple.bzl`
  - `drivers/mfd/qcom_pm8008_fix.diff`, `drivers/regulator/qcom_pm8008_regulator_fix.diff`
  - `drivers/soc/qcom/gh_cpusys_vm_mem_access.c`
  - `drivers/soc/qcom/system_health_monitor.c`, `system_health_monitor_v01.c`, `system_health_monitor_v01.h`
  - `drivers/soc/qcom/tmecom/tmecom.c`, `tmecom.h`
  - `drivers/thermal/qcom/gpu_dump_skip_cdev.c`
  - `include/linux/mi_display_pwrkey.h`, `include/soc/qcom/sys_pm_vx.h`, `include/soc/qcom/system_health_monitor.h`
- `SHA256SUMS`: Integrity checksums across all patches, README, and untracked files.
