# AGENTS.md — Rin Launcher 接手指南

> 面向下一位接手的 AI / 工程师。最后更新：2026-12-30，当前发布基线 `v1.3.4`（commit 见 `git log`）。
> 发布形态已定案：只有便携 zip，无安装器、无签名（见第 2 节）。
> 规则优先级：用户当场指令 > 本文件 > 个人偏好。不确定就查代码 / 官方文档，不要凭记忆断言。

## 1. 项目是什么

Windows 10/11 启动台：常驻右下角的小窗、托盘、全局热键、启动台编辑、设置、自动更新和独立恢复模式。技术栈：

- Python 3.15（`requires-python = ">=3.15"`）；PySide6 >= 6.12.1,< 6.14（当前验证 6.12.1）
- 1.2.12 起不加 `from __future__ import annotations`（PEP 649 默认惰性注解），多异常 except 用 PEP 758 无括号写法
- QML + RinUI 0.5.0（`rinui==0.5.0`，补丁记录见 `docs/rinui-local-patches.md`）
- Nuitka standalone 打包，UPX 只压主 exe（见硬约束 4）；GitHub Actions：`main` 跑 CI，`v*` tag 跑 Release

## 2. 不可违反的硬约束

1. **发布资产只能是 `RinLauncher.zip`**。更新器按这个文件名找资产；改名会
   直接让自动更新失效。zip 根目录必须能解出 `RinLauncher.exe`、`qml/`、
   `assets/`、`RinUI/`、Qt 运行库、`install-manifest.json`、`repair.ps1`。
2. **不做安装器、不做代码签名（2026-11-30 定案，长期有效）**：发布形态只有
   便携 `RinLauncher.zip`，不提供安装器；不做代码签名，自签名也不行。
   SmartScreen 提示是**永久**预期行为，不要在代码里想办法绕过。`1.3.0` 起进
   稳定线：`vX.Y.Z` tag 配 `prerelease=false`、`make_latest=true`；需要预览
   时仍用 `vX.Y.Z-pre` 配 `prerelease=true`、`make_latest=false`。
   信任根是 GitHub 账号本身：更新器的 digest 取自 Release API，镜像只换下载
   URL，所以镜像污染拦得住、仓库被攻破拦不住 —— 不要把它说成「验证发布者」。
3. **版本号单一来源**：只改 `rin_launcher/__init__.py` 的 `__version__`。
   构建时 Windows 文件版本由 `scripts/build_nuitka.py` 把 `1.2.10-pre` 转成
   `1.2.10.0`；Release 版本从 git tag 取。不要在别处再写死版本号。
4. **Nuitka + UPX 策略**：发布构建只对主 exe 执行 `upx --best`。
   `--upx-all` 能把 Qt DLL / 插件也压掉（本机实测 payload 143.8 → 102.2 MB、
   冷启动 1552 → 932 ms），但它必须加 `--force`，而 Qt 6.12 的每个 DLL 都带
   Control Flow Guard，强制压缩会**改写 load config 并丢掉 CFG 标记** ——
   那是实打实的漏洞利用缓解退化，换体积和启动速度不划算。**发布构建不要启用
   `--upx-all`**，它只留作本地体积实验。也**绝对不要压 `.pyd`**：1.2.9 时期
   测出「冷启动翻倍（1133 → 2200 ms）」就是连 `.pyd` 一起压了。
5. **zip 体积门禁 100 MiB**（CI 用 PowerShell 的 1 MB = 1,048,576 B）。
   1.2.10 起内置 MiSans 两个字重（Medium 380 / Bold 630，共 12.6 MB），1.2.11
   又把 MiSans 许可换成官方 PDF（79 KB），门禁保持 100 MiB；新增依赖前先估算。
6. **不要随手改更新载荷结构 / `appmodset.conf` 语义 / 单实例协议**。
   这些牵一发动全身；要改必须同时更新 `updater.py`、`app_mode.py`、
   `install-manifest.json` 生成逻辑、测试与文档。
7. **不提交运行时文件**：`data/`、`appmodset.conf`、`updates/`、`backup-*`、
   `dist/`、`build/`、`.venv*`、日志、密钥、用户配置。提交前看 `git status`。
8. **`repair.zip` 是运行期产物，不进发布包**。安装脚本在校验通过后把它从
   `<数据目录>/updates/repair-next.zip` 移进安装目录，只留最近一份；
   `scripts/build_zip.py` 必须把它排除在外。别把它当成第二个发布资产。
  1.2.12 起 `repair-next.zip` 不归 cleanup/autoclean 管（清理误删会让修复能力丢失）；
  安装脚本失败会写 `repair-failed` / 缺包写 `repair-skipped`，启动时缺 `repair.zip` 会先从
  updates 里的同版本发布包补生成（`updater_repair.UpdaterRepairMixin`）。
9. **`scripts/repair.ps1` 保持 ASCII-only**。Windows PowerShell 5.1 在没有 BOM
   时按系统代码页解析这个文件，写进中文会直接语法错误 —— 而它正是「程序完全
   起不来时唯一的救命脚本」。`tests/test_update_integrity.py` 会逐字节校验。

## 3. 目录与职责

