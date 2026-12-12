import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../../components"

// 设置 → 个性化：主题模式、强调色（可提取系统色）、磁贴尺寸、动画。
Item {
    id: pageRoot

    property var page

    // 由 main.py 在创建窗口时注入的 context property。防御式取值：抓图脚本与
    // 单元测试里这个引擎未必注入了它，缺省按 Win11 处理（保持既有表现）。
    readonly property bool win11: typeof IsWin11 !== "undefined" ? IsWin11 : true

    // 颜色选择器在组件构造阶段会从默认红色发出一次 colorChanged。
    // 只有「已完成回填」且「用户真正打开过选择器」时才把它当成用户操作。
    property bool accentReady: false
    property bool accentUserEditing: false

    // system 模式显示的是 ConfigManager 算出来的实际系统色；model.accentColor
    // 只是持久化的自定义色，切换「跟随系统」后它不会变。
    function displayAccent() {
        // 用户正在选择器里拖动时，色块要跟着走，不能等 350ms 落盘后再刷新。
        if (pageRoot.accentUserEditing) {
            var picked = accentPicker.color
            if (picked && picked.a > 0) {
                return picked
            }
        }
        var model = (pageRoot.page && pageRoot.page.model) || ({})
        if ((model.accentColorMode || "custom") === "system") {
            var system = ConfigManager.accentColor
            if (system && system.length > 0) {
                return system
            }
        }
        return model.accentColor || "#0078d4"
    }

    Connections {
        target: ConfigManager
        function onAccentColorChanged() {
            if (!pageRoot.accentReady || pageRoot.accentUserEditing) return
            var model = (pageRoot.page && pageRoot.page.model) || ({})
            if ((model.accentColorMode || "custom") !== "system") return
            pageRoot.accentReady = false
            accentPicker.color = pageRoot.displayAccent()
            pageRoot.accentReady = true
        }
    }

    Flickable {
        id: flick
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: content.implicitHeight + 48
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: content
            x: Math.max(24, (flick.width - width) / 2)
            width: Math.min(flick.width - 48, 860)
            spacing: 18

            SettingsGroup {
                title: qsTr("主题")
                iconKey: "ic_fluent_paint_brush_20_regular"

                FormRow {
                    label: qsTr("主题模式")
                    RinComboBox {
                        id: themeCombo
                        Layout.preferredWidth: 180
                        model: [qsTr("跟随系统"), qsTr("浅色"), qsTr("深色")]
                        onActivated: function (index) {
                            pageRoot.page.apply("theme",
                                ["system", "light", "dark"][index])
                        }
                    }
                }

                FormRow {
                    label: qsTr("跟随系统强调色")
                    Switch {
                        id: followAccentSwitch
                        checkedText: qsTr("开")
                        uncheckedText: qsTr("关")
                        onCheckedChanged: {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("accentColorMode",
                                checked ? "system" : "custom")
                            if (!checked) {
                                // 取消跟随时把当前系统色存成自定义色，颜色不跳变。
                                pageRoot.page.apply("accentColor", ConfigManager.accentColor)
                            }
                        }
                    }
                }

                FormRow {
                    label: qsTr("强调色")
                    RowLayout {
                        spacing: 8

                        DropDownColorPicker {
                            id: accentPicker
                            objectName: "accentPicker"
                            Layout.preferredWidth: 150
                            enabled: !followAccentSwitch.checked
                            // RinUI 的 DropDownColorPicker 把预览色委托给
                            // Flyout 里的 ColorPicker；Flyout 是懒创建的，
                            // 首次打开前那个颜色永远是默认红。这里用自己
                            // 的 contentItem 画真实颜色，避免「跟随系统」
                            // 显示成红色色块。
                            contentItem: Row {
                                anchors.centerIn: parent
                                spacing: 8

                                Rectangle {
                                    objectName: "accentSwatch"
                                    width: 32
                                    height: 22
                                    radius: Theme.currentTheme.appearance.smallRadius
                                    color: pageRoot.displayAccent()
                                    border.width: 1
                                    border.color: Theme.currentTheme.colors.dividerBorderColor
                                }

                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: String(pageRoot.displayAccent()).toUpperCase()
                                    color: Theme.currentTheme.colors.textColor
                                    font.pixelSize: 12
                                }
                            }
                            onClicked: {
                                // Flyout 打开后 ColorPicker 才实例化；延后一拍
                                // 回填，避免它带着默认红出现在用户面前。
                                pageRoot.accentReady = false
                                pageRoot.accentUserEditing = false
                                Qt.callLater(function () {
                                    accentPicker.color = pageRoot.displayAccent()
                                    pageRoot.accentReady = true
                                    pageRoot.accentUserEditing = true
                                })
                            }
                            onColorChanged: {
                                if (!pageRoot.accentReady || !pageRoot.accentUserEditing) return
                                if (!pageRoot.page || pageRoot.page.syncing) return
                                pageRoot.page.apply("accentColor", color.toString())
                                pageRoot.page.apply("accentColorMode", "custom")
                            }
                        }

                        Button {
                            text: qsTr("从系统提取")
                            icon.name: "ic_fluent_color_20_regular"
                            onClicked: pageRoot.pickSystemAccent()
                        }

                        ToolButton {
                            icon.name: "ic_fluent_arrow_reset_20_regular"
                            ToolTip.text: qsTr("恢复默认强调色")
                            onClicked: pageRoot.applyAccent("#0078d4")
                        }
                    }
                }

                FormRow {
                    label: qsTr("磁贴尺寸")
                    description: qsTr("小窗面板的目标边长；每行放几格由面板宽度自动算")
                    RinComboBox {
                        id: tileSizeCombo
                        Layout.preferredWidth: 180
                        model: [qsTr("小"), qsTr("中"), qsTr("大")]
                        onActivated: function (index) {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("tileSize",
                                ["small", "medium", "large"][index])
                        }
                    }
                }

                FormRow {
                    label: qsTr("动画效果")
                    Switch {
                        id: animationSwitch
                        checkedText: qsTr("开")
                        uncheckedText: qsTr("关")
                        onCheckedChanged: {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("animationEnabled", checked)
                        }
                    }
                }
            }

            SettingsGroup {
                title: qsTr("窗口形态与位置")
                iconKey: "ic_fluent_window_20_regular"

                FormRow {
                    label: qsTr("启动台形态")
                    description: qsTr("也可以从小窗「更多」菜单里随时切换")
                    RinComboBox {
                        id: modeCombo
                        Layout.preferredWidth: 180
                        model: [qsTr("完整启动台"), qsTr("迷你模式")]
                        onActivated: function (index) {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("compactMode",
                                ["normal", "mini"][index])
                        }
                    }
                }

            }

            SettingsGroup {
                title: qsTr("云母与透明度")
                iconKey: "ic_fluent_paint_brush_20_regular"

                FormRow {
                    label: qsTr("材质")
                    // 原来写的是「启动台固定亚克力（Acrylic），设置 / 引导 /
                    // 编辑 / 恢复窗口固定云母（Mica）」—— 英文术语、四类窗口
                    // 全列一遍，读起来像设计文档。用户只需要知道「哪个窗口什么
                    // 质感」。
                    description: qsTr("启动台用亚克力，其它窗口用云母")
                }

                // Win10 的 Acrylic 由 DWM 单独合成、不遵守窗口裁剪区，圆角和材质
                // 没法同时成立。1.2.10 起 Win10 直接放弃材质、改用不透明卡片，
                // 所以这里的滑杆在 Win10 上没有作用对象 —— 禁掉并说明原因，
                // 比留一个拖了没反应的控件诚实。
                Rectangle {
                    Layout.fillWidth: true
                    visible: !pageRoot.win11
                    implicitHeight: win10Note.implicitHeight + 24
                    radius: Theme.currentTheme.appearance.windowRadius
                    color: Qt.rgba(Theme.currentTheme.colors.systemCautionColor.r,
                                   Theme.currentTheme.colors.systemCautionColor.g,
                                   Theme.currentTheme.colors.systemCautionColor.b,
                                   0.12)

                    Text {
                        id: win10Note
                        anchors.fill: parent
                        anchors.margins: 12
                        wrapMode: Text.Wrap
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textColor
                        text: qsTr("Windows 10 上透明度调整已停用：系统的亚克力材质由桌面窗口管理器单独合成，"
                                   + "不遵守窗口圆角裁剪，圆角外会露出一圈方角底色。为保证启动台保持圆角，"
                                   + "这里改用不透明卡片显示。升级到 Windows 11 后本设置会自动恢复。")
                    }
                }

                FormRow {
                    label: qsTr("完整启动台透明度")
                    enabled: pageRoot.win11
                    description: pageRoot.win11
                        ? qsTr("%1%（越大越透）").arg(Math.round(compactSlider.value))
                        : qsTr("Windows 10 上不可用")
                    Slider {
                        id: compactSlider
                        Layout.preferredWidth: 240
                        enabled: pageRoot.win11
                        from: 0
                        to: 90
                        stepSize: 1
                        onMoved: {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("compactTransparency", Math.round(value))
                        }
                    }
                }

                FormRow {
                    label: qsTr("迷你启动台透明度")
                    enabled: pageRoot.win11
                    description: pageRoot.win11
                        ? qsTr("%1%（越大越透）").arg(Math.round(miniSlider.value))
                        : qsTr("Windows 10 上不可用")
                    Slider {
                        id: miniSlider
                        Layout.preferredWidth: 240
                        enabled: pageRoot.win11
                        from: 0
                        to: 90
                        stepSize: 1
                        onMoved: {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("miniTransparency", Math.round(value))
                        }
                    }
                }
            }
        }
    }

    function applyAccent(value) {
        pageRoot.accentReady = false
        pageRoot.accentUserEditing = false
        accentPicker.color = value
        pageRoot.accentReady = true
        if (pageRoot.page) {
            pageRoot.page.apply("accentColorMode", "custom")
            pageRoot.page.apply("accentColor", value)
        }
    }

    function pickSystemAccent() {
        var value = ConfigManager.systemAccentColor()
        if (!value) {
            ConfigManager.notify(qsTr("没能读到系统主题色，请手动选择"), "warning")
            return
        }
        applyAccent(value)
        ConfigManager.notify(qsTr("已从系统提取强调色 %1").arg(value.toUpperCase()), "success")
    }

    function reload() {
        var model = page.model || ({})
        pageRoot.accentReady = false
        pageRoot.accentUserEditing = false
        themeCombo.currentIndex = Math.max(0,
            ["system", "light", "dark"].indexOf(model.theme))
        followAccentSwitch.checked = (model.accentColorMode || "custom") === "system"
        accentPicker.color = displayAccent()
        tileSizeCombo.currentIndex = Math.max(0,
            ["small", "medium", "large"].indexOf(model.tileSize || "medium"))
        animationSwitch.checked = model.animationEnabled !== false
        modeCombo.currentIndex = Math.max(0,
            ["normal", "mini"].indexOf(model.compactMode === "mini" ? "mini" : "normal"))
        // 贴角与窗口偏移已拆到「设置 → 窗口」（WindowSettingsPage）。
        compactSlider.value = model.compactTransparency !== undefined
            ? Number(model.compactTransparency) : 82
        miniSlider.value = model.miniTransparency !== undefined
            ? Number(model.miniTransparency) : 30
        // DropDownColorPicker 在自己的 Component.onCompleted 里还会把颜色
        // 重置成默认红；延后一拍再回填，才能让「跟随系统」显示真实系统色。
        Qt.callLater(function () {
            accentPicker.color = pageRoot.displayAccent()
            pageRoot.accentReady = true
        })
    }
}
