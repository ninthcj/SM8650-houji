# SM8650 (`houji`) 纯 GKI 2.0 跨代演进复盘与下一代 LTS 迁移作战手册

> **核心定位**：本手册沉淀 `6.1 -> 6.12 -> 6.18` 实机趟过的全部**静默语义/契约断层**与**承重边界**，并为明年从 **`6.18` 迁移至下一代 Android GKI LTS（`6.x` / `7.x`）** 提供强制前置静态对账清单。  
> **硬约束**：`common`（GKI 内核主线）永远保持 **0 行修改**；无 Root（零 KernelSU / `su`）；`SELinux = Enforcing`。

---

## 一、头号铁律：严禁退回出厂 `6.1` 跨代盲迁，永远以 `N-1` 已验证分支（`6.18`）为唯一基线

本次 `6.18` 迁移最大的弯路，是在模块映射表（如早期 `STOCK_6_1_TO_6_18_MAP`）、裁剪清单与设备树参照上一度退回出厂 `6.1` 视角重算，导致把 `6.12` 已经解决或证伪的边界重新踩了一遍。

**下一代 LTS 迁移铁律**：
1. **唯一对比基准是当前已跑通的 `6.18` 分支**（`patches-soc-repo/`、`devicetree-houji/`、`techpacks-*/`、`xiaomi-modules/`、300 个 vendor `.ko` + 49 个 `system_dlkm` `.ko` 集合），**彻底丢弃出厂 `6.1` 模块表与 stock DTB 作为迁移起点**（stock `6.1` 仅保留作物理硬件寄存器/引脚真值备查）。
2. **为什么「事前泛泛查 API 差异」没用？**
   - 函数改名、参数增减（如 `platform_driver.remove` 返回 `void`、`hrtimer_setup`、`MODULE_IMPORT_NS("...")` 字符串化、`del_timer_sync -> timer_delete_sync`）**编译器和 `modpost` 会 100% 自动报错拦截**，根本不需要人工提前焦虑。
   - **真正致命、会让手机卡第一屏或运行几秒后崩掉的，全是「C 签名完全兼容、编译零警告，但上游 `kernel/common` 内部状态不变量或默认行为变了」的静默契约断层！**

---

## 二、动工前必做的「六大跨界接口」源码级 `git diff` 预检清单（Next-LTS Pre-Flight）

明年拉下新一代 `android18-6.x`（或对应 LTS）的 `common` 与 `build/kernel` 后，**在写第一行适配代码之前**，必须对 `v6.18..<new_lts>` 的以下 **6 个上游目录**逐一跑 `git log -p` / `git diff`，逐条核对下游外置驱动的隐含假设：

### 1. `drivers/iommu/`（SMMU 页表、IOTLB Gather 与 DMA-IOMMU 分配器）
- **`6.18` 血泪实证 #1（静默跳过 TLB 刷新）**：
  - 上游 `iommu_unmap()` 改为先检查 `!iommu_iotlb_gather_is_empty(gather)` 才触发 `ops->iotlb_sync()`。
  - 高通外置 `qcom-io-pgtable-arm.c` 的 `qcom_arm_lpae_unmap_pages()` 原本不往 `gather` 填入地址区间，编译完全通过，但运行期 SMMU IOTLB 永远不刷新，导致 USB / 高速外设出现幽灵陈旧映射。
  - **解法**（见 `patches-soc-repo/0001`）：在 `qcom_arm_lpae_unmap_pages()` 未排队时显式调用 `iommu_iotlb_gather_add_range(gather, iova, unmapped)` 并更新 `gather->pgsize`。
- **下一代预检动作**：
  - `git diff <6.18_sha>..<new_sha> -- drivers/iommu/iommu.c drivers/iommu/dma-iommu.c drivers/iommu/io-pgtable-arm.c include/linux/iommu.h`
  - 重点核查：`struct iommu_iotlb_gather` 状态机、`iommu_domain_ops` 回调契约（`map_pages`/`unmap_pages`/`flush_iotlb_all`）、`DMA_ATTR_*` 位定义是否与 `soc-repo/include/linux/qcom-dma-mapping.h`（bit 13..18）冲突、以及 `iommu_dma_alloc_iova()` 对 `dev->bus_dma_limit` 和 `aperture_end` 的夹紧逻辑。