```text
rin_launcher/   后端。__init__.py 是版本号唯一来源；main.py 入口与启动模式（日志 / 字体 /
                托盘桥在 main_support.py）；config_manager 配置与 QML 契约（mixin：备份 /
                通知 / 缩略图 / config_launcher 启动台槽位图标 / config_system 恢复重启）；
                updater.py 状态机（脚本模板在 updater_scripts.py，repair.zip 自愈在
                updater_repair.py）；app_mode / elevation / runtime / single_instance /
                logging_setup 各管一块；其余按功能分。
qml/            CompactWindow（小窗，别随便加 QtQuick.Window）、LauncherEditorWindow、
                SettingsWindow、RecoveryWindow、OobeWindow；pages/ components/ dialogs/。
scripts/        build_nuitka / build_zip / build_manifest / lint_qml / check_qml_load / verify_ui / verify_modes / bench_frozen / repair.ps1
tests/ docs/    pytest（改行为必须补回归测试）；Nuitka 迁移、RinUI 补丁等长文档。
.github/        ci.yml（main）、release.yml（v* tag）。
```

## 4. 运行期语义（改之前必须理解）

### 4.1 路径

- 源码：`python -m rin_launcher.main`（README 的标准入口），配置目录 `%APPDATA%\RinLauncher`。
- 冻结包：`dist/RinLauncher/RinLauncher.exe`，配置在 exe 同级 `data/`。
- `runtime.bundle_root()` 是只读资源根；`runtime.app_dir()` 是安装目录。
  Nuitka 靠 `__compiled__` 识别，**不要直接判断 `sys.frozen`**。

### 4.2 `appmodset.conf`

逐行 `key==value`，布尔只认 `true` / `false`。默认键：`first-run`、`normal-boot`、`failsafe`、
`debug`、`channel`、`recovery`；优先级 `failsafe > recovery > first-run > debug`。`recovery` 或
`failsafe` 为真时只加载恢复窗口；`normal-boot==false` 不自动显示小窗；`channel` 是唯一通道源。

安装目录不可写时，`ConfigManager._write_app_mode()` 会退到数据目录的 `appmodset.conf` 覆盖
文件；`main.py` 在抢单实例锁之前就调用 `app_mode.load_effective(None, peek_config_dir())` 把
覆盖值叠进来，否则 Program Files 下写的 `recovery==true` 会被旧实例挡掉。这条合并路径已有
测试；新增 appmodset 键时两边（`app_mode` 与 `main.py` 的预读）都要照顾到。

### 4.3 重启

- `restartWithMode("recovery")` 必须先写 `recovery==true`、`failsafe==false`，再重启；
  只有恢复窗口里的「继续使用」调用 `restartWithMode("normal")` 才清掉两个标记。
- `safe` / `diagnostic` 是一次性命令行模式，不落盘；重启时 `_restart_target()` 会从旧
  argv 里剥掉 `--recovery` / `--safe-mode` / `--diagnostic`，再附加本次目标。
- 源码模式重启用 `sys.executable -m rin_launcher.main`，工作目录 `runtime.bundle_root()`。
  **不要回到 `sys.argv[0]`**：`python -m` 下它指向包内 `main.py`，直接按路径启动会走错 bootstrap。
- **不要把 `sys.executable` 当安装 exe**：Nuitka standalone 默认把它设成
  `<安装目录>\python.exe`（构建时 Python 的 basename），这个文件并不存在；
  从旧快捷方式、8.3 短路径或改名副本启动时还可能指向别处。自启动、重启、
  提权辅助、更新 / 修复、通知注册统一走 `runtime.launch_target()`；`main.py` 在导入 Qt 前用
  `runtime.adopt_canonical_executable()` 归一到 `runtime.app_dir() / "RinLauncher.exe"`，启动日志
  的 `Runtime:` 行记录 `exe / raw / processImage / launchTarget`。
- 排查启动路径用 `RinLauncher.exe --runtime-info=<json>`；CI 冻结包冒烟同时验收正常启动
  和「复制成 python.exe 启动」两种路径。
- 重启辅助脚本等旧 PID 消失（最多 60 s）再 `Start-Process`；拉起后观察 1.5 s，提前退出会重试
  （最多 5 次），全程写 `%TEMP%\rinlauncher-restart-<pid>.log`。不要改回「固定睡 2 秒」：退出时
  停托盘 / 热键 / 监听偶尔更慢，新进程会撞上单实例锁后静默退出，表现为「关掉后再也没起来」。
- 更新安装脚本自己会等 60 s + 1.2 s，再覆盖、校验、拉起；不要把这段等待
  删掉或缩短到不可靠的固定值。

### 4.4 单实例与退出

- `QSharedMemory` 占位 + `QLocalServer`，命令只有 `show` / `quit`；恢复类模式不抢锁、也不被旧实例拦截。
- 安装 / 升级 / 卸载前用 `RinLauncher.exe --quit` 让主实例优雅退出；它只建 `QCoreApplication`，不加载 QML、不抢锁。

### 4.5 启动顺序

`main.py`：恢复模式（命令行或 appmodset）→ 否则抢单实例锁 → 创建小窗 → `Launcher.run()`；`run()` 里是
恢复窗口 > 首次运行 OOBE > 正常小窗（受 `startMinimized` / `normal-boot` 影响）。

### 4.6 更新与修复（1.2.11 起重写）

- 更新包固定叫 `RinLauncher.zip`。安装脚本等旧进程退出 → 覆盖（保留 `data/`）→
  按 `install-manifest.json` 校验 → 把这次用的 zip 落成 `<安装目录>\repair.zip` →
  重新拉起。**`backup-*` 那套备份目录已整体下线**，不要再写回来。
