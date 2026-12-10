# Roadmap

> 复盘于 2026-10-16（v1.0.0 之后）。按「先基建、后功能、再发布级」推进；
> 已完成的条目直接从清单移除，历史见 git log。
> 当前开发线：**1.2.8-pre（Remielle / 1.3.0 预发布）**。1.3.0 仍是目标，
> 但 1.2.8 又补了一轮功能与修复，稳定版收口顺延。
> 发布形态与 1.3.0 的退出标准见本文末「发布级」。

## 已完成（2026-12-09，1.2.10-pre）

- [x] 设置与启动台编辑窗口改用 RinUI `FluentWindow` + `NavigationView`：标题栏、
      圆角、最大化行为、左侧导航栏全部交给组件库，手写的仿 WinUI 3 侧栏
      （展开 280 / 折叠 48、汉堡按钮、强调条）删除
- [x] 分类页拆成 `navigationItems` 的独立页面，共用状态收进 `SettingsStore`
      单例；分类页里的 `page.xxx` 调用点保持不变
- [x] 字体改成 MiSans Medium(380) / Bold(630) 两档：正文请求 400 落到 Medium、
      标题请求 600 落到 Bold，消除 330/450 混用导致的两套粗细
- [x] 托盘右键菜单改用 QML 浮层，与启动台右键菜单共用 `CompactMenuWindow`
- [x] 清理改造后无发送者的托盘信号与 `handle_tray_page`

## 已完成（2026-12-07，1.2.9-pre）

- [x] 运行时升到 Python 3.15.2：`requires-python` 改 `>=3.15`，两个 workflow 的
      `python-version` 改 `3.15`，ruff `target-version` 改 `py315`
- [x] 依赖更新：Nuitka 4.3.5 → 4.4.1（3.15 才进正式支持列表），PySide6 6.12.1，
      上限放宽到 `<6.14`
- [x] 字体修正：MiSans L3 换成 Regular / Demibold / Bold 三个 OTF —— L3 只含
      生僻字，正文会回落宋体；随包附许可声明，关于页加鸣谢
- [x] 启动台整体缩放：窗口、格子、字号、间距、圆角、迷你条、右键菜单一起乘系数
- [x] 清理：6 个无引用函数；`requirements-build.txt` 去掉用不到的依赖
- [x] 体积门禁 75 → 100 MiB

## 已完成（2026-11-30，1.2.8-pre）

- [x] 内置 MiSans L3 字体（`assets/fonts/MiSans-L3.otf`），接管 RinUI 硬编码的
      `Microsoft YaHei` / `Segoe UI`；取不到时回落系统字体
- [x] 设置新增「窗口」分类：启动台界面缩放（80%–140%）、贴角与 X/Y 偏移
      （从「个性化」拆出）
- [x] 修复自启动显示错乱：下拉显示配置期望值，新增 `known` 标记避免误报失效
- [x] 安装完整性校验改后台线程 + 进度，不再卡死界面
- [x] UWP 图标：不缓存失败结果、清单读不到时按目录兜底、补 HKLM 包仓库
- [x] 开始菜单条目改用 lnk 文件名
- [x] 关于页回滚 v1.1.0 版式，诊断信息收进折叠区
- [x] `config_manager.py` 拆出三块：`config_backup` / `config_notify` /
      `config_thumbs`（2291 → 1989 行）
- [x] 构建裁剪：Qt 非中文翻译、测试与开发工具链不进包；体积门禁 55 → 75 MiB

## 已完成（2026-11-24，1.2.7-pre）

- [x] `runtime.launch_target()` / `adopt_canonical_executable()`：Nuitka 的
      `sys.executable` 归一到安装目录的 `RinLauncher.exe`
- [x] 自启动、重启、提权辅助、更新 / 修复、通知注册全部改用归一后的路径
- [x] 启动日志增加 `Runtime:` 路径快照；新增隐藏入口 `--runtime-info=<json>`
- [x] 关于页诊断增加 Exe / Install / Startup；启动项失效时弹一次提示
- [x] `assets/` 改从 `runtime.bundle_root()` 取，不再依赖 `__file__`
- [x] CI 冒烟覆盖正常启动与「复制成 python.exe 启动」两种路径
- [x] 清理旧版 `dist/`、UPX 试验包与旧 zip 等本地构建残留

## 已完成（2026-11-24，1.2.6-pre）