### 2. `drivers/of/` + `drivers/iommu/of_iommu.c`（设备树地址翻译、保留区与 `fw_devlink`）
- **`6.18` 血泪实证 #2（相机第 8 帧变焦/微信扫码必死，`rc = -22`）**：
  - `6.1/6.12` 高通私有 `iommu-addresses` 解析器直接按 cell 读数值，掩盖了总线位宽错误。
  - `6.18` 启用主线 `of_iommu_get_resv_regions()` -> `of_translate_dma_region()`，严格沿父节点向上做总线地址翻译。`pineapple-camera.dtsi` 原本把无物理寄存器的 36 位虚拟节点 `qcom,cam_smmu`（`#address-cells = <2>`）放在 32 位 `&soc`（`#address-cells = <1>`）下，`of_bus_default_translate()` 在 `na == 1` 时静默丢弃高 32 位 `0xf`，将顶栏保护区 `0xf_fff00000`（64 GiB）截断成 `0x0_fff00000`（4 GiB），把 `cb:icp` **60 GiB** 的图像缓冲窗口砍成 **106 MiB**！单摄前 7 帧勉强塞下，第 8 帧多摄平滑变焦（SAT）或扫码双流映射 3MB 显示缓冲时耗尽 IOVA 返回 `-EINVAL (-22)`。
  - **解法**：在 `devicetree-houji/src/qcom/camera/pineapple-camera.dtsi` 中将 `qcom,cam_smmu` 移至 `#address-cells = <2>` 的根总线 `&{/}`。
- **下一代预检动作**：
  - `git diff <6.18_sha>..<new_sha> -- drivers/of/address.c drivers/of/device.c drivers/of/platform.c drivers/of/property.c drivers/iommu/of_iommu.c`
  - 核查所有含 `> 32-bit` 地址或尺寸的节点（`/reserved-memory`、`iommu-addresses`、`dma-ranges`）父总线 `#address-cells` 是否全程 `>= 2`；核查 `fw_devlink` `supplier` 解析规则是否新增属性类型（谨防无驱动节点导致下游永久 `-EPROBE_DEFER`）。

### 3. `security/selinux/` + `drivers/base/firmware_loader/`（新增强制 Hook 与扩展权限类）
- **`6.18` 血泪实证 #3 & #4（蜂窝断网 + 14 个硬件固件被拒）**：
  - **Linux `6.13+` `netlink_xperm`**：主线新增路由/XFRM/TCPDiag netlink 消息级扩展权限检查（`nlmsg` class permission + `allowxperm`），未配策略时高通闭源 `ipacm`/`nicmd`/`shsusrd`/`cnd`/`ims_service` 静默失灵，蜂窝数据与 IMS 断流。
  - **Linux `6.15+` `system:firmware_load`**：`selinux_kernel_read_file(READING_FIRMWARE)` 对内核 `request_firmware()` 直接打开的固件文件新增 `allow kernel <type>:system firmware_load;` 强制检查，且 `/odm/firmware` 若未标为 `vendor_firmware_file`，相机 ICP（`CAMERA_ICP.mbn`）、EVA（`evass.mbn`）、GPU（`gen70900_zap.mbn`）、功放（`cs35l41`）、触控固件在 `Enforcing` 下全部加载失败。
- **下一代预检动作**：
  - `git diff <6.18_sha>..<new_sha> -- security/selinux/hooks.c security/selinux/include/classmap.h`
  - **凡是 `classmap.h` 新增的权限词，或 `hooks.c` 新增的 `avc_has_perm` / `avc_has_extended_perms` / `selinux_kernel_read_file` 分支，100% 需要在 Android 侧 `device/xiaomi/sm8650-common/sepolicy/vendor/` 同步补齐策略**，绝不在真机开机后才抓瞎看 `avc: denied`。

### 4. `kernel/sched/`（调度器核心状态机与 Vendor Hooks）
- **`6.18` 实证**：主线引入 proxy-execution（拆分 `rq->curr` 与 `rq->donor`）并将 `pick_next_task` 重构为 `pick_task`，`sched-walt` 必须同步对齐 `rq->donor` 语义与 trace hook 签名，只改结构体字段名会导致睡眠/唤醒死锁或 panic。
- **下一代预检动作**：
  - `git diff <6.18_sha>..<new_sha> -- kernel/sched/core.c kernel/sched/sched.h include/trace/hooks/sched.h`
  - 先评估高通是否已为新内核发布对应 `sched-walt` 基线（如 `KP7` `soc-repo`）；若有新版优先迁新版 `soc-repo` 基线而非在旧 `soc-repo` 上硬打大面积调度补丁。