- 修复只有一条路径：`<安装目录>\repair.ps1 -Restore`。它从 `repair.zip` 解压覆盖，
  只保留 `data/`、`repair.ps1` 自己与 `repair.zip`；不依赖主程序，可以独立运行。
  程序内的「修复」只是生成一个等待 PID 退出的包装脚本去调它。
- 更新通道三档（`appmodset.conf` 的 `channel`，同时写进 `config.yaml` 的
  `updateChannel`）：`stable` 只取非 prerelease、`prerelease` **只取** prerelease、
  `all` 不按 prerelease 过滤。
- 自动更新四档（`config.yaml` 的 `autoUpdateMode`）：`off` / `notify` /
  `download`（下次启动装，状态存在 `<数据目录>/updates/pending-install.json`）/
  `install`。`autoCheckUpdates` 只为迁移旧配置保留。
- 离线包安装前必须让用户逐字输入 `我确认执行并自担风险`（`updater.RISK_PHRASE`），
  校验只认去掉首尾空白后的精确相等。

## 5. UI 规则

### 5.1 设置与启动台编辑窗口

设置窗口用 RinUI 的 `FluentWindow`（`FluentWindowBase` + `NavigationView`），标题栏、圆角、最大化、
左侧导航栏全由组件库提供；**启动台编辑窗口是单页内容，用 `FluentWindowBase`**（有 TitleBar、
无侧栏）。**不要退回手写导航条**：1.2.10 之前那套仿 WinUI 3 侧栏已删除。

1.2.11 起三个窗口**共用同一个 QQmlApplicationEngine**（`_create_window` 里
`RinUIWindow(shared_engine=True)`）。本机 offscreen 实测依次创建 小窗 / 编辑 / 设置的总耗时
从 3696 ms 降到 1449 ms，编辑窗口单独看从 2334 降到 840 ms —— 「首次打开设置或启动台编辑
卡顿」主要就是这里。代价是 `Theme` / `Utils` 从 per-engine 单例变成全局单份；这两个单例
承载的本来就是全局设置，各窗口的 `applyAccentColor()` / `applyThemeSetting()` 写的是同一份
值。**不要改回 `shared_engine=False`**：那会让每次开窗都重新解析全部 QML。
`main.py` 另外在启动 14 s / 18 s 后各预热一个窗口（`prewarm_editor_window` /
`prewarm_settings_window`），`create_editor_window` / `create_settings_window` 因此必须保持
幂等。

编辑页 / 设置页的**内存规则**（1.3.0 定下、1.3.1 修订，见第 10 节 27~33）：

- 输入框 / 下拉框 / 数值框 / 滑杆 / 进度条 / 复选框统一用 `qml/components/` 下的
  `AppTextField`、`RinComboBox`、`AppSpinBox`、`AppSlider`、`AppProgressBar`、
  `AppCheckBox`，**不要直接用 RinUI 的 `TextField` / `ComboBox` / `SpinBox` /
  `Slider` / `ProgressBar` / `CheckBox`**（各自首次加载要常驻几十 MB，见第 10 节 27）。
- 重对话框（`SlotEditorDialog`、`StartMenuDialog`、`IconPickerDialog`、颜色选择器）在
  页面里用 `Loader` 懒加载、关闭后卸载，不要常驻；**Loader 自身必须 `z: 2000`**（见第
  10 节 31），`RinToast` 用 `z: 3000`。
- `SettingsWindow.qml` 在 `Component.onCompleted` 关掉 NavigationBar 里不可见却反复
  捕获整页的 `AcrylicBrush`，并用空 `Transition` 关掉 `StackView.replace` 的 420 ms
  过渡。**不要调用 `EmptyWorkingSet` / `trimWorkingSet`**（1.3.1 已整体移除，见第 10 节 32）。

单页窗口**不要在页面内再写一个大标题**：`FluentWindowBase` 的 TitleBar 已经写着「启动台设置」，
页面里再放一行 Title 字号的标题就是「一页两个标题」，还白吃一行高度。

- `navigationItems` 每项 `{ title, icon, page }`，`page` 必须是**绝对 URL**
  （`Qt.resolvedUrl("pages/settings/GeneralPage.qml")`）；NavigationView 用
  `currentPage === itemData.page` 判断高亮，传 Component 时 `toString()` 不稳定，高亮会整片失效。
- `titleEnabled` 保持 `false`：否则 NavigationBar 的「返回 + 图标 + 标题」会和 TitleBar 撞出两个标题。
- 分类页在 `qml/pages/settings/` 下各自独立，由 `SettingsPageFrame` 提供标题与内容区；共用
  状态（`model` / `pending` / `syncing` / `updater` / `apply()` / `flush()` / `openConfirm()`）
  收在 `SettingsStore` 单例，分类页继续用 `page.xxx` 访问。
- 分类页 `Flickable`：`contentWidth: width`、`contentHeight: content.implicitHeight + 48`、内容
  `x/width` 用 `min(width - 48, 860)` 居中、底部留 48 px；`SettingsPageFrame` 的标题用同一套公式，
  改一边必须改另一边，否则差 8 px。
