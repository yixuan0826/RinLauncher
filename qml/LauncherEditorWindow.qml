import QtQuick 2.15
import RinUI

import "pages"
import "components"

// 启动台编辑窗口。编辑内容只有一页，不需要左侧导航：外壳用 RinUI 的
// FluentWindowBase，只保留标准标题栏、圆角与关闭拦截。
FluentWindowBase {
    id: editorWindow

    objectName: "editorWindow"

    width: 1040
    height: 740
    minimumWidth: 900
    minimumHeight: 580
    title: qsTr("启动台设置")
    // 单页窗口没有导航栏，标题栏用完整窗口的高度，与设置窗口一致。
    titleEnabled: true
    titleBarHeight: Theme.currentTheme.appearance.windowTitleBarHeight

    property bool materialFallback: false

    readonly property string launcherPage: Qt.resolvedUrl("pages/LauncherSettingsPage.qml")

    // 小窗右键「编辑」由 main.py 写入 {row, index}；窗口可能刚创建，也可能
    // 已经开着，所以放在属性变化里处理，不依赖信号连接时序。
    property var pendingEdit: null

    onPendingEditChanged: editorWindow.dispatchPendingEdit()
    // 窗口重新显示时可能刚点了另一格，补一次转交；隐藏时顺手停掉按键录制。
    onVisibleChanged: {
        if (!visible && typeof KeyRecorder !== "undefined" && KeyRecorder) {
            KeyRecorder.stop()
        }
        Qt.callLater(editorWindow.dispatchPendingEdit)
    }

    function dispatchPendingEdit() {
        if (!pendingEdit) {
            return
        }
        if (editorPage && editorPage.pendingEdit !== undefined) {
            editorPage.pendingEdit = pendingEdit
            pendingEdit = null
        }
    }

    // 强调色是全局设置，但 Theme/Utils 是每个 QML 引擎各自的单例：
    // 本窗口创建时应用一次，之后跟着 ConfigManager 的信号走。
    function applyAccentColor() {
        if (typeof ConfigManager === "undefined" || !ConfigManager) {
            return
        }
        var value = ConfigManager.accentColor
        if (value && value.length > 0) {
            Utils.primaryColor = value
        }
    }

    property string appliedThemeMode: ""

    function applyThemeSetting() {
        if (typeof ConfigManager === "undefined" || !ConfigManager) {
            return
        }
        var mode = String(ConfigManager.getSettings().theme || "system")
        if (mode === appliedThemeMode) {
            return
        }
        appliedThemeMode = mode
        Theme.setTheme(mode === "light" ? Theme.mode.Light
                      : mode === "dark" ? Theme.mode.Dark
                      : Theme.mode.Auto)
    }

    Component.onCompleted: {
        applyAccentColor()
        applyThemeSetting()
        Qt.callLater(editorWindow.dispatchPendingEdit)
    }

    LauncherSettingsPage {
        id: editorPage
        anchors.fill: parent
    }

    onClosing: function (close) {
        close.accepted = false
        // 关窗只是 hide()，编辑页对象树还活着；正在录制的话要主动停掉全局键盘监听。
        if (typeof KeyRecorder !== "undefined" && KeyRecorder) {
            KeyRecorder.stop()
        }
        editorWindow.closeRequested()
    }

    signal closeRequested()

    property Connections accentWatcher: Connections {
        target: ConfigManager
        function onAccentColorChanged() { editorWindow.applyAccentColor() }
        function onConfigChanged() { editorWindow.applyAccentColor() }
        function onSettingsChanged() { editorWindow.applyThemeSetting() }
    }

    Rectangle {
        objectName: "materialFallback"
        parent: editorWindow.contentItem
        anchors.fill: parent
        z: -0.5
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundColor
        visible: editorWindow.materialFallback
    }
}