- [x] 重启辅助脚本等待旧 PID 上限提到 60 秒，拉起后观察 1.5 秒并在提前退出时重试
- [x] 软件内重启先返回 QML 栈，再由 `QTimer.singleShot(0, quit)` 退出
- [x] 管理员自启动校验任务 XML / 注册表命令是否指向当前程序，失效时给出提示
- [x] 源码模式自启动改用 `startup-launcher.py`，不再依赖 `sys.argv[0]`
- [x] 抢单实例锁前合并数据目录 `appmodset.conf` 覆盖值
- [x] 小窗右键菜单：快捷方式运行 / 管理员运行 / 编辑，存储卡打开 / 编辑，U 盘打开 / 刷新
- [x] 右键菜单坐标改用 `mapToGlobal`，修正漂移、二次叠加与靠边越界
- [x] 菜单改为不透明窗口底色 + 主题空值兜底，修复偶发全透明
- [x] UWP 图标按真实像素面积取最大变体，图标 / 缩略图至少 128×128
- [x] 启动时清理更新残留（下载包、旧脚本、staging / rollback、过期备份与日志）
- [x] 托盘菜单 Fluent 化，迷你条存储 / U 盘卡片补内边距
- [x] 缩略图清理 / 自动备份延后到首帧之后

## 已完成（2026-11-24，1.2.5-pre）

- [x] 重启辅助脚本等待旧进程退出，修复软件内 / 更新后 / 恢复模式重启不自动拉起
- [x] 源码模式重启改用 `-m rin_launcher.main`，不再依赖 `sys.argv[0]`
- [x] 恢复模式重启先持久化 `recovery==true`，只有「继续使用」写回正常模式
- [x] 设置左侧导航改为 WinUI 3 NavigationView（展开 280 / 折叠 48）
- [x] 设置标题与分类页卡片统一宽度 / 居中，最小窗口 900×620
- [x] 新增重启目标、恢复标记持久化与重启等待行为的回归测试

## 已完成（2026-11-08，1.2.1）

- [x] 依赖全面升级：Python 3.14.10 / PySide6 6.12.0 / watchdog 7.1 / winrt 4!10
- [x] RinUI 从内联 0.4.4.1 改成 pip 0.5.0，补丁清单归档到 `docs/rinui-local-patches.md`
- [x] 新增 `RinComboBox` 包装器：0.5.0 不再发 `activated`，改由弹层 `itemSelected` 转发（9 个文件 20 处）
- [x] `config_manager.py` 第一批拆分：默认值与清洗规则 → `config_schema.py`，监听器 → `config_watcher.py`
- [x] `updater.py` 拆分：Release 列表与 Markdown 解析 → `updater_release.py`
- [x] 无用代码清理：无引用的常量、方法与属性共 14 处（已交叉核对 QML / 测试）
- [x] 构建期依赖断言：拼音搜索与 Windows Toast 缺包时直接失败，不再静默降级
- [x] `system_controls.py` 拆分：音量后端 → `system_audio.py`，Wi-Fi / 热点 →
  `system_network.py`，外壳只留 QML 契约与线程调度（839 → 327 行）
- [x] `CompactWindow.qml` 拆分：存储行 / 迷你条 / 自绘提示 → `CompactStorageRow` /
  `CompactMiniBar` / `CompactToast`（965 → 557 行）
- [x] `SlotEditorDialog.qml` 拆分：预览卡 / 类型选择 / 目标字段 → `SlotPreviewCard` /
  `SlotKindSelector` / `SlotTargetFields`（606 → 407 行）
- [x] WinRT 工作线程懒启动：恢复模式与仅开设置页时不再白起线程和 winrt 导入链
- [x] 依赖清单去水：`darkdetect` 无直接引用（由 rinui 传递），从本项目声明里移除
- [x] 迷你条存储卡 / U 盘卡副标题改为纯容量数字，96px 卡宽下不再被省略号吃掉
- [x] CI 增加 QML lint（不再只在 tag 时跑）；导入路径改为 pip 安装位置
- [x] 归档 1.1.12-pre / 1.1.13-pre / 1.1.15-pre / 1.2.0（细节见 CHANGELOG）

## 已完成（2026-11-03，1.1.11-pre）

- [x] 迷你模式：单行工具条（前三个固定应用 + 存储 + U 盘 + 更多）
- [x] 悬浮球：右下角置底 / 无焦点 / 不可拖拽，单击展开三种模式入口
- [x] 首次启动 OOBE，可从设置重新打开
- [x] `appmodset.conf` 取代 `channel.txt`，统一启动模式与发布通道
- [x] 窗口左下 / 右下与 X / Y 偏移；三套形态独立透明度
- [x] 检测 Wallpaper Engine 时改用 Acrylic，响应动态壁纸叠层
- [x] 开始菜单后台扫描与全类别缩略图缓存
- [x] U 盘设备名 / 多分区合并容量 / 一键打开全部分区
- [x] 系统通知快速注册并发送测试通知
- [x] Python 3.14 与 WinRT 4.1+

## 已完成（2026-10-29，1.1.10-pre）

