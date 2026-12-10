# AGENTS.md — Rin Launcher 接手指南

> 面向下一位接手的 AI / 工程师。最后更新：2026-12-09，基线 `v1.2.10-pre`（commit 见 `git log`）。
> 发布形态已定案：只有便携 zip，无安装器、无签名（见第 2 节）。
> 先读完本文件再动代码。规则优先级：用户当场指令 > 本文件 > 个人偏好。
> 不确定就查代码 / 官方文档，不要凭记忆断言。

## 1. 项目是什么

Rin Launcher 是 Windows 10/11 的启动台：常驻右下角的小窗、托盘、全局热键、
启动台编辑、设置、自动更新和独立恢复模式。技术栈：

- Python 3.15（`requires-python = ">=3.15"`）
- PySide6 >= 6.6,< 6.14（当前验证 6.12.1）
- QML + RinUI 0.5.0（`rinui==0.5.0`，补丁记录见 `docs/rinui-local-patches.md`）
- Nuitka standalone 打包，UPX 只压主 exe
- GitHub Actions：`main` 跑 CI，`v*` tag 跑 Release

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
4. **Nuitka + UPX 策略**：只对主 exe 执行 `upx --best`。不要压 Qt DLL /
   插件：实测冷启动会从约 1.05 s 退化到约 2.2 s，已明确拒绝。
5. **zip 体积门禁 100 MiB**（CI 用 PowerShell 的 1 MB = 1,048,576 B）。
   1.2.10 起内置 MiSans 两个字重（Medium 380 / Bold 630，共 12.6 MB），门禁保持 100 MiB；新增依赖前先估算。
6. **不要随手改更新载荷结构 / `appmodset.conf` 语义 / 单实例协议**。
   这些牵一发动全身；要改必须同时更新 `updater.py`、`app_mode.py`、
   `install-manifest.json` 生成逻辑、测试与文档。
7. **不提交运行时文件**：`data/`、`appmodset.conf`、`updates/`、`backup-*`、
   `dist/`、`build/`、`.venv*`、日志、密钥、用户配置。提交前看 `git status`。

## 3. 目录与职责

```text
rin_launcher/   后端。__init__.py 是版本号唯一来源；main.py 入口与启动模式；
                config_manager 配置与 QML 契约（备份 / 通知 / 缩略图是它的 mixin）；
                app_mode / updater / elevation / runtime / single_instance /
                logging_setup 各管一块；hotkey、tray、effects、drive*、system_* 按功能分。
qml/            CompactWindow（小窗，别随便加 QtQuick.Window）、LauncherEditorWindow、
                SettingsWindow、RecoveryWindow、OobeWindow；pages/ components/ dialogs/。
scripts/        build_nuitka / build_zip / build_manifest / lint_qml / verify_ui /
                verify_modes / bench_frozen / repair.ps1。
tests/          pytest；改行为必须补回归测试。
docs/           Nuitka 迁移、RinUI 补丁等长文档。
.github/        ci.yml（main）、release.yml（v* tag）。
```

## 4. 运行期语义（改之前必须理解）

### 4.1 路径

- 源码：`python -m rin_launcher.main`（README 的标准入口）。
  配置目录是 `%APPDATA%\RinLauncher`。
- 冻结包：`dist/RinLauncher/RinLauncher.exe`，配置在 exe 同级 `data/`。
- `runtime.bundle_root()` 是只读资源根；`runtime.app_dir()` 是安装目录。
  Nuitka 靠 `__compiled__` 识别，**不要直接判断 `sys.frozen`**。

### 4.2 `appmodset.conf`

逐行 `key==value`，布尔只认 `true` / `false`。默认键：

```text
first-run / normal-boot / failsafe / debug / channel / recovery
```

优先级：`failsafe > recovery > first-run > debug`。`recovery` 或 `failsafe`
为真时只加载恢复窗口；`normal-boot==false` 表示启动不自动显示小窗；
`channel` 是 `stable` / `prerelease` 的单一来源。

安装目录不可写时，`ConfigManager._write_app_mode()` 会退到数据目录的
`appmodset.conf` 覆盖文件。`main.py` 在抢单实例锁之前就调用
`app_mode.load_effective(None, peek_config_dir())` 把覆盖值叠进来，否则
Program Files 下写的 `recovery==true` 会被旧实例挡掉。这条合并路径已有测试；
新增 appmodset 键时两边（`app_mode` 与 `main.py` 的预读）都要照顾到。