### 5. `arch/arm64/` + `build/kernel/kleaf/`（编译器 ABI、AutoFDO + BTI、栈保护、kCFI 与 Bzlmod）
- **`6.18` 实证**：
  - **GKI `LTO_NONE` 下 Clang `CONFIG_AUTOFDO_CLANG=y` 与硬件 `BTI` 的 `.cold` 跳转冲突（切忌一刀切关 AutoFDO！）**：
    - 自 GKI 5.19 起上游 `gki_defconfig` 默认关闭 LTO（`LTO_NONE`）并开启 `CONFIG_AUTOFDO_CLANG=y` + `CONFIG_ARM64_BTI_KERNEL=y`。在 Clang 22 (`r596125`) 下，`scripts/Makefile.autofdo` 注入的 `-fsplit-machine-functions` 将冷路径切入 `.text.split.*` 时，`BranchRelaxation` 会把跳回热块中段的分支（如 `__vmap_pages_range_noflush.cold` 跳回 `+0xb8`）展开为间接跳转 `adrp x0; add x0; br x0`（置 `PSTATE.BTYPE=j-`），但目标指令处未插入 `bti j` 落地垫，导致开机 `start_kernel -> init_IRQ` 当场触发 `Oops - BTI`！
    - **错误做法**：早期用全局 `defconfig_fragment = no_autofdo_defconfig` 把主核 `vmlinux` 与全部模块的 `CONFIG_AUTOFDO_CLANG` 一刀切关掉，白白丢掉采样内联与分支权重优化。
    - **根治正道**（见 `patches-soc-repo/0002` `kernel_env.bzl`）：注意 `scripts/Makefile.lib` 中 `$(CFLAGS_AUTOFDO_CLANG)` 排在 `$(KBUILD_CFLAGS)` **之后**，而 `$(CFLAGS_KERNEL)` / `$(CFLAGS_MODULE)` / `$(RUSTFLAGS_KERNEL)` / `$(RUSTFLAGS_MODULE)` 排在最末位但在顶层 `Makefile` 中有空初始化 `=`；因此必须在 `kernel_env.bzl` 通过 `TOOL_ARGS`（`make` 命令行变量优先级）追加 `CFLAGS_KERNEL=-fno-split-machine-functions CFLAGS_MODULE=-fno-split-machine-functions RUSTFLAGS_KERNEL=-Cllvm-args=-split-machine-functions=false RUSTFLAGS_MODULE=-Cllvm-args=-split-machine-functions=false`。这样主核与全部 411 个模块 **100% 保留完整 `CONFIG_AUTOFDO_CLANG=y` 采样反馈优化**，同时彻底根除 BTI 非法间接跳转。
  - ARM64 GKI 主核使用 `sp_el0` per-task stack canary，不导出全局 `__stack_chk_guard`；外置 `ddk_module` 必须统一注入 `-fno-stack-protector`（`patches-soc-repo/0002`）。
  - 存量高通/小米驱动存在 `u8 data[1]` 假柔性数组，必须对 techpacks 注入 `-fstrict-flex-arrays=0`，否则在 `CONFIG_UBSAN_BOUNDS=y` 下触发致命 `BRK`。
  - 严格 `kCFI`（`CONFIG_CFI=y` 且关闭 `PERMISSIVE`）：跨模块函数指针回调（如 `mi_display_pwrkey_callback_set`）两边原型必须逐字节一致，且组装后必须过 ARM64 QEMU `kCFI` + `BTI` 实载冒烟（`qemu/`）。
  - Android 17 `build/kernel` 彻底删除了旧 `build/config.sh`、`envsetup.sh`、`_wrapper_common.sh`，Bazel 升级至 Bazel 8（`@rules_python` 显式加载 `py_binary`）。
- **下一代预检动作**：
  - `git diff <6.18_sha>..<new_sha> -- arch/arm64/Makefile Makefile build/kernel/kleaf/`
  - 对比 Clang 大版本默认 flag 变化、Rust/bindgen 工具链要求、以及 Kleaf `ddk_module` 规则属性变更。

