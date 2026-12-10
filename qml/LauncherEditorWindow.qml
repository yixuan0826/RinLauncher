import QtQuick 2.15
import RinUI

import "pages"
import "components"

// 启动台编辑窗口。外壳和设置窗口统一成 RinUI 的 FluentWindow：标题栏、圆角、
// 最大化行为、左侧导航栏都由组件库提供。内容只有一页，导航栏只有一项。
FluentWindow {
    id: editorWindow

    objectName: "editorWindow"

    width: 1040
    height: 740
    minimumWidth: 900
    minimumHeight: 580
    title: qsTr("启动台设置")
    // TitleBar 自己的标题关掉：NavigationBar 会把「返回 + 图标 + 标题」
    // 放进 TitleBar 的左侧区，两边都开就会看到两个标题。
    titleEnabled: false

    property bool materialFallback: false

    readonly property string launcherPage: Qt.resolvedUrl("pages/LauncherSettingsPage.qml")

    navigationItems: [
        { title: qsTr("启动台"), icon: "ic_fluent_apps_20_regular", page: launcherPage }
    ]

    // 小窗右键「编辑」由 main.py 写入 {row, index}；窗口可能刚创建，也可能
    // 已经开着，所以放在属性变化里处理，不依赖信号连接时序。
    property var pendingEdit: null

    onPendingEditChanged: editorWindow.dispatchPendingEdit()

    function dispatchPendingEdit() {
        if (!pendingEdit) {
            return
        }
        var item = navigationView.currentItem
        if (item && item.pendingEdit !== undefined) {
            item.pendingEdit = pendingEdit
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

    function applyThemeSetting() {
        if (typeof ConfigManager === "undefined" || !ConfigManager) {
            return
        }
        var mode = String(ConfigManager.getSettings().theme || "system")
        Theme.setTheme(mode === "light" ? Theme.mode.Light
                      : mode === "dark" ? Theme.mode.Dark
                      : Theme.mode.Auto)
    }

    Component.onCompleted: {
        applyAccentColor()
        applyThemeSetting()
        // 首屏由 NavigationView 异步加载，等它落位后再把待编辑的格子交过去。
        Qt.callLater(editorWindow.dispatchPendingEdit)
    }

    onClosing: function (close) {
        close.accepted = false
        editorWindow.closeRequested()
    }

    signal closeRequested()

    property Connections accentWatcher: Connections {
        target: ConfigManager
        function onAccentColorChanged() { editorWindow.applyAccentColor() }
        function onConfigChanged() { editorWindow.applyAccentColor() }
        function onSettingsChanged() { editorWindow.applyThemeSetting() }
    }

    property Connections pageWatcher: Connections {
        target: editorWindow.navigationView
        function onPageChanged() { Qt.callLater(editorWindow.dispatchPendingEdit) }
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