- `SettingsWindow` 最小 900×620、默认 1040×760；`LauncherEditorWindow` 最小 900×580、默认 1040×740。
- 抓图脚本用 `findChild(QObject, "settingsPage")` 的 `currentIndex` 切页，那个对象是隐藏代理，
  与 `SettingsStore` 双向同步；改名要先改 `scripts/verify_ui.py` 与 `verify_modes.py`。切页是
  异步的，抓图前还要按 `SettingsWindow.currentPageUrl` 轮询到目标页（见第 10 节第 21 条）。

### 5.2 组件与控件

- 设置分组用 `qml/components/SettingsGroup.qml`，行用 `FormRow.qml`，标题用 `ZoneHeader.qml`。
- **不要用 RinUI 的 `SettingItem` / `SettingCard` 替代 `FormRow`**：它把左侧内容限制在行宽
  60%，宽输入框会被挤变形。
- **输入框用 `AppTextField`，下拉框用 `RinComboBox`**（都基于 Qt Quick Controls Basic 自绘
  样式）。RinUI 0.5.0 的 `TextField` 每个实例带一个内嵌 `TextInputMenu`、`ComboBox` 带
  自绘菜单和内嵌输入框，单个多占 8~10 MB 内存（10 个实测 +80~107 MB）。`RinComboBox`
  直接发原生 `activated(index)`，调用点写 `onActivated: function (index) { … }` 即可。
- 图标名必须是 `Utils.fontIconIndex` 里存在的 `ic_fluent_*`；`AppIcon` 支持 `lawnicons:` / `file:` / `url:`。
- `CompactWindow.qml` 在 `import RinUI` **之后**再 `import QtQuick.Window`：QML 里后导入的类型
  优先，`Window` / `Text` 才解析到 Qt Quick 原生类型，而不是 RinUI 自带标题栏与背景的窗口包装。
  不要调换导入顺序。
- QML 用 `qsTr()`；中文正文用全角标点；文件 UTF-8；不要在注释 / 提交信息里写角色口癖。

### 5.3 布局检查

UI 改动至少检查：1040×760 默认、900×620 最小、导航展开 / 折叠、125% 和 150% DPI（如有条件）、
最后一张卡片能滚到且不被底边裁切、更新页在「可安装」按钮出现时仍不溢出。自动抓图（输出在
`build/verify-ui/`、`build/verify-modes/`，不进提交）：

```powershell
.venv-nuitka\Scripts\python.exe scripts\verify_ui.py
.venv-nuitka\Scripts\python.exe scripts\verify_modes.py
```

## 6. 本机环境与常用命令

Windows 本地检查使用项目虚拟环境 `.venv-nuitka\Scripts\python.exe`；GitHub CLI 是否可用取决于当前环境，
优先使用已认证的 `gh`，不可用时再走 GitHub API。

```powershell
.venv-nuitka\Scripts\python.exe -m rin_launcher.main
.venv-nuitka\Scripts\python.exe -m ruff check rin_launcher tests scripts --no-cache
.venv-nuitka\Scripts\python.exe -m pytest tests -q
.venv-nuitka\Scripts\python.exe scripts\lint_qml.py
.venv-nuitka\Scripts\python.exe scripts\check_qml_load.py
.venv-nuitka\Scripts\python.exe scripts\build_nuitka.py --zig --upx   # 无 MSVC：只用 Zig，跳过 LTO
.venv-nuitka\Scripts\python.exe scripts\build_nuitka.py --upx         # CI / 有 MSVC：自动 --lto=yes
```

本地构建不是发布前置条件，CI 会用 MSVC + LTO 重建；用户要求“直接 CI”时跳过本地冻结包，但仍要跑测试 / lint。

## 7. 修改流程（Definition of Done）

1. **先读**：`git status`、相关入口、调用方、测试。不要凭文件名猜行为。
2. **先复现**：能写失败测试就写；不能就保留日志 / 命令输出作为证据。
3. **最小改动**：只改与问题相关的代码；不顺手重构、不改行尾、不动 lockfile、不加不必要依赖。
4. **补测试**：新增行为至少一个回归测试；重启 / 恢复 / 更新 / 单实例这类路径优先做纯函数或脚本内容测试，避免真弹 UAC。
5. **跑检查**：ruff + pytest + qmllint + `check_qml_load`；UI 改动加 verify_ui / verify_modes。
6. **同步文档**：CHANGELOG、README（当前版本 / 版本记录）、ROADMAP；行为或构建变化补 `docs/`。
7. **提交**：一次一件事；`git add` 具体文件，不用 `git add -A`；Conventional Commits，中文正文；提交前 `git status` 和 `git diff --check`。
8. **推送前确认**：工作区干净、版本号正确、CHANGELOG 标题能被 CI 正则匹配、没有 `appmodset.conf` / `data/` 混入。

## 8. 版本与文档同步清单

发布前逐项确认（合并进第 7 节的提交前检查，发版时全跑一遍）：

- [ ] `rin_launcher/__init__.py` 的 `__version__` 是目标版本。
- [ ] `CHANGELOG.md` 新标题严格为 `## X.Y.Z（说明）— YYYY-MM-DD` 或 `## X.Y.Z-pre（说明）— YYYY-MM-DD`；
      Release 用正则按版本截取，括号内的说明不可省。
- [ ] `README.md` 当前版本 / 构建说明 / 版本记录；`ROADMAP.md` 当前开发线与已完成项；行为或
      构建变化涉及的 `docs/*.md`。
- [ ] 测试示例里若把旧版本当“当前版本”，改成新版本或明确标注历史，没有过期“当前版本”残留。