### 4.3 重启

- `restartWithMode("recovery")` 必须先写 `recovery==true`、
  `failsafe==false`，再重启；只有恢复窗口里的「继续使用」调用
  `restartWithMode("normal")` 才清掉两个标记。
- `safe` / `diagnostic` 是一次性命令行模式，不落盘；重启时
  `_restart_target()` 会从旧 argv 里剥掉 `--recovery` / `--safe-mode` /
  `--diagnostic`，再附加本次目标。
- 源码模式重启用 `sys.executable -m rin_launcher.main`，工作目录
  `runtime.bundle_root()`。**不要回到 `sys.argv[0]`**：`python -m` 下它
  指向包内 `main.py`，直接按路径启动会走错 bootstrap。
- **不要把 `sys.executable` 当安装 exe**：Nuitka standalone 默认把它设成
  `<安装目录>\python.exe`（构建时 Python 的 basename），这个文件并不存在；
  从旧快捷方式、8.3 短路径或改名副本启动时还可能指向别处。自启动、重启、
  提权辅助、更新 / 修复、通知注册统一走 `runtime.launch_target()`。
  `main.py` 在导入 Qt 之前会调用
  `runtime.adopt_canonical_executable()` 把它归一到
  `runtime.app_dir() / "RinLauncher.exe"`，启动日志里的 `Runtime:` 行会
  记录 `exe / raw / processImage / launchTarget`。
- 排查启动路径用 `RinLauncher.exe --runtime-info=<json>`；CI 的冻结包冒烟
  会同时验收正常启动和「复制成 python.exe 启动」两种路径。
- 重启辅助脚本会等旧 PID 消失（最多 60 s），再 `Start-Process`；拉起后观察
  1.5 s，子进程提前退出会重试（最多 5 次），全程写
  `%TEMP%\rinlauncher-restart-<pid>.log`。不要改回「固定睡 2 秒」：退出时停
  托盘 / 热键 / 监听偶尔更慢，新进程会撞上单实例锁后静默退出，表现为
  「程序关掉后再也没起来」。
- 更新安装脚本自己会等 60 s + 1.2 s，再覆盖、校验、拉起；不要把这段等待
  删掉或缩短到不可靠的固定值。

### 4.4 单实例与退出

- `QSharedMemory` 占位 + `QLocalServer`，命令只有 `show` / `quit`。
- 恢复类模式不抢锁、也不被旧实例拦截。
- 安装 / 升级 / 卸载前用 `RinLauncher.exe --quit` 让主实例优雅退出；
  它只建 `QCoreApplication`，不加载 QML、不抢锁。

### 4.5 启动顺序

`main.py`：恢复模式（命令行或 appmodset）→ 否则抢单实例锁 → 创建小窗 →
`Launcher.run()`。`run()` 里：恢复窗口 > 首次运行 OOBE > 正常小窗
（受 `startMinimized` / `normal-boot` 影响）。

## 5. UI 规则

### 5.1 设置与启动台编辑窗口

两个窗口都用 RinUI 的 `FluentWindow`（`FluentWindowBase` + `NavigationView`），
标题栏、圆角、最大化行为、左侧导航栏全部由组件库提供。**不要退回手写导航条**：
1.2.10 之前那套仿 WinUI 3 的侧栏（展开 280 / 折叠 48、汉堡按钮、左侧强调条）
已经删除，行为与 RinUI 不一致，维护成本也高。

- `navigationItems` 每项 `{ title, icon, page }`，`page` 必须是**绝对 URL**
  （`Qt.resolvedUrl("pages/settings/GeneralPage.qml")`）。NavigationView 用
  `currentPage === itemData.page` 判断高亮，传 Component 时 `toString()` 不稳定，
  高亮会整片失效。
- `titleEnabled` 保持 `false`：NavigationBar 会把「返回 + 图标 + 标题」放进
  TitleBar 的左侧区，两边都开就会看到两个标题。
- 设置分类页在 `qml/pages/settings/` 下各是一个独立页面，由
  `SettingsPageFrame` 提供标题与内容区。它们共用的状态（`model` / `pending` /
  `syncing` / `updater` / `apply()` / `flush()` / `openConfirm()`）收在
  `SettingsStore` 单例里，分类页继续用 `page.xxx` 访问，不用改调用点。