### 6. `drivers/gpio/`、`drivers/gpu/drm/`、`drivers/usb/`（已验证跨代机制守恒检查）
- **`gpiolib` 动态基址**：`houji` 四摄共享引脚必须保持 `shared-pinctrl-gpios = <&tlmm 103 0>, <&tlmm 110 0>;` phandle 动态解析，严禁回退硬编码整数 GPIO 号。
- **DRM `possible_clones` 与面板 ID**：保持 `sde` CWB 虚拟编码器自反对称 `possible_clones` 掩码，锁死 TCL CSOT N3 面板 `N3_42_0D_0A_PANEL_ID = 0x00004E3300420D0A`（防 5 秒一次误判 ESD 黑屏重置）及 `mi_disp_parser.c` SMEM `min_t` 边界夹紧。
- **IPA 5.5 硬件表**：保持 `assemble-images-6.18.py` 对 `ipam.ko` ELF64 内 SM8650 `IPA_5_5` 20KB SRAM 与 `rmnet_ctl` 端点表的离线静态断言，防止错编进其他代际表导致蜂窝加载崩溃。

---

## 三、SM8650 模块精简「生死红线」（查斯特顿栅栏台账）

做模块净化时，严禁凭名字带 `debug` / `dump` / `log` / `hdmi` 就盲目一刀切！本次实机已用第一屏无限重启验证出以下严格分界：

### 1. 承重模块（严禁关闭或剔除，缺一不可）
| 模块 / Kconfig | 为什么不能删（真实承重因果链） |
| :--- | :--- |
| `qcom_ipc_logging.ko` (`IPC_LOGGING`) | 数十个高通 Stage-1/Stage-2 基座驱动（PCIe、USB、IPA、GLink、传感器）强符号依赖或运行时初始化依赖。 |
| `minidump.ko` / `memory_dump_v2.ko` / `qcom_va_minidump.ko` / `dmesg_dumper.ko` | 高通 Gunyah EL2 Hypervisor 与子系统 PAS（ADSP/CDSP/MPSS）启动握手及异常恢复基础设施，关闭会在 Stage-2 早期直接触发内核崩溃回滚。 |
| `qti_iommu_util.ko` (`QTI_IOMMU_SUPPORT`) | 高通 SMMU fastmap / reserved-region 辅助库，显示、相机、视频、IPA 均直接依赖。 |
| `adsp_sleepmon.ko` (`QCOM_ADSP_SLEEPMON`) | ADSP 睡眠监测通道，音频/传感器 DSP 正常在线与低功耗协同所需。 |
| `gh_tlmm_vm_mem_access.ko` (`GH_TLMM_VM_MEM_ACCESS`) | Gunyah VM TLMM GPIO 共享访问支持，缺失破坏平台安全外设初始化。 |
| `hdmi_dlkm.ko`（位于 `audio-kernel`） | **极易误杀！** 小米 14 虽无物理 HDMI 口，但音频板级设备树 `houji-audio-mtp.dtsi` 的声卡拓扑硬引用了该模块注册的 `msm-ext-disp-audio-codec-rx` DAI 组件。一旦删掉 `hdmi_dlkm.ko`，ALSA 声卡永远无法完成 `component_bind_all` 注册，开机 65 秒后 `system_server` 因 `AudioService` 阻塞被 Watchdog 杀死，表现为无限卡开机动画/重启！ |
| `sched-walt.ko` / `tipc.ko` + `tipc_diag.ko` / `hci_uart.ko` | 分别为 SM8650 四丛集能效调度、高通 MPSS TIPC 通信、蓝牙 H4/IBS 串口协议承重模块。 |

