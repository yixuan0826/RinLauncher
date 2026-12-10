# Rin Launcher

> **VIBE CODING 提示**：代码与文档由 AI 辅助生成，未经专业安全审计。提权（UAC）、
> 自启动等功能会接触系统，请自行评估风险后使用。

基于 **RinUI（PySide6 + QML）** 的 Windows 桌面启动台：常驻右下角的小窗负责「点一下
即可」，启动台编辑与设置各自独立成窗。当前版本 **1.2.10-pre**（开发代号 **Remielle**），
是 1.3.0 的 Nuitka 预发布验证版（Python 3.15 / RinUI 0.5.0 / PySide6 6.12），完整变更见
[更新日志](CHANGELOG.md)，历史发行见
[Releases](https://github.com/yixuan0826/RinLauncher/releases)。

## 功能

| | |
| --- | --- |
| 🪟 **常驻小窗** | 云母桌面挂件，Win11 圆角（RinUI `windowRadius`，当前 7px），固定右下角、沉底、不抢焦点；Win10 用 `SetWindowRgn` 裁剪同样的圆角 |
| 🧩 **槽位** | 2 × 5 双行面板（最多 10 格）+ 存储区；每格可设文件 / 命令 / 网址 / 按键 / UWP |
| 🖱 **右键菜单** | 快捷方式可运行 / 管理员运行 / 编辑；存储卡可打开 / 编辑；U 盘卡可打开 / 刷新 |
| 💽 **存储卡片** | 固定到文件夹或整块磁盘；磁盘显示卷标，U 盘是固定的内置卡片并自动检测 |
| 🎛 **系统控制** | 音量、Wi-Fi、移动热点；状态每 2 秒与系统同步 |
| 🚀 **开始菜单导入** | 普通 / UWP / WSA / WSL 合并列表；UWP 读包清单、WSA 读快捷方式图标 |
| ⚡ **冷启动** | winrt / pycaw / watchdog 延迟导入，托盘与热键让首帧先出现 |
| 🔄 **更新** | 稳定 / 预发布双通道提醒；版本列表任选版本下载安装；镜像测速、sha256 与 `install-manifest.json` 校验；覆盖前自动备份，失败回滚 |
| 💾 **备份** | 手动备份永久保留；每 7 天自动备份，保留最近 8 份；恢复前先兑底一份；坏 YAML 保留原文件并自动尝试最近备份 |
| 🛡 **恢复模式** | 独立进程：点入口后主程序退出，只剩恢复窗口；安全 / 诊断模式、恢复备份、重置与清理；附 `repair.ps1` 检查 / 回滚安装 |
| 🌱 **后台节能** | 更新检查、下载与后台轮询使用 Windows EcoQoS 线程级调度；界面、热键与按键回放不降频 |
| 🔔 **通知** | 按功能类别选择渠道：应用内提示 / 托盘气泡 / Windows 原生通知 |
| 🔍 **搜索** | 启动台编辑页支持中文、全拼与首字母（`qidongtai` / `qdt`） |
| ⌨️ **按键模拟** | 录制或手动编辑，支持组合键与长按，兼容中日韩输入法 |
| 🎨 **图标** | Fluent / 随包 Lawnicons / 自定义图片 / 从 exe·dll·lnk·UWP 包清单提取；界面图标一律单色 |
| 🔐 **提权** | 条目级 UAC、提权前确认、任务计划管理员自启动 |

---

## 界面与操作

- **小窗**：标题条（编辑 / 更多）→ 双行面板 → 存储区 → 系统控制条。左键启动；
  右键快捷方式格子可「运行 / 管理员运行 / 编辑」，右键存储卡可「打开 / 编辑」，
  右键 U 盘卡可「打开 / 刷新」；「更多」里能打开设置、重启、提权重启、隐藏与退出。
  标题、卡片与系统控制条统一使用 RinUI 的 `Theme.typography` / `windowRadius` 令牌，
  视觉基线对齐 RinUI 官方 Gallery。
- **存储区**：第一张卡片固定到设置里选的文件夹或磁盘 —— 磁盘显示卷标（如「课件」），
  文件夹显示目录名；后面的 U 盘槽位插上才亮。
- **系统控制**：音量滑条可静音；Wi-Fi 开关会自动连回第一个标记「自动连接」的网络；
  热点固定为 `rinlauncher-hotspot` / `12345678`（WPA2），开热点前会自动打开 Wi-Fi。
- **设置**：通用（启动 / 热键 / 权限）、个性化（主题 / 强调色 / 磁贴尺寸 / 动画）、
  窗口（缩放 / 贴角 / 偏移）、通知（类别 × 渠道）、更新、备份、存储、关于。
  左侧分类栏可折叠。
- **开始菜单导入**：编辑窗口标题栏或槽位编辑器里点「从开始菜单导入」，普通快捷方式、
  UWP、WSA 与 WSL 合并成一张列表，搜索后多选添加；名称固定单行、过长省略；UWP 从
  包清单、WSA 从快捷方式 `IconLocation` 读取真实图标。
- **托盘与热键**：托盘可显示 / 隐藏、打开编辑或设置、打开配置目录、重载、退出；
  默认热键 `Ctrl+Space`，编辑 / 设置窗口关闭时只收起自己。
- **恢复模式**：小窗「更多」菜单、托盘右键菜单、设置 → 存储与更新页都能进入，
  也可以用 `--recovery` 启动。它**不是**一个弹窗：主程序会退出，重启到一个只加载
  恢复窗口的独立进程 —— 小窗、托盘、全局热键与系统轮询都不会启动，关掉窗口就退出程序。

## 快速开始

**下载**：从 Releases 下载 `RinLauncher.zip`，解压后运行 `RinLauncher.exe`。
数据保存在同级 `data/`（`config.yaml`、`logs/`、`icons/`、`backups/`）；
目录不可写时自动回退到 `%APPDATA%\RinLauncher`。

**源码运行**（需要 Python 3.15 或更高）：

```bash
git clone https://github.com/yixuan0826/RinLauncher.git
cd RinLauncher
pip install -r requirements.txt
python -m rin_launcher.main
```

RinUI 自 1.2.1 起不再内联，由 `requirements.txt` 里的 `rinui==0.5.0` 提供；
下游对接的本地补丁清单见 `docs/rinui-local-patches.md`。

源码模式的数据目录是 `%APPDATA%\RinLauncher`。

**打包（Nuitka）**：

```bash
pip install -r requirements.txt -r requirements-build.txt
python scripts/build_nuitka.py --upx        # 有 MSVC（CI / 正式构建）
python scripts/build_nuitka.py --zig --upx  # 本机没有 MSVC 时用 Nuitka 自带 Zig
```

产物是 `dist/RinLauncher/`（exe + qml / assets / RinUI / Qt 运行库），发布时由
CI 生成 `RinLauncher.zip`。构建脚本会裁掉 WebEngine、3D、Charts、OpenGL 等
未使用 Qt 模块；发布前可用 `scripts/bench_frozen.py` 测冻结包冷启动。

1.2.10-pre 只发布便携 zip，不提供安装器；未签名产物的 SmartScreen 提示属预期。
首次运行时 Windows 会显示「已保护你的电脑」：点「更多信息」→「仍要运行」即可。
发布页同时给出 `RinLauncher.zip` 的 SHA-256，可自行核对下载内容；
不放心二进制时，也可以克隆仓库按源码运行（见下方「快速开始」）。

---

## 更新与备份

- **更新**：稳定版取 Latest，测试版取最新 Pre-Release；包名固定 `RinLauncher.zip`。
  下载完成后点「安装并重启」，脚本会等待进程退出、覆盖安装目录并保留 `data/`。
  设置里可切换 GitHub / ghfast / ghproxy 镜像并手动测速，测速完成后可自动切到
  最快的可用源（可关闭）；下载慢或离线时也可选择本地 `RinLauncher.zip` 安装。
  安装流程仅在打包版可用，源码模式只能检查、下载或打开下载目录。
- **备份**：手动备份不会被清理；自动备份默认每 7 天一次、保留最近 8 份，
  间隔与份数可在设置里改。备份页可逐份恢复或删除，恢复前会自动保存当前配置。
  每次写盘前还会额外保留 10 份 `config.yaml.bak.*` 兜底。
- **日志**：写入 `data/logs/log-<年月日>.txt`（如 `log-261026.txt`），保留最近
  30 天；「设置 → 存储」可一键导出 ZIP 或清理历史日志。

## 配置

路径：`data/config.yaml`（源码模式为 `%APPDATA%\RinLauncher\config.yaml`）。
外部修改会自动重载（0.5 秒防抖）。

```yaml
version: 3
launcher:
  slots:
    - {kind: action, row: 0, label: 记事本, action: {type: file, target: notepad.exe}}
    - {kind: tool, row: 0, key: configFolder}
    - {kind: path, row: 1, label: D 盘, path: "D:\\"}
  storagePath: ""          # 空 = 用户主目录；盘根会显示卷标，文件夹显示目录名
settings:
  theme: system            # system | light | dark
  accentColorMode: system  # system | custom
  accentColor: "#0078d4"   # accentColorMode=custom 时生效
  tileSize: medium         # small | medium | large（只影响格子边长）
  windowScale: 1.0         # 0.8 – 1.4，整块启动台界面一起缩放
  globalHotkey: "Ctrl+Space"
  startupMode: off         # off | normal | admin
  updateChannel: stable    # stable | prerelease
  updateMirror: github     # github | ghfast | ghproxy
  updateMirrorAuto: true   # 测速后自动选择最快镜像
```

槽位 `kind`：`action`（完整动作）/ `tool`（内置功能）/ `path`（路径）；
`row` 0 = 面板，1 = 存储区。U 盘卡片固定显示在存储区，不占槽位、不可增删改。
内置功能 key：`launcherPage` `settings` `configFolder`
`configFile` `reload` `elevate` `hide` `quit`。旧版 `apps` / `tools` / `keymouse` 配置会在读取时自动迁移。

---

## 动作类型与按键

| 类型 | 字段 | 说明 |
| --- | --- | --- |
| `file` | target / arguments / working_dir / run_as | 路径或 PATH 里的程序名 |
| `cmd` | target + arguments | 交给 shell 执行 |
| `url` | target | 自动补 `https://`；自定义协议（如 `classisland://`）原样交给系统 |
| `uwp` | target | UWP / WSA 的 AUMID，经 `shell:AppsFolder` 启动 |
| `keyboard` | keyboard_steps | 按顺序回放按键 / 等待 |

按键步骤：`{type: key, key: "ctrl+c", action: click|press|release, duration: 0.1}`
或 `{type: wait, duration: 0.5}`；有 `vk` 时优先按虚拟键码回放。
中日韩输入法下可打印字符走 `WM_CHAR` 注入，组合键与功能键仍走虚拟键码。

**占位符**：`{appdir}` `{configdir}` `{homedir}` `{tempdir}` `{desktop}` `{documents}` `{downloads}`；
`~` 与环境变量（`%APPDATA%`）同样会展开。

**图标**：`ic_fluent_*`、`lawnicons:*`、`file:<路径>`、空串（占位）。
更多 Lawnicons：`python scripts/vendor_lawnicons.py --source <svg 目录>`。

---

## 开发

```
rin_launcher/   Python 后端（配置 / 动作 / 系统控制 / 更新 / 输入法）
qml/            三个窗口与组件（components / dialogs / pages）
docs/           RinUI 补丁清单等维护文档
tests/          pytest 回归
```

- RinUI 是 pip 依赖（`rinui==0.5.0`），不再内联；旧的那叠本地补丁的结论记在
  [`docs/rinui-local-patches.md`](docs/rinui-local-patches.md)。
- 后端按职责分模块：默认值与清洗在 `config_schema`，配置文件监听见
  `config_watcher`，更新器的 Release 解析在 `updater_release`，音量与 Wi-Fi /
  热点分别是 `system_audio` 与 `system_network`；`config_manager` 只留 QML 契约与状态。
- 小窗界面按块拆在 `qml/components/`：`CompactPanel` / `CompactStorageRow` /
  `CompactMiniBar` / `CompactToast` / `SystemControlBar`。
- 三个窗口各自使用独立 QML 引擎；编辑 / 设置窗口按需创建。
- 下拉用 `onActivated: function (index) {...}`；弹窗用 `dialogs/AppDialog.qml`。
- 检查：`ruff check rin_launcher tests scripts` 与 `pytest -q`。
- 真机 UI 验证：`python scripts/verify_ui.py`（窗口自动置底，抓图输出到 `build/verify-ui/`）。
- 启动路径诊断：`RinLauncher.exe --runtime-info=<json>`（源码 / 冻结都支持），
  输出 `sys.executable`、真实进程映像、安装目录与归一后的启动目标；自启动 /
  重启指向旧 exe 时先看这里。
- 冷启动分段计时：`python scripts/bench_startup.py`（无头，适合同机前后对比）。
- 重依赖（`winrt` / `pycaw` / `watchdog`）保持延迟导入，不要挪回模块顶层。

## 版本记录

完整变更见 [CHANGELOG.md](CHANGELOG.md)，历史发行见
[Releases](https://github.com/yixuan0826/RinLauncher/releases)。

## 已知限制

- 仅 Windows；非 Windows 上相关功能安全降级或直接提示失败。
- 自动更新与离线安装只在打包版可用；源码模式只能检查、下载或打开下载目录。
- 小窗固定沉底、高度为桌面可用高度的一半，被最大化窗口挡住属预期。
- 托盘不可用时，关掉编辑 / 设置窗口可能直接退出程序。
- 个别没有声明清单图标的 UWP 应用仍会用类型占位图标；普通 `.lnk`（含 WSA 安卓应用）
  与绝大多数 UWP 应用会带上真实图标。
- 存储卡片固定在配置的文件夹或磁盘上；路径不存在时显示「容量未知」，不会自动回退主目录。
- 目标程序以管理员运行时，非提权进程的按键注入会被 UIPI 拦下。
- 只读 `WM_KEYDOWN` 的程序（部分游戏）可能收不到 Unicode 注入的字符。

---

## 许可证与致谢

MIT（见 [`LICENSE`](LICENSE)）。[RinUI](https://github.com/RinLit-233-shiroko/Rin-UI) 为 MIT；
[Lawnicons](https://github.com/LawnchairLauncher/lawnicons) 为 Apache-2.0（图标补过 `viewBox`，
见 ssets/icons/lawnicons/NOTICE）；Fluent UI System Icons 为 MIT。
界面字体 MiSans 版权归小米科技，依《MiSans 字体知识产权许可协议》随包使用（见
ssets/fonts/LICENSE-MiSans.txt）。
更多依赖与版本信息见「设置 → 关于与鸣谢」。
