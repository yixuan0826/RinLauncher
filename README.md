# Rin Launcher

> **VIBE CODING 提示**：代码与文档由 AI 辅助生成，未经专业安全审计。提权（UAC）、
> 自启动等功能会接触系统，请自行评估风险后使用。

基于 **RinUI（PySide6 + QML）** 的 Windows 桌面启动台：常驻右下角的小窗负责「点一下
即可」，编辑与设置各自独立成窗。当前 **1.3.4**（正式版）：缓存有界治理与后台任务稳定性
修复（Python 3.15 / RinUI 0.5.0 / PySide6 6.12），变更见
[CHANGELOG.md](CHANGELOG.md)。

## 功能

| | |
| --- | --- |
| 🪟 **常驻小窗** | 桌面挂件：固定右下角、沉底、不抢焦点。Win11 用系统圆角与亚克力；Win10 走不透明卡片 + 窗口裁剪区出圆角 |
| 🧩 **槽位与菜单** | 2 × 5 双行面板（最多 10 格）+ 存储区，每格可设文件 / 命令 / 网址 / 按键 / UWP，条目级 UAC 与提权前确认；右键快捷方式运行 / 管理员运行 / 编辑，「更多」里有设置、重启、隐藏与退出 |
| 💽 **存储与控制** | 固定到文件夹或整块磁盘并显示卷标；U 盘自动检测。音量 / Wi-Fi / 热点每 3 秒与系统同步 |
| 🚀 **开始菜单导入** | 普通 / UWP / WSA / WSL 合并列表，只按应用名称做 Unicode 正则过滤（非法正则按字面量回退并提示）；UWP 从包清单、WSA 从 `IconLocation` 取真实图标 |
| 🔄 **更新与修复** | 通道三档（正式版 / 预览版 / 全部）、自动更新四档（关闭 / 仅通知 / 下载待装 / 立即装）；镜像测速、sha256 与 `install-manifest.json` 校验。装完在安装目录留一份 `repair.zip`（缺了会在下次启动时从 updates 里的本次发布包自动补齐），程序起不来也能自己修 |
| 🛡 **恢复与清理** | 恢复模式是独立进程（主程序退出，只剩恢复窗口）：安全 / 诊断模式、恢复备份、重置配置；autoclean 清理旧框架遗留、更新残留与缩略图缓存 |
| 🔔 **通知与输入** | 通知按类别选渠道（应用内 / 托盘气泡 / 原生 Toast）；可录制组合键与长按，兼容中日韩输入法；图标取 Fluent / Lawnicons / 自定义 / exe·dll·lnk·UWP 包清单 |
| 🔄 **360 兼容** | 检测到 360 安全软件（国际版 / 国内版 / 极速版）在本程序之后启动时，完全退出并重新启动一次，避开启动顺序导致的卡死；通用页与 OOBE 都有开关（检测到 360 自动打开） |
| ⚡ **内存与性能** | 编辑页重对话框按需加载、关闭即卸载；输入框与下拉框用轻量实现；设置页关闭切页动画。Qt QML 类型缓存不会因页面销毁而归还；程序不调用 `EmptyWorkingSet` 强制回收工作集。三个窗口共享一个 QML 引擎并错开预热 |

---

## 快速开始

