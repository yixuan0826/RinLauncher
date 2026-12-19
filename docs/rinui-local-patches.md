# RinUI 本地补丁清单

> 历史存档。RinUI 自 1.2.1 起改为 pip 依赖（`rinui==0.5.0`），仓库里不再有内联副本；
> 下面几处本地补丁的**现状与结论**见文末的对照表，新的兼容层是
> `qml/components/RinComboBox.qml`。

RinUI 为 MIT，上游：<https://github.com/RinLit-233-shiroko/Rin-UI>。
内联时代同步上游时，下面几处本地补丁必须手工保留（或移植后再同步）。

## 1. ComboBox 手动补发 `activated`

`components/BasicInput/ComboBox.qml` 的 `handleItemSelected()`（约 146–154 行）。

组件用自定义 `ContextMenu`（普通 Popup）实现下拉，不走 Qt 菜单的激活通道，
原生 `activated` 信号永远不会发。`handleItemSelected()` 里手动
`root.activated(index)` 补一发，外部写的 `onActivated` 才能拿到选中的项。

- 症状（丢掉补丁）：所有监听 `onActivated` 的下拉「选了不生效」。

## 2. Menu 高度钉回 `implicitHeight`

`components/MenusAndToolbars/Menu.qml`（约 104–114 行）。

enter 动画会把 `height` 定格在动画结束那一刻的 `implicitHeight`；菜单条目
在首开后布局才稳定时，height 就会停在偏小的值上，表现为「最后一行被裁掉」。
补丁给 `root` 加了：

```qml
Binding {
    target: root
    property: "height"
    value: root.implicitHeight
    when: !enter.running
    restoreMode: Binding.RestoreNone
}
```

- 症状（丢掉补丁）：菜单最后一行显示不全。

## 3. Slider 手柄不再读 `parent`

`components/BasicInput/Slider.qml` 的 `handle` 定位（约 126–132 行）。

`handle` 挂载前 `parent` 还是 `null`，原来的 `parent.width / parent.height`
会在控件构造阶段报 `Cannot read property 'height' of null`。改为读 `root`，
位置语义不变。

- 症状（丢掉补丁）：设置页 / 音量滑条创建时控制台刷空引用错误。

## 4. `Utils.accentIconColor`

`themes/utils.qml`：新增只读属性 `accentIconColor`，按当前深浅主题给强调色
加一个亮度下限 / 上限（深色主题提亮、浅色主题压暗），供图标与强调文字着色。

- 症状（丢掉补丁）：系统主题色偏暗时，启动台里的小图标几乎糊在深色卡片上。

## 5. 平台探测缓存与配置路径

`core/config.py`：

- `is_windows` / `is_win11` / `is_win11_22h2` / `is_win10` 加 `lru_cache`。
  首次导入时这几个函数会被反复调用，`platform.version()` 在 Windows 上每次
  要几十毫秒，缓存后冷启动明显更快。
- `PATH` 从 `Path.cwd() / "RinUI" / "config"` 改为 `RINUI_PATH / "RinUI" / "config"`。
  从开始菜单或计划任务启动时 cwd 可能是 `System32`，旧写法会在那里新建一份
  `rin_ui.json`，读不到随包配置。

- 症状（丢掉补丁）：冷启动多几十毫秒；从快捷方式启动时配置文件「不见了」。

## 6. 窗口圆角对齐 Win11

`themes/light.qml` / `themes/dark.qml` 的 `appearance.windowRadius` 由 7 改为 8。

Windows 11 的窗口圆角是 8px，DWM 按 8px 裁切窗口；QML 背景画 7px 时，
弧边会和系统的裁切差 1px，浅色背景下能看到一圈毛边。改成 8 之后两者重合。

- 症状（丢掉补丁）：窗口四角的描边和系统圆角错位，放大后有一圈细齿。

## 同步建议

