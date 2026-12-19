import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "components"
import "dialogs"

// 首次启动引导（OOBE）。
//
// 四步：认识启动台 → 基本设置 → 使用指引 → 完成。设置项只保留第一次真正
// 需要决定的几项，其余都留在设置窗口里。完成后由后端把 appmodset.conf 的
// first-run 写回 false。
FluentWindowBase {
    id: oobe

    width: 900
    height: 680
    minimumWidth: 760
    minimumHeight: 600
    title: qsTr("欢迎使用 Rin Launcher")
    titleEnabled: true

    property int step: 0
    readonly property int lastStep: 3
    property var model: ({})
    property bool saving: false
    // 用户在这一页选的形态，与第二页的「启动台形态」共用。
    property string pendingMode: "normal"

    signal closeRequested()

    function applyAccentColor() {
        if (typeof ConfigManager === "undefined" || !ConfigManager) return
        var value = ConfigManager.accentColor
        if (value && value.length > 0) {
            Utils.primaryColor = value
        }
    }

    property string appliedThemeMode: ""

    function applyThemeSetting() {
        if (typeof ConfigManager === "undefined" || !ConfigManager) return
        var mode = String(ConfigManager.getSettings().theme || "system")
        if (mode === appliedThemeMode) return
        appliedThemeMode = mode
        Theme.setTheme(mode === "light" ? Theme.mode.Light
                      : mode === "dark" ? Theme.mode.Dark
                      : Theme.mode.Auto)
    }

    // 重置到第一步并重读配置：main.py 的 show_oobe() 复用常驻窗口，关掉再打开时
    // 不能停在上次的 step 和旧表单快照上。
    function reset() {
        if (typeof ConfigManager === "undefined" || !ConfigManager) return
        step = 0
        model = ConfigManager.getSettings()
        reloadControls()
        applyAccentColor()
        appliedThemeMode = ""
        applyThemeSetting()
    }

    property bool materialFallback: false

    Rectangle {
        objectName: "materialFallback"
        parent: oobe.contentItem
        anchors.fill: parent
        z: -0.5
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundColor
        visible: oobe.materialFallback
    }

    function reloadControls() {
        themeCombo.currentIndex = Math.max(0,
            ["system", "light", "dark"].indexOf(model.theme || "system"))
        tileCombo.currentIndex = Math.max(0,
            ["small", "medium", "large"].indexOf(model.tileSize || "medium"))
        animationSwitch.checked = model.animationEnabled !== false
        minimizeSwitch.checked = model.startMinimized === true
        arrowSwitch.checked = model.shortcutArrowGlobal !== false
        traySwitch.checked = model.showTray !== false
        // 用户明确留空热键（关闭热键）时保持空串，别再塞回默认组合键。
        hotkeyField.value = model.globalHotkey !== undefined
            && model.globalHotkey !== null
            ? String(model.globalHotkey) : "Ctrl+Space"
        antivirusSwitch.checked = model.antivirusRestart === true
        pendingMode = model.compactMode === "mini" ? "mini" : "normal"
        modeCombo.currentIndex = pendingMode === "mini" ? 1 : 0
        startupSwitch.checked = (model.startupMode || "off") !== "off"
    }

    Component.onCompleted: reset()

    onVisibleChanged: {
        if (visible) {
            reset()
        }
    }

    // 确认弹窗是独立顶层窗口，不能进窗口的 content（那是 Item 列表），用属性承载。
    property ConfirmDialog confirmReset: ConfirmDialog {}

    property Connections accentWatcher: Connections {
        target: ConfigManager
        function onAccentColorChanged() { oobe.applyAccentColor() }
        function onConfigChanged() { oobe.applyAccentColor() }
        function onSettingsChanged() { oobe.applyThemeSetting() }
    }

    onClosing: function (close) {
        close.accepted = false
        // 关窗不等于完成：主题下拉只是即时预览、没落盘，关掉时要还原成配置里的主题。
        oobe.appliedThemeMode = ""
        oobe.applyThemeSetting()
        oobe.closeRequested()
    }

    function finish(skip) {
        saving = true
        var payload = skip ? ({}) : ({
            "theme": ["system", "light", "dark"][themeCombo.currentIndex],
            "tileSize": ["small", "medium", "large"][tileCombo.currentIndex],
            "startMinimized": minimizeSwitch.checked,
            "animationEnabled": animationSwitch.checked,
            "shortcutArrowGlobal": arrowSwitch.checked,
            "showTray": traySwitch.checked,
            "globalHotkey": hotkeyField.value,
            "antivirusRestart": antivirusSwitch.checked,
            "compactMode": oobe.pendingMode,
            // 重新打开 OOBE 时不要把「管理员自启动」降级成普通自启动：
            // 开关只表达「开 / 关」，具体形态沿用原配置。
            "startupMode": startupSwitch.checked
                ? (oobe.model.startupMode === "admin" ? "admin" : "normal")
                : "off"
        })
        ConfigManager.completeOobe(payload)
        saving = false
        oobe.closeRequested()
        ConfigManager.requestPage("compact")
    }

    Flickable {
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: content.implicitHeight + 48
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: content
            x: Math.max(24, (parent.width - width) / 2)
            width: Math.min(parent.width - 48, 760)
            spacing: 18

            // ── 步骤指示 ──
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 24
                spacing: 8

                Repeater {
                    model: 4
                    delegate: Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 4
                        radius: 2
                        color: index <= oobe.step
                            ? Theme.currentTheme.colors.primaryColor
                            : Theme.currentTheme.colors.controlSecondaryColor
                    }
                }
            }

            // ── 第一步：认识启动台 ──
            ColumnLayout {
                Layout.fillWidth: true
                visible: oobe.step === 0
                spacing: 16

                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 12
                    spacing: 16

                    AppIcon {
                        iconKey: "url:" + Qt.resolvedUrl("../assets/icon.png")
                        iconSize: 64
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        // 窗口 TitleBar 已经写着「欢迎使用 Rin Launcher」，页内不再重复大标题。
                        Text {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            typography: Typography.Body
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: qsTr("一个常驻桌面的启动台。先选一种形态，之后随时可以在「更多」菜单里切换。")
                        }
                    }
                }

                Repeater {
                    model: [
                        { mode: "normal", icon: "ic_fluent_apps_20_regular",
                          title: qsTr("完整启动台"),
                          text: qsTr("贴在主屏右下角：固定应用、存储位置与系统控制都在这一块。") },
                        { mode: "mini", icon: "ic_fluent_dock_row_20_regular",
                          title: qsTr("迷你模式"),
                          text: qsTr("收成单行工具条：常驻应用、存储与 U 盘开关，占地方最小。") }
                    ]
                    delegate: Frame {
                        id: modeCard
                        Layout.fillWidth: true
                        implicitHeight: 92
                        radius: Theme.currentTheme.appearance.windowRadius
                        readonly property bool chosen: oobe.pendingMode === modelData.mode
                        // 选中的那一张用强调色描边，右上角给个勾。
                        border.width: chosen ? 2 : 1
                        border.color: chosen
                            ? Theme.currentTheme.colors.primaryColor
                            : Theme.currentTheme.colors.windowBorderColor

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: oobe.pendingMode = modelData.mode
                        }

                        AppIcon {
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 10
                            z: 2
                            visible: modeCard.chosen
                            iconKey: "ic_fluent_checkmark_circle_20_filled"
                            iconSize: 18
                            tint: Theme.currentTheme.colors.primaryColor
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 14
                            anchors.rightMargin: 36
                            spacing: 14

                            AppIcon {
                                Layout.alignment: Qt.AlignVCenter
                                iconKey: modelData.icon
                                iconSize: 28
                                tint: Theme.currentTheme.colors.textColor
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignVCenter
                                spacing: 3
                                Text {
                                    typography: Typography.BodyStrong
                                    color: Theme.currentTheme.colors.textColor
                                    text: modelData.title
                                }
                                Text {
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: modelData.text
                                }
                            }
                        }
                    }
                }
            }

            // ── 第二步：基本设置 ──
            ColumnLayout {
                Layout.fillWidth: true
                visible: oobe.step === 1
                spacing: 12

                Text {
                    typography: Typography.TitleLarge
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("先调成你顺手的样子")
                }

                SettingsGroup {
                    title: qsTr("外观")
                    iconKey: "ic_fluent_paint_brush_20_regular"

                    FormRow {
                        label: qsTr("主题")
                        RinComboBox {
                            id: themeCombo
                            Layout.preferredWidth: 180
                            model: [qsTr("跟随系统"), qsTr("浅色"), qsTr("深色")]
                            Component.onCompleted: currentIndex = Math.max(0,
                                ["system", "light", "dark"].indexOf(oobe.model.theme || "system"))
                            onActivated: function (index) {
                                Theme.setTheme(index === 1 ? Theme.mode.Light
                                              : index === 2 ? Theme.mode.Dark
                                              : Theme.mode.Auto)
                            }
                        }
                    }

                    FormRow {
                        label: qsTr("磁贴尺寸")
                        RinComboBox {
                            id: tileCombo
                            Layout.preferredWidth: 180
                            model: [qsTr("小"), qsTr("中"), qsTr("大")]
                            Component.onCompleted: currentIndex = Math.max(0,
                                ["small", "medium", "large"].indexOf(oobe.model.tileSize || "medium"))
                        }
                    }

                    FormRow {
                        label: qsTr("动画效果")
                        Switch {
                            id: animationSwitch
                            checkedText: qsTr("开")
                            uncheckedText: qsTr("关")
                            checked: oobe.model.animationEnabled !== false
                        }
                    }
                }

                SettingsGroup {
                    title: qsTr("启动与系统")
                    iconKey: "ic_fluent_settings_20_regular"

                    FormRow {
                        label: qsTr("启动台形态")
                        description: qsTr("之后可以在「更多」菜单里随时切换")
                        RinComboBox {
                            id: modeCombo
                            Layout.preferredWidth: 180
                            model: [qsTr("完整启动台"), qsTr("迷你模式")]
                            onActivated: function (index) {
                                oobe.pendingMode = ["normal", "mini"][index]
                            }
                        }
                    }

                    FormRow {
                        label: qsTr("开机自动启动")
                        description: qsTr("登录 Windows 后自动打开启动台")
                        Switch {
                            id: startupSwitch
                            checkedText: qsTr("开")
                            uncheckedText: qsTr("关")
                        }
                    }

                    FormRow {
                        label: qsTr("启动时最小化")
                        description: qsTr("登录后只留托盘图标；需要时按热键唤出")
                        Switch {
                            id: minimizeSwitch
                            checkedText: qsTr("开")
                            uncheckedText: qsTr("关")
                            checked: oobe.model.startMinimized === true
                        }
                    }

                    FormRow {
                        label: qsTr("隐藏快捷方式小箭头")
                        description: qsTr("修改当前用户注册表，重启资源管理器后生效")
                        Switch {
                            id: arrowSwitch
                            checkedText: qsTr("开")
                            uncheckedText: qsTr("关")
                            checked: oobe.model.shortcutArrowGlobal !== false
                        }
                    }

                    FormRow {
                        label: qsTr("系统托盘图标")
                        Switch {
                            id: traySwitch
                            checkedText: qsTr("开")
                            uncheckedText: qsTr("关")
                            checked: oobe.model.showTray !== false
                        }
                    }

                    FormRow {
                        label: qsTr("显示 / 隐藏热键")
                        description: qsTr("需要包含修饰键；留空即关闭")
                        HotkeyField {
                            id: hotkeyField
                            Layout.preferredWidth: 260
                        }
                    }
                }

                SettingsGroup {
                    title: qsTr("启动兼容")
                    iconKey: "ic_fluent_shield_20_regular"

                    FormRow {
                        label: qsTr("360 兼容重启")
                        description: qsTr("检测到 360 安全软件（国际版 / 国内版 / 极速版）在本程序之后启动时，立即完全退出并重新启动一次，避免启动顺序导致的卡死")
                        Switch {
                            id: antivirusSwitch
                            checkedText: qsTr("开")
                            uncheckedText: qsTr("关")
                        }
                    }
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("更多选项（通知、备份、更新通道、日志级别）可以在设置窗口里调整。")
                }
            }

            // ── 第三步：使用指引 ──
            ColumnLayout {
                Layout.fillWidth: true
                visible: oobe.step === 2
                spacing: 12

                Text {
                    typography: Typography.TitleLarge
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("几件常用的事")
                }

                Repeater {
                    model: [
                        { icon: "ic_fluent_edit_20_regular",
                          title: qsTr("右键格子编辑"),
                          text: qsTr("右键任意格子可以编辑或移除它，也可以在右键菜单里以管理员身份运行。") },
                        { icon: "ic_fluent_settings_20_regular",
                          title: qsTr("标题栏「…」菜单"),
                          text: qsTr("小窗标题栏的「更多」可以打开设置、切换完整 / 迷你形态、隐藏小窗或退出程序。") },
                        { icon: "ic_fluent_keyboard_20_regular",
                          title: qsTr("全局热键"),
                          text: qsTr("随时按热键显示或隐藏小窗，默认 Ctrl+Space，可在设置 → 通用里修改。") },
                        { icon: "ic_fluent_hard_drive_20_regular",
                          title: qsTr("存储与系统控制"),
                          text: qsTr("小窗底部的卡片可以查看磁盘与 U 盘，调节音量、Wi-Fi 与移动热点。") },
                        { icon: "ic_fluent_arrow_download_20_regular",
                          title: qsTr("更新"),
                          text: qsTr("设置 → 更新里可以选择更新通道与自动更新方式；更新不会改动启动台内容。") },
                        { icon: "ic_fluent_wrench_20_regular",
                          title: qsTr("出问题时"),
                          text: qsTr("恢复模式是独立进程：可切换安全 / 诊断模式、恢复备份或重置配置。") }
                    ]
                    delegate: Frame {
                        Layout.fillWidth: true
                        implicitHeight: 68
                        radius: Theme.currentTheme.appearance.windowRadius
                        border.width: 1
                        border.color: Theme.currentTheme.colors.windowBorderColor

                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 12

                            AppIcon {
                                Layout.alignment: Qt.AlignVCenter
                                iconKey: modelData.icon
                                iconSize: 22
                                tint: Theme.currentTheme.colors.primaryColor
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignVCenter
                                spacing: 2
                                Text {
                                    typography: Typography.BodyStrong
                                    color: Theme.currentTheme.colors.textColor
                                    text: modelData.title
                                }
                                Text {
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: modelData.text
                                }
                            }
                        }
                    }
                }
            }

            // ── 第四步：完成 ──
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignHCenter
                visible: oobe.step === 3
                spacing: 12

                Item { Layout.preferredHeight: 40 }

                AppIcon {
                    Layout.alignment: Qt.AlignHCenter
                    iconKey: "ic_fluent_checkmark_circle_20_filled"
                    iconSize: 56
                    tint: Theme.currentTheme.colors.systemSuccessColor
                }

                Text {
                    Layout.alignment: Qt.AlignHCenter
                    typography: Typography.Title
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("准备好了")
                }

                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("启动台会出现在主屏右下角。右键任意一格可以编辑，标题栏的「…」里可以切换形态与设置。")
                }

                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("形态：%1 ｜ 主题：%2 ｜ 磁贴：%3 ｜ 开机自启：%4 ｜ 360 兼容：%5")
                        .arg(oobe.pendingMode === "mini" ? qsTr("迷你模式") : qsTr("完整启动台"))
                        .arg([qsTr("跟随系统"), qsTr("浅色"), qsTr("深色")][themeCombo.currentIndex])
                        .arg([qsTr("小"), qsTr("中"), qsTr("大")][tileCombo.currentIndex])
                        .arg(startupSwitch.checked ? qsTr("开") : qsTr("关"))
                        .arg(antivirusSwitch.checked ? qsTr("开") : qsTr("关"))
                }

                Button {
                    Layout.alignment: Qt.AlignHCenter
                    text: qsTr("恢复默认设置")
                    icon.name: "ic_fluent_arrow_reset_20_regular"
                    onClicked: confirmReset.ask(
                        qsTr("把外观、启动与系统开关恢复到默认值？启动台内容不会动。"),
                        function () {
                            ConfigManager.resetAppSettings()
                            oobe.model = ConfigManager.getSettings()
                            oobe.reloadControls()
                            oobe.step = 1
                        })
                }
            }

            Item { Layout.fillHeight: true }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: Theme.currentTheme.colors.dividerBorderColor
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.bottomMargin: 24
                spacing: 8

                Button {
                    text: qsTr("跳过引导")
                    visible: oobe.step < oobe.lastStep
                    onClicked: oobe.finish(true)
                }

                Item { Layout.fillWidth: true }

                Button {
                    text: qsTr("上一步")
                    visible: oobe.step > 0
                    onClicked: oobe.step -= 1
                }

                Button {
                    text: oobe.step < oobe.lastStep ? qsTr("下一步") : qsTr("打开启动台")
                    highlighted: true
                    enabled: !oobe.saving
                    onClicked: {
                        if (oobe.step < oobe.lastStep) {
                            oobe.step += 1
                        } else {
                            oobe.finish(false)
                        }
                    }
                }
            }
        }
    }
}