### 2. 已证实的纯赘肉模块（已在 `6.18` 连根关闭，迁下一代继续保持关闭）
- **追踪与仿真赘肉**：全套 `CONFIG_CORESIGHT*`、`CONFIG_STM*`、`CONFIG_QCOM_EUD`（**注意连带铁律**：关闭 `EUD` 时，`pineapple-usb.dtsi` 的 `ssusb@a600000` 必须没有 `extcon = <&eud>` 且 `pineapple.dtsi` 的 `eud@88e0000` 必须为 `status = "disabled"`，否则 USB 永久 `-EPROBE_DEFER` 失联！）、`MSM_RDBG`、`QCOM_DCC_V2`、`USB_F_QDSS`、`SM_DEBUGCC_PINEAPPLE`、`MSM_BOOT_STATS`、`MSM_CORE_HANG_DETECT`、`USB_QCOM_EMU_PHY`、`NOP_USB_XCEIV`。
- **异构 SoC 与测试废件**：`PHY_QCOM_UFS_QRBTC_SDM845`、`pinctrl-spmi-mpp`、`crm-v2`、`clk-dummy`、`radio-i2c-rtc6226-qca`、`tornado_mod`、`hdcp2p2_test`、`seccam_test_driver`、`si_core_test`、`ipclite_test`、`qseecom_dlkm`（已被 `qseecom-proxy` 取代）、`qcom_dynamic_ramoops`（已由 GKI 内建 `CONFIG_PSTORE_RAM=y` `console=ramoops` 原生接管）。
- **小米 BSP 冗余与产线自检**：`miev`、`mi_md_kmsg`、`dump_display`、小米仓内重复的旧版 `cs35l41`/`swr-haptics` 副本、以及 `synaptics_tcm2` 产线工厂自检模块。

---

## 四、实机调试与无人值守救砖标准流程（拒绝盲刷循环）

1. **三分区同步铁律**：凡属 Stage-1 / Recovery 闭包的 `.ko`（`212` 个），同时存在于 `vendor_boot.img`、`recovery.img`、`vendor_dlkm.img`；`dtbo` 与 `vendor_boot`（内含 `dtb.img`）受 `vbmeta` 链式公钥校验，而 `init_boot`、`odm`、`vendor`、`vendor_dlkm` 的哈希描述符直接焊在 `vbmeta.img` 内——改动任一内嵌描述符分区后，**必须重签并同刷 `vbmeta`（同样改动 `system_dlkm` 必须重签并同刷 `vbmeta_system`）**。
2. **严守保护分区**：任何自动化脚本严禁触碰 `userdata`、`persist`、`metadata`、`misc`、`modem*`、`fsg`、`fsc`、`frp` 及备用槽位。
3. **抓第一屏无限重启日志的标准动作**：
   - 先刷回已验证可开机的保底内核（如 `golden-6.18-working/`）正常进系统 -> 刷入待测内核复现一次第一屏重启 -> 进 `fastboot` 刷回保底内核正常开机 -> 直接读取 `/sys/fs/pstore/console-ramoops-0`（由 GKI 内建 `CONFIG_PSTORE_RAM=y` + `console=ramoops` 落盘），一次定位精确崩溃栈，绝不盲猜重刷。
4. **出库前必过真机全链路体验关**：
   - 除编译 + 6 道离线/QEMU `kCFI` 门禁全绿外，真机 `SELinux=Enforcing` 下必须亲手核验：亮屏静置无面板重置、声卡与双扬外放、Wi-Fi 7、蜂窝数据 + IMS VoLTE `0%` 丢包、**相机连续预览 >15 秒（跨过第 8 帧 SAT 切换与 5 秒看门狗）+ 0.6x/1x/3.2x/前置实拍落盘 + 扫码双流模式**、快充与旁路充电、以及 `dmesg` 零固件/SMMU 报错。

---

## 五、跨大版本强制红线：新代旗舰非硬件限制特性 100% 满血对齐

**硬性准则**：今后每一次升级新代际 GKI LTS 内核或高通基线，绝不止步于“能开机、硬件不坏”，出库前必须强制执行**「同代最新旗舰全量差集清盘」**——将新基线最高阶旗舰平台（如 `canoe_perf.bzl` / `sun_perf.bzl` 及后续新一代旗舰 `.bzl` + `.dtsi`）与 Google 新版 `gki_defconfig` 新增特性逐项与 `pineapple` 做集合差集：
1. **默认应开尽开**：凡不依赖新代际专属物理硅片寄存器/IP、且未被零售版 XBL/TZ/EL2 `hyp.mbn` 签名固件锁死的正向性能、内存、安全与调度特性（排除纯研发台架调压、追踪日志与降级桩），**一律打通全链路（Kconfig + DT 属性 + Vendor Hook + 用户态开关 + SELinux）并刷机实测运行时计数大于零**，严禁留着旧代际默认关闭状态或只开无效空壳开关。
2. **排除项必须见源码/硬件铁证**：任何未开启的新旗舰项，必须逐条核实驱动 `of_device_id` / 寄存器硬件依赖或固件限制并记入下表备查，严禁凭猜测放弃。

