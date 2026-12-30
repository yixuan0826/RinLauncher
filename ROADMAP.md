# Roadmap

> 复盘于 2026-10-16（v1.0.0 之后）。按「先基建、后功能、再发布级」推进；
> 已完成的条目直接从清单移除，逐版本历史见 `CHANGELOG.md` 与 git log。
> 当前发布基线：**1.3.4 正式版**（tag `v1.3.4`；Release workflow 只发布便携 `RinLauncher.zip`）。
> 发布形态见本文末「发布级」。

## 1.3.4 正式版

- [x] 同一 UWP 包的多个应用共用最多 64 份清单图标元数据，避免重复解析 XML
- [x] 成功图标缓存改为最多 256 项 LRU；失败结果仍不缓存，保证后续扫描可重试
- [x] 路径状态缓存过期回收并限量；开始菜单超时扫描去重；动作线程并发限 4；WinRT 异常复位与退出防竞态
- [x] 增加缓存上限、扫描并发、动作压力及 WinRT 异常回归测试；保持 1.3.4 版本号不变
- [x] Windows CI：427 个测试通过；Ruff、66 个 QML lint 文件和 66 个 QML 引擎加载文件均无失败
- [x] 通过 `v1.3.4` tag 触发 Release workflow；验收唯一资产 `RinLauncher.zip`、SHA-256 与 100 MiB 门禁

## 已完成

只留对后续开发还有约束力的结论，逐版本明细见 `CHANGELOG.md`。

**1.3.1（2026-12-19）**

- [x] 修复 Loader 缺 z 导致设置/编辑页弹窗全透明、点不动（`LauncherSettingsPage` /
      `SlotEditorDialog` / 颜色选择器 Loader 补 `z: 2000`，`RinToast` 抬到 `3000`）；
      `verify_ui` 增加真实鼠标点击弹窗取消按钮的验收
- [x] 内存骤升骤降与切页卡顿治理：删除 `memory.py` / `EmptyWorkingSet` 调用、
      禁用 `StackView.replace` 420 ms 过渡、个性化颜色选择器懒加载、`AppSpinBox` /
      `AppSlider` / `AppProgressBar` / `AppCheckBox` / 轻量 `AppIcon`、图标选择器页签懒加载、
      下载进度信号拆分与可写性探针缓存
- [x] 设置窗口 `reloadCurrentPage()` 修复（原读不存在的 `navigationView.currentItem`）
- [x] 更新器：SemVer 预发布比较（pre → 同号正式版）、待安装包 digest 复核、通道切换 busy
      互斥、安装准备异步化、资产名大小写统一
- [x] 只读安装目录容错（`shell_tweaks`、`appmodset.conf` 部分覆盖）、恢复模式不跑后台
      定时器 / 不自动装待更新、`getRuntimeInfo` 去掉同步 WMI PowerShell
- [x] 隐藏 CLI 提前处理（监护进程不再加载 Qt/RinUI）、360 检测移后台线程、U 盘无设备不启
      PowerShell、断网 UNC 缓存保留、按键录制停止与 `@Slot()`、清理保护 `repair-next.zip`、
      启动方式异步、托盘 / 提权 / 日志 / 导出清理修复
- [x] QML 一批修复：toast severity 类型、关于页行高、OOBE 重开重置 / 主题回滚、主题重复重建、
      设置页回填 syncing 保护、双击绑定 / 下拉同步 / 多选 / Tab / 确认框回调清理等
- [x] `verify_ui` / `verify_modes` 验收增强；pytest 417 passed；文档四件套同步 1.3.1

**1.3.0（2026-12-18）**

- [x] 设置 / 编辑页内存治理：编辑页的格子编辑器 / 开始菜单选择器 / 图标选择器改为
      `Loader` 按需加载、关闭即卸载；`AppTextField` / `RinComboBox` 替代 RinUI 里
      内嵌菜单与图层特效的输入控件；热键输入框去掉额外的 Consolas 字体；设置窗口
      关掉 NavigationBar 里不可见却反复捕获整页的 `AcrylicBrush`；曾尝试切页 / 关窗后
      调用 `EmptyWorkingSet` 整理工作集，但该做法在 1.3.1 已移除（见上方说明）