- [x] 恢复模式独立成进程：主程序退出 → 新进程只加载恢复窗口；新增小窗「更多」、
      托盘菜单与 `--recovery` 三个入口
- [x] 发布流水线加质量门禁：`ruff` + `pytest` + `pyside6-qmllint`，红灯 tag 发不出去
- [x] 打包体积：剔除未用到的 Qt Quick Controls 样式、调试图插件与非中文翻译
- [x] `config_manager.py` 拆分第一批：磁盘探测 → `drives.py`，备份 → `backups.py`，
      图标库 → `icon_store.py`（2304 → 1990 行）
- [x] 小窗多显示器定位：改用主屏真实可用区域，不再跑到最右侧副屏
- [x] Python 最低版本与 CI / 发布流水线统一到 3.12

## 已完成（2026-10-27，1.1.7-pre）

- [x] 恢复模式：安全 / 诊断模式重启、恢复备份、重置与清理
- [x] 更新：提示式检查 + 手动安装 + GitHub `digest` 校验；回滚改为「在线选旧版本」
- [x] 通知类别 × 渠道（应用内 / 托盘气泡 / Windows 原生 Toast）
- [x] 风险行为库：危险命令、系统目录、开机启动目录、提权动作的保存前二次确认
- [x] 启动台编辑页拼音搜索（全拼 / 首字母）
- [x] 磁贴尺寸三档，按面板宽度自动决定每行格数
- [x] 槽位在编辑器内上下移动（拖拽排序仍待做）

## 已完成（2026-10-16）

- [x] GitHub Actions：pytest + ruff 质量门禁（推送到 main / PR 触发）
- [x] 标签发布流水线：`v*` tag → Nuitka standalone 构建 → zip 附加到 Release（1.2.4-pre 起）
- [x] `action_executor` 测试补齐（参数拆分 / 提权闸门 / 动作分发 / 键盘回放）
- [x] RinUI 本地补丁清单（现归档为 `docs/rinui-local-patches.md`）
- [x] 清理未使用的 `shutil` 导入与 `pytest-qt` 开发依赖

## 待办

### 1.3.0 收尾（P0，按顺序做完再发）

- [ ] 真机验证「重启」「重启到恢复模式」「继续使用」三条链路；这是
      1.2.4→1.2.7 连修四版的根因，不验证就只是又一轮
- [ ] 升级前可写性检查：便携版可能被解压到 Program Files、U 盘或受控目录，
      覆盖不了文件。`canInstall` 现在只看「已下载 + 打包运行 + 文件在」，
      要在 `checkInstallation()` 里加目录可写性判定，不可写时把状态写成
      「安装目录不可写，请移到用户目录后重试」这类可操作的话，并让
      `installUpdate()` 提前拒绝（现在会拉起脚本、失败一次再回滚）
- [ ] README 的 SmartScreen 说明改成可操作步骤 + 公开 SHA-256
- [ ] 信任模型写进 README（`sha256` 的边界，见发布级那段）

### 稳定性与架构

- [ ] `config_manager.py` 继续拆分：1.2.8 已拆出备份 / 通知 / 缩略图三块
      （2291 → 1989 行），还剩两块没动 ——
      存储与 U 盘（`getStorageInfo` / `_path_state` / `getRemovableDevices` 等）
      和开始菜单扫描（`startMenuApps` / `refreshStartMenuApps` / 缩略图队列入口）。
      这两块与 `drives.py` / `start_menu.py` 耦合较多，单独一轮做。
- [x] 配置 schema 校验：`autoBackupKeep` / `autoBackupIntervalDays` / 颜色 / 布尔
      字段已做类型与范围兜底，坏 YAML 会保留 `.broken` 并尝试最近备份（1.2.2）
- [ ] `updater.py` 拆分：版本解析 / 下载 / 安装脚本生成（当前 1124 行，
      `updater_release.py` 另 230 行）

### 功能（1.4 之后再谈）

- [ ] 小窗内搜索面板：小窗带 `WindowDoesNotAcceptFocus`，键盘输入收不到；
      需要另开一个可聚焦的搜索浮层（原定 1.2.0，两轮都没排上，1.4 之后再谈）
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

- [ ] 真机点通「重启」「重启到恢复模式」「继续使用」三条链路
- [ ] 设置里重选一次管理员自启动，注销 / 重启后确认能起来
- [ ] 从 1.2.7-pre 覆盖升级到候选版本走通一次（含失败回滚路径）
- [ ] 升级前可写性检查到位（见「1.3.0 收尾」清单第 2 条）
- [ ] README / CHANGELOG / ROADMAP / AGENTS 四份文档同步到稳定版口径
- [ ] CI 全绿，`RinLauncher.zip` 守住 55 MiB 门禁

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
