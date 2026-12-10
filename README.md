# Rin Launcher

> **VIBE CODING 提示**：代码与文档由 AI 辅助生成，未经专业安全审计。提权（UAC）、
> 自启动等功能会接触系统，请自行评估风险后使用。

基于 **RinUI（PySide6 + QML）** 的 Windows 桌面启动台：常驻右下角的小窗负责「点一下
即可」，编辑与设置各自独立成窗。当前 **1.2.10-pre**（**Remielle**）是 1.3.0 的 Nuitka 预发布
验证版（Python 3.15 / RinUI 0.5.0 / PySide6 6.12），变更见 [CHANGELOG.md](CHANGELOG.md)。

## 功能

| | |
| --- | --- |
| 🪟 **常驻小窗** | 云母桌面挂件，Win11 圆角（`windowRadius`，当前 7px），固定右下角、沉底、不抢焦点；Win10 用 `SetWindowRgn` 裁同样的圆角 |
| 🧩 **槽位与菜单** | 2 × 5 双行面板（最多 10 格）+ 存储区，每格可设文件 / 命令 / 网址 / 按键 / UWP，条目级 UAC 与提权前确认；右键快捷方式运行 / 管理员运行 / 编辑，存储卡打开 / 编辑，U 盘卡打开 / 刷新；「更多」里有设置、重启、提权重启、隐藏与退出 |
| 💽 **存储与控制** | 固定到文件夹或整块磁盘，磁盘显示卷标；U 盘是内置卡片并自动检测。音量 / Wi-Fi / 热点每 2 秒与系统同步 |
| 🚀 **开始菜单导入** | 普通 / UWP / WSA / WSL 合并列表；UWP 从包清单、WSA 从 `IconLocation` 取真实图标 |
| ⚡ **冷启动与节能** | winrt / pycaw / watchdog 延迟导入，托盘与热键让首帧先出现；后台轮询走 EcoQoS，界面 / 热键 / 按键回放不降频 |
| 🔄 **更新与备份** | 稳定 / 预发布双通道提醒，任选版本安装，镜像测速、sha256 与 `install-manifest.json` 校验，失败回滚；手动备份永久保留，另每 7 天自动备份、留最近 8 份 |
| 🛡 **恢复模式** | 独立进程：主程序退出，只剩恢复窗口；安全 / 诊断模式、恢复备份、重置与清理；附 `repair.ps1` |
| 🔔 **通知与搜索** | 通知按类别选渠道（应用内 / 托盘气泡 / 原生 Toast）；编辑页支持中文、全拼与首字母 |
| ⌨️ **按键与图标** | 录制或编辑组合键、长按，兼容中日韩输入法；图标取 Fluent / Lawnicons / 自定义 / exe·dll·lnk·UWP 包清单 |

---

## 界面与操作

- **设置**：通用、个性化、窗口、通知、更新、备份、存储、关于八类，左侧分类栏可折叠。
- **开始菜单导入**：编辑窗口标题栏或槽位编辑器里进入，四类应用合并成一张列表，搜索后多选添加。
- **托盘与热键**：托盘可显示 / 隐藏、打开编辑或设置、配置目录、重载、退出；默认热键 `Ctrl+Space`，编辑 / 设置窗口关闭时只收起自己。
- **恢复模式**：小窗「更多」、托盘菜单、设置 → 存储与更新都能进入，也可用 `--recovery` 启动。
  它**不是**弹窗：主程序退出，重启到只加载恢复窗口的独立进程，小窗、托盘、全局热键与系统
  轮询都不启动，关掉窗口就退出程序。

## 快速开始

**下载**：从 Releases 下载 `RinLauncher.zip`，解压后运行 `RinLauncher.exe`。数据保存在同级
`data/`（`config.yaml`、`logs/`、`icons/`、`backups/`），目录不可写时回退到 `%APPDATA%\RinLauncher`。

**源码运行**（需要 Python 3.15 或更高；RinUI 由 `requirements.txt` 的 `rinui==0.5.0` 提供，
本地补丁见 `docs/rinui-local-patches.md`）：

```bash
git clone https://github.com/yixuan0826/RinLauncher.git
cd RinLauncher
pip install -r requirements.txt
python -m rin_launcher.main
```

**打包（Nuitka）**：

```bash
pip install -r requirements.txt -r requirements-build.txt
python scripts/build_nuitka.py --upx        # 有 MSVC（CI / 正式构建）
python scripts/build_nuitka.py --zig --upx  # 没有 MSVC 时用 Nuitka 自带 Zig
```

产物是 `dist/RinLauncher/`（exe + qml / assets / RinUI / Qt 运行库），CI 生成
`RinLauncher.zip`；构建脚本会裁掉 WebEngine、3D、Charts、OpenGL 等未使用模块。

1.2.10-pre 只发布便携 zip，不提供安装器；未签名产物的 SmartScreen 提示属预期。
首次运行时 Windows 会显示「已保护你的电脑」：点「更多信息」→「仍要运行」即可。
发布页同时给出 `RinLauncher.zip` 的 SHA-256，可自行核对下载内容；
不放心二进制时，也可以克隆仓库按源码运行（见下方「快速开始」）。

---

## 更新与备份