- [x] 升级前可写性检查：`runtime.app_dir_writable()` 写探针；`canInstall` 含可写性，
      `_install_archive` 提前拒绝并给出「安装目录不可写，请把程序移到用户目录后重试」，
      `checkInstallation` 的状态里同样提示，更新页显示同一句提示
- [x] README 增补 SmartScreen 可操作步骤、SHA-256 与信任边界（`sha256` 不等于验证发布者）
- [x] 清理：删除未引用的 `antivirus_guard.find_360_processes` 与 `updater.py` 的
      `REPAIR_NEXT` 遗留再导出；`docs/rinui-local-patches.md` 同步 0.5.0 现状
- [x] 文档四件套同步 1.3.0 稳定版口径；CHANGELOG 1.3.0 以 `v1.2.3` 为对照基线

**1.2.13-pre（2026-12-17）**

- [x] 360 卡死防护（国际版 / 国内版 / 极速版）：`rin_launcher/antivirus_guard.py`
      检测（路径白名单 + 版本信息兜底）、隐藏监护进程 `--guard360=<pid>` 3 秒轮询、
      触发后「完全退出再启动」、一次性跳过标记防循环、`--manual-restart` 不参与、
      更新后重启标记 `update-restart.flag`
- [x] 通用页与 OOBE 的「360 兼容重启」开关（`settings.antivirusRestart`，默认关，
      检测到 360 自动打开并持久化；手动关后本会话不再自动打开）
- [x] OOBE 新增「使用指引」页与更多预先设置（系统托盘图标、显示 / 隐藏热键、360 开关）
- [x] QML 修复：`StartMenuDialog` 关闭时 `startMenuLoading` 判空；6 个组件的信号处理器
      改声明形参，消除「Parameter "…" is not declared」警告

**1.2.12-pre（2026-12-15）**

- [x] `repair.zip` 生成链路自愈：安装脚本覆盖写 + 3 次重试 + 长度校验；autoclean 不再删
      `repair-next.zip`；启动时从 updates 里的本次发布包补生成；`repair-failed` 明确提示
- [x] 卡顿治理：`getRuntimeInfo()` 进程内缓存 + WMI caption 后台预热（关于页 250+ → 13 ms）；
      设置窗口切页过渡 667 → 200 ms；启动任务错开、系统控制轮询 2 → 3 s；
      `config.yaml` 与 `rin_ui.json` 内容未变不写盘、备份轮转限频 5 分钟（缓解 360 国际版偶发顿挫）
- [x] 搜索重做：删除启动台编辑页搜索框、`search.py`、`SlotSearchResults`、`searchSlots`；
      开始菜单选取只按名称做 Unicode 正则过滤（非法正则按字面量回退并提示）；
      修掉 `_decode` 把系统 ANSI 字节误当 UTF-16 的乱码问题
- [x] 移除 `pypinyin` 及配套（requirements / pyproject / 打包参数 / 鸣谢 / 文档）
- [x] Python 3.15：移除全部 `from __future__ import annotations`（93 文件）、PEP 758 except（44 处）、
      PEP 695 type 别名；依赖下限两处同步
- [x] 拆解三大模块：`config_manager`（→ config_launcher / config_system）、
      `updater`（→ updater_scripts / updater_repair）、`main`（→ main_support）
- [x] CI：checkout / setup-python / action-gh-release 升到 Node.js 24 主版本（v7 / v7 / v3）

**1.2.11-pre（2026-12-12）**

- [x] 三个窗口共享同一个 QML 引擎（`shared_engine=True`）：本机 offscreen 实测依次
      创建 小窗 / 编辑 / 设置的总耗时 3696 → 1449 ms（编辑窗口 2334 → 840 ms，
      设置窗口 1129 → 306 ms），另在启动 10 s / 14 s 后错开预热两个窗口
- [x] Win10 小窗圆角真正生效：`_window_backdrop()` 的 Win10 分支提到 compact 判断
      **之前**（此前每次 `show_compact()` 都会把刚降级掉的 Acrylic 铺回去，
      1.2.10 的修复在真机上等于没生效）；新增 `effects.disable_dwm_frame()`
      去掉 DWM 非客户区边框；Win10 上卡片强制不透明、透明度设置停用并给说明