## 9. 发布流程

预检：命令见第 6 节，`git status --short` 必须干净；发版前把第 8 节清单全跑一遍。

### 9.2 提交与打 tag

```powershell
# 变更先通过 PR 合并到 main；在最新 main 上确认版本号与工作区后再打 tag。
git fetch origin main
git switch --detach origin/main
git tag vX.Y.Z
git push origin refs/tags/vX.Y.Z
```

将 `vX.Y.Z` 替换为实际版本；tag 必须匹配 `^v\d+\.\d+\.\d+(-[0-9A-Za-z][0-9A-Za-z.-]*)?$`，
否则 Validate tag 直接失败。
`-pre` 结尾自动 `prerelease=true`、`make_latest=false`；不带后缀的 `vX.Y.Z` 是稳定版，走
`prerelease=false`、`make_latest=true`。Release workflow 会在正文附加该 zip 的 SHA-256。

### 9.3 监控 Release

优先用 `gh` 查看 Release workflow；若当前环境没有已认证的 GitHub CLI，再用 GitHub API：

```powershell
gh run list --repo yixuan0826/RinLauncher --workflow release.yml --limit 1
gh run view <run-id> --repo yixuan0826/RinLauncher --log
```

必须通过的步骤：`Validate tag` → `Ruff` → `Pytest` → `QML lint` → `Build` →
`Smoke test frozen package` → `Clean runtime files` → `Build install manifest` → `Upgrade dry-run`
→ `Package (zip)` → `Verify zip size gate` → `Extract release notes` → `Publish release`。

### 9.4 发布后验收

```powershell
$rel = Invoke-RestMethod -Headers $h "https://api.github.com/repos/yixuan0826/RinLauncher/releases/tags/v1.2.7-pre"
$rel.prerelease          # True
$rel.assets | Select-Object name, size, digest
```

确认：预发布 `prerelease=true`、`draft=false` 且不是 Latest（稳定版相反）；资产唯一
且名为 `RinLauncher.zip`；`size` 未超 100 MiB 门禁；`digest` 以 `sha256:` 开头且与 Release body
中的 SHA-256 一致；body 是 CHANGELOG 对应段落。

### 9.5 失败处理

- CI 失败：先看具体步骤日志，在主分支修复后重新提交。
- tag 已推但 Release 未发布：修复后删除本地 / 远程 tag 再重打，需先向用户确认。
- Release 已发布：不要移动 / 覆盖已发布 tag，发新的 `-pre` 版本并在 CHANGELOG 说明；删除 Release / tag、force push 必须先取得明确确认。

## 10. 已知坑（按踩坑频率排序）

1. **冻结包里 `encoding="utf-8-sig"` 会 `LookupError`**。PowerShell 脚本
   统一走 `powershell.write_script()`：`BOM_UTF8 + text.encode("utf-8")`。
2. **Nuitka 不设 `sys.frozen`**，只注入 `__compiled__`；路径判断统一走
   `runtime.py`。
3. **Nuitka 的 `sys.executable` 不是安装 exe**：standalone 默认把它设成
   `<安装目录>\python.exe`（构建 Python 的 basename），正常双击也会得到一个
   不存在的路径。自启动、重启、更新、通知注册统一用
   `runtime.launch_target()`；启动时 `adopt_canonical_executable()` 会把它
   归一到 `RinLauncher.exe`。
4. **源码重启不能用 `sys.argv[0]`**，用 `-m rin_launcher.main`。
5. **固定 sleep 重启会撞单实例锁**；必须等旧 PID 退出。
6. **恢复标记不落盘**会导致重启后回正常模式；恢复模式只认文件标记 +
   一次性命令行参数。
7. **QML 图标名不存在时是空白**，不是报错；只用已验证的 `ic_fluent_*`。
8. **设置标题与卡片宽度公式不一致**会产生 8 px 错位；改一边必须改另一边。
9. **更新器只认 `RinLauncher.zip`**；Release 不要加第二个 zip 或改资产名。
10. **zip 体积门禁 100 MiB**（字体占 12.6 MB），新增依赖前先看产物。
11. **qmllint 的 warning 走 stderr**；CI 必须通过
    `scripts/lint_qml.py`，不要用 PowerShell 直接循环调用。
12. **本地根目录会生成 `appmodset.conf`**（源码探针 / 首次运行）；
    它被 `.gitignore` 忽略，但发布前要清掉。
13. **GitHub CLI 依赖当前环境**：可用且已认证时优先使用 `gh`；否则用 GitHub API 或网页，
不要把某台机器的工具安装状态当作仓库的固定条件。
14. **不需要本地完整构建**；CI 是发布构建的权威，除非用户明确要求本地
    冻结包验证。
15. **MiSans 的 `usWeightClass` 用非标准刻度**：Thin 150 / ExtraLight 200 /
    Light 250 / Normal 305 / Regular 330 / Medium 380 / Demibold 450 /
    Semibold 520 / Bold 630 / Heavy 700。注意 `Normal` 比 `Regular` 还细，
    想要"更饱满的正文"不能用它。随包只放 Medium(380) 与 Bold(630)：正文把
    `QGuiApplication` 默认字体设成 380，RinUI 的 `Text` 请求 `Font.Normal`(400)
    也落到 380；标题请求 `Font.DemiBold`(600) 落到 630。QML 里要粗体写
    `font.weight: 630`，不要写 `Font.DemiBold`。