**下载**：从 [v1.3.4 Release](https://github.com/yixuan0826/RinLauncher/releases/tag/v1.3.4)
下载 `RinLauncher.zip`，解压后运行 `RinLauncher.exe`。数据保存在同级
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

产物是 `dist/RinLauncher/`，CI 生成 `RinLauncher.zip`；构建脚本会裁掉 WebEngine、3D、
Charts、OpenGL 等未使用模块。只发布便携 zip，不提供安装器。

**首次运行被 SmartScreen 拦住**：未签名产物会弹「Windows 已保护你的电脑」，属预期行为。
点「更多信息」→「仍要运行」即可；不想运行未签名二进制时，也可以按上面的方式从源码运行。

**信任与校验**：发布页给出 `RinLauncher.zip` 的 SHA-256，可下载后本地复算。更新器的
sha256 取自 GitHub Release API —— 它拦得住镜像污染与传输损坏，但**不等于验证了发布者**：
信任根是 GitHub 账号本身，仓库被攻破时 digest 会跟着改。不放心时请从源码运行，或用
GitHub 的 Source code zip 自行构建。升级前还会检查安装目录是否可写，只读位置会明确
提示「请把程序移到用户目录后重试」。

## 更新与修复

- **通道**：正式版只提醒非预发布版本，预览版只提醒预发布版本，接收全部则按发布时间取
  最新。版本列表始终包含全部版本，手动选版本（含回滚）不受通道影响。
- **自动更新**：关闭 / 仅通知 / 下载更新（下次启动时安装）/ 下载并立即安装。镜像可切
  GitHub / ghfast / ghproxy 并测速。
- **修复**：每次更新成功后，这次用的 zip 会留成安装目录里的 `repair.zip`（只留一份）。
  程序起不来时直接双击或在命令行跑 `repair.ps1 -Restore`，它解压覆盖程序文件、保留
  `data/`，不需要主程序配合。手动选本地包安装前要逐字输入确认短语。
- **清理**：设置 → 存储、恢复窗口各有一个 autoclean 入口，先算出可释放空间再确认。
- **备份**：手动备份不清理；自动备份默认每 7 天一次、保留最近 8 份，间隔与份数可改。
  恢复前自动保存当前配置；内容有变化时轮转保留最多 10 份 `config.yaml.bak.*`（至少间隔 5 分钟），内容没变不写盘。
- **日志**：`data/logs/log-<年月日>.txt` 保留 30 天，每次启动有分隔 banner 与分段耗时，
  「设置 → 存储」可导出或清理。

## 配置

路径：`data/config.yaml`（源码模式为 `%APPDATA%\RinLauncher\config.yaml`），外部修改自动重载（0.5 秒防抖）。

```yaml
version: 3
launcher:
  slots:
    - {kind: action, row: 0, label: 记事本, action: {type: file, target: notepad.exe}}
  storagePath: ""            # 空 = 用户主目录；盘根显示卷标
settings:
  theme: system              # system | light | dark
  accentColorMode: system    # system | custom
  accentColor: "#0078d4"     # accentColorMode=custom 时生效
  tileSize: medium           # small | medium | large
  windowScale: 1.0           # 0.8 – 1.4
  globalHotkey: "Ctrl+Space"
  startupMode: off           # off | normal | admin
  updateChannel: stable      # stable | prerelease | all
  autoUpdateMode: notify     # off | notify | download | install
```

槽位 `kind`：`action` / `tool` / `path`，`row` 0 = 面板、1 = 存储区；U 盘卡片固定显示
在存储区，不占槽位。内置 key：`launcherPage` `settings` `configFolder` `configFile`
`reload` `elevate` `hide` `quit`。旧版 `apps` / `tools` / `keymouse` 读取时自动迁移。

## 动作类型与按键

| 类型 | 字段 | 说明 |
| --- | --- | --- |
| `file` | target / arguments / working_dir / run_as | 路径或 PATH 里的程序名 |
| `cmd` | target + arguments | 交给 shell 执行 |
| `url` | target | 自动补 `https://`；自定义协议（如 `classisland://`）原样交给系统 |
| `uwp` | target | UWP / WSA 的 AUMID，经 `shell:AppsFolder` 启动 |
| `keyboard` | keyboard_steps | 按顺序回放按键 / 等待 |

按键步骤：`{type: key, key: "ctrl+c", action: click|press|release, duration: 0.1}` 或
`{type: wait, duration: 0.5}`；有 `vk` 时优先按虚拟键码回放，中日韩输入法下可打印字符走
`WM_CHAR` 注入。**占位符** `{appdir}` `{configdir}` `{homedir}` `{tempdir}` `{desktop}`
`{documents}` `{downloads}`，`~` 与环境变量同样展开。**图标** `ic_fluent_*`、`lawnicons:*`、
`file:<路径>`、空串（占位）；扩充用 `python scripts/vendor_lawnicons.py --source <svg 目录>`。

## 开发

模块划分、UI 规则、发布流程与踩坑见 [`AGENTS.md`](AGENTS.md)。常用检查：`ruff check rin_launcher
tests scripts`、`pytest -q`；真机 UI 抓图用 `python scripts/verify_ui.py`（图出到 `build/verify-ui/`）；
启动路径诊断用 `RinLauncher.exe --runtime-info=<json>`；冷启动分段用 `python scripts/bench_startup.py`。

## 版本记录

- **1.3.4**（2026-12-30）：正式版。限制 UWP 清单元数据、图标与路径缓存容量；开始菜单扫描超时后
  复用仍在运行的线程；动作执行并发限制为 4；Wi-Fi / 热点异常与退出竞态可恢复。完整条目见
  [CHANGELOG.md](CHANGELOG.md)。
- **1.3.1**（2026-12-19）：修复设置/编辑页弹窗被页面内容盖住点不到、移除
  UI 线程 `EmptyWorkingSet` 导致的切页内存骤升骤降与卡顿、更新版本比较与只读目录
  容错、360 监护进程轻量化、设置页重控件瘦身与一批健壮性修复，完整条目见
  [CHANGELOG.md](CHANGELOG.md)。
- **1.3.0**（2026-12-18）：相对 `v1.2.3` 的首个 Nuitka 稳定版，汇总
  `1.2.4-pre` ～ `1.2.13-pre` 与 1.3.0 收尾，完整条目见 [CHANGELOG.md](CHANGELOG.md)。
- **1.2.3**（2026-11-18）：PyInstaller 时代的最后一个 1.2.x 维护版（U 盘固定卡片）。

## 已知限制

- 仅 Windows；非 Windows 上相关功能安全降级或直接提示失败。自动更新与离线安装仅在打包版
  可用。小窗固定沉底、高度为桌面可用高度的一半，被最大化窗口挡住属预期；托盘不可用时，
  关掉编辑 / 设置窗口可能直接退出程序。
- **Windows 10 上启动台不使用系统材质**：系统的亚克力由 DWM 单独合成、不遵守窗口圆角
  裁剪，圆角外会露出一圈方角底色。那一代系统上小窗固定为不透明卡片，透明度设置停用并
  给出说明；升级到 Windows 11 后自动恢复。
- 程序以管理员身份运行时，Windows 会拦截任务栏投递的托盘点击消息，托盘图标可能点了
  没反应。启动日志的 `Tray diagnostics:` 一行会标出 `elevated=true`；改用普通权限运行即可。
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
知识产权许可协议》随包使用（见 `assets/licenses/LICENSE-MiSans.pdf`）；更多见「设置 → 关于与鸣谢」。