- [x] 托盘菜单改走信号（`TrayMenuBridge`）而不是 `QMetaObject.invokeMethod`；
      右键加 `QMenu.aboutToShow` 第二路径；浮层窗口从 `Qt.Popup` 改成 `Qt.Tool`；
      启动日志记 `elevated`，用来判断是不是 UIPI 拦了托盘点击消息
- [x] 更新通道三档（`stable` / `prerelease` / `all`）与自动更新四档
      （`off` / `notify` / `download` / `install`）；`download` 档把待安装状态
      持久化到 `updates/pending-install.json`
- [x] 修复机制收成一份 `repair.zip`：安装校验通过后落在安装目录，
      `repair.ps1 -Restore` 从它解压覆盖（保留 `data/`）；`backup-*` 与
      `restore-backup.ps1` 整体下线
- [x] 新增 `rin_launcher/cleanup.py` 与 autoclean 入口（存储页、恢复窗口）：
      清 PyInstaller 时代的 `_internal/`、旧备份目录、更新残留与缩略图缓存，
      先算可释放空间再确认
- [x] 鸣谢页退回「左简介 + 右官网 / 许可证」版式，MiSans 许可换成官方 PDF，
      页底补三行致谢；构建信息在本地构建时显示警示卡，并新增「构建系统」字段
      （CI 从 `ImageOS` 映射，本地读 Windows Caption）
- [x] 日志每次启动写 banner 与分段耗时，退出时输出告警计数；
      `verify_ui.py` 修掉 `LauncherSettingsPage` / `launcherSettingsPage`
      大小写不一致导致搜索验收一直空跑的问题

**1.2.10-pre（2026-12-09）**

- [x] 设置与启动台编辑窗口改用 RinUI `FluentWindow` + `NavigationView`：标题栏、
      圆角、最大化行为、左侧导航栏全部交给组件库，手写的仿 WinUI 3 侧栏
      （展开 280 / 折叠 48、汉堡按钮、强调条）删除
- [x] 分类页拆成 `navigationItems` 的独立页面，共用状态收进 `SettingsStore`
      单例；分类页里的 `page.xxx` 调用点保持不变
- [x] 字体改成 MiSans Medium(380) / Bold(630) 两档：正文请求 400 落到 Medium、
      标题请求 600 落到 Bold，消除 330/450 混用导致的两套粗细
- [x] 托盘右键菜单改用 QML 浮层，与启动台右键菜单共用 `CompactMenuWindow`

**1.2.9-pre（2026-12-07）**

- [x] 运行时升到 Python 3.15.2；Nuitka 4.4.1、PySide6 6.12.1，上限放宽到 `<6.14`
- [x] 字体修正：MiSans L3 换成 Regular / Demibold / Bold 三个 OTF —— L3 只含
      生僻字，正文会回落宋体；随包附许可声明，关于页加鸣谢
- [x] 启动台整体缩放：窗口、格子、字号、间距、圆角、迷你条、右键菜单一起乘系数
- [x] 清理 6 个无引用函数；`requirements-build.txt` 去掉用不到的依赖
- [x] 体积门禁 75 → 100 MiB（门禁沿用至今，见发布级）

**1.2.8-pre 及更早**：细节见 `CHANGELOG.md`，此处不再复述。

## 待办

### 历史手工验证项（仍未完成，不作为当前发布阻塞）

- [ ] 真机验证「重启」「重启到恢复模式」「继续使用」三条链路；这是
      1.2.4→1.2.7 连修四版的根因，不验证就只是又一轮
      （需要用户在自己的 Windows 会话里点一遍，自动化只能覆盖 `_restart_target` 等纯函数）
- [x] 升级前可写性检查：便携版可能被解压到 Program Files、U 盘或受控目录，
      覆盖不了文件。`canInstall` 现在含目录可写性判定，`checkInstallation()` 的状态与
      更新页都会写「安装目录不可写，请把程序移到用户目录后重试」，`installUpdate()`
      与 `_install_archive()` 提前拒绝（不再拉起脚本、失败一次再回滚）