16. **Win10 上材质会盖掉圆角**，顺序不能反。`_window_backdrop()` 里
    `if not is_win11(): return None_` 必须排在 `if window is self.compact` **前面**。
    排在后面时 `show_compact()` 的调用链是「`_update_compact_region()` 把材质降级成
    None_、`backdropActive=False`」→「`_settle_backdrop()` → `apply_backdrop()` 又把
    Acrylic 铺回去」，每次显示小窗自我推翻一次 —— 1.2.10 声称「Win10 放弃材质换圆角」
    在真机上等于没生效。`tests/test_win10_material.py` 会钉住这个顺序。
17. **Win10 上 DWM 还会给顶层窗口画一圈非客户区边框**，`SetWindowRgn` 裁不掉它，
    浅色主题下就是「圆角窗口外一圈方角白底」。`DWMWA_BORDER_COLOR`(34) 只有 Win11 有，
    Win10 只能靠 `effects.disable_dwm_frame()`（`DwmExtendFrameIntoClientArea` 全 0 +
    `DWMWA_NCRENDERING_POLICY=DISABLED`）。另外 Win10 上 QML 卡片颜色必须 alpha=1：
    半透明会让 DWM 那层底色透出来，看起来又变成方角。
18. **不要用 `QMetaObject.invokeMethod` 调 QML 里定义的 JS 函数**。QML 的松类型参数
    在 meta-object 里是 `QVariant`，`Q_ARG(int, …)` 匹配不上时调用**静默失败**（返回值
    此前没检查，连日志都没有），表现是「点了没反应」。走信号：`main.TrayMenuBridge`
    配 QML 侧 `Connections`。
19. **托盘点击可能被 UIPI 拦掉**。任务栏 `explorer.exe` 以普通完整性运行，不能向以
    管理员身份运行的进程投递 `WM_TRAYICON` —— 图标照常显示，左右键都没有反应。
    `tray.describe_tray_support()` 会把 `elevated` 记进启动日志；`QMenu.aboutToShow`
    是第二条右键路径，它不依赖托盘消息窗口。托盘浮层窗口用 `Qt.Tool`，**不要用
    `Qt.Popup`**：Popup 一失去 active 就自动关闭，而托盘右键时前台窗口是别人的。
20. **`qmllint` 不校验「给不存在的属性赋值」**。`RiskConfirmDialog.qml` 在 `TextInput`
    上写了 `placeholderText`（那是 `TextField` 的属性），qmllint 59 个文件全绿、CI 全绿，
    用户一开更新页直接白屏。这类错误只在 `QQmlComponent` 编译期报
    `Cannot assign to non-existent property`。`scripts/check_qml_load.py` 用真实引擎
    逐个编译 `qml/` 下的文件，已接进 CI / Release / pytest —— **改 QML 后必须跑**。
21. **抓图脚本切页要等真的切过去**。`verify_ui.py` 写 `settingsPage.currentIndex` 只会让
    左侧高亮立刻变，NavigationView 的内容是异步 push 的，等固定时长不可靠（1.2.11 的
    `settings-about.png` 就存成了存储页）。按 `SettingsWindow.currentPageUrl` 轮询到目标
    页 URL 再抓；页面循环也要覆盖满 9 页，别写成 `range(8)`。

22. **Windows 子进程输出不要先试 `utf-16-le`**。GBK / CP1252 的系统代码页输出字节数为偶数时会被
    「成功」解成 UTF-16 乱码（1.2.11 的 `_decode` 就踩了）。只有带 BOM 或 NUL 字节才按
    UTF-16 解；PowerShell 命令自己先 `[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)`。
23. **`save()` 内容没变不写盘**（`config.yaml` 与 RinUI 的 `rin_ui.json` 都是）。显式恢复备份要走
    `save(..., force=True)`，否则写失败测试会被「跳过写盘」骗过；`config.yaml.bak.*` 轮转有
    5 分钟限频（`backups.ROTATE_MIN_INTERVAL`），测试要改内容或把这个常量调 0。
24. **关于页的运行环境信息进程内缓存**（`ConfigManager._runtime_info_cache`）。别在 QML 页面
    里反复同步调 `getRuntimeInfo()`；系统版本只读注册表 + build 号推导（1.3.1 起不再起
    PowerShell/WMI，曾因 `Get-CimInstance` 卡死把关于页冻住）。
25. **QML 上下文属性在窗口销毁时可能先变成 null**。绑定里读 `ConfigManager.xxx` 前先判
    `typeof ConfigManager !== "undefined" && ConfigManager`，否则关闭窗口时刷 TypeError。