- 分类页的 `Flickable` 统一：`contentWidth: width`、
  `contentHeight: content.implicitHeight + 48`、内容 `x/width` 用
  `min(width - 48, 860)` 居中、底部留 48 px。`SettingsPageFrame` 的标题用同一套
  公式，改一边必须改另一边，否则会差 8 px。
- `SettingsWindow` 最小 900×620、默认 1040×760；`LauncherEditorWindow` 最小
  900×580、默认 1040×740。
- 抓图脚本通过 `findChild(QObject, "settingsPage")` 上的 `currentIndex` 切页，
  那个对象是 `SettingsWindow` 里的隐藏代理，与 `SettingsStore` 双向同步；
  改名要先改 `scripts/verify_ui.py` 与 `scripts/verify_modes.py`。

### 5.2 组件与控件

- 设置分组用 `qml/components/SettingsGroup.qml`，行用 `FormRow.qml`，
  标题用 `ZoneHeader.qml`。
- **不要用 RinUI 的 `SettingItem` / `SettingCard` 替代 `FormRow`**：它把
  左侧内容限制在行宽 60%，宽输入框会被挤变形。
- 图标名必须是 `Utils.fontIconIndex` 里存在的 `ic_fluent_*`；不确定就用
  项目里已经出现的名字。`AppIcon` 支持 `lawnicons:`、`file:`、`url:`。
- `CompactWindow.qml` 在 `import RinUI` **之后**再 `import QtQuick.Window`：
  QML 里后导入的类型优先，这样 `Window` / `Text` 解析到 Qt Quick 原生类型，
  而不是 RinUI 自带标题栏与背景的窗口包装。不要调换导入顺序。
- QML 用 `qsTr()`；中文正文用全角标点；文件 UTF-8；不要在代码 / 注释 /
  提交信息里写角色口癖或梗。

### 5.3 布局检查

UI 改动至少检查：

- 1040×760 默认尺寸；
- 900×620 最小尺寸；
- 导航展开 / 折叠；
- 125% 和 150% DPI（如有条件）；
- 最后一张卡片能滚到、不被底边裁切；
- 更新页在「可安装」按钮出现时仍不溢出。

自动抓图：

```powershell
.venv-nuitka\Scripts\python.exe scripts\verify_ui.py
.venv-nuitka\Scripts\python.exe scripts\verify_modes.py
```

输出在 `build/verify-ui/`、`build/verify-modes/`，不进提交。

## 6. 本机环境与常用命令

这台机器没有 `gh`，系统 Python 也可能没装 ruff / pytest。项目虚拟环境：

```powershell
.venv-nuitka\Scripts\python.exe
```

常用检查：

```powershell
# 源码运行
.venv-nuitka\Scripts\python.exe -m rin_launcher.main

# 静态检查
.venv-nuitka\Scripts\python.exe -m ruff check rin_launcher tests scripts --no-cache
.venv-nuitka\Scripts\python.exe -m pytest tests -q
.venv-nuitka\Scripts\python.exe scripts\lint_qml.py
```

UI / 模式抓图见 5.3。构建：

```powershell
# 本地没有 MSVC 时（只用 Zig，跳过 LTO）
.venv-nuitka\Scripts\python.exe scripts\build_nuitka.py --zig --upx

# CI / 有 MSVC 时（自动 --lto=yes）
.venv-nuitka\Scripts\python.exe scripts\build_nuitka.py --upx
```

本地构建不是发布的前置条件；CI 会用 MSVC + LTO 重新构建。用户要求“直接
CI”时，不要花时间在本地压冻结包，但仍应跑源码级测试 / lint。

## 7. 修改流程（Definition of Done）

1. **先读**：`git status`、相关入口、调用方、测试。不要凭文件名猜行为。
2. **先复现**：能写失败测试就写；不能就保留日志 / 命令输出作为证据。
3. **最小改动**：只改与问题相关的代码；不顺手重构、不改行尾、不动
   lockfile、不加不必要依赖。
4. **补测试**：新增行为至少一个回归测试；重启 / 恢复 / 更新 / 单实例
   这类路径优先做纯函数或脚本内容测试，避免真弹 UAC。