- [x] README 的 SmartScreen 说明改成可操作步骤 + 公开 SHA-256
- [x] 信任模型写进 README（`sha256` 的边界，见发布级那段）

### 稳定性与架构

- [ ] `config_manager.py` 继续拆分：1.2.8 已拆出备份 / 通知 / 缩略图三块
      （2291 → 1989 行），还剩两块没动 ——
      存储与 U 盘（`getStorageInfo` / `_path_state` / `getRemovableDevices` 等）
      和开始菜单扫描（`startMenuApps` / `refreshStartMenuApps` / 缩略图队列入口）。
      这两块与 `drives.py` / `start_menu.py` 耦合较多，单独一轮做。
- [ ] `updater.py` 拆分：版本解析 / 下载 / 安装脚本生成（当前 1124 行，
      `updater_release.py` 另 230 行）
- [x] 配置 schema 校验：`autoBackupKeep` / `autoBackupIntervalDays` / 颜色 / 布尔
      字段已做类型与范围兜底，坏 YAML 会保留 `.broken` 并尝试最近备份（1.2.2）

### 功能（1.4 之后再谈）

- [ ] 槽位拖拽排序 / 文件夹分组（现在只能上下移动）

> 1.3.0 之前不动功能项：时间有限，先保稳定性与发布收口。

> 应用级 i18n **不做**：项目只面向中文用户，QML 里的 `qsTr` 保留原样，
> 不再投入 `.ts` 提取与 `QTranslator` 装载。

### 发布级

**已决策（2026-11-30）：不做安装器、不做代码签名。**

- 安装器（Inno Setup / WiX）：**取消**。开发时间有限，便携 zip 够用。
- 代码签名：**取消**。证书成本与项目规模不匹配；自签名只会换来更多警告，
  明确不做。
- 自动更新：**保持「提醒 + 用户手动确认」**，不做静默升级。理由见下。

发布形态固定为便携 `RinLauncher.zip`（解压即用）。这不是过渡方案，是长期
形态，所以下面这几件事从「可选优化」升级成「必须成立」。

#### 1.3.0 的定义

> 1.3.0 = Nuitka 迁移完成、真机端到端验证通过的**便携 zip 稳定版**。
> tag `v1.3.0`，`prerelease=false`、`make_latest=true`。

退出标准（逐条可验收，全部满足才打 tag）：

- [ ] 真机点通「重启」「重启到恢复模式」「继续使用」三条链路（待用户真机确认）
- [ ] 设置里重选一次管理员自启动，注销 / 重启后确认能起来（待用户真机确认）
- [ ] 从 1.2.7-pre 覆盖升级到候选版本走通一次（含失败回滚路径）（待用户真机确认）
- [x] 升级前可写性检查到位（见「1.3.0 收尾」清单第 2 条）
- [x] README / CHANGELOG / ROADMAP / AGENTS 四份文档同步到稳定版口径
- [x] CI 全绿，`RinLauncher.zip` 守住 100 MiB 门禁

#### 无签名带来的三条硬约束

1. **信任根是 GitHub 账号本身**。更新器的 digest 取自 Release API
   （`updater_release.py`），镜像只替换下载 URL，所以镜像污染与传输损坏拦得住；
   但仓库被攻破时 digest 会跟着改，`sha256` 校验**不**等于「验证了发布者」。
   文档里要这么写，别让人误读。
2. **SmartScreen 是永久摩擦**，只能靠文案缓解：README 写清「更多信息 → 仍要运行」
   的可操作步骤，Release 页面公开 `RinLauncher.zip` 的 SHA-256。
3. **源码运行是无证书下最正当的信任替代**。README 已有
   `pip install -r requirements.txt` + `python -m rin_launcher.main` 的路径，
   加上 GitHub 自带的 Source code zip，明确引导「不放心就从源码跑」。

## 原则

- 目标平台 Windows 10/11，不投入跨平台；
- 小窗「沉底、不抢焦点、高度固定」是设计边界，不是缺陷；
- 发布形态只有便携 zip：不加安装器，不签名，不加静默自动更新；
- 新增依赖必须说明体积 / 许可证 / 替代方案。