- **更新**：稳定版取 Latest、测试版取最新 Pre-Release，包名固定 `RinLauncher.zip`。下载后点「安装
  并重启」，脚本等进程退出、覆盖并保留 `data/`；镜像可切 GitHub / ghfast / ghproxy 并测速。
- **备份**：手动备份不清理；自动备份默认每 7 天一次、保留最近 8 份，间隔与份数可改。
  恢复前自动保存当前配置，每次写盘前额外保留 10 份 `config.yaml.bak.*` 兜底。
- **日志**：`data/logs/log-<年月日>.txt`（如 `log-261026.txt`）保留 30 天，「设置 → 存储」可导出或清理。

## 配置

路径：`data/config.yaml`（源码模式为 `%APPDATA%\RinLauncher\config.yaml`），外部修改自动重载（0.5 秒防抖）。

```yaml
version: 3
launcher:
  slots:
    - {kind: action, row: 0, label: 记事本, action: {type: file, target: notepad.exe}}
  storagePath: ""          # 空 = 用户主目录；盘根显示卷标
settings:
  theme: system            # system | light | dark
  accentColorMode: system  # system | custom
  accentColor: "#0078d4"   # accentColorMode=custom 时生效
  tileSize: medium         # small | medium | large
  windowScale: 1.0         # 0.8 – 1.4
  globalHotkey: "Ctrl+Space"
  startupMode: off         # off | normal | admin
  updateChannel: stable    # stable | prerelease
```

槽位 `kind`：`action` / `tool` / `path`，`row` 0 = 面板、1 = 存储区；U 盘卡片固定显示
在存储区，不占槽位。内置 key：`launcherPage` `settings` `configFolder` `configFile`
`reload` `elevate` `hide` `quit`。旧版 `apps` / `tools` / `keymouse` 读取时自动迁移。

---

## 动作类型与按键

| 类型 | 字段 | 说明 |
| --- | --- | --- |
| `file` | target / arguments / working_dir / run_as | 路径或 PATH 里的程序名 |
| `cmd` | target + arguments | 交给 shell 执行 |
| `url` | target | 自动补 `https://`；自定义协议（如 `classisland://`）原样交给系统 |
| `uwp` | target | UWP / WSA 的 AUMID，经 `shell:AppsFolder` 启动 |
| `keyboard` | keyboard_steps | 按顺序回放按键 / 等待 |

按键步骤：`{type: key, key: "ctrl+c", action: click|press|release, duration: 0.1}` 或
`{type: wait, duration: 0.5}`；有 `vk` 时优先按虚拟键码回放，中日韩输入法下可打印字符走 `WM_CHAR`
注入。**占位符**：`{appdir}` `{configdir}` `{homedir}` `{tempdir}` `{desktop}` `{documents}`
`{downloads}`，`~` 与环境变量同样展开。**图标**：`ic_fluent_*`、`lawnicons:*`、`file:<路径>`、
空串（占位），扩充用 `python scripts/vendor_lawnicons.py --source <svg 目录>`。

---

## 开发

```
rin_launcher/   后端（配置 / 动作 / 系统控制 / 更新 / 输入法）
qml/            小窗、编辑、设置、恢复、OOBE 与 components / dialogs / pages
docs/ tests/    RinUI 补丁清单等维护文档；pytest 回归
```

模块划分、UI 规则、发布流程与踩坑见 [`AGENTS.md`](AGENTS.md)。常用检查：`ruff check rin_launcher
tests scripts`、`pytest -q`；真机 UI 用 `python scripts/verify_ui.py`（图出到 `build/verify-ui/`）；
启动路径诊断用 `RinLauncher.exe --runtime-info=<json>`；冷启动分段用 `python scripts/bench_startup.py`。

## 已知限制

- 仅 Windows；非 Windows 上相关功能安全降级或直接提示失败。自动更新与离线安装仅在打包版可用。
- 小窗固定沉底、高度为桌面可用高度的一半，被最大化窗口挡住属预期；托盘不可用时，
  关掉编辑 / 设置窗口可能直接退出程序。
- 个别没有声明清单图标的 UWP 应用仍用类型占位图标；普通 `.lnk`（含 WSA 安卓应用）与
  绝大多数 UWP 应用会带上真实图标。
- 存储卡片固定在配置的文件夹或磁盘上；路径不存在时显示「容量未知」，不回退主目录。
- 目标程序以管理员运行时，非提权进程的按键注入会被 UIPI 拦下；只读 `WM_KEYDOWN` 的程序
  （部分游戏）可能收不到 Unicode 注入的字符。

---

## 许可证与致谢

MIT（见 [`LICENSE`](LICENSE)）。[RinUI](https://github.com/RinLit-233-shiroko/Rin-UI) 与 Fluent UI System
Icons 为 MIT；[Lawnicons](https://github.com/LawnchairLauncher/lawnicons) 为 Apache-2.0（图标补过
`viewBox`，见 `assets/icons/lawnicons/NOTICE`）。界面字体 MiSans 版权归小米科技，依《MiSans 字体
知识产权许可协议》随包使用（见 `assets/fonts/LICENSE-MiSans.txt`）；更多见「设置 → 关于与鸣谢」。