1. 用上游 release 全目录对比 `RinUI/`，逐个文件过 diff；
2. 合并前 grep 两个文件里的 `本地` / `本地兼容补丁` 字样，确认补丁还在；
3. 同步后冒烟：随便打开一个下拉（选中后确认联动生效）+ 打开「…」更多菜单
   （看最后一行是否完整）。

---

## 迁移到 pip `rinui==0.5.0` 后的判定（2026-11-08）

| 补丁 | 0.5.0 现状 | 处理 |
| --- | --- | --- |
| 1 ComboBox `activated` | 改成自绘 `ContextMenu`，仍不发 `activated` | 由 `qml/components/RinComboBox.qml` 把 `itemSelected` 转回 `activated` |
| 2 Menu 高度 | `contentItem` 改为 `Flickable`，未再复现末行裁切 | 无需补丁 |
| 3 Slider 读 `parent` | 仍是 `parent.width/height`，构造期打印 `TypeError` | 只是控制台噪音，暂不 fork |
| 4 `Utils.accentIconColor` | 0.5.0 没有该属性 | 仓库 QML 未使用，忽略 |
| 5 配置路径 / 平台缓存 | `PATH` 改用 `QStandardPaths` + `init_config()`（`RinUIWindow.__init__` 自动调用） | 上游方案更优，直接采纳；`lru_cache` 仍缺，可接受 |
| 6 `windowRadius` 7 | 主题里仍是 7 | 暂未覆盖，与 Win11 的 8px 差 1px |

## 1.3.0 现状补充（2026-12-18）

- **TextField / ComboBox 不再使用**：RinUI 0.5.0 的 `TextField` 每个实例内嵌
  `TextInputMenu`，`ComboBox` 还带自绘菜单与内嵌输入框；实测单个多占 8~10 MB
  内存。项目统一用 `qml/components/AppTextField.qml` 与重写后的
  `qml/components/RinComboBox.qml`（Qt Quick Controls Basic + 自绘样式，原生
  `activated(index)` 信号）。
- **NavigationBar 的 `AcrylicBrush`**：`SettingsWindow.qml` 在 `Component.onCompleted`
  通过 `disableNavigationBackdrop()` 关掉它 —— 设置窗口最小 900 宽，那块背景按
  RinUI 的显示条件永远不可见，但底下的 `ShaderEffectSource` / `MultiEffect` 会随
  切页反复捕获整页。不改 RinUI 本体。
- **Slider**：构造期仍打印 `TypeError: Cannot read property 'height' of null`
  （每个 Slider 几条），属控制台噪音，未 fork。
- **`windowRadius` 7**：保持 7；窗口圆角由 DWM（Win11）/ `SetWindowRgn`（Win10）
  处理，卡片与弹窗共用主题里的 7px。

## 1.3.1 现状补充（2026-12-19）

- **ColorPicker 懒加载**：个性化页不再常驻 `DropDownColorPicker`（它会连带 ColorPicker /
  Canvas / 多层 OpacityMask，首次进入约 90 MB）；改为点击色块后由 Loader 加载
  `dialogs/ColorPickerDialog.qml`。弹窗里仍用 RinUI 的 `ColorPicker`，所以打开时
  `Slider.qml:131` 的上游 TypeError 仍会打印 6 条；`verify_ui.py` 只对这个精确路径做了
  白名单，别的 QML TypeError 仍算失败。
- **重控件替代**：设置页的 `SpinBox` / `Slider` / `ProgressBar` / `CheckBox` 已换成
  `AppSpinBox` / `AppSlider` / `AppProgressBar` / `AppCheckBox`；`AppIcon` 不再实例化
  RinUI `Icon`（字体图标直接用 `Text` + `Utils.iconFontFamily`），`ColorOverlay` 只在
  随包单色 SVG 上按需加载。
- **`EmptyWorkingSet` 已移除**：1.3.0 的切页 / 关窗 `trimWorkingSet()` 在 1.3.1 删除；
  NavigationBar 的 `AcrylicBrush` 仍按 1.3.0 的做法在设置窗口关闭。
