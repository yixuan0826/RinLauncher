import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "components"
import "dialogs"

// 恢复模式窗口。
//
// 独立于主程序：恢复进程只加载这一个窗口 —— 小窗、托盘、全局热键、系统状态
// 轮询都不启动。设置页、小窗「更多」菜单与托盘菜单点「恢复模式」时会重启到
// 这里；也可以带 --recovery / --safe-mode / --diagnostic 直接启动。
//
// 它只依赖 ConfigManager 的几个只读接口和最基本的文件操作，所以配置被改坏、
// 更新装出问题时仍然打得开。
FluentWindowBase {
    id: recoveryWindow

    width: 820
    height: 800
    minimumWidth: 700
    minimumHeight: 560
    title: qsTr("恢复模式")
    titleEnabled: true

    property var info: ({})
    property var backups: []

    readonly property bool inRecoveryMode: info.launchMode === "recovery"
                                          || info.launchMode === "safe"
                                          || info.launchMode === "diagnostic"
    readonly property string modeLabel: info.launchMode === "recovery"
        ? qsTr("恢复模式")
        : info.launchMode === "safe" ? qsTr("安全模式")
        : info.launchMode === "diagnostic" ? qsTr("诊断模式") : qsTr("正常模式")

    // 启动动作：继续使用 / 安全模式 / 诊断模式。
    readonly property var launchActions: [
        { key: "continue", title: qsTr("继续使用"),
          description: qsTr("退出恢复模式，按正常模式重新启动"),
          icon: "ic_fluent_play_20_regular", danger: false },
        { key: "safe", title: qsTr("以安全模式重启"),
          description: qsTr("跳过全局热键、系统状态轮询与配置监听"),
          icon: "ic_fluent_shield_20_regular", danger: false },
        { key: "diagnostic", title: qsTr("以诊断模式重启"),
          description: qsTr("日志级别临时拉到 DEBUG，方便复现问题"),
          icon: "ic_fluent_bug_20_regular", danger: false }
    ]

    // 诊断与清理。
    readonly property var diagnoseActions: [
        { key: "logs", title: qsTr("打开日志目录"),
          description: qsTr("日志按天记录，最近 30 天会保留"),
          icon: "ic_fluent_folder_open_20_regular", danger: false },
        { key: "export", title: qsTr("导出日志"),
          description: qsTr("打包成 ZIP，方便发给开发者"),
          icon: "ic_fluent_arrow_download_20_regular", danger: false },
        { key: "copy", title: qsTr("复制诊断信息"),
          description: qsTr("版本、系统、数据目录与最近日志"),
          icon: "ic_fluent_copy_20_regular", danger: false },
        { key: "temp", title: qsTr("清除临时文件"),
          description: qsTr("删除下载的更新包与解包残留"),
          icon: "ic_fluent_broom_20_regular", danger: true },
        { key: "cleanup", title: qsTr("清理空间"),
          description: qsTr("删除更新缓存、旧备份与缩略图"),
          icon: "ic_fluent_delete_20_regular", danger: true }
    ]

    // 数据与版本。
    readonly property var dataActions: [
        { key: "restore", title: qsTr("恢复备份"),
          description: qsTr("最近的一份配置备份会覆盖当前配置"),
          icon: "ic_fluent_history_20_regular", danger: false },
        { key: "resetSettings", title: qsTr("重置应用设置"),
          description: qsTr("启动台和图标保留，设置项回到默认值"),
          icon: "ic_fluent_settings_20_regular", danger: true },
        { key: "resetAll", title: qsTr("重置全部配置"),
          description: qsTr("启动台一起清空，图标文件留在磁盘上"),
          icon: "ic_fluent_warning_20_regular", danger: true }
    ]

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

    property bool materialFallback: false

    Rectangle {
        objectName: "materialFallback"
        parent: recoveryWindow.contentItem
        anchors.fill: parent
        z: -0.5
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundColor
        visible: recoveryWindow.materialFallback
    }

    function reload() {
        if (typeof ConfigManager === "undefined" || !ConfigManager) {
            return
        }
        info = ConfigManager.getRecoveryInfo()
        backups = ConfigManager.listBackups()
    }

    function runAction(key) {
        if (typeof ConfigManager === "undefined" || !ConfigManager) {
            return
        }
        switch (key) {
        case "continue":
            // 安全 / 诊断模式下「继续使用」= 正常重启，否则热键与轮询仍然关着。
            if (recoveryWindow.inRecoveryMode) {
                ConfigManager.restartWithMode("normal")
            } else {
                recoveryWindow.closeRequested()
                ConfigManager.requestPage("compact")
            }
            break
        case "safe":
            ConfigManager.restartWithMode("safe")
            break
        case "diagnostic":
            ConfigManager.restartWithMode("diagnostic")
            break
        case "logs":
            ConfigManager.openLogFolder()
            break
        case "export":
            ConfigManager.exportLogs()
            break
        case "copy":
            if (ConfigManager.copyDiagnostics()) {
                ConfigManager.notify(qsTr("诊断信息已复制"), "success")
            }
            break
        case "temp":
            confirmDialog.ask(qsTr("清除临时文件？下载中的更新包也会被删掉。"),
                              function () { ConfigManager.cleanTempFiles() })
            break
        case "cleanup":
            var cleanupInfo = ConfigManager.autocleanScan()
            if (!cleanupInfo.bytes) {
                ConfigManager.notify(qsTr("没有可清理的文件"), "info")
                return
            }
            confirmDialog.ask(
                qsTr("清理将释放 %1 MB，会删除更新缓存、旧备份与缩略图，确定继续？")
                    .arg((cleanupInfo.bytes / 1048576).toFixed(1)),
                function () {
                    var result = ConfigManager.autocleanRun(cleanupInfo.items)
                    ConfigManager.notify(result.freed > 0
                        ? qsTr("已清理 %1 MB").arg(
                              (result.freed / 1048576).toFixed(1))
                        : qsTr("没有可清理的文件"), "success")
                })
            break
        case "restore":
            if (backups.length === 0) {
                ConfigManager.notify(qsTr("还没有可用的备份"), "warning")
                return
            }
            confirmDialog.ask(qsTr("用最近的备份 %1 覆盖当前配置？")
                              .arg(backups[0].name), function () {
                if (ConfigManager.restoreBackup(backups[0].name)) {
                    recoveryWindow.reload()
                }
            })
            break
        case "resetSettings":
            confirmDialog.ask(qsTr("重置应用设置？配置会先自动备份一份。"),
                              function () {
                ConfigManager.resetAppSettings()
                recoveryWindow.reload()
            })
            break
        case "resetAll":
            confirmDialog.ask(qsTr("重置全部配置？启动台槽位会被清空。"),
                              function () {
                ConfigManager.resetToDefaults()
                recoveryWindow.reload()
            })
            break
        }
    }

    Component.onCompleted: {
        applyAccentColor()
        applyThemeSetting()
        reload()
    }

    // FluentWindowBase 的默认属性是 content（只收 Item），Connections 不能直接
    // 当子对象写；挂到属性上，信号一样能收到。
    property Connections accentWatcher: Connections {
        target: ConfigManager
        function onAccentColorChanged() { recoveryWindow.applyAccentColor() }
        function onConfigChanged() { recoveryWindow.applyAccentColor() }
        function onSettingsChanged() { recoveryWindow.applyThemeSetting() }
    }

    property Connections dataWatcher: Connections {
        target: ConfigManager
        function onBackupChanged() { recoveryWindow.reload() }
        function onConfigChanged() { recoveryWindow.reload() }
    }

    signal closeRequested()

    onClosing: function (close) {
        close.accepted = false
        recoveryWindow.closeRequested()
    }

    // 确认弹窗是独立顶层窗口，不能进窗口的 content（那是 Item 列表），用属性承载。
    property ConfirmDialog confirmDialog: ConfirmDialog {}

    RinToast {
        id: toast
    }

    property Connections toastWatcher: Connections {
        target: ConfigManager
        function onShowToast(message, severity) { toast.show(message, severity) }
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
            width: Math.min(flick.width - 48, 760)
            spacing: 18

            // ── 标题区 ──────────────────────────────────────────────
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 24
                spacing: 12

                AppIcon {
                    Layout.alignment: Qt.AlignVCenter
                    iconKey: "ic_fluent_shield_20_regular"
                    iconSize: 28
                    tint: Theme.currentTheme.colors.textColor
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        typography: Typography.Title
                        color: Theme.currentTheme.colors.textColor
                        text: qsTr("恢复模式")
                    }

                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("v%1 · %2 · %3")
                            .arg(recoveryWindow.info.version || "")
                            .arg(recoveryWindow.modeLabel)
                            .arg(recoveryWindow.info.configDir || "")
                    }
                }
            }

            // ── 模式提示 ────────────────────────────────────────────
            Rectangle {
                Layout.fillWidth: true
                visible: recoveryWindow.inRecoveryMode
                implicitHeight: modeText.implicitHeight + 24
                radius: Theme.currentTheme.appearance.windowRadius
                color: Qt.rgba(Theme.currentTheme.colors.systemCautionColor.r,
                               Theme.currentTheme.colors.systemCautionColor.g,
                               Theme.currentTheme.colors.systemCautionColor.b,
                               0.12)

                Text {
                    id: modeText
                    anchors.fill: parent
                    anchors.margins: 12
                    wrapMode: Text.Wrap
                    color: Theme.currentTheme.colors.textColor
                    text: recoveryWindow.info.launchMode === "safe"
                        ? qsTr("当前处于安全模式：全局热键、系统状态轮询与配置监听都不会启动。确认问题解决后，请在「继续使用」里正常重启。")
                        : recoveryWindow.info.launchMode === "diagnostic"
                          ? qsTr("当前处于诊断模式：日志级别已临时拉到 DEBUG。复现问题后，请导出日志并附在反馈里。")
                          : qsTr("当前是独立的恢复进程：小窗、托盘与全局热键都没有启动，关掉这个窗口就退出程序。处理完问题后，请在「继续使用」里正常重启。")
                }
            }

            // ── 启动 ───────────────────────────────────────────────
            RecoveryGroup {
                Layout.fillWidth: true
                title: qsTr("启动")
                iconKey: "ic_fluent_play_20_regular"
                actions: recoveryWindow.launchActions
                onTriggered: function (key) { recoveryWindow.runAction(key) }
            }

            // ── 诊断与清理 ──────────────────────────────────────────
            RecoveryGroup {
                Layout.fillWidth: true
                title: qsTr("诊断与清理")
                iconKey: "ic_fluent_bug_20_regular"
                actions: recoveryWindow.diagnoseActions
                onTriggered: function (key) { recoveryWindow.runAction(key) }
            }

            // ── 数据与版本 ──────────────────────────────────────────
            RecoveryGroup {
                Layout.fillWidth: true
                title: qsTr("数据与版本")
                iconKey: "ic_fluent_database_20_regular"
                actions: recoveryWindow.dataActions
                onTriggered: function (key) { recoveryWindow.runAction(key) }
            }

            // ── 备份概况 ────────────────────────────────────────────
            Text {
                Layout.fillWidth: true
                Layout.topMargin: 4
                wrapMode: Text.Wrap
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: recoveryWindow.backups.length > 0
                    ? qsTr("共 %1 份配置备份，最近一份：%2（%3）")
                        .arg(recoveryWindow.backups.length)
                        .arg(recoveryWindow.backups[0].time)
                        .arg(recoveryWindow.backups[0].name)
                    : qsTr("还没有配置备份。重置类操作会先自动备份一份。")
            }

            Item { Layout.fillWidth: true; Layout.preferredHeight: 8 }
        }
    }
}
