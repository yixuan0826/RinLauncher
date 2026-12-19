pragma Singleton

import QtQuick 2.15
import RinUI

import "../dialogs"

// 设置窗口的共享状态层。
//
// 设置改成 RinUI 的 FluentWindow + NavigationView 之后，每个分类页都是
// StackView 里独立实例化的页面，拿不到共同的父对象。分类页原来依赖
// `page.xxx` 的写法保持不动，由包装页把本单例赋给它们的 `page` 属性。
// 本文件不画界面，只放状态与函数。
QtObject {
    id: store

    property var model: ({})
    property var pending: ({})
    property var backupInfo: ({})
    property var backups: []
    property var storageInfo: ({})
    // 可清理文件扫描结果：{ items: [...], bytes: n }，存储页与恢复窗口共用。
    property var cleanupInfo: ({})

    // 读取配置时控件会跟着变。这个标记把「程序赋值」和「用户操作」区分开，
    // 免得一次重读把所有值又当成用户改动写回磁盘。
    property bool syncing: false

    // 当前分类下标。SettingsWindow 会与 NavigationView 双向同步；
    // 抓图脚本也是写这个属性来切页，保持可写。
    property int currentIndex: 0

    readonly property var sections: [
        { key: "general", title: qsTr("通用"),
          icon: "ic_fluent_settings_20_regular" },
        { key: "personalization", title: qsTr("个性化"),
          icon: "ic_fluent_paint_brush_20_regular" },
        { key: "window", title: qsTr("窗口"),
          icon: "ic_fluent_window_20_regular" },
        { key: "notification", title: qsTr("通知"),
          icon: "ic_fluent_alert_20_regular" },
        { key: "update", title: qsTr("更新"),
          icon: "ic_fluent_arrow_download_20_regular" },
        { key: "backup", title: qsTr("备份"),
          icon: "ic_fluent_save_20_regular" },
        { key: "storage", title: qsTr("存储"),
          icon: "ic_fluent_database_20_regular" },
        { key: "about", title: qsTr("关于"),
          icon: "ic_fluent_info_20_regular" },
        { key: "acknowledgement", title: qsTr("鸣谢"),
          icon: "ic_fluent_heart_20_regular" }
    ]

    readonly property string appVersion: typeof ConfigManager !== "undefined" && ConfigManager
        ? String(ConfigManager.getRuntimeInfo().version || "") : ""

    readonly property var updater: UpdateManager
    readonly property string updateState: updater ? updater.state : "idle"
    readonly property string updateMessage: updater ? updater.message : ""
    readonly property real updateProgress: updater ? updater.progress : 0
    readonly property bool updateBusy: updater ? updater.busy : false
    readonly property bool updateCanInstall: updater ? updater.canInstall : false
    readonly property var updateNoteBlocks: updater ? updater.releaseNoteBlocks : []
    readonly property string updateReleaseUrl: updater ? updater.releaseUrl : ""
    readonly property string updateCurrentVersion: updater ? updater.currentVersion : ""
    readonly property string updateLatestVersion: updater ? updater.latestVersion : ""
    // download 模式下载完成的版本号；非空时更新页显示「立即安装」。
    readonly property string updatePendingVersion: updater
        ? updater.pendingInstallVersion : ""

    readonly property var activeSection: sections[Math.max(0,
        Math.min(currentIndex, sections.length - 1))]

    // 分类页可能不在（用户切走了），刷新交给窗口转给当前页。
    signal toastRequested(string message, string severity)
    signal reloadRequested()
    signal backupReloadRequested()
    signal storageReloadRequested()

    // 确认弹窗是独立顶层窗口，不能进窗口的 content（那是 Item 列表），用属性承载。
    property ConfirmDialog confirmDialog: ConfirmDialog {}

    property Timer applyTimer: Timer {
        interval: 350
        repeat: false
        onTriggered: store.flush()
    }

    property Connections configWatcher: Connections {        target: ConfigManager

        function onShowToast(message, severity) {
            store.toastRequested(message, severity)
        }

        function onSettingsChanged() {
            if (Object.keys(store.pending).length === 0) {
                store.reloadSettings()
            }
        }

        function onBackupChanged() {
            store.reloadBackupInfo()
        }

        function onSettingsSectionRequested(name) {
            store.selectSection(name)
        }
    }

    function openPage(page) {
        // 页面够不到窗口对象，切页请求从后端转交给 main.py。
        ConfigManager.requestPage(page)
    }

    // 分类页共用一个确认弹窗；每个分类各养一个纯属浪费。
    function openConfirm(message, onAccepted) {
        confirmDialog.ask(message, onAccepted)
    }

    // 分类切换。兼容旧的「分组 id」写法（标题栏 / 托盘菜单还在用）。
    function selectSection(name) {
        var map = {
            "general": 0, "generalGroup": 0, "launcherGroup": 0,
            "hotkeyGroup": 0, "advancedGroup": 0,
            "personalization": 1, "appearanceGroup": 1,
            "window": 2, "windowGroup": 2,
            "notification": 3, "notificationGroup": 3,
            "update": 4, "updateGroup": 4,
            "backup": 5, "backupGroup": 5,
            "storage": 6, "storageGroup": 6,
            "about": 7, "aboutGroup": 7,
            "acknowledgement": 8, "acknowledgementGroup": 8
        }
        var index = map[String(name || "")]
        if (index !== undefined) {
            currentIndex = index
        }
    }

    function reloadSettings() {
        syncing = true
        model = ConfigManager.getSettings()
        reloadRequested()
        syncing = false
    }

    function reloadBackupInfo() {
        backupInfo = ConfigManager.getBackupInfo()
        backups = ConfigManager.listBackups()
        backupReloadRequested()
        reloadStorageInfo()
    }

    function reloadStorageInfo() {
        storageInfo = ConfigManager.getStorageUsage()
        storageReloadRequested()
    }

    function reloadCleanupInfo() {
        cleanupInfo = ConfigManager.autocleanScan()
    }

    // 先攒进 pending，再由定时器合并写盘；主题这类要立刻看到效果的顺手就应用。
    function apply(key, value) {
        pending[key] = value
        applyTimer.restart()
        applyLive(key, value)
    }

    function flush() {
        if (Object.keys(pending).length === 0) {
            return
        }
        // 页面销毁 / 程序退出时定时器可能还欠着一拍，此时上下文已经开始拆了，
        // 拿不到 ConfigManager。丢掉这最后一拍没有副作用：下次进来还会重读配置。
        if (typeof ConfigManager === "undefined" || !ConfigManager) {
            return
        }
        var payload = pending
        pending = ({})
        ConfigManager.updateSettings(payload)
    }

    function applyLive(key, value) {
        switch (key) {
        case "theme":
            Theme.setTheme(value === "light" ? Theme.mode.Light
                          : value === "dark" ? Theme.mode.Dark
                          : Theme.mode.Auto)
            break
        case "accentColor":
            // 只改当前引擎的 Utils 单例：强调色以 config.yaml 为准，其余窗口
            // 由 ConfigManager.accentColorChanged 同步；不走 Theme.setThemeColor，
            // 免得拖动颜色选择器时每帧都往 RinUI 的配置文件里写一次。
            Utils.primaryColor = value
            break
        case "accentColorMode":
            if (value === "system") {
                var systemColor = ConfigManager.systemAccentColor()
                if (systemColor && systemColor.length > 0) {
                    Utils.primaryColor = systemColor
                }
            }
            break
        }
    }

    // 单例没有 Component.onCompleted 的可靠时机（窗口创建顺序不定），
    // 由 SettingsWindow 在最外层调一次完成初始化。
    function bootstrap() {
        reloadSettings()
        reloadBackupInfo()
        if (ConfigManager.takePendingSettingsSection) {
            selectSection(ConfigManager.takePendingSettingsSection())
        }
    }
}