### `6.18` 已完成清盘对标台账

| 旗舰特性 | 曾缺失/失效的真实原因 | 根治方案与跨代守恒点 |
| :--- | :--- | :--- |
| **Clang AutoFDO (`CONFIG_AUTOFDO_CLANG=y`)** | `device.bazelrc` 早期全局挂载 `no_autofdo_defconfig` 误伤主核与全模块 | 删除 `no_autofdo_defconfig`，在 `kernel_env.bzl` `TOOL_ARGS` 末位注入 `-fno-split-machine-functions`，兼得完整采样优化与硬件 `BTI` + `kCFI`。 |
| **Android 17 `Rust Binder` + WALT VIP 继承** | 1) 未传 `binder.impl=rust`；2) `kcmdlinemodprobe` 读 `/system/lib/modules/modules.dep` 而 GKI 默认仅生成 `<release>/` 子目录；3) `sched-walt` 仅注册了 C Binder hook | 1) `cmdline` 传 `binder.impl=rust`；2) `assemble-images-6.18.py` 同步生成 `/system_dlkm/lib/modules/` 顶层 `<release>/` 前缀索引；3) `walt_cfs.c` 接入内置 `android_vh_rust_binder_{set,restore}_priority` 与 `RUST_BINDER_LAYOUT`（零模块硬依赖）。 |
| **SMMU 64KB Contiguous PTE (`CONFIG_IOMMU_IO_PGTABLE_CONTIG_HINT=y`)** | `6.12` 时代 `pineapple_perf.bzl` 未开启，导致 SMMU Stage-1 从不设置 `ARM_LPAE_PTE_CONT` | 在 `pineapple_perf.bzl` 启用，使相机/GPU/显示连续 64KB 映射自动合并为单条 SMMU TLB 项。 |
| **Best-Fit CMA (`CONFIG_CMA_BEST_FIT=y`) + `bootargs` 对齐** | 1) Kconfig 未开且 DT `/reserved-memory` 缺 `cma-best-fit;`；2) 高通上游 `mem-hooks.c` 存在 exact-fit 分支 `bitmap_no = &start_bit;` 未解引用指针 Bug 与 `of_node_put` 泄漏 | 修复 `mem-hooks.c` `*bitmap_no = start_bit;` 与节点释放，开启 `CONFIG_CMA_BEST_FIT=y`，在 `pineapple.dtsi` 可复用共享 CMA 池标注 `cma-best-fit;` 并对齐 `slub_debug=- restrict_cma_redirect=false`。 |
| **ARM64 64KB Contiguous-PTE `mTHP`** | 小米 `6.1` 遗留 `vendor/bin/init.kernel.post_boot.sh` 强写 `never` 锁死 `hugepages-64kB/enabled` | 在 ROM 侧 `init.xiaomi.rc` `on property:vendor.post_boot.parsed=1` 覆写 `hugepages-64kB/enabled = always`、`defrag = never` 并补齐 `vendor_init` `sysfs_transparent_hugepage` SELinux 权限。 |
| **Gunyah AVF 动态虚拟机 *(硬件/固件锁死排除)*** | 小米 14 零售版 HyperOS 3 底包 `/vendor/vm-system` 为空且 EL2 `hyp.mbn` 仅放行签名受信静态 VM | 属商业签名 EL2 固件锁死边界（`ro.boot.hypervisor.protected_vm.supported=0`），保持不打包死 VM 模块，防止无用常驻内存占用。 |
| **PCE 硬件页压缩 / MMIO MPAM MSC / ARMv9 全盘 MTE *(物理硅片/XBL 排除)*** | `QTI_PAGE_COMPRESSION_ENGINE`、`QTI_MPAM_MSC*`、`QCOM_LLCC_HEURISTICS`、`QCOM_FDCVS` 为骁龙 8 Elite+ 新增硬件外设（SM8650 采用已开启的 SCMI MPAM + `c1dcvs_scmi_v2`）；出厂 XBL/TZ 未划分 MTE Tag Storage | 确认无对应物理硬件节点/固件预留内存后排除；其余 GKI `6.18` 主线能力（`MGLRU 0x0003`、`Per-VMA Lock`、`WrapFD`、`EROFS HIPRI kthread`、`F2FS 压缩`、`BPF JIT`）均已核实在线生效。 |