5. **跑检查**：ruff + pytest + qmllint；UI 改动加 verify_ui / verify_modes。
6. **同步文档**：CHANGELOG、README（当前版本 / 版本记录）、ROADMAP；
   行为或构建变化补 `docs/`。
7. **提交**：一次一件事；`git add` 具体文件，不用 `git add -A`；
   Conventional Commits，中文正文；提交前 `git status` 和
   `git diff --check`。
8. **推送前确认**：工作区干净、版本号正确、CHANGELOG 标题能被 CI 正则
   匹配、没有 `appmodset.conf` / `data/` 混入。

## 8. 版本与文档同步清单

发布前逐项确认：

- [ ] `rin_launcher/__init__.py` 的 `__version__` 是目标版本。
- [ ] `CHANGELOG.md` 新标题严格为 `## X.Y.Z（说明）— YYYY-MM-DD`（稳定版，如
      `## 1.3.0（…）— 2026-12-05`）或 `## X.Y.Z-pre（说明）— YYYY-MM-DD`
      （预发布）。Release 用正则按版本截取，括号内的说明不可省。
- [ ] `README.md` 当前版本、构建说明里的版本、版本记录。
- [ ] `ROADMAP.md` 当前开发线与本次已完成项。
- [ ] 行为 / 构建变化涉及的 `docs/*.md`。
- [ ] 测试示例里若把旧版本当“当前版本”，改成新版本或明确标注历史。
- [ ] 没有在代码 / 文档里留下 `1.2.4-pre` 之类的过期“当前版本”。

## 9. 发布流程

### 9.1 预检

```powershell
git status --short                 # 必须干净
.venv-nuitka\Scripts\python.exe -m ruff check rin_launcher tests scripts --no-cache
.venv-nuitka\Scripts\python.exe -m pytest tests -q
.venv-nuitka\Scripts\python.exe scripts\lint_qml.py
```

### 9.2 提交与打 tag

```powershell
git add <具体文件>
git commit -m "fix(1.2.7-pre): ..."
git push origin main

git tag v1.2.7-pre
git push origin v1.2.7-pre
```

tag 必须匹配 `^v\d+\.\d+\.\d+(-[0-9A-Za-z][0-9A-Za-z.-]*)?$`，否则
Validate tag 会直接失败。`-pre` 结尾会自动 `prerelease=true`、
`make_latest=false`；不带后缀的 `vX.Y.Z` 是稳定版，会走
`prerelease=false`、`make_latest=true`。

发布 1.3.0 时同时要做：

```powershell
# 1) rin_launcher/__init__.py 的 __version__ 去掉 -pre
# 2) CHANGELOG 顶层段落改成 ## 1.3.0（…）— YYYY-MM-DD
# 3) README 的「当前版本」与版本记录同步
git tag v1.3.0
git push origin v1.3.0
```

### 9.3 监控 Release

本机没有 `gh`，用 GitHub API：

```powershell
$h = @{ 'User-Agent' = 'RinLauncher-CI' }
$run = (Invoke-RestMethod -Headers $h `
  "https://api.github.com/repos/yixuan0826/RinLauncher/actions/workflows/release.yml/runs?per_page=1").workflow_runs[0]
$run.id; $run.status; $run.conclusion

Invoke-RestMethod -Headers $h `
  "https://api.github.com/repos/yixuan0826/RinLauncher/actions/runs/$($run.id)/jobs" |
  ForEach-Object { $_.jobs.steps | Select-Object conclusion, name }
```

Release 必须全部通过的关键步骤：

`Validate tag` → `Ruff` → `Pytest` → `QML lint` → `Build` →
`Smoke test frozen package` → `Clean runtime files` → `Build install manifest` →
`Upgrade dry-run` → `Package (zip)` → `Verify zip size gate` →
`Extract release notes` → `Publish release`。

### 9.4 发布后验收

```powershell
$rel = Invoke-RestMethod -Headers $h `
  "https://api.github.com/repos/yixuan0826/RinLauncher/releases/tags/v1.2.7-pre"
