import QtQuick 2.15
import RinUI

import "pages"
import "components"

// 设置窗口。外壳用 RinUI 的 FluentWindow：标题栏、圆角、最大化行为、
// 左侧 NavigationView 全部由组件库提供，不再手写导航条。
//
// 分类页在 pages/settings/ 下各是一个独立页面，由 NavigationView 按需实例化；
// 它们共用的状态（配置快照、待写队列、更新器代理）放在 SettingsStore 单例里。
FluentWindow {
    id: settingsWindow

    objectName: "settingsWindow"

    width: 1040
    height: 760
    // 导航展开占 280 px，内容侧至少留 620 px，宽表格 / 双按钮行不会被裁切。
    minimumWidth: 900
    minimumHeight: 620
    title: qsTr("设置")
    // TitleBar 自己的标题关掉：NavigationBar 会把「返回 + 图标 + 标题」
    // 放进 TitleBar 的左侧区，两边都开就会看到两个标题。
    titleEnabled: false

    // 材质应用失败（DWM 关闭 / 远程桌面）时的实色兜底；由 Python 在
    // apply_backdrop 里设置。正常 Win11 / Win10 下始终为 false。
    property bool materialFallback: false

    readonly property var pages: [
        { title: qsTr("通用"), icon: "ic_fluent_settings_20_regular",
          page: Qt.resolvedUrl("pages/settings/GeneralPage.qml") },
        { title: qsTr("个性化"), icon: "ic_fluent_paint_brush_20_regular",
          page: Qt.resolvedUrl("pages/settings/PersonalizationPage.qml") },
        { title: qsTr("窗口"), icon: "ic_fluent_window_20_regular",
          page: Qt.resolvedUrl("pages/settings/WindowPage.qml") },
        { title: qsTr("通知"), icon: "ic_fluent_alert_20_regular",
          page: Qt.resolvedUrl("pages/settings/NotificationPage.qml") },
        { title: qsTr("更新"), icon: "ic_fluent_arrow_download_20_regular",
          page: Qt.resolvedUrl("pages/settings/UpdatePage.qml") },
        { title: qsTr("备份"), icon: "ic_fluent_save_20_regular",
          page: Qt.resolvedUrl("pages/settings/BackupPage.qml") },
        { title: qsTr("存储"), icon: "ic_fluent_database_20_regular",
          page: Qt.resolvedUrl("pages/settings/StoragePage.qml") },
        { title: qsTr("关于"), icon: "ic_fluent_info_20_regular",
          page: Qt.resolvedUrl("pages/settings/AboutPage.qml") },
        { title: qsTr("鸣谢"), icon: "ic_fluent_heart_20_regular",
          page: Qt.resolvedUrl("pages/settings/AcknowledgementPage.qml") }
    ]

    navigationItems: pages

    // 验收脚本用：NavigationView 已经切到的页面 URL。切页是异步的，
    // 只写 SettingsStore.currentIndex 时左侧高亮立刻变、右侧内容还没跟上，
    // 抓图会拍到上一页 —— 1.2.11 的「关于」截图就拍成了存储页。
    readonly property string currentPageUrl: navigationView
        ? String(navigationView.currentPage || "") : ""

    // 本窗口换色时自己已经当场应用；这里接住其他来源（恢复默认 / 导入配置 /
    // 外部修改 config.yaml）的强调色变化。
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

    // NavigationView 用绝对 URL 作为 currentPage，和 pages[i].page 是同一个字符串，
    // 所以导航项自己的高亮判断也能对上，不用另外维护状态。
    function indexOfPage(key) {
        var text = String(key || "")
        for (var i = 0; i < pages.length; ++i) {
            if (String(pages[i].page) === text) {
                return i
            }
        }
        return -1
    }

    function syncIndexFromPage() {
        var index = indexOfPage(navigationView.currentPage)
        if (index >= 0 && index !== SettingsStore.currentIndex) {
            SettingsStore.currentIndex = index
        }
    }

    // NavigationView 没有暴露 currentItem，要沿它的子项找到内部的 StackView。
    function findStackView(item) {
        var kids = item.children || []
        for (var i = 0; i < kids.length; ++i) {
            var child = kids[i]
            if (child.currentItem !== undefined && child.busy !== undefined
                    && child.depth !== undefined && child.push !== undefined) {
                return child
            }
            var found = findStackView(child)
            if (found) {
                return found
            }
        }
        return null
    }

    // RinUI 的 StackView.replace 默认要播 420ms 的淡入 + 位移，切页时白白多等一拍。
    // 设置页靠左侧高亮指示当前页，不需要这段过场，用空 Transition 直接替换。
    function disablePageTransitions() {
        var stack = findStackView(navigationView)
        if (!stack) {
            return
        }
        var enter = Qt.createQmlObject("import QtQuick 2.15; Transition {}", stack,
                                       "settingsReplaceEnter")
        var exit = Qt.createQmlObject("import QtQuick 2.15; Transition {}", stack,
                                      "settingsReplaceExit")
        stack.replaceEnter = enter
        stack.replaceExit = exit
    }

    // 刷新当前页：页面外层是 SettingsPageFrame，它再把 reload 转给真正的分类页。
    function reloadCurrentPage() {
        var stack = findStackView(navigationView)
        var item = stack ? stack.currentItem : null
        if (item && typeof item.reload === "function") {
            item.reload()
        }
    }

    // RinUI NavigationView 的导航栏背景里挂着一个 AcrylicBrush（sourceItem 是整个
    // 页面 StackView）。设置窗口最小宽度就是 900，那块背景按它的显示条件永远不可见，
    // 但底下的 ShaderEffectSource / MultiEffect 仍会在切页时重新捕获整页并做模糊，
    // 实测让每次切页多占一部分内存。窗口就绪后把这类背景特效关掉。
    function disableNavigationBackdrop(item) {
        if (!item) {
            return
        }
        var kids = item.children
        for (var i = 0; i < kids.length; ++i) {
            var child = kids[i]
            if (child.sourceItem !== undefined) {
                child.enabled = false
                child.live = false
                child.visible = false
            }
            disableNavigationBackdrop(child)
        }
    }

    Component.onCompleted: {
        // 切页过渡来自 RinUI 的 pushEnter 动画（animationSpeedMiddle 默认 667 ms）：
        // 每次点左侧导航都要滑近 0.7 秒，叠加页面实例化的耗时就是「设置界面卡顿」。
        // 压缩到与透明度过渡同档（约 200 ms），只在设置窗口生效。
        if (Utils.animationSpeedMiddle > 200) {
            Utils.animationSpeedMiddle = 200
        }
        disablePageTransitions()
        disableNavigationBackdrop(settingsWindow.navigationView.navigationBar)
        applyAccentColor()
        applyThemeSetting()
        SettingsStore.bootstrap()
        syncIndexFromPage()
    }

    onClosing: function (close) {
        close.accepted = false
        // 关窗前把可能开着的独立确认窗口收掉，免得上一次的回调残留。
        if (SettingsStore.confirmDialog) {
            SettingsStore.confirmDialog.reject()
        }
        // 分类页的改动先攒在 SettingsStore.pending 里，关窗前必须落盘。
        SettingsStore.flush()
        settingsWindow.closeRequested()
    }

    signal closeRequested()

    // 抓图脚本通过 findChild("settingsPage") 拿 currentIndex 切页。单例不在窗口
    // 对象树里，所以这里放一个隐藏代理做双向同步。
    Item {
        id: pageProxy

        objectName: "settingsPage"
        visible: false
        property int currentIndex: 0

        Component.onCompleted: currentIndex = SettingsStore.currentIndex
        onCurrentIndexChanged: SettingsStore.currentIndex = currentIndex
    }

    // ── 信号转发 ──────────────────────────────────────────────
    property Connections accentWatcher: Connections {
        target: ConfigManager
        function onAccentColorChanged() { settingsWindow.applyAccentColor() }
        function onConfigChanged() { settingsWindow.applyAccentColor() }
        // 重置 / 恢复 / 导入会整份替换配置：主题也要跟着重放。
        function onSettingsChanged() { settingsWindow.applyThemeSetting() }
    }

    property Connections storeWatcher: Connections {
        target: SettingsStore

        function onCurrentIndexChanged() {
            var index = SettingsStore.currentIndex
            if (pageProxy.currentIndex !== index) {
                pageProxy.currentIndex = index
            }
            if (index < 0 || index >= settingsWindow.pages.length) {
                return
            }
            var target = String(settingsWindow.pages[index].page)
            if (String(settingsWindow.navigationView.currentPage) !== target) {
                settingsWindow.navigationView.push(target)
            }
        }

        function onToastRequested(message, severity) {
            toast.show(message, severity)
        }

        function onReloadRequested() { settingsWindow.reloadCurrentPage() }
        function onBackupReloadRequested() { settingsWindow.reloadCurrentPage() }
        function onStorageReloadRequested() { settingsWindow.reloadCurrentPage() }
    }

    property Connections pageWatcher: Connections {
        target: settingsWindow.navigationView
        function onPageChanged() {
            settingsWindow.syncIndexFromPage()
        }
    }

    RinToast {
        id: toast
    }

    Rectangle {
        objectName: "materialFallback"
        parent: settingsWindow.contentItem
        anchors.fill: parent
        z: -0.5
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundColor
        visible: settingsWindow.materialFallback
    }
}