26. **360 卡死防护**（`rin_launcher/antivirus_guard.py`）：主窗口首帧后拉起隐藏的监护
    进程 `--guard360=<pid>`（3 秒轮询），检测到 360 安全软件在目标进程之后出现就写
    `<数据目录>/guard360-skip.flag`、发 `quit` 等 10 秒、仍在就结束自己的进程树并拉起
    新实例；新实例读到标记就跳过本次防护（防循环）。`--manual-restart`（软件内重启 /
    提权重启 / 重启到恢复模式）不参与；更新脚本落 `update-restart.flag` 识别更新后重启。
    检测只读路径：`\360\Total Security\`（国际版）、`\360\360Safe\`（国内版），其余读
    exe 的 `CompanyName`/`ProductName` 兜底（极速版）；不要改成结束 360 进程或改它的设置。
    注意：**PEP 758 只在没有 `as` 时允许省略多异常括号**，`except (A, B) as e:` 必须保留
    括号。

27. **RinUI 输入控件的内存黑洞**：RinUI 0.5.0 的 `TextField` 每个实例内嵌一个
    `TextInputMenu`（ContextMenu + 阴影层），`ComboBox` 还带自绘菜单与内嵌输入框；
    实测 10 个 TextField 多占约 80 MB、10 个 ComboBox 多占约 107 MB（Basic 的只要
    2 MB 左右）。项目里统一用 `qml/components/AppTextField.qml` 与重写后的
    `qml/components/RinComboBox.qml`（Basic + 自绘样式），不要直接用 RinUI 的
    `TextField` / `ComboBox`。
28. **重对话框不能常驻**：编辑页的格子编辑器里挂着图标选择器（上百个图标格）+ 一堆控件，
    直接实例化时即使没打开，编辑窗口显示内存也会从约 250 MB 涨到约 650 MB（渲染另加）。
    对话框一律用 `Loader` 懒加载、关闭后 `active = false` 卸载；图标选择器的四个页签也
    用 Loader 按需实例化。`scripts/verify_ui.py` 找 `startMenuDialog` 前要先通过编辑页的
    `openStartMenu()` 激活 Loader。
29. **设置页切页 / 关闭后的内存**：设置页用 `StackView.replace` 整页销毁重建，Qt QML
    引擎的类型缓存不会随页面销毁归还（实测首次访问新分类页会常驻大量内存，销毁只回收
    很少一部分）。`SettingsWindow.qml` 在 `Component.onCompleted` 里用
    `disableNavigationBackdrop()` 关掉 AcrylicBrush，并用空 `Transition` 关掉
    `StackView.replace` 的 420 ms 过渡（切页从 400~700 ms 降到多数 10~100 ms）。
    `reloadCurrentPage()` 必须从 `navigationView` 内部找 `StackView` 取 `currentItem`，
    NavigationView 没有 `currentItem` 属性。
30. **安装目录可写性**：`canInstall` 含 `runtime.app_dir_writable()`（目录里写探针，
    结果缓存 30 秒，`force=True` 才重新探测——下载进度每 256 KB 发信号时不能反复写盘），
    `updater.installDirWritable` 给 QML 显示提示；安装准备（解压 + 逐文件 sha256 + 复制修复包）
    在后台线程 `_prepare_install` 里做，主线程 `_finalize_install` 起脚本；冻结运行且
    目录不可写时直接失败并提示「安装目录不可写，请把程序移到用户目录后重试」。
31. **`Loader` 必须设 `z`**：`AppDialog` 的 `z: 2000` 只在它自己的父项（Loader 内部）排序，
    Loader 本身若 `z: 0` 且声明在页面内容之前，加载出来的弹窗会被后面的 `ColumnLayout` /
    `Flickable` 压住 —— 表现是「遮罩可见、卡片全透明且点不动」。所有页面内弹窗 Loader
    一律 `z: 2000`，`RinToast` 用 `z: 3000`。`verify_ui.py` 用真实鼠标点击弹窗取消按钮
    做可点击回归（`QQuickItem.childAt` 只查直接子项，RinUI 的透明 FloatLayer 还会挡住
    层级命中测试，别用它判可点性）。
32. **不要调 `EmptyWorkingSet`**：1.3.0 曾在切页 / 关窗 / 卸载弹窗后调
    `memory.trim_working_set()`（1.3.1 已删除整个模块与 `trimWorkingSet`）。
    它把整个进程工作集换出，随后绘制 / 交互触发大量 page-in，任务管理器呈现
    「暴跌 → 暴涨」，调用本身还阻塞 UI 线程；真实占用并不会下降。
33. **主题重复重建**：RinUI 的 `Theme.setTheme()` 每次都 `Qt.createQmlObject` 新建
    Light/Dark 对象。窗口 `applyThemeSetting()` 必须按 `appliedThemeMode` 缓存，模式没变
    直接 return，否则任何设置变更（`settingsChanged`）都会重建主题并重算全窗口绑定。
34. **验收脚本别装 Python 版 `qInstallMessageHandler`**：Qt 的 QQmlThread 在编译 QML 时
    发告警会回调 Python handler 抢 GIL，与主线程互锁卡死（表现为切到某页永远不返回）。
    收集 QML 告警请连 `QQmlEngine.warnings` 信号；`verify_ui.py` 对 RinUI 0.5.0
    `Slider.qml:131` 的已知上游噪音做了白名单，其它 TypeError 仍算失败。

## 11. 当前基线与最近工作

### 11.1 最近完成

逐版本细节在 `CHANGELOG.md`。对后续开发有约束力的只有三条：1.2.4 起构建走 Nuitka
standalone（`runtime.py` + `--quit`）；1.2.7 用 `runtime.launch_target()` /
`adopt_canonical_executable()` 把 `sys.executable` 归一到安装目录的 `RinLauncher.exe`；
1.2.10 起设置窗口用 RinUI `FluentWindow` + `NavigationView`（编辑窗口是单页，用
`FluentWindowBase`），字体两档 Medium(380) / Bold(630)；关于页的构建信息来自
`install-manifest.json` 的 `build` 对象（`rin_launcher/build_info.py`），按 `buildType`
区分 CI / 本地 / 源码三种来源。

1.2.11 又立了四条：三个窗口共享一个 QML 引擎（第 5.1 节）；更新与修复统一走
`RinLauncher.zip` + `<安装目录>\repair.zip` 的单包模型（第 4.6 节，`backup-*` 已下线）；
Win10 上不铺系统材质、靠 region 加关掉 DWM 非客户区渲染出圆角（第 10 节第 16 / 17 条）；
托盘右键走信号加 `QMenu.aboutToShow` 双路径（第 10 节第 18 / 19 条）。

1.2.13 立了一条：360 卡死防护走首帧后拉起的隐藏监护进程（第 10 节第 26 条），设置项
`settings.antivirusRestart` 在通用页与 OOBE 都暴露；OOBE 现在是四步（含使用指引）。

1.3.0 立了三条：RinUI 的 TextField / ComboBox 不再直接用（换 `AppTextField` /
`RinComboBox`），重对话框用 `Loader` 懒加载并关闭即卸载（第 10 节第 27 / 28 条）；
关掉 NavigationBar 的 AcrylicBrush（第 29 条）；升级前检查安装目录可写性（第 30 条）。
其中「切页后 EmptyWorkingSet」在 1.3.1 被证明有害并整段删除（第 10 节第 32 条）。

1.3.1 立了五条：页面内弹窗 `Loader` 必须 `z: 2000`（第 31 条）；不再使用
`EmptyWorkingSet`；新增 `AppSpinBox` / `AppSlider` / `AppProgressBar` / `AppCheckBox` /
轻量 `AppIcon` / 懒加载颜色选择器与图标页签，并关掉 `StackView.replace` 过渡；
隐藏 CLI（含 `--guard360`）在导入 Qt/RinUI 前处理，360 自动检测移后台线程；
窗口按已应用模式缓存主题（第 33 条）；验收脚本用 `QQmlEngine.warnings` 而不是
`qInstallMessageHandler`（第 34 条）。

1.3.4 收口性能与高负载稳定性：UWP 清单元数据缓存最多 64 包，成功图标 LRU 最多 256 项；
路径状态与 UNC 负缓存过期回收并限量；开始菜单扫描超时后不重复启动工作线程，动作线程并发
限制为 4；Wi-Fi / 热点异常复位 busy 状态并在退出时抑制晚到信号。稳定性回归包含在 427 个
Windows CI 测试中。

### 11.2 当前发布基线

每次发版后只更新这一节，历史数字不要往回改：tag / Release `v1.3.4`；Windows CI 427 passed，
Ruff 通过，qmllint 与 `check_qml_load` 各 66 个文件 0 失败。Release workflow
run `52726427647`（attempt 2）通过；`RinLauncher.zip` 为 64,925,586 B（61.92 MiB），
SHA-256 `63ecf18fb48ab8dfb003fdd6c1b8f36d7328f2290c7235736c3b13271c61897b`。
1.3.4 在 1.3.1 基础上继续限制缓存与后台任务资源，完整变化见 CHANGELOG 的 1.3.4 段；1.3.1 是
1.3.0 的缺陷与内存治理修复版（对照基线 `v1.3.0`），完整变化见 CHANGELOG 的 1.3.1 段；
1.3.0 是相对 `v1.2.3` 的首个 Nuitka 稳定版；1.2.12 起没有启动台搜索与
`pypinyin`，搜索只剩「开始菜单选取」里按名称的 Unicode 正则过滤；1.2.13 新增 360 卡死
防护（`antivirus_guard.py`）与 OOBE 使用指引页。

### 11.3 下一步建议

1. 安装器与代码签名**已定案不做**（2026-11-30），不要再当待决策项；1.3.4 已发布。
   仍需真机点验的链路是重启 / 恢复模式 / 管理员自启动 / 覆盖升级。
2. Program Files 正式支持**取消**；但数据目录 `appmodset.conf` 覆盖机制要留着 —— 便携 zip 解压到只读位置时仍需要它；安装目录可写性已由 `runtime.app_dir_writable()` 在升级前检查。
3. 设置 / 编辑页内存规则见第 10 节 27~33：新加输入 / 数值 / 滑动 / 复选控件用轻量替代组件，新加对话框走 `Loader` 懒加载并设 `z: 2000`，不要调 `EmptyWorkingSet`。
4. Win10 22H2 用同版本冻结包复测小窗 / 菜单圆角与材质，以及 MiSans 字重；更新器 / 恢复模式的新改动优先补纯逻辑测试，避免测试里真弹 UAC。
5. 真机跑一遍 repair.zip 恢复链路：装一次更新 → 删掉安装目录里一个随机 `.dll` →
   在命令行直接跑 `repair.ps1 -Restore -Force` → 确认程序能启动、`data/` 未被改动。
   这条只有真机验证得了，`tests/test_update_integrity.py` 用的是临时目录里的假 zip。
6. 托盘「左右键都点不动」如果复现，先看启动日志的 `Tray diagnostics:` 一行：
   `elevated=true` 就是 UIPI 拦了托盘消息，让程序以普通权限运行即可。

## 12. 交付格式

回复用四段：**结论**（先给结果，事实必须真）→ **变更**（`path:line`，只列关键改动）→
**验证**（命令 + 真实输出摘要；未验证要写“未验证”+ 原因）→ **未决**（风险、待决策、需要
用户点的操作）。不要把完整代码贴聊天代替落盘；改完就写文件，不要声称用了未提供的工具。