$rel.prerelease          # True
$rel.assets | Select-Object name, size, digest
```

必须确认：

- 预发布：`prerelease=true`、`draft=false`，且不是 Latest；
  稳定版（1.3.0 起）：`prerelease=false`、`make_latest=true`；
- 资产唯一且名为 `RinLauncher.zip`；
- `size` 未超过 100 MiB 门禁；
- `digest` 以 `sha256:` 开头，记录到交付说明（稳定版还要写进 Release body，
  无签名时这是用户唯一能自查的东西）；
- Release body 是 CHANGELOG 对应版本段落，中文正常。

### 9.5 失败处理

- CI 失败：先看具体步骤日志，在主分支修复后重新提交。
- tag 已推但 Release 未发布：修复后删除本地 / 远程 tag 再重打，需先向
  用户确认。
- Release 已发布：不要移动 / 覆盖已发布 tag；发新的 `-pre` 版本，并在
  CHANGELOG 说明。删除 Release / tag、force push 必须先取得明确确认。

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
13. **`gh` 不可用**；不要假设能 `gh run watch`，用 REST API 或网页。
14. **不需要本地完整构建**；CI 是发布构建的权威，除非用户明确要求本地
    冻结包验证。
15. **MiSans 的 `usWeightClass` 用非标准刻度**：Thin 150 / ExtraLight 200 /
    Light 250 / Normal 305 / Regular 330 / Medium 380 / Demibold 450 /
    Semibold 520 / Bold 630 / Heavy 700。注意 `Normal` 比 `Regular` 还细，
    想要"更饱满的正文"不能用它。随包只放 Medium(380) 与 Bold(630)：正文把
    `QGuiApplication` 默认字体设成 380，RinUI 的 `Text` 请求 `Font.Normal`(400)
    也落到 380；标题请求 `Font.DemiBold`(600) 落到 630。QML 里要粗体写
    `font.weight: 630`，不要写 `Font.DemiBold`。

## 11. 当前基线与最近工作

### 11.1 最近完成

逐版本细节在 `CHANGELOG.md`，这里只留对后续开发有约束力的：

- **1.2.4-pre**：构建从 PyInstaller 迁到 Nuitka standalone，新增
  `runtime.py` 路径兼容层与 `--quit` 单实例命令；UPX 只压主 exe。
- **1.2.5-pre / 1.2.6-pre**：重启辅助脚本等旧 PID 退出并重试；恢复标记落盘；
  设置侧栏改 WinUI 3 NavigationView（280 / 48，最小 900×620）；小窗右键菜单
  改用不透明独立窗口。
- **1.2.7-pre**：`runtime.launch_target()` / `adopt_canonical_executable()`
  把 Nuitka 的 `sys.executable` 归一到安装目录的 `RinLauncher.exe`。
- **1.2.9-pre**：运行时升到 Python 3.15.2；字体换成 MiSans 常规字重；
  启动台缩放改成整块界面缩放。
- **1.2.10-pre**：设置与启动台编辑窗口改用 RinUI `FluentWindow` +
  `NavigationView`，手写导航条删除；字体改成 Medium(380) / Bold(630) 两档；
  托盘右键菜单改用 QML 浮层，与启动台右键菜单同一套渲染。

### 11.2 当前发布基线

每次发版后只更新这一节，历史数字不要往回改。

- tag / Release：`v1.2.10-pre`
- 测试：247 passed；qmllint 55 个文件 0 失败
- 体积与 SHA-256 以 Release 页为准

### 11.3 下一步建议

1. 安装器与代码签名**已定案不做**（2026-11-30），不要再当待决策项；
   1.3.0 收尾清单见 `ROADMAP.md`「1.3.0 收尾（P0）」。
2. Program Files 正式支持**取消**；但数据目录 `appmodset.conf` 覆盖机制要
   留着 —— 便携 zip 解压到只读位置时仍需要它。
3. 升级前必须查安装目录可写性：便携版可能被解压到任何地方，`canInstall`
   只看「已下载 + 打包运行 + 文件在」会给出误导性的「可安装」。
4. Win10 22H2 用同版本冻结包复测小窗 / 菜单圆角与材质，以及 MiSans 字重。
5. 更新器 / 恢复模式的新改动优先补纯逻辑测试，避免测试里真弹 UAC。

## 12. 交付格式

回复用户时用四段：

- **结论**：先给结果，事实必须真。
- **变更**：`path:line`，只列关键改动。
- **验证**：命令 + 真实输出摘要；未验证要写“未验证”+ 原因。
- **未决**：风险、待决策、需要用户点的操作。

不要把完整代码贴聊天代替落盘；改完就写文件。不要声称使用了未提供的工具。
