# 更新日志

本文件记录 Rin Launcher 的用户可见变更。更早版本见
[Releases](https://github.com/yixuan0826/RinLauncher/releases)。
1.2.4-pre 起所有版本都只发布便携 `RinLauncher.zip`，不提供安装器、未签名，SmartScreen 提示属预期。

## 1.3.4（性能与内存优化）— 2026-12-30

> **正式版**；通过 `v1.3.4` tag 的 Release workflow 发布。仍只发布便携 `RinLauncher.zip`。

### 性能与内存

- 开始菜单扫描按包缓存 UWP 清单解析结果；同一包内多个应用不再重复解析 `AppxManifest.xml`，
  缓存只保留提取后的图标元数据且最多 64 个包。
- UWP 图标成功缓存改为最多 256 项的 LRU，长期运行不再无限保留条目；失败结果仍不缓存，
  后续扫描可重试。
- 启动台路径状态与不可达网络路径负缓存改为有 TTL 清理和容量上限，长期编辑大量不同路径
  不再留住过期路径键。
- 开始菜单扫描超时后仍跟踪原工作线程，避免重复打开时再启动扫描线程；动作执行并发限制为
  4 个，线程资源不足时显式提示。
- WinRT 操作异常时清除 Wi-Fi / 热点忙碌状态；退出时丢弃排队任务，并抑制停止后发出的
  Qt 信号，避免工作线程阻塞或退出竞态扩大影响。

### 回归覆盖

- 新增同包多应用复用清单解析、图标 / 路径缓存有界清理、超时扫描去重、动作并发限制、
  WinRT 失败复位回归用例。
- Windows 云端 CI：427 个测试通过；Ruff 全部通过；qmllint 与 QML 引擎加载各检查 66 个文件，
  均为 0 失败。

## 1.3.1（Remielle）— 2026-12-19

> **正式版**，对照基线 `v1.3.0`。仍只发布便携 `RinLauncher.zip`，不提供安装器、未签名，
> SmartScreen 提示属预期。

### 修复

- **设置 / 编辑页弹窗恢复可点**：`Loader` 自身补 `z: 2000`（`LauncherSettingsPage` 两个、
  `SlotEditorDialog` 两个、个性化的颜色选择器 Loader），修复 1.3.0 懒加载后开始菜单
  选择器 / 格子编辑器 / 图标选择器「只看见遮罩、卡片全透明且点不动」；`RinToast` 抬到
  `z: 3000`，提示不再被弹窗遮住。
- **内存骤升骤降与切页卡顿**：
  - 移除 UI 线程的 `EmptyWorkingSet`（删除 `memory.py` 与 `ConfigManager.trimWorkingSet`、
    设置页 900 ms 的 `trimTimer`、弹窗卸载与关窗后的调用）：它只把工作集页换出，造成
    任务管理器里「暴跌 → page-in 暴涨」，调用本身还阻塞 UI 线程。
  - 关闭 `NavigationView` 内部 `StackView.replace` 的 420 ms 淡入 + 位移过渡，设置页切页
    直接替换（实测耗时从 400~700 ms 降到多数 10~100 ms）。
  - 重控件瘦身：个性化颜色选择器改为点击后懒加载的 `ColorPickerDialog`（原来常驻
    `DropDownColorPicker`）；`SpinBox` / `Slider` / `ProgressBar` / `CheckBox` 换成轻量
    自绘的 `AppSpinBox` / `AppSlider` / `AppProgressBar` / `AppCheckBox`；`AppIcon` 改用
    字体图标 `Text`（不再加载 RinUI `Icon`），`ColorOverlay` 仅随包单色 SVG 按需加载；
    图标选择器四个页签改为 Loader 按需实例化。
  - 下载进度改用独立的 `progressChanged` 信号，不再每 256 KB 让挂在 `changed` 上的整页
    绑定重算；`runtime.app_dir_writable()` 结果缓存 30 秒，下载中不再反复写删探针文件；
    `SettingsStore` 里更新相关的属性绑定不再被下载进度风暴触发。
- **设置窗口刷新当前页恢复生效**：`SettingsWindow.reloadCurrentPage()` 改为从
  `NavigationView` 内部 `StackView` 取 `currentItem`（原来读不存在的
  `navigationView.currentItem`，重置 / 重读配置 / 导入配置后页面不刷新）。
- **更新**：
  - 版本比较改为完整 SemVer 键：`1.3.0-pre` 能升级到同号正式版 `1.3.0`；`1.2.3` 不再把
    `1.2.3-beta.1` 当成更新；预发布内部按段比较（alpha < beta < beta.1 < beta.2）。
  - 待安装包重启后安装前按 `pending-install.json` 的 sha256 重新校验；检查 / 下载期间
    切换更新通道会被拒绝并提示；更新安装的「解压 + 逐文件 sha256 + 复制 repair 包」移到
    后台线程，失败清理 staging 目录；资产名统一显示为 `RinLauncher.zip`。
- **只读安装目录与配置**：
  - 快捷方式小箭头（`shell_tweaks`）在冻结包安装目录只读时使用真实数据目录并吞掉
    `OSError`，不再启动即崩；数据目录 `appmodset.conf` 覆盖文件只写显式改过的键
    （`partial` 标记），旧版整份模板覆盖文件不再把安装目录里预置的 `recovery` /
    `channel` 冲回默认值。
  - 恢复模式的 ConfigManager 不再启动自动备份 / 缩略图清理定时器；恢复类进程不再
    15 秒后自动安装待更新。
  - `getRuntimeInfo()` 不再同步起 PowerShell 查 WMI Caption（某些机器上会卡住关于页），
    直接用注册表值 + build 号推导 Windows 版本；`--prefetch_os_caption` 预热删除。
  - `DEFAULT_CONFIG_DIR` 跟随 `%APPDATA%`；YAML 里写成字符串的 `"false"` 不再被
    `bool()` 当成 `True`；`updateSettings` 写盘失败时回滚内存值；重置配置保持
    appmodset 的更新通道；`@Slot(bool)` 与无参方法不匹配修正。
- **后台行为**：
  - 隐藏命令行入口（`--guard360` / `--runtime-info` / `--set-startup-mode` / `--quit`）
    移到导入 Qt / RinUI 之前处理：360 监护进程不再白占上百 MB 内存与整套启动导入；
    360 自动检测移到后台线程，避免每 3 秒在主线程全量枚举进程。
  - 无 U 盘时不再每 5 秒起 PowerShell 查 CIM；网络盘 / 光驱不读卷标；小窗 2.5 秒刷新
    不再清掉断网 UNC 的 60 秒负缓存（避免周期性 SMB 卡 GUI）。
  - 关闭编辑窗口 / 退出时停止按键录制；`KeyRecorder.start()/stop()` 补上 `@Slot()`
    （以前 QML 调不到，录制按钮不可用）；录制原始事件设上限。
  - `cleanTempFiles()` 不再删除 `repair-next.zip` / `pending-install.json` /
    `update-in-progress.json`（硬约束 8）。
  - `setStartupMode` 的 schtasks 操作移到后台线程并给 schtasks 加 15 秒超时；托盘反复
    开关不再累积隐藏 `QSystemTrayIcon`；提权调用 `CloseHandle` 并修正 UAC 取消检测；
    源码模式的提权启动命令不再用 `sys.argv[0]`；图标库条目 `stat()` 失败时跳过。
  - 日志在读取配置前先缓冲到内存，配置恢复阶段的告警不再丢失；导出日志 zip 只保留最近
    3 份。
- **界面**：
  - 设置 toast 的 `severity` 参数类型修正（warning / error 不再退化成 info）；关于页
    BuildInfo 文本块行高改为固定像素（原来被当倍数把整页撑到几千像素）；OOBE 再次打开
    时回到第 0 步并重读配置，留空热键保持为空，未完成关闭时回滚主题预览；单页窗口
    （OOBE / 恢复模式）不再在页内重复大标题。
  - 每个窗口按已应用模式缓存，模式不变不再重复 `Theme.setTheme`（避免每次设置变更都
    重建 Light/Dark 对象与全窗口绑定）；设置页 reload 期间挡住控件赋值触发的回写。
  - 修复 `AppTextField` 双向绑定被清空按钮打断、磁盘下拉不显示当前值、回滚下拉被用户
    选择后丢同步、`StartMenuDialog` 挑选模式仍可多选、`HotkeyField` 吞掉 Tab、
    `ConfirmDialog` 回调残留、启动台槽位移动不跳过无效槽位、`SystemControlBar` 上下文
    属性判空、字号统一 `font.weight: 630` 等问题。
- **验收脚本与测试**：
  - `verify_ui.py`：改用 `QQmlEngine.warnings` 收集 QML 告警（不用
    `qInstallMessageHandler`，避免 QQmlThread 抢先抢 GIL 与主线程互锁），新增真实鼠标
    点击弹窗取消按钮 / 颜色选择器弹窗、`startMenuDialog.filtered` 与列表数一致性、图标
    选择器四页签切换截图、关键失败非零退出与 `report.json` 的 `ok` 字段；
    `verify_modes.py` 补 `StackView.currentItem` 切页等待、OOBE 四步与重开校验、槽位添加
    结果校验与失败非零退出。
  - pytest 从 399 增至 417：新增 `test_shell_tweaks.py`、`test_audit_regressions.py`，
    并补充版本比较、appmodset 部分覆盖、USB 不启 PowerShell、清理保护、可写性缓存、
    进度信号、通道切换互斥、待安装包 digest 复核、按键录制槽与上限、网络路径缓存保留
    等回归用例。

### 已知限制

- 设置窗口逐个首次访问分类页时仍会有一次性内存与加载开销（Qt QML 引擎的类型缓存不会
  随页面销毁归还给系统）；1.3.1 已把重页的控件类型和过渡耗时压下来，但未改三个窗口共享
  同一 QML 引擎的架构。
- 本机 360 国际版已卸载，360 真机重启链路未做人工实测；`repair.ps1 -Restore` 真机恢复
  与管理员自启动仍只有自动化 / dry-run 覆盖。
- 打开颜色选择器时 RinUI 0.5.0 的 `Slider.qml` 仍会打印上游控制的构造期 TypeError
  （`docs/rinui-local-patches.md` 已记录，未 fork）。

## 1.3.0（Remielle）— 2026-12-18

> **正式版**，对照基线 `v1.2.3`。这里汇总 `1.2.4-pre` ～ `1.2.13-pre` 十个预发布验证版
> 以及 1.3.0 收尾的全部用户可见变化。仍然只发布便携 `RinLauncher.zip`，不提供安装器；
> 未签名，SmartScreen 提示属预期。

### 相对 v1.2.3 的主要变化

**打包与运行环境**

- 发布构建从 PyInstaller 迁移到 **Nuitka standalone**（1.2.4-pre）；UPX 只对主 exe 做
  `--best`，不压 `.pyd` / Qt DLL、不启用 `--upx-all`（Control Flow Guard 红线不变）；
  zip 体积门禁 100 MiB。运行时升到 **Python 3.15.2 / PySide6 6.12.1 / RinUI 0.5.0**，
  代码同步到 Python 3.15 语法（惰性注解、PEP 758、PEP 695）。
- 随包内置 **MiSans Medium(380) / Bold(630)** 两档字体与许可 PDF；随包 MiSans 图标
  与许可证纳入鸣谢页。
- 安装路径统一走 `runtime.launch_target()` / `adopt_canonical_executable()`：
  自启动、重启、更新、修复与通知注册不再使用 Nuitka standalone 下不存在的
  `python.exe` 路径；`--runtime-info=<json>` 可导出路径诊断，`--quit` 让主实例优雅退出。

**界面**

- 设置窗口改用 RinUI `FluentWindow` + `NavigationView`（9 个分类页，共用 `SettingsStore`
  单例）；启动台编辑窗口改用 `FluentWindowBase`（无侧栏）。「关于」与「鸣谢」拆成两页，
  关于页显示构建信息（构建分支 / 提交 / 时间 / 系统 / Python / PySide6 / Nuitka / UPX）
  与精确系统版本，本地构建给非官方分发警示；鸣谢页列 MiSans / RinUI / Lawnicons 的官网
  与许可证入口。
- 设置 / 编辑 / 小窗三个窗口**共享同一个 QML 引擎**，并在启动后错开预热，首次打开
  设置或编辑窗口明显更快。
- **OOBE 重做**为四步（认识启动台 / 基本设置 / 使用指引 / 完成）；基本设置增加系统托盘、
  显示 / 隐藏热键、360 兼容重启，完成页汇总同步。
- 窗口外观：Win11 走系统圆角与云母 / 亚克力，Win10 放弃系统材质、改用不透明卡片 +
  窗口裁剪区 + 关掉 DWM 非客户区渲染出圆角（透明度设置在 Win10 上停用并说明）；
  启动台整体缩放（窗口 / 格子 / 字号 / 间距 / 圆角 / 迷你条 / 菜单一起乘系数），
  「窗口」页可设贴角、偏移与跟随系统缩放；新增可选动画开关。
- 托盘右键菜单改用 QML 浮层（与启动台右键菜单同一套圆角与间距），修复管理员权限下
  托盘点击无响应的问题（走信号 + `QMenu.aboutToShow` 双路径）；托盘 / 热键 / 系统控制
  轮询在首帧后启动，轮询间隔 3 秒。
- 新增「通知」设置页：按功能类别选应用内 / 托盘气泡 / 原生 Toast 渠道，可一键注册
  Windows 通知。
- **启动台搜索整体移除**（1.2.12）：编辑页的搜索框、`rin_launcher/search.py` 与
  `pypinyin` 一并删除；搜索只剩「开始菜单选取」里按应用名称的 Unicode 正则过滤
  （非法正则按字面量回退并提示）。开始菜单导入合并普通 / UWP / WSA / WSL，UWP 从
  包清单、WSA 从 `IconLocation` 取真实图标；快捷方式条目名统一取 `.lnk` 文件名。
- 开机自启动项指向旧路径时启动 12 秒后弹一次提示；高分屏下从 exe / dll / lnk / UWP
  提取的图标与开始菜单缩略图至少落成 128×128 PNG。

**更新、修复与清理**

- 更新器重写为「Release 列表 + 手动选版本」：通道三档（正式版 / 预览版 / 全部），
  自动更新四档（关闭 / 仅通知 / 下载待装 / 立即安装），镜像可切 GitHub / ghfast / ghproxy
  并测速，下载包按 GitHub API digest 做 sha256 校验、解压后按 `install-manifest.json`
  逐文件校验，支持旧版本回滚。
- **修复统一到 `repair.zip`**：每次更新成功后把本次 zip 留在安装目录，`repair.ps1 -Restore`
  可脱离主程序解压覆盖（保留 `data/`），缺包时启动自动从 updates 里的本次发布包补生成；
  旧的 `backup-*` 目录与 `restore-backup.ps1` 整体下线。
- 新增 autoclean（设置 → 存储 / 恢复窗口）：清 PyInstaller 时代的 `_internal/`、旧回滚包
  `old.zip`、更新残留与缩略图缓存，先算可释放空间再确认；`repair-next.zip` 不归清理管。
- 离线包安装前须逐字输入「我确认执行并自担风险」；升级前检查安装目录**是否可写**
  （只读位置给出可操作提示并拒绝安装，不再拉起脚本失败一次再回滚）。
- `config.yaml` 与 `rin_ui.json` 内容未变不再写盘、配置备份轮转限频 5 分钟，减少
  无意义的写盘与实时防护顿挫。

**稳定性与性能**

- **360 卡死防护**：主窗口首帧后拉起隐藏的监护进程（`--guard360=<pid>`，3 秒轮询），
  检测到 360 安全软件（国际版 / 国内版 / 极速版）在本程序之后启动时，写一次性跳过标记、
  优雅退出（最多等 10 秒，仍在就结束本程序自己的进程）并拉起新实例；设置项
  `antivirusRestart` 默认关，检测到 360 自动打开并持久化，手动关后本会话不再自动打开。
  手动重启（`--manual-restart`）不参与，更新后重启用 `update-restart.flag` 识别。
- **设置 / 编辑页内存治理**：编辑页把格子编辑器、开始菜单选择器、图标选择器等改成
  **按需加载、关闭即卸载**（图标选择器里 126 格图标网格不再随编辑页常驻）；输入框与
  下拉框改用不带内嵌菜单 / 图层特效的轻量实现（`AppTextField` / `RinComboBox`）；热键
  输入框不再加载额外字体；设置窗口关掉 RinUI 导航栏里永远不会显示、却会反复捕获整页的
  亚克力背景特效；切页、关窗与卸载重对话框后调用 `EmptyWorkingSet` 把空闲工作集页交还
  系统。编辑页首次打开的峰值内存从 650 MB 级降到 300 MB 级。
- 设置 / 更新页卡顿：`getRuntimeInfo()` 进程内缓存、WMI 系统版本后台预热、切页过渡
  667 → 200 ms、启动预热与监听任务错开。

### 本版（1.3.0）修复与清理

- 修复关闭开始菜单对话框时的 `ConfigManager` 判空 `TypeError` 刷屏、6 个组件信号
  处理器的注入参数警告。
- 删除未引用的 `antivirus_guard.find_360_processes` 与 `updater.py` 里遗留的
  `REPAIR_NEXT` 再导出。
- 文档：`docs/rinui-local-patches.md` 同步为 0.5.0 现状（项目不再使用 RinUI 的
  TextField / ComboBox，改用项目内轻量替代；NavigationBar 的 AcrylicBrush 由设置窗口关闭）。

### 升级提示

- 从 v1.2.3 覆盖升级：解压 `RinLauncher.zip` 覆盖程序文件即可，`data/` 保留；旧配置的
  `apps` / `tools` / `keymouse` 与 `kind: usb` 槽位读取时自动迁移 / 丢弃。
- v1.2.3 的启动台编辑页搜索框与拼音搜索已移除，要按名称找应用请在「开始菜单选取」里搜索。
- 旧版的 `backup-*` 目录、`restore-backup.ps1` 与 PyInstaller 的 `_internal/` 已不再使用，
  可在「设置 → 存储」里一次清理。
- 未签名产物的 SmartScreen 提示：点「更多信息」→「仍要运行」。发布页给出 zip 的
  SHA-256；更新器的 digest 取自 Release API，信任根是 GitHub 账号本身（见 README
  「信任与校验」）。

## 1.2.13-pre（Remielle / 1.3.0 预发布）— 2026-12-17

> **预发布**：这一版加上 360 安全软件卡死防护、OOBE 的更多预先设置与使用指引，
> 并修掉几处 QML 判空 / 信号参数警告。资产仍为 `RinLauncher.zip`，不提供安装器、未签名。

### 新增

- **360 卡死防护（国际版 / 国内版 / 极速版）**：当 Rin Launcher 比 360 安全软件先启动、
  360 随后启动时，本程序会偶发卡死（主线程停转、进程仍在、日志停写且无异常）。现在主窗口
  首帧后拉起隐藏的监护进程（`RinLauncher.exe --guard360=<pid>`，3 秒轮询），检测到 360
  在本程序之后出现时：写入一次性跳过标记 → 发 `quit` 并等最多 10 秒 → 仍在就结束自己这份
  `RinLauncher.exe` 进程 → 拉起新实例；新实例读到标记后跳过本次防护，避免循环。检测只读
  枚举进程 exe 路径：`...\360\Total Security\`（国际版）与 `...\360\360Safe\`（国内版）
  直接命中；路径没命中的可疑进程读 exe 的 `CompanyName` / `ProductName` 兜底（覆盖极速版）。
  不结束 360 的进程、不改它的设置、不读它的安装文件。
- **通用页与 OOBE 开关「360 兼容重启」**（`settings.antivirusRestart`，默认关）：检测到
  任一 360 安全软件在运行时自动打开并写入 `config.yaml`；用户手动关掉后本会话不再自动
  打开（同时停掉本次会话的监护）。手动重启（重启 / 提权重启 / 重启到恢复模式）带
  `--manual-restart`，不参与防护；更新安装完成后落 `update-restart.flag`，新实例识别为
  「更新后重启」并照常参与。恢复模式、更新与导入期间不触发。
- **OOBE 完善**：新增「使用指引」一步（右键格子编辑、标题栏「…」菜单、全局热键、存储与
  系统控制、更新、恢复模式）；基本设置新增系统托盘图标、显示 / 隐藏热键与「360 兼容重启」
  开关，完成页汇总行同步显示 360 兼容状态。

### 修复

- **关闭开始菜单对话框时刷 `TypeError`**：`StartMenuDialog.qml` 的提示文字可见性绑定裸读
  了 `ConfigManager.startMenuLoading`，窗口销毁后 `ConfigManager` 已为 null（每关一次
  刷若干条 `Cannot read property 'startMenuLoading' of null`）。补上与 BusyIndicator
  相同的判空。
- **信号处理器注入参数警告**：`CompactStorageRow` / `CompactTile` / `CompactMiniBar` /
  `CompactRow` / `CompactPanel` / `CompactWindow` 的 `onClicked` / `onActivated` /
  `onSlotActivated` 改为声明形参（`function (mouse)` / `function (slot)`），消除 Qt 6
  「Parameter "…" is not declared. Injection of parameters into signal handlers is
  deprecated」刷屏。

### 说明

- Python 3.15 语法迁移复查：带 `as` 的多异常 `except (A, B) as e:` 仍须保留括号（PEP 758
  只允许不带 `as` 时省略括号），现有 3 处是正确写法，不改。

## 1.2.12-pre（Remielle / 1.3.0 预发布）— 2026-12-15

> **预发布**：这一版把上一轮挖下的几处坑填掉并清掉历史包袱：`repair.zip` 生成链路可自愈，
> 设置 / 更新页卡顿的多处根因修复，启动台搜索与 `pypinyin` 整体移除、只在「开始菜单选取」
> 里保留按名称的 Unicode 正则过滤，三大超长模块拆成 mixin，依赖与 Python 3.15 语法全面
> 对齐，CI 升到 Node.js 24 世代的 actions。资产仍为 `RinLauncher.zip`，不提供安装器、未签名。
>
> 说明：自本版起「拼音搜索 / 启动台编辑页搜索」与 `pypinyin` 已整体删除，历史段落中与它们
> 相关的记载只作为版本归档保留，不再代表当前行为。

### 修复

- **`repair.zip` 没有生成**。安装脚本原来用单次 `Move-Item` 落盘，一旦被实时防护或旧文件占用
  打断就只写一行 `repair-failed` 且没人读；残留的 `repair-next.zip` 又会被下次启动的
  autoclean 当作垃圾删掉。现在：安装脚本改用 `[System.IO.File]::Copy(..., $true)` 覆盖
  写并重试 3 次、校验字节长度，失败写 `repair-failed` / 缺包写 `repair-skipped`；
  `cleanup.UPDATE_FILES` 不再包含 `repair-next.zip`（手动清理与启动清理都不碰它）；
  启动时若安装目录缺 `repair.zip`，会从 updates 里的本次下载包 / 旧版更新器留下的
  `RinLauncher-<版本>.zip` / 残留 `repair-next.zip` 中校验出「当前版本的完整发布包」补生成；
  更新结果日志里的 `repair-failed` 会明确提示到更新页，不再静默。
- **设置界面 / 更新页卡顿明显**。三个根因一起处理：`getRuntimeInfo()` 每次实例化「关于」页
  都会重新执行 WMI caption 查询与 git 子进程（多则几百毫秒），现在进程内缓存并在启动
  9 秒后后台预热 WMI；设置窗口把 RinUI `pushEnter` 的 667 ms 过渡压到 200 ms；启动后
  窗口预热、配置监听、任务计划查询、更新检查都往后错开（2.5 / 6 / 8 / 14 / 18 s 或 16 s），
  系统控制条轮询 2 s → 3 s。本机 offscreen 实测：关于页实例化 250 ms+ → 13 ms，
  设置窗口首次创建 1374 → 901 ms，小窗首次创建 1124 → 656 ms。
- **开始菜单选择框的 Unicode 文本乱码 / 匹配错误**。`start_menu._decode()` 原来把
  `utf-16-le` 排在 `mbcs` 之前，GBK / CP1252 等系统代码页输出只要字节数为偶数就会被
  「成功」解成 UTF-16 乱码（`启动` 变怪字）；现在只在有 NUL 字节或 BOM 时才按 UTF-16
  解码，其余严格 UTF-8 → 系统 ANSI → latin-1。`Get-StartApps` 强制控制台 UTF-8 输出。
- **重复写盘触发实时防护顿挫（360 国际版偶发卡顿）**：`config.yaml` 内容没变不再落盘也
  不再轮转备份；`config.yaml.bak.*` 轮转至少间隔 5 分钟；RinUI 每次窗口激活的
  `save_config` 内容未变直接跳过。不改系统安全设置、不检测也不绕过任何安全软件，
  只减少无意义的子进程 / 脚本与文件写入触发。
- 更新完成提示、修复失败提示与 `repair.zip` 重新生成的状态都写进启动日志；关闭
  `StartMenuDialog` 时 `ConfigManager` 已为 null 的绑定 TypeError 也补了判空。

### 移除与重做

- **启动台搜索整体砍掉**：删除 `rin_launcher/search.py`、`ConfigManager.searchSlots()`、
  `qml/components/SlotSearchResults.qml` 与启动台编辑页顶部搜索框（`slotSearchField`）。
- **开始菜单选取功能改为按名称的简单正则搜索**：`start_menu.filter_apps()` +
  `ConfigManager.searchStartMenu()`，只匹配应用名称，Python `re.IGNORECASE` 原生
  Unicode 安全；空模式返回全部；非法正则（如单个 `(`）按字面量回退并在搜索框下方提示
  「正则表达式无效，已按普通文本匹配」。
- **`pypinyin` 及配套内容全部移除**：`requirements.txt`、`pyproject.toml`、
  `build_nuitka.py` 的 `--include-package-data=pypinyin`、鸣谢页、测试与文档现行描述
  均不再引用，不留兼容层。

### 工程

- **依赖对齐**：`requirements.txt` 与 `pyproject.toml` 同步为本机实测下限
  （PySide6>=6.12.1,<6.14、PyYAML>=6.0.4、pynput>=1.8.2、watchdog>=7.1.1,<8、
  pywin32>=312、pycaw>=20260927、comtypes>=1.5.0、WinRT 10.0.28000.2957）。
- **拥抱 Python 3.15 语法**：93 个文件去掉冗余的 `from __future__ import annotations`
  （PEP 649 起注解默认惰性）、44 处 `except (A, B):` 改写为 PEP 758 的无括号写法、
  类型别名改用 PEP 695 `type` 语句，并按 py315 目标跑通 ruff `UP` 规则。
- **模块拆解**（QML 接口名全部不变）：
  `config_manager.py` 2297 → 1303 行，拆出 `config_launcher.py`（LauncherMixin，启动台槽位 /
  图标 / 存储）与 `config_system.py`（SystemMixin，恢复 / 重启 / 更新通道入口）；
  `updater.py` 1618 → 1372 行，拆出 `updater_scripts.py`（PowerShell 脚本模板）与
  `updater_repair.py`（repair.zip 校验与自愈）；`main.py` 1219 → 1092 行，拆出
  `main_support.py`（日志 / 崩溃钩子 / 内嵌字体 / 托盘桥）。
- **性能与 UPX**：UPX 继续只压主 exe 的 `--best`（此前 A/B 已证 `--lzma` 解压更慢，
  为冷启动不回头；不压 `.pyd` / Qt DLL、不启用 `--upx-all` 的 CFG 红线不变）；
  启动阶段通过缓存、延迟预热与去重写盘缩短首帧与切页等待。
- **CI**：`actions/checkout@v4 → v7`、`actions/setup-python@v5 → v7`、
  `softprops/action-gh-release@v2 → v3`（Node.js 20 过期问题的根治），作业加 30 分钟
  超时，pip 关闭版本检查。本版本 QML 文件 58 个（少了 SlotSearchResults），
  qmllint 与 `check_qml_load` 仍全绿。
- **文案与排版**：开始菜单选择框占位与提示改成正则语义，空结果提示分两种；鸣谢页去掉
  pypinyin；更新页 / README / ROADMAP / AGENTS 同步本版行为说明。

## 1.2.11-pre（Remielle / 1.3.0 预发布）— 2026-12-12

> **预发布**：修掉托盘点击无响应与 Win10 小窗方角白底，更新通道拆成三档、自动更新
> 拆成四档，修复机制改用安装目录里的一份 `repair.zip`，新增 autoclean 清理入口，
> 设置与编辑窗口首次打开明显变快。资产仍为 `RinLauncher.zip`，不提供安装器、未签名。

### 修复

- **托盘左右键都没反应**。右键菜单在 1.2.10 从原生 `QMenu` 换成 QML 浮层时，Python
  侧用 `QMetaObject.invokeMethod` 调 QML 里定义的 JS 函数 —— QML 的松类型参数是
  `QVariant`，`Q_ARG(int, …)` 匹配不上时调用**静默失败**，连日志都没有。改成
  `TrayMenuBridge` 信号加 QML `Connections`。另外补两条兜底：托盘挂一个隐藏 `QMenu`，
  用 `aboutToShow` 收右键（不依赖托盘消息窗口）；浮层窗口从 `Qt.Popup` 改成 `Qt.Tool`
  （Popup 一失去 active 就自动关闭，而托盘右键时前台窗口是别人的）。启动日志新增
  `Tray diagnostics:` 一行：`elevated=true` 说明程序以管理员身份运行，Windows 会拦截
  任务栏投递的托盘点击消息 —— 这是「图标在、左右键全哑」的系统级原因。
- **Win10 小窗四角仍露一圈方角白底**。两个独立原因：其一，`_window_backdrop()` 里
  「启动台走 Acrylic」的判断排在「Win10 不铺材质」前面，`show_compact()` →
  `_settle_backdrop()` 每次显示都把刚降级掉的材质重新铺回去，1.2.10 的修复在真机上
  等于没生效；其二，DWM 会给顶层窗口画一圈非客户区边框，`SetWindowRgn` 裁不掉它，
  而能把这圈填透明的 `DWMWA_BORDER_COLOR` 只有 Win11 有。现在 Win10 上
  `_window_backdrop()` 一律返回 `None_`，并新增 `effects.disable_dwm_frame()`
  （`DwmExtendFrameIntoClientArea` 全 0 加 `DWMWA_NCRENDERING_POLICY=DISABLED`），
  QML 卡片颜色也强制 `alpha = 1`。Win11 行为完全不变。
- **设置 → 存储的拼音搜索验收一直空跑**。`scripts/verify_ui.py` 找的是
  `"LauncherSettingsPage"`，QML 里 `objectName` 实际是 `"launcherSettingsPage"`，
  `findChild` 永远返回 `None`，`report["search"]` 从来没被填过。
- **设置 → 更新整页加载失败（白屏）**。`RiskConfirmDialog.qml` 在 `TextInput` 上写了
  `placeholderText` —— 那是 `TextField` 的属性，`TextInput` 没有，QML 编译期直接报
  `Cannot assign to non-existent property`，整个更新页连带打不开。改用独立 `Text`
  做占位提示。这类错误 `qmllint` 查不出来（它对属性存在性不做类型检查），所以另加
  `scripts/check_qml_load.py`：用真实 `QQmlEngine` 逐个编译 `qml/` 下的文件，接进
  CI、Release 与 pytest 三重门禁。
- **更新页顶部「最新版本」显示成比当前更旧的版本号**。它取的是列表第一条，而列表按
  发布时间排、始终包含全部版本，于是「当前 v1.2.11-pre / 最新 v1.2.10-pre / 已是最新
  版本」三句自相矛盾。现在只在确实存在更高版本时才有值，否则显示「—」。
- **「修复安装（回滚）」的确认文案还在说「用更新前备份覆盖」**。`backup-*` 备份目录
  在 1.2.11 已整体下线，修复实际是从安装目录的 `repair.zip` 解压，文案改成照实描述，
  按钮名也去掉「（回滚）」—— 回滚是页面底部另一条独立流程。
- **抓图验收漏掉鸣谢页、且抓到的页面会慢一拍**。`verify_ui.py` 的页面循环只走到
  `range(8)`，第 9 页（鸣谢）从没被抓过；切页又是异步的，只写 `currentIndex` 时左侧
  高亮立刻变、右侧内容还没跟上，`settings-about.png` 实际存的是存储页。现在按
  `SettingsWindow.currentPageUrl` 轮询到页面真的切过去再抓，9 页全覆盖。

### 变更

- **更新通道三档**：正式版 / 预览版 / 接收全部更新。`stable` 只提醒非 prerelease，
  `prerelease` 只提醒 prerelease，`all` 不按 prerelease 过滤。写进 `appmodset.conf`
  的 `channel`，同时同步 `config.yaml` 的 `updateChannel`；版本列表仍然始终包含全部
  版本 —— 通道只决定自动提醒谁，手动选版本（含回滚）不受影响。
- **自动更新四档**：关闭 / 仅通知 / 下载更新（下次启动时安装）/ 下载并立即安装。
  新增 `autoUpdateMode`，旧 `autoCheckUpdates` 只用于迁移旧配置。`download` 档会把包
  留在 `<数据目录>/updates/pending-install.json`，下次启动提示安装。
- **修复机制改用 `repair.zip`**：每次更新成功后（含手动选本地包），这次用的 zip 会被
  复制成安装目录里的 `repair.zip`，只留一份。`repair.ps1 -Restore` 从它解压覆盖，
  只保留 `data/`、脚本自身与 `repair.zip`，不依赖主程序，可以独立运行。`backup-*`
  那套备份目录与 `restore-backup.ps1` 整体下线。
- **autoclean**：新增 `rin_launcher/cleanup.py`，清理 PyInstaller 时代的 `_internal/`、
  旧备份目录、更新临时文件与缩略图缓存。设置 → 存储与恢复窗口各有一个入口，
  先算出可释放空间再确认。
- **离线包安装前输入确认短语**：必须逐字输入「我确认执行并自担风险」才能继续，
  校验只认去掉首尾空白后的精确相等。
- **Win10 关闭透明度调整**：Win10 上小窗固定不透明（见上），透明度滑杆在这一代系统上
  禁用并给出说明，而不是留一个拖了没反应的控件。
- **鸣谢页退回旧版式**：三张项目卡片回到「左侧名称加一句介绍，右侧官网与许可证两个
  按钮」，去掉卡片上的许可证文本标签与「在本项目的作用」说明，也去掉了整块许可证
  列表，只留一个独立的本项目许可证入口。卡片高度改成跟着内容走，修掉长介绍被底边
  裁切的问题。页底加三行致谢。
- **MiSans 许可换成小米官方 PDF**：`assets/licenses/LICENSE-MiSans.pdf` 取代原来的
  txt，其它项目仍是文本。
- **构建信息区分本地构建**：本地打包时 CI/CD 卡片换成警示卡（非官方分发版本，请到
  Releases 下载官方构建），CI 构建保持原样；新增「构建系统」字段，CI 从 `ImageOS`
  映射（如 `Microsoft Windows Server 2022 Datacenter`），本地读 Windows Caption。
- **启动台编辑页**：去掉和窗口标题栏重复的页面内大标题，顶部改成一条操作栏
  （搜索框铺开、从开始菜单添加、重新加载），两个分组各加一句说明讲清它管什么。
- **U 盘卡片名称最多两行**：占满时省略号收尾，占用信息仍是一行，卡片高度跟着内容走。
- **启动与开窗变快**：三个窗口改成共享同一个 QML 引擎，本机 offscreen 实测依次创建
  小窗 / 编辑 / 设置的总耗时从 3696 ms 降到 1449 ms（编辑窗口 2334 → 840 ms）；
  启动 10 s / 14 s 之后再各预热一个窗口。首次打开设置或启动台编辑的白屏明显缩短。
- **日志**：每次启动写一条 banner 把同一天里的多次运行分开，新增启动分段耗时
  （`[启动] <阶段>：+N ms`）与退出时的告警计数，定位「启动慢 / 首次开窗卡」不用再掐表。

### 其他

- 仓库与工作区清理：删掉 1.2.9 时代遗留的打包产物与 MiSans 字体压缩包
  （其中还带着已废弃的 Regular / Demibold 字重）。
- `AGENTS.md` 补上这一轮踩到的坑：Win10 材质与圆角的调用顺序、DWM 非客户区边框、
  `invokeMethod` 调 QML 函数的静默失败、托盘 UIPI 拦截、`repair.ps1` 的 ASCII 约束。

## 1.2.10-pre（Remielle / 1.3.0 预发布）— 2026-12-09

> **预发布**：关于页新增构建信息与精确系统版本，关于与鸣谢拆成两页，启动台缩放
> 可在「自定义」与「跟随系统」之间切换，修掉 Win10 小窗方角。资产仍为
> `RinLauncher.zip`，不提供安装器、未签名。

### 变更

- **关于与鸣谢拆成两页**：设置侧栏新增「鸣谢」，MiSans / RinUI / Lawnicons 各给
  一段介绍与「在本项目中的作用」，底部四个许可证入口用系统默认程序打开随包原文
  （`assets/licenses/`）。关于页去掉 RinUI 官网按钮，只留项目仓库。
- **关于页显示构建信息**：新增「构建信息」分组，字段来自构建期写入
  `install-manifest.json` 的 `build` 对象。排版照 Inkeys 的「自动构建详情信息」：
  左对齐单列、等宽、空行分组，顶部两张可跳转卡片。CI 构建显示 `CI/CD` 链接与
  「CI 构建」；用户本地打包显示「本地构建」且不出链接；源码直接运行整组隐藏。
- **系统版本改用 WMI Caption**：注册表的 `ProductName` 在部分机器上仍写
  `Windows 10`（本机就是），现在以 `Win32_OperatingSystem.Caption` 为主、注册表兜底，
  输出形如 `Windows 11 教育版 Insider Preview(Build 26340.10147)`。
- **启动台缩放加开关**：`windowScaleMode` 取 `custom` / `system`。`system` 时自定义
  百分比不参与计算，缩放固定 1.0，尺寸完全交给 Windows DPI。
- **Win10 小窗圆角**：根因是 Acrylic 由 DWM 单独合成、不遵守 `SetWindowRgn`，
  region 只裁掉内容层，四角仍露直角色块。现在 Win10 上主动把材质降级为不透明，
  让 QML 卡片自身的 radius 成为唯一圆角来源。`region_geometry()` 抽成纯函数，
  按 DPR 换算物理像素并把半径钳在 `min(宽, 高) // 2` 以内，避免画出两端尖的梭形。
- **启动台编辑窗口去掉侧栏**：单页内容不需要导航，退回 `FluentWindowBase`，
  标题栏样式与设置窗口保持一致。
- **UPX 压缩范围**：新增 `--upx-all` 开关，可把 Qt DLL / 插件一并压掉。本机 A/B
  实测（交替测量、8 样本取中位数）payload 从 143.8 MB 降到 102.2 MB、冷启动从
  1552 ms 降到 932 ms，但它必须用 `--force`，而 Qt 6.12 的 DLL 都带 Control Flow
  Guard，强制压缩会丢掉 CFG 标记 —— 属于安全缓解退化。**发布构建不启用它**，
  `RinLauncher.zip` 仍只压主 exe，`--upx-all` 仅留作本地体积实验。
- **文档精简**：ROADMAP 从 182 行压到 115 行（-36.8%），README / AGENTS 删掉重复
  叙述与过期数据；ROADMAP 顶部「当前开发线」与退出标准里的体积门禁口径一并修正。

### 已知事项

- MiSans 的 `usWeightClass` 用非标准刻度：Thin 150、ExtraLight 200、Light 250、
  **Normal 305**、Regular 330、Medium 380、Demibold 450、Semibold 520、Bold 630、
  Heavy 700。注意 `Normal` 比 `Regular` 还细，想要更饱满的正文不能用它。
- Win10 上「圆角」与「亚克力」不可兼得：DWM 合成的材质不遵守窗口 region，
  本版选择圆角优先，Win10 小窗走不透明底色。
- Win10 22H2 仍未真机复测。

## 1.2.9-pre（Remielle / 1.3.0 预发布）— 2026-12-07

> **预发布**：运行时升到 Python 3.15.2，界面字体换成 MiSans 常规字重，启动台缩放改成整块界面一起缩放。

### 变更、修复与构建

- **运行时升到 Python 3.15.2**：`requires-python` 提到 `>=3.15`，CI 两个 workflow 的
  `python-version` 同步改成 `3.15`。Nuitka 从 4.3.5 升到 4.4.1（4.4.1 才把 3.15 移进正式支持
  列表），PySide6 升到 6.12.1，ruff 的 `target-version` 改成 `py315`。
- **字体换回 MiSans 常规字重**：1.2.8-pre 误用了 MiSans L3 —— 那个文件只含生僻字，正文全部回落
  宋体。本版改为 Regular / Demibold / Bold 三个 OTF，正文、卡片标题、加粗各自命中对应字重。
  随包附 `LICENSE-MiSans.txt`，关于页也加了一条 MiSans 鸣谢（许可协议要求注明）。
- **启动台缩放改为整体缩放**：设置 → 窗口 → 启动台缩放现在同时改窗口尺寸、格子、字号、间距、
  圆角、迷你条和右键菜单。以前只乘了格子边长，设置页写的「只放大格子与字号」和实际行为还对不上。
- 删掉 6 个只定义、没人调用的函数：`atomic_write_bytes`、`_app_command`、`_query_task_exists`、
  `disable_process`、`reset_process`、`run_on_startup_enabled`。
- zip 体积门禁从 75 MiB 提到 100 MiB：三个 MiSans 字重共 19.7 MB。
- `requirements-build.txt` 只留 `nuitka>=4.4.1`。`ordered-set` 与 `zstandard` 在 `rin_launcher/`、
  `scripts/` 里都没有 import，`zstandard` 也只挂在 Nuitka 的 onefile / app 模式上，本项目用 standalone。

### 已知事项

- MiSans 的 `usWeightClass` 是 330 / 450 / 630，不是标准的 400 / 600 / 700。QML 里想要 Demibold
  得写 `font.weight: 450`，写 `Font.DemiBold`（600）会命中 Bold。
- RinUI 内部组件仍用 `Font.DemiBold`，那部分文字会落到 Bold，比设计稿粗一档。
- Win10 22H2 仍未在本轮复测，正式验证以 CI 产物为准。

## 1.2.8-pre（Remielle / 1.3.0 预发布）— 2026-11-30

> **预发布**：1.3.0 早期预览版，代号改为 **Remielle**。随包内置 MiSans L3 字体，新增「窗口」
> 设置分类，并修掉一批实际使用中暴露的问题。

### 新增

- **内置 MiSans L3 字体**：`assets/fonts/MiSans-L3.otf` 随包分发，启动时注册为界面默认字体，
  并把 RinUI 硬编码的 `Microsoft YaHei` / `Segoe UI` 映射过去，不再依赖系统是否装了雅黑。
  取不到字体文件时静默回落系统字体。
- **设置 → 窗口**：新分类，包含启动台界面缩放（80% – 140%，只改格子与字号，不改窗口尺寸）与
  从「个性化」拆出的贴角、X / Y 轴偏移。
- **开始菜单命名**：条目名一律取 `.lnk` 文件名（`Deepseek.lnk` → `Deepseek`），不再优先用
  快捷方式里的 Description；卸载 / 帮助类条目的过滤仍看 Description。

### 修复

- **自启动显示错乱**：设置页的启动方式下拉改为显示配置里的期望值，不再拿系统探测值当选中项。
  以前重启后系统状态还没预热，会把已生效的「管理员自启动」显示成「关闭」。同时新增 `known`
  标记，未探测完不再误报启动项失效。
- **安装完整性校验卡死**：逐个文件算 sha256 搬到后台线程，界面显示「正在校验… N%」并禁用按钮。
- **UWP 图标取不到**：取不到图标时不再把空结果写进缓存（以前一次失败就永久取不到）；清单读不
  出来时从包目录挑最大的 Logo 类 PNG 兜底；包仓库注册表改为先读 HKLM 再读 HKCU，机器级预装
  应用的图标也能找到。
- **关于与鸣谢**：主体排版回滚到 v1.1.0 的旧版式（含各依赖项目的简介），1.2.7-pre 新增的
  Exe / Install / Startup 诊断收进可折叠区域。

### 构建与已知事项

- zip 体积门禁从 55 MiB 提到 75 MiB：内置字体占约 14 MB，这是本版体积上升的唯一原因。
- 裁掉 Qt 非中文翻译（`*.qm`），只保留 `qt_zh` / `qtbase_zh` / `qtmultimedia_zh`；
  `--nofollow-import-to` 增加测试与开发工具链（`tests` / `_pytest` / `ruff` / `setuptools` /
  `pip` / `wheel` / `pydoc` / `doctest`），减小发布包体积。
- Win10 22H2 冻结包仍未在本轮复测，正式验证以 CI 产物为准。
- 界面缩放对迷你模式的工具条尚未生效，只影响完整启动台的格子与字号。

## 1.2.7-pre（1.3.0 预发布）— 2026-11-24

> **预发布**：修复 Nuitka 迁移后暴露的启动路径问题。旧快捷方式 / 任务计划指向的 `python.exe`
> 已经不存在，导致管理员自启动、重启、更新和通知注册全部拿着一个坏路径。

### 根因

Nuitka standalone 会把 `sys.executable` 设成「安装目录 + 构建时 Python 的文件名」，也就是
`<安装目录>\python.exe`，而不是 `RinLauncher.exe`。这个文件根本不存在——**即使正常双击
RinLauncher.exe 也会命中**；从改名副本、8.3 短路径或 PyInstaller 时代留下的 `python.exe`
快捷方式启动时还可能指向别处。这不是旧的 PyInstaller 残留，而是 Nuitka standalone 的默认行为。
之后所有「再启动一个自己」的逻辑都会复制这个坏路径：管理员自启动任务 / 注册表、重启辅助脚本
（表现为「关掉后再也没起来」）、更新修复脚本、系统通知的开始菜单快捷方式。

### 修复

- **启动路径归一**：新增 `runtime.launch_target()` / `runtime.adopt_canonical_executable()`。
  冻结包启动时（包括正常双击）优先认安装目录下的 `RinLauncher.exe`，把 `sys.executable` 改回它。
- **全部改用归一后的路径**：自启动命令与任务创建、重启辅助脚本、提权辅助进程、更新 / 修复脚本
  的 `-Exe`、通知快捷方式注册，都不再直接信任 `sys.executable`。
- **启动诊断**：启动日志新增 `Runtime: frozen=… exe=… raw=… image=… argv0=… app_dir=… launch=…`；
  `raw` 是归一旦前的原始 `sys.executable`（通常就是坏掉的 `<安装目录>\python.exe`）。新增隐藏
  入口 `--runtime-info=<路径>`，把同一份信息写成 JSON。
- **关于页诊断**：复制诊断信息里增加 `Exe` / `Install` / `Startup` 三项，下次再遇到「启动项指向
  旧路径」可以直接看出来。
- **启动项失效提示**：设置里开了自启动、系统里却没有（或仍指向旧程序）时，启动 12 秒后弹一次
  警告，提示到「设置 → 通用 → 启动方式」重新选择。
- **资源路径**：`assets/` 从 `runtime.bundle_root()` 取，不再依赖 `__file__`。

### 发布流程与维护

- 冻结包冒烟新增两项：`--runtime-info` 验收正常启动路径；把 exe 复制成 `python.exe` 再启动，
  验收归一逻辑真的把 `sys.executable` 改回 `RinLauncher.exe`。CI 会直接拦住这类回归。
- 清掉本地 2.3 GB 旧构建残留（1.2.4 的 `dist/`、UPX 试验包、旧 zip），避免手工测试误用旧产物。
- 新增运行期路径、归一逻辑、自启动命令、重启目标、启动项提示的回归测试，全量测试 232 项通过。
- 退出时不再刷 `Signal source has been deleted`：启动方式的后台刷新线程在退出前等完，回调侧对
  已析构的 `ConfigManager` 直接跳过（新增 `tests/test_startup_refresh.py`）。同时修正接手指南里
  已过时的 `appmodset.conf` 抢锁说明与两处 zip 体积数字，Roadmap 的模块行数改成本次实测值。

### 已知事项

- 已经被旧版本写成 `python.exe` 的任务 / 注册表项不会自动删除；本版会把它标记为失效并提示，
  重新选择一次启动方式即可覆盖为 `RinLauncher.exe`。
- Win10 22H2 冻结包仍未在本轮复测，正式验证以 CI 产物为准。

## 1.2.6-pre（1.3.0 预发布）— 2026-11-24

> **预发布**：1.2.5-pre 之后的一轮综合修复，重点是重启与管理员自启动、小窗右键菜单、图标清晰度
> 和更新残留清理。

### 修复

- **重启流程补强**：重启辅助脚本最多等旧进程 60 秒（原来 30 秒）；拉起新进程后观察 1.5 秒，
  提前退出自动重试（最多 5 次）；等待超时不再硬拉起新实例，避免撞单实例锁后静默退出。全过程写
  `%TEMP%\rinlauncher-restart-<pid>.log`。
- **退出顺序**：软件内重启、提权重启、恢复模式重启改为先返回 QML 栈，再由
  `QTimer.singleShot(0, quit)` 退出事件循环，旧进程不再迟迟不释放单实例锁。
- **管理员自启动校验**：不再只看任务是否存在。读取 `schtasks /XML` 与 `HKCU\...\Run`，校验启动
  命令是否指向**当前**程序；更新 / 移动目录后，指向旧 `python.exe` 或已删除 exe 的任务显示为失效。
- **源码模式自启动**：写一个 `startup-launcher.py` 作为入口，绕开 `Run` 值没有工作目录的问题。
- **恢复模式不再被旧实例拦截**：抢单实例锁之前合并数据目录里的 `appmodset.conf` 覆盖值；只读
  安装目录（如 Program Files）下的 `recovery==true` 也能第一时间生效。

### 小窗菜单、图标与清理

- **右键菜单回归**：10 个快捷方式格子支持「运行 / 管理员运行 / 编辑」；固定存储卡支持
  「打开 / 编辑」；U 盘卡支持「打开 / 刷新」；系统控制条等其它卡片保持不弹菜单。「编辑」会直接
  打开启动台编辑页并定位到对应槽位。
- **菜单坐标**：统一用 `mapToGlobal()` 取屏幕坐标，去掉二次窗口偏移；菜单已打开时再次右键只关闭
  旧菜单；靠近屏幕边缘时自动翻转并夹在可用区域内。
- **菜单偶发全透明**：菜单改用不透明窗口底色，主题颜色为空 / 非法时回退固定深色；Win11 交给
  DWM 裁圆角，Win10 用窗口 region 裁剪。
- **开始菜单 / UWP 图标**：按真实像素面积选择最大变体（`Square150` / `Square44` / `Logo` 汇总），
  不再按文件名猜尺寸。
- **图标最小尺寸**：所有从 exe / dll / lnk / UWP 提取的图标，以及开始菜单缩略图，至少落成
  128×128 PNG；高分屏小窗与编辑页不再发虚。
- **更新残留清理**：启动时清掉下载 zip、旧 `apply-update.ps1`、staging / rollback 目录、超过
  2 份的 `backup-*` 和超过 5 份的更新结果日志；`update-in-progress.json` 保留给恢复流程。
- 托盘右键菜单改为 Fluent 风格的间距、悬停色与分隔线；迷你条的存储 / U 盘卡片补上下内边距。
- 缩略图清理延后 6 秒、自动备份延后 8 秒，避开小窗首帧，减少冷启动 IO。

### 维护与已知事项

- 新增重启辅助脚本拉起 / 超时、任务 XML 解析、启动命令匹配、128 图标、UWP 最大变体、缩略图、
  更新残留清理的回归测试，全量测试 215 项通过。
- 旧版创建的管理员自启动任务如果指向不存在的 `python.exe`，本版只标记失效，不会擅自修改系统
  任务；请在设置里重新选择一次「管理员自启动」。
- Win10 22H2 冻结包尚未在本轮复测，正式验证以 CI 产物为准。

## 1.2.5-pre（1.3.0 预发布）— 2026-11-24

> **预发布**：修复 1.2.4-pre 暴露的重启与设置导航问题，作为 1.3.0 的第二个公开验证版。

### 修复

- **重启后不再「关掉就没了」**：重启辅助脚本改为等待旧进程真正退出（最多 30 秒）再拉起新进程，
  而不是固定睡 2 秒。退出时停托盘 / 热键 / 配置监听较慢时，新进程不会再撞上单实例锁后静默退出。
  软件内重启、提权重启、更新后重启和恢复模式重启共用这条路径。
- **源码模式重启走对入口**：不再把 `sys.argv[0]` 当脚本路径（`python -m rin_launcher.main` 下会
  指向不存在的仓库根 `main.py`），统一改为 `-m rin_launcher.main`。
- **恢复模式标记持久化**：重启到恢复模式前先写 `recovery==true`（并清掉 `failsafe`），自动拉起的
  新进程仍是恢复进程；只有恢复窗口里的「继续使用」才写回 `recovery==false` / `failsafe==false`。
  写盘失败时明确提示并取消重启，不再出现「重启后配置被重置为正常模式」。

### 设置与界面

- **左侧导航改为标准 WinUI 3 NavigationView**：展开 280px / 折叠 48px，左上角汉堡按钮，20px
  图标 + 16px 间距文字，40px 导航项，选中项圆角胶囊 + 左侧强调条，折叠时显示图标与悬停提示；
  底部显示当前版本。
- **设置页排版统一**：内容标题与分类页卡片共用同一套宽度 / 居中公式，标题不再比卡片多偏 8px；
  最小窗口调整为 900×620，280px 导航展开时仍保留足够内容宽度。
- **窄窗口适配**：更新页的版本号、更新状态和操作按钮在 280px 导航展开时仍能完整显示；分类页
  底部统一留白，最后一张卡片不再贴边。
- 新增重启目标（源码 / 冻结）与恢复标记持久化的回归测试；重启辅助脚本的「等待旧 PID」行为纳入
  源码级测试。

## 1.2.4-pre（1.3.0 预发布）— 2026-11-23

> **预发布**：1.3.0 的 Nuitka 打包验证版，不是稳定版。更新仍走 `RinLauncher.zip`，不提供安装器；
> 未签名，SmartScreen 提示属预期。

### 打包

- **全面迁移到 Nuitka**：发布链从 PyInstaller onedir 切到 Nuitka standalone，产物仍是
  `dist/RinLauncher/` + `RinLauncher.zip`，自更新资产名不变。
- 新增 `rin_launcher/runtime.py`：统一识别 PyInstaller / Nuitka / 源码三种运行形态，修正 Nuitka
  下 `sys.frozen` 缺失导致的资源路径和 `data/` 落点问题。
- 构建后裁掉未使用的 Qt 模块（WebEngine、3D、Charts、OpenGL 软件兜底等）；主 exe 用 UPX
  `--best` 压缩（Qt DLL 的 A/B 会显著拖慢冷启动，未压）；本机 zip 从 71.4 MB 降到约 51.8 MB。
- `pypinyin` 改为首次搜索时懒加载，启动路径少约 200 ms；冻结包冷启动中位数约 1.05 s（本机基线
  约 1.13 s）。
- CI 改用 `scripts/build_nuitka.py` + `scripts/build_zip.py`，仍执行 Ruff、Pytest、QML lint、
  冻结包冒烟、清单校验与升级覆盖测试。
- 新增单实例 `quit` 命令与 `RinLauncher.exe --quit`：安装 / 卸载 / 升级前可让运行中的实例在
  2 秒内正常退出；`show` 行为保持不变。
- 修复短命本地套接字在 Windows 上偶发丢失命令的问题（发送端泵事件直到写完）。
- 更新页拆分：顶部版本栏负责状态与检查 / 下载 / 安装；回滚列表独立放到页面底部，只列出低于
  当前版本的 Release。
- 修复 `ctypes.wintypes.SHELLEXECUTEINFOW` 在 Python 3.14 不存在导致的提权 / 管理员自启动
  `AttributeError`。
- 版本号、更新日志与预发布标记同步到 `1.2.4-pre`；更新列表能正确识别预发布。

## 1.2.3（1.2.x 维护线）— 2026-11-18

> 维护版：把 U 盘入口恢复成固定的内置卡片。

- **U 盘卡片固定回来**：存储区固定「存储位置 + U 盘」两张卡，U 盘不再占用配置槽位，不能增删改，
  也不会因为配置缺项而消失；没插盘时保留灰卡。
- **老配置清理**：`kind: usb` 的槽位读入时自动丢弃，其余槽位不受影响。

## 1.2.2（1.2.x 维护线）— 2026-11-14

> 稳定性维护版：修 Win10 材质与圆角、系统强调色、配置持久化、热重载、更新回滚与后台 EcoQoS。
> Win11 现有视觉与交互不变。

### Win10 显示

- **设置 / 编辑 / OOBE / 恢复窗口不再全透明**：`_pin_rinui_backdrop()` 先 `init_config()` 再写
  `RinConfig`，Win10 钉 `none`、Win11 钉 `mica`；只在值变化时写盘。
- **启动台方形 Acrylic 边框**：Win10 用 `SetWindowRgn` 按 `surfaceRadius` 裁剪窗口，尺寸 / 形态 /
  DPI 变化后重设；裁剪失败自动关闭 Acrylic 走不透明回退。
- **材质失败兜底**：DWM 返回失败时 QML 铺一层实色背景，远程桌面 / DWM 关闭时不再出现全透明窗口。
- **`rin_ui.json` 损坏恢复**：启动前校验 JSON，坏文件保留为 `.corrupt-<时间>`，优先从 `.bak`
  恢复；写入不再每次启动重写。

### 系统强调色

- 首选 `UISettings.GetColorValue(UIColorType.Accent)`，失败回退注册表
  `ColorizationColor → AccentColorMenu → AccentColor`。
- 灰阶强调色不再被丢弃；设置页「跟随系统」时色块显示实际系统色。强调色统一为 `#RRGGBB` /
  `#AARRGGBB`，写入前校验。

### 配置与热重载

- `config.yaml` / `appmodset.conf` / 导出导入全部改为原子写；坏配置保留 `.broken-<时间>` 并尝试
  最近备份，不再静默覆盖为默认值。
- `autoBackupKeep`（1–100）、`autoBackupIntervalDays`（1–365）等设置做类型与范围兜底；备份页
  不再因非法值抛异常。
- `appmodset.conf` 非 UTF-8 字节容错；安装目录不可写时所有键回退到数据目录覆盖文件；更新通道
  失败不再「看起来成功、重启变回去」。空启动台不再在第二次启动时自动长出 U 盘槽位。
- 热重载处理 created / moved，真正防抖，并通过 Qt 队列信号回到 GUI 线程；整份配置替换后统一
  重放热键、托盘、启动方式、shell 箭头与主题。
- 小窗路径解析加 TTL 缓存，网络路径跳过容量读取；U 盘 / 磁盘容量文字随刷新更新；重开 OOBE
  不再把管理员自启动降级。快捷方式箭头只把本程序的空白 ICO 视为「已隐藏」，修改前无条件备份原值。

### 更新与恢复

- 更新包携带 `install-manifest.json`（路径 + SHA-256），安装前校验；覆盖前备份当前安装到
  `backup-<时间戳>`，失败自动回滚。
- `updates/update-in-progress.json` 记录复制阶段；中断后启动会提示可在设置页「修复安装（回滚）」。
- 新增 `repair.ps1`：`-Check` 校验安装清单，`-Restore` 用最近备份恢复。设置 → 更新新增
  「安装完整性」检查 / 修复入口。
- **EcoQoS**：新增 `rin_launcher/ecoqos.py`，只对更新检查 / 下载 / 镜像测速 / 任务状态刷新线程
  启用 `POWER_THROTTLING_EXECUTION_SPEED`；GUI、热键、按键录制与键盘回放永不启用，也不使用
  `POWER_THROTTLING_IGNORE_TIMER_RESOLUTION`。「通用 → 权限与维护」新增「后台任务节能（EcoQoS）」
  开关，默认开启；Win10 不支持时静默降级。

## 1.2.1（1.2.x 维护线）— 2026-11-08

> 1.2.x 维护线。这一版的主题是**按职责拆分**：几个已经膨胀到近千行的核心文件被拆成各自单一
> 职责的模块，对外行为与界面一律不变。

### 重构：把大文件拆开

三个文件已经涨到六百到近千行，改一处要滚到屏幕外找另一处，评审基本靠通读。这一版按「一个文件
只回答一个问题」拆开：

| 原文件 | 拆成 | 行数 |
| --- | --- | --- |
| `system_controls.py` | `system_audio.py`（音量，pycaw）+ `system_network.py`（Wi-Fi / 热点，WinRT） | 839 → 327 |
| `CompactWindow.qml` | `CompactStorageRow` / `CompactMiniBar` / `CompactToast` | 965 → 557 |
| `SlotEditorDialog.qml` | `SlotPreviewCard` / `SlotKindSelector` / `SlotTargetFields` | 606 → 407 |

**意义**：COM 公寓、WinRT 异步操作、QML 布局这三种最容易踩雷的东西，现在各自关在一个文件里；
改动的影响面从「整个窗口」缩到「一个组件」。`SystemControls` 暴露给 QML 的属性与槽位签名一个
字没动，所以小窗和编辑器不需要跟着改。

**效果**：`pytest` 142 项全绿，45 个 QML 文件 qmllint 0 错，真机 10 张截图回归通过；无头冷启动
2360 → 2245 ms（OS 缓存冷）/ 1203 ms（热缓存复测），WinRT 工作线程改为懒启动后
`launcher-services` 分段 52 → 27 ms。

### 变更与改进

- **RinUI 改用 pip 0.5.0**：删除内联的 `RinUI/` 目录，`requirements.txt` 与 `pyproject.toml`
  增加 `rinui==0.5.0`；本地补丁清单归档到 `docs/rinui-local-patches.md`。
- **下拉框兼容层**：0.5.0 的 `ComboBox` 用自绘弹层，不再发 `activated`；新增
  `qml/components/RinComboBox.qml` 把 `itemSelected` 转回 `activated`，替换了 9 个文件里的
  20 处调用。
- **依赖升级**：PySide6 6.12.0、watchdog 7.1.0、winrt 投影 4!10.0；给 PySide6 与 watchdog 加上限，
  并补上 `winrt-Windows.Storage.Streams` 声明。
- **依赖去水**：`darkdetect` 本项目零直接引用（由 `rinui` 传递声明），从两个清单里移除。
- **构建护栏**：`build.spec` 对 pypinyin 与 Windows Toast 的 winrt 模块做「缺失即失败」断言，
  避免静默降级被打进发布包。
- **CI**：QML lint 从只在 tag 时跑改到 PR / push 也跑；导入路径改为 pip 安装位置（内联目录已删除，
  旧写法会直接让发布流水线卡住）。`Ruff` / `Pytest` / `QML lint` 三道门禁在 CI 与发布流水线都是
  硬性阻断，跑法与本地完全一致。

- **迷你条容量不再被截断**：96px 卡宽下副标题只放容量数字，「剩余」交给悬停提示。
- **存储占用条平滑过渡**：每 2.5 秒刷新的磁盘占用不再硬跳。
- **无用代码清理**：无引用的常量、方法与属性共 15 处（已交叉核对 QML 与测试）。
- 无头冷启动基准：2360 ms → 2245 ms；热缓存复测 1203 ms。
- WinRT 工作线程懒启动：恢复模式、只开设置页时不再拉起线程与整条 winrt 导入链。

## 1.2.0（Hoshimi Miyabi）— 2026-11-04

> 1.2.0 正式版。收敛启动台交互、补齐开始菜单预览图，并做了一轮瘦身。

- **移除启动台右键菜单**：菜单会随窗口置底 / 失焦乱飘，整体删除；格子编辑、以管理员身份运行
  等入口统一走「更多」菜单与完整窗口。
- **移除无用代码路径**：槽位编辑请求通路、迷你样式分支、隐藏的 Popup 定位辅助函数与已停用的
  mini 样式均已清除。
- **U 盘卡片只显示剩余空间**：迷你模式不再显示「已用百分比」，悬停提示也只留名称与剩余容量。
- **开始菜单预览图全覆盖**：WSL 以及没有 IconLocation 的快捷方式会继续从快捷方式 / 目标程序里
  抽图；磁盘上已有的缩略图在对话框打开首帧就回填，不再先闪一列类型图标。
- **打包体积**：继续裁剪 Qt 可选 QML 模块（虚拟键盘、Dialogs、Particles、Timeline 等）与无用
  插件（TLS 后端、后备 QPA 平台、触摸设备插件）。

## 1.1.15-pre（Hoshimi Miyabi）— 2026-11-04

> 1.2.0 的早期预览版。本版收敛形态、锁死存储行、修好菜单越界。

- **悬浮球模式整体下线**：桌面球、展开入口、全局 Esc / 点外部监听、设置项与三处透明度配置全部
  删除。旧配置里的 `compactMode: floating` 自动迁移为 `mini`。启动台只保留「完整启动台」与
  「迷你模式」两种形态。
- **菜单偏移 / 越界**：菜单位置在 Popup 打开**之前**量尺寸，拿到的是 0，导致「向上展开」「右对齐」
  全错并冲出屏幕。改为打开后再量尺寸，并按主屏可用区域翻转 + 夹紧。
- **编辑窗口偶发亚克力**：RinUI 的 WinEventFilter 会在窗口激活时把全局 `RinConfig["backdrop_effect"]`
  刷给所有窗口，旧配置残留的 acrylic 会把编辑 / 设置窗口染成亚克力。启动时把该值钉死为云母，并在
  每次建窗后按角色重铺。
- **存储行钉死**：存储位置卡与 U 盘卡不能新增、删除、移动，也不再打开编辑器；固定位置的路径仍可
  在设置页修改（UI 与后端双重拦截）。
- **OOBE 完善**：第一步直接选形态（两张大卡片），第二步补「启动台形态」与「开机自动启动」，第三步
  给出本次设置摘要；文案与流程去掉悬浮球。
- **追加修复：菜单仍然偏移 / 越界**：QQC2 `Menu`（含 `popupType: Window`）在置底、不抢焦点的小窗上会被 Qt
  立即关闭并把 x/y 重置成 0。改为自绘独立窗口（`CompactMenuWindow`），尺寸、定位与失焦关闭全部
  自己掌控。
- **开始菜单卡在加载并拖卡界面**：全量扫描实测 **12 秒**，而每次打开对话框都强制重扫；缩略图每
  45ms 批量刷新还会触发整表重建。现在改为磁盘缓存秒开（暖启动 0.3s）+ 后台强制刷新 + 缩略图关窗
  后再生成 + 加载态独立信号 + 20 秒超时兜底。
- **`appmodset.conf` 不再随包**：首次启动由 `app_mode.load()` 自动生成，覆盖式升级保留旧文件，
  不再每次更新都重走 OOBE。

## 1.1.13-pre（Hoshimi Miyabi）— 2026-11-04

> 1.2.0 的早期预览版。修复 1.1.12 启动即崩，以及两处菜单被窗口裁切。

- **首次启动直接报错**：确认弹窗改成顶层 `Window` 后仍被当作 Item 塞进窗口的 `content` 列表，
  `FluentWindowBase` 拒绕加载（`Cannot assign object of type ConfirmDialog to list property
  "content"`）。改用属性承载实例后，启动台、设置、编辑、恢复、引导五个窗口都能正常打开。
- **恢复窗口创建函数被误删**：`show_recovery()` 调不到 `create_recovery_window()`，点「恢复模式」
  会直接抛 `AttributeError`。
- **迷你条 / 悬浮球的「更多」菜单显示不全**：窗口只有 404×56 / 72×72，Item 类型的菜单会被窗口
  裁掉。菜单改为独立弹出窗口，并按主屏可用区域翻转、夹紧。

## 1.1.12-pre（Hoshimi Miyabi）— 2026-11-03

> 1.2.0 的早期预览版，继续以 Pre-Release 发布。本版重做启动台的材质、边框与确认弹窗。

- **启动台灰色不透明**：系统 Acrylic 只在激活窗口上绘制，置底、不抢焦点的桌面挂件用它永远是一块
  实色。启动台改用不挑激活状态的 AccentPolicy 亚克力模糊，并在窗口真正可见之后补设一次 DWM 属性。
- **三种形态多出一圈边框**：卡片与系统控制条不再绘制 1px 描边，窗口的 `DWMWA_BORDER_COLOR` 也
  显式设为无边框。
- **材质按窗口角色固定**：启动台恒为亚克力，设置 / 引导 / 编辑 / 恢复窗口恒为经典云母；个性化页的
  「材质模式」改为说明文字。
- **确认弹窗独立化**：确认框不再是小窗里的自绘遮罩，而是屏幕居中、置顶的独立窗口，支持回车确认与
  Esc 取消。提权确认与退出确认一并迁过去。
- **三形态视觉统一**：迷你条胶囊化、存储卡片按张数自适应宽度、悬浮球与展开按钮补齐悬停反馈。

## 1.1.11-pre（Hoshimi Miyabi）— 2026-11-03

> 1.1.11 仍是 1.2.0 的早期预览版，继续以 Pre-Release 发布。本版将运行与构建环境统一切到
> Python 3.14。

### 新增

- **迷你模式**：小窗「更多」菜单可切到单行工具条，依次显示前三个固定应用（仅图标）、固定存储
  位置、U 盘快捷开关和「…」菜单；编辑入口收进「…」。
- **悬浮球模式**：右下角置底、无焦点、不可拖拽的圆形入口；点开后依次是完整模式、迷你模式与更多
  菜单。支持 Esc、点外部或再次点击收起。
- **首次启动 OOBE**：三步引导（认识三种形态 → 基本设置 → 完成），可跳过，也可从设置 → 通用重新打开。
- **`appmodset.conf`**：取代 `channel.txt`，作为首次运行、正常启动、故障安全、调试、发布通道与
  恢复模式的单一来源；支持 `#` 注释。旧 `channel.txt` 会自动迁移一次并保留原文件。
- **窗口位置与偏移**：个性化页可选择左下 / 右下贴角，并用 X / Y 像素偏移微调。
- **三套形态独立透明度**：完整启动台、迷你条与悬浮球可分别调节；检测到 Wallpaper Engine 时自动
  改用 Acrylic，让动态壁纸叠层透进来。
- **开始菜单异步扫描与缩略图**：选择器不再卡住界面；所有类别的条目都会生成持久化缩略图缓存。
- **系统通知快速注册**：创建带 AUMID 的开始菜单快捷方式并立即发送测试通知。
- **RinUI Toast**：设置、启动台编辑与恢复窗口补齐应用内轻提示。

### 改进与升级说明

- 固定位置编辑重做为「磁盘 / 文件位置」两种类型；文件位置点击后打开所在目录并选中文件。U 盘入口
  不再允许手动新增或编辑。
- U 盘按物理设备聚合：显示设备型号（如 `TransMemory`）与多分区合并后的总容量，点击时依次打开
  全部分区。
- 安装包 / CI 全面切到 Python 3.14；WinRT 依赖统一到 4.1+，修复旧版 `create_toast_notifier`
  投影的参数绑定问题。
- 发布流程新增严格 tag 格式校验、冻结包恢复窗口冒烟与覆盖式升级演练；更新页增加当前版本 /
  最新版本 / 状态摘要。
- 首次运行只生成空的启动台配置，由 OOBE 引导添加内容。配置格式仍为 `version: 3`，旧槽位与备份
  会自动迁移。从 1.1.10-pre 可以直接覆盖安装，`data/` 不受影响。

## 1.1.10-pre（Hoshimi Miyabi）— 2026-10-29

> 1.1.10 与 1.2.0 共用开发代号 **Hoshimi Miyabi**，以 Pre-Release 发布。从 1.1.9 可以直接用
> 内置更新升级到这一版（配置格式不变）。

- **恢复模式独立成进程**：点「恢复模式」不再只是弹一个窗口，而是主程序退出、重启到一个只加载
  恢复窗口的独立进程。那个进程不建桌面小窗、不装托盘、不注册全局热键、不跑系统状态轮询与静默更新
  检查，关掉恢复窗口就直接退出。入口新增三处：小窗「更多」菜单、托盘右键菜单、`--recovery` 启动
  参数；设置 → 存储与更新页原有的按钮改为「重启到恢复模式」。
- **发布流水线加质量门禁**：`release.yml` 在 PyInstaller 之前先跑 `ruff check`、`pytest` 与
  `pyside6-qmllint`，测试红着的 tag 发不出去。
- **打包体积**：剔除 Qt Quick Controls 里没用到的 Imagine / Material / Universal 三套样式、
  `qmltooling` 调试插件、四种用不到的图片格式插件与全部非简体中文翻译。解压后体积从 183MB 降到
  **167MB**，发布 zip 约 67MB。（Basic / FluentWinUI3 / Windows / Fusion 四套样式必须保留：
  默认 style 解析会依次尝试，少一个就会报 `module is not installed` 并白屏。）
- **`config_manager.py` 拆分**：从 2304 行降到 1990 行。磁盘探测、备份文件操作、图标库分别拆到
  `drives.py`、`backups.py`、`icon_store.py` —— 都是不依赖 Qt 对象的纯逻辑或单一职责类。
- **Python 最低版本提到 3.12**：`requires-python`、ruff target 与 CI / 发布流水线三处统一，不再
  声明一个从未验证过的 3.10。
- **多显示器定位**：小窗改用 `QGuiApplication.primaryScreen()` 的真实可用区域定位。旧实现用
  `Screen.virtualX + desktopAvailableWidth`，算出来的是**虚拟桌面**右边缘，多屏时窗口会跑到最右侧
  那块屏上。主屏切换、分辨率与任务栏变化时会自动重新贴角。
- 配置格式不变（`version: 3`），本版以 Pre-Release 通道发布；从 1.1.9 可用内置更新直接升级。

## 1.1.9-pre（Hoshimi Miyabi）— 2026-10-28

> ## ⚠️ 请手动下载安装这一版
>
> **1.1.6-pre ~ 1.1.8-pre 的内置更新是坏的，装不上。** 这一版修好了，但你手上的旧版本没法自己
> 升上来，所以：
>
> 1. 在 Release 页面下载 `RinLauncher.zip`；
> 2. 退出正在运行的 Rin Launcher（托盘图标 → 退出）；
> 3. 把 zip 里的内容解压覆盖到原安装目录，**保留 `data` 文件夹**（配置、日志、图标都在里面）。
>
> 请不要用旧版本里的「更新」或「离线更新 / 从文件安装」来装这一版 —— 那条路本身就是坏的。

> 1.1.9 与 1.2.0 共用开发代号 **Hoshimi Miyabi**，同样以 Pre-Release 发布。

### 修复

- **更新装不上的根因**：安装脚本用 `encoding="utf-8-sig"` 落盘，而 PyInstaller 冻结包里没有静态
  收集 `encodings.utf_8_sig`（编码器是按名字动态查找的），于是抛
  `LookupError: unknown encoding: utf-8-sig`。脚本根本没写出来，程序既没装更新也没退出。现在改用
  `codecs.BOM_UTF8 + utf-8` 写字节流，并在打包清单里显式收集 `encodings.utf_8_sig` /
  `encodings.utf_8` 兜底。同一个坑也修了「重启 / 提权重启」。
- **安装失败不再静默**：脚本改为 `$ErrorActionPreference = 'Stop'`，每一步都写结果文件
  （`start` / `copy-retry N` / `copied` / `started` / `OK` / `FAIL 原因`）；下次启动时由程序读回，
  把失败原因直接显示在更新页。
- **复制失败会重试，且不会把用户晾着**：文件仍被占用时最多重试 10 次；仍然失败就写 `FAIL` 并把
  旧版本重新拉起来，不会只剩一个空目录。
- **辅助进程没起来就不退出**：启动安装脚本 700ms 后确认它仍在运行，才允许主进程退出；脚本立刻
  退出（解析失败 / 被策略拦截）时留在程序里报错。
- **下载线程不再抛 `Signal source has been deleted`**：退出时的后台下载会自己收手。

### 变更与验证

- **更新页改成「版本列表 → 下载 → 安装」**：下拉列出仓库里全部 Release（含预发布，最多 30 条，
  标注当前版本与无更新包的版本），可以任选一个新版或旧版下载安装。「回滚」不再靠 `old.zip`。
- **彻底删除 `old.zip` 回滚机制**：安装脚本不再打包旧版本，更新页的「上一版本 / 回滚」区块、
  设置 → 存储里的 old.zip 占用与删除按钮、恢复模式里的回滚动作、`rollbackUpdate()` /
  `deleteOldVersion()` 接口全部下线；启动时顺手清掉历史遗留的 `old.zip`、`updates/staging-*` 与
  `rollback-*.zip`。
- 「离线更新」改名为「高级：从文件安装」，并在界面上标注不推荐；「更新通道」改名为「自动提醒
  通道」，它只影响自动检查时的提示，列表里始终包含全部版本。
- 更新失败时更新页新增「错误详情」一行，可一键复制。
- `ruff check rin_launcher tests scripts` 通过；`pytest -q` **132 passed**，含一项**真实执行
  PowerShell 安装脚本**的用例（校验覆盖、保留 `data`、不生成 old.zip、结果文件为 OK、新程序被
  拉起），以及「源码里不许再出现 `encoding="utf-8-sig"`」的回归测试。全部 QML 经
  `pyside6-qmllint` 检查无 `Error:`。
- 真机 `scripts/verify_ui.py`：实际拉取 GitHub Release 列表，9 个版本正常排序、当前版本识别正确。

## 1.1.8-pre（Hoshimi Miyabi）— 2026-10-27

> 1.1.8 与 1.1.7、1.2.0 共用开发代号 **Hoshimi Miyabi**，同样以 Pre-Release 发布。

- **启动台恢复 2 × 5 排版**：1.1.7 让「磁贴尺寸」顺带改变了每行格数（6 格会排成 4 + 2 甚至
  5 + 1），看起来比原来散。现在回到 1.1.6 的规则——5 格以内一行铺满，6–10 格两行平分（10 格
  正好 5 + 5）；三档尺寸只决定格子边长上限。
- **关于页裁切**：主卡片高度写死 112px，加上「开发代号」那一行之后，「项目仓库 / RinUI 文档」
  两个按钮被卡片底边截掉一截。卡片改为按内容撑高。
- **指示性图标全部去掉强调色**：分区标题、存储卡片、磁盘卡片、槽位列表、编辑器预览、开始菜单
  选择器、图标网格、系统控制条（音量 / Wi-Fi / 热点）与恢复模式标题的图标统一改为文字色，强调色
  只留给「选中态」与进度条。托盘 / 小窗里的应用图标本来就是原图，不受影响。
- **代码清理**：通知的类别 / 渠道与配置归一化抽到 `rin_launcher/notifications.py`，
  `config_manager` 不再内联这张表，也有了纯函数级测试；删掉材质固定为云母之后遗留的
  `materialChanged` 信号、`MATERIALS` 映射与相关分支；README 的配置示例同步移除已下线的
  `material` 键，补上 `tileSize`。
- 配置格式不变（`version: 3`），`settings.tileSize` 仍然有效，只是不再影响每行格数。
- `ruff check rin_launcher tests scripts` 通过；`pytest -q` **121 passed**（新增通知模块纯函数
  测试 2 项）；QML 经 `pyside6-qmllint` 检查无 `Error:`；真机实测小窗 6 格为 3 + 3，关于页截图
  完整显示版本 / 代号 / 两个按钮。

## 1.1.7-pre（Hoshimi Miyabi）— 2026-10-27

> 1.1.7 是 1.2.0 的开发预览版，与 1.2.0 共用开发代号 **Hoshimi Miyabi**。

### 新增

- **恢复模式窗口**：独立于设置页的救命通道。可以「继续使用」、以**安全模式**重启（跳过全局热键、
  系统状态轮询与配置监听）、以**诊断模式**重启（日志级别临时拉到 DEBUG），以及打开日志目录、导出
  日志、复制诊断信息、清除临时文件、恢复备份、回滚到上一版本、重置应用设置、重置全部配置。入口在
  「设置 → 存储 → 恢复」，也可以用 `--safe-mode` / `--diagnostic` 启动参数直接进入（不抢单实例锁）。
- **版本回滚**：安装更新前先把当前程序文件打包成 `old.zip`（数据目录除外）；更新页与恢复模式都能
  一键回滚，回滚时又会把当前版本另存为新的 `old.zip`，可以来回切换。
- **通知分类 × 渠道**：「设置 → 通知」把通知分成动作执行 / 更新提示 / 备份与恢复 / 系统与设置
  四类，每类可分别选择应用内提示、托盘气泡与 Windows 原生 Toast。错误与警告永远补一条应用内提示。
- **风险行为库**：保存槽位前检查危险命令（格式化磁盘、删除注册表、改写启动项、动态 PowerShell
  等）、系统目录、开机启动目录与管理员权限动作，命中后弹出二次确认，确认后仍然允许保存。
- **拼音搜索**：启动台编辑页顶部新增搜索框，支持中文、全拼与首字母（如 `qidongtai` / `qdt`）。
- **磁贴三档尺寸**：「设置 → 个性化 → 磁贴尺寸」可选小 / 中 / 大，面板会按宽度自动决定每行格数
  与行数（小 5+1、中 4+2、大 3+3 这类差异是预期行为）。

### 改进、修复与升级说明

- **更新更克制**：下载完成后只发通知并停在「已下载」，安装由用户在更新页手动点击；下载时比对
  GitHub API 提供的 `sha256` digest，结果（通过 / Release 未提供）会显示在更新页。
- 更新提示、系统控制提示分开成独立通知类别；关于页显示开发代号，诊断信息与复制文本一并带上代号；
  设置分类栏新增「通知」，快捷键跳转（托盘 / 标题栏菜单）同步更新。
- 个性化设置页在重载时仍引用已删除的材质下拉，会抛 `ReferenceError` 并中断整个页面的回填。
- 配置格式不变（`version: 3`）。新增 `settings.tileSize` 与顶层 `notifications` 段，旧配置读入时
  自动补齐默认值。新增依赖 `pypinyin`、`winrt-Windows.Data.Xml.Dom` 与
  `winrt-Windows.UI.Notifications`；缺 `pypinyin` 时搜索退化为普通子串匹配，缺 winrt 组件时原生
  通知静默跳过。本版以 Pre-Release 通道发布。
- `ruff check rin_launcher tests scripts` 通过；`pytest -q` **119 passed**（新增通知 / 风险规则 /
  拼音搜索 / 恢复模式测试 11 项）；QML 无 `Error:`；真机四窗口渲染正常，磁贴三档实测每行 5 / 4 / 3 格。

## 1.1.6-pre — 2026-10-27

### 新增与改进

- **按天日志**：日志改写到 `data/logs/log-<年月日>.txt`（如 `log-261026.txt`），自动保留最近
  30 天；「设置 → 存储」可打开日志目录、把最近 30 天日志一键打包成 ZIP 导出，或清理历史日志。
- **备份恢复**：备份页列出全部备份，可逐份恢复或删除；恢复前会先把当前配置存成一份手动备份。
  自动备份支持开关、间隔（1–30 天）与保留份数（4–32 份）。
- **诊断信息**：关于页显示构建通道（Release / Pre-Release）、Python、Qt、Windows Build，并可
  一键复制完整诊断信息。
- **存储清理**：「设置 → 存储」汇总日志、备份与上一版本回滚包的占用，删除前都有确认。
- **退出确认**：小窗「更多 → 退出」会先弹一句「确认退出？查理会想你的。」
- 窗口材质固定为**云母**，Windows 10 或应用失败时自动回退不透明；设置里的材质切换（增强云母 /
  云母 / 不透明）已移除。
- 小窗图标改为黑白灰：不再按强调色着色，只用主次级文字色区分可用 / 停用。
- 磁盘与 U 盘改为实时检测：小窗可见时每 2.5 秒重读一次存储卡片与可移动磁盘槽位，插拔后不再需要
  手动刷新。
- 磁贴点击与动作执行：打开程序、网址、UWP 等动作统一移到后台线程，点击后小窗不再等命令跑完。
- 确认 / 取消文案统一为「动手！」与「先别……」。
- 配置格式不变（`version: 3`），旧配置里的 `material` 设置会在下次保存时自动移除；旧日志
  （`launcher.log`）不再写入；本版以 Pre-Release 通道发布。
- `ruff check rin_launcher tests scripts` 通过；`pytest -q` **108 passed**（新增日志与备份恢复
  测试 8 项）；QML 无 `Error:`。

## 1.1.5 — 2026-10-22

- **UWP 图标**：UWP 应用在开始菜单选择器里只显示通用占位图标。现在直接读包目录里的
  `AppxManifest.xml`，按 AUMID 找到对应 `Application`，再取 `Square44x44Logo` /
  `Square150x150Logo`，并在 `targetsize-*` / `scale-*` 变体里挑最大的普通版本；添加槽位时同步
  存入图标库。开始菜单选择器里的长名称锁定单行，超出部分用省略号。
- **视觉基线**：界面统一以 **RinUI 官方 Gallery** 为基线：页面标题使用 `Typography.Title`，分组
  卡片使用 `Frame` + `windowRadius` + 16px 内边距，悬停态使用 `subtleSecondaryColor`，控件圆角
  保持 RinUI 自带的 `buttonRadius` / `smallRadius`，不再另写一套数值。
- **小窗**：补上 Win11 的 8px 窗口圆角（`DWMWA_WINDOW_CORNER_PREFERENCE`）：云母背景与自绘卡片
  一起被 DWM 裁切；RinUI 的 `windowRadius` 同步为 8，消除四角 1px 错位。标题条 48px + 发丝分隔线；
  字号改用 `Theme.currentTheme.typography` 的 Body Strong / Caption 令牌；系统控制卡片设定 100px
  最小宽度，`Wi-Fi` 不再被省略成 `Wi...`。
- **编辑 / 设置窗口**：分组卡片补 16px 内边距与 8px 圆角，页面标题改为 28px；槽位行、类型胶囊与
  图标底板统一使用 `windowRadius` / `smallRadius`，列表悬停与选中态改用 Fluent 的 subtle fill。
- 新增 `scripts/verify_ui.py`：在真实桌面上创建三个窗口、压到底层后抓图，同时校验窗口样式、
  Win11 圆角偏好、存储卷标、开始菜单数据与 UWP 图标。
- 配置格式不变（`version: 3`），无需迁移；已添加的 UWP 槽位若仍是占位图标，重新从开始菜单导入
  一次即可。`ruff check rin_launcher tests scripts` 通过，QML 无 `Error:`。
- 真机验证（Windows 11，150% 缩放，系统深色主题；窗口全部置底、不抢焦点）：小窗
  `WS_EX_NOACTIVATE` / `WS_EX_TOOLWINDOW` 生效，非置顶，DWM 圆角偏好 = 2；存储卡片读取卷标
  「课件」；开始菜单 148 项（112 快捷方式 / 30 UWP / 6 WSA），UWP **30/30** 解析到图标；动作
  执行器运行 `cmd.exe /c exit 0` 返回成功；抓图保存在 `build/verify-ui/`。

## 1.1.3 — 2026-10-20

- **存储卡片**：位于磁盘根目录时只显示 `E:\` 这类盘符；现在改为读取并显示卷标（如「课件」），普通
  文件夹仍显示目录名。配置的存储路径不存在时，小窗不再悄悄回退到用户主目录，而是保留原路径并提示
  容量未知。
- **WSA 图标**：开始菜单里的 WSA 安卓应用图标总是显示成 `WsaClient.exe` 的通用图标；现在优先读取
  快捷方式自己的 `IconLocation`，拿到真正的安卓应用图标。
- **冷启动**：`winrt` / `pycaw` 的导入和 `schtasks` 子进程会跟小窗抢启动资源，导致首帧偏慢。现在
  `winrt` / `pycaw` 改为工作线程内延迟导入，`watchdog` 改为开始监听时才导入；托盘、全局热键、
  配置监听、任务计划预查与更新检查全部推迟到小窗首帧之后。
- **开始菜单选择器**：把普通快捷方式、UWP、WSA、WSL 合并成一张列表，搜索框统一过滤，右侧用类型
  标签区分；搜索现在也会匹配快捷方式路径（`source`），WSA 条目显示更有意义的位置而不是
  `WsaClient.exe`。
- **存储设置**：启动台设置新增「磁盘」下拉，可直接把存储卡片固定到某块盘，文件夹仍用「浏览…」选择。
- **新增 `scripts/bench_startup.py`**：用于在同一台机器上对比冷启动分段耗时。
- RinUI 平台探测结果加缓存，`rin_ui.json` 不再依赖进程当前工作目录（从开始菜单或计划任务启动时
  更稳）；WSA 快捷方式的图标会转成 256px PNG 存入图标库。
- 配置文件版本不变（`version: 3`），无需手动迁移；已添加的 WSA 槽位若图标仍是通用图标，重新从
  「开始菜单导入」添加一次即可。冷启动数据受机器与磁盘缓存影响，README 记录的是本机同条件对比。
- `ruff check rin_launcher tests scripts` 通过；`pytest -q` **100 passed**；QML 无 `Error:`。
  冷启动分段计时（源码模式，无头）：首次 1847ms → **1098ms**（约 -41%）；热缓存 1050ms →
  **676ms**（约 -36%）；`rin_launcher.main` 导入 1289ms → **348ms**。离屏运行验证：存储卡片显示
  「课件」；开始菜单枚举 148 项，含 `lnk` / `uwp` / `wsa`。

## 1.1.2 — 2026-10-20

### 修复

- 打开设置页时，强调色被颜色选择器的默认红色覆盖并写回配置。
- 键盘模拟在东亚输入法环境下可能卡住界面；回放改为后台执行，并增加总时长超时与强制松键。
- 输入法检测改用键盘布局列表，不再依赖可能阻塞的前台窗口查询。
- 旧配置中的 `accentColor: '#ff0000'` 不再被当作有效自定义色，首次读取时自动切换为跟随系统。

### 新增与改进

- **强调色模式**：跟随系统 / 自定义。系统强调色变化会自动同步，自定义色保持持久化。
- **更新镜像**：支持 GitHub、ghfast、ghproxy；可一键测速并自动切换到最快可用源（可关闭自动选择）。
- **离线更新**：可选择本地 `RinLauncher.zip` 安装，复用在线更新的路径校验、`RinLauncher.exe` 检查
  与 `data/` 保留逻辑（仅打包版）。
- **开始菜单导入**：搜索并多选添加 `.lnk`、UWP / WSA 应用与 WSL 发行版；传统快捷方式会自动带上
  启动参数并抽取图标。编辑窗口标题栏与槽位编辑器新增「从开始菜单导入」入口。
- **URL 与协议**：`url` 动作支持 `classisland://` 等自定义协议；新增 `uwp` 动作类型，通过
  `shell:AppsFolder` 启动。
- 更新设置页新增镜像下拉、测速结果、自动选择开关与离线安装按钮。开始菜单扫描结果缓存 30 秒；
  跳过卸载项，并按目标与参数去重。
- 更新包安装统一走校验流程：拦截空包、非法路径（Zip Slip）与缺少 `RinLauncher.exe` 的压缩包。
  旧配置自动补全 `accentColorMode`、`updateMirror`、`updateMirrorAuto` 等字段。
- 配置文件仍为 `version: 3`，首次启动自动补全新字段。镜像前缀对 Release 资源、raw 文件与归档地址
  有效；GitHub API 仍优先直连，失败后再尝试镜像。在线与离线安装都只在打包版可用；源码模式只能
  检查、下载或打开下载目录。
- `ruff check rin_launcher tests` 通过；`pytest -q` **91 passed**；QML 无 `Error:`。PyInstaller
  onedir 打包成功，打包版启动冒烟无错误日志。离屏运行验证：设置页打开前后强调色保持不变；开始
  菜单枚举 148 项（`.lnk` + `.uwp`）；镜像测速返回三个源的结果。

## 1.1.1

- 修复热点开关的 `NoneType` 异常。
- Wi-Fi / 热点状态改为每 2 秒与系统同步。
- 强调色跨窗口同步并持久化；修正图标对比度。

## 1.1.0

- 编辑 / 设置拆分为独立窗口，设置页改为可折叠分类栏。
- 支持提取系统强调色；Release 说明支持 Markdown 渲染。
- 改善中日韩输入法兼容性。
