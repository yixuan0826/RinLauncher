import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../components"

// Steam「添加非 Steam 游戏」风格的选择器：搜索 + 多选列表 + 底部添加。
// add 模式直接往启动台加槽位；pick 模式只把选中的应用交给条目编辑器回填。
AppDialog {
    id: dialog

    property var apps: []
    property var selected: ({})
    property int targetRow: 0
    property bool pickMode: false

    signal picked(var app)

    title: pickMode ? qsTr("选择一个开始菜单应用") : qsTr("从开始菜单添加")
    preferredWidth: 760
    preferredHeight: 680
    closeOnScrim: false

    readonly property int selectedCount: Object.keys(selected).length
    // 搜索只在开始菜单选择框里提供：按应用名称做 Unicode 正则匹配（大小写
    // 不敏感，由后端 Python re 执行，匹配结果回传）；非法正则按字面量回退
    // 并在搜索框下方提示。普通快捷方式 / UWP / WSA / WSL 合并成同一张列表。
    property var filterResult: ({ apps: [], message: "" })
    readonly property var visibleApps: filterResult.apps || []
    readonly property string filterMessage: String(filterResult.message || "")

    onAboutToShow: reload()
    onAppsChanged: refreshFilter()

    onVisibleChanged: {
        if (!visible) {
            // 关掉对话框再生缩略图，避免边浏览边抽图标把主线程拖卡。
            ConfigManager.startThumbnailQueue()
        }
    }

    function reload() {
        selected = ({})
        apps = ConfigManager.startMenuApps
        refreshFilter()
        ConfigManager.refreshStartMenuApps()
    }

    function refreshFilter() {
        filterResult = ConfigManager.searchStartMenu(dialog.apps, searchField.text)
    }

    Connections {
        target: ConfigManager

        function onStartMenuAppsChanged() {
            dialog.apps = ConfigManager.startMenuApps
        }
    }

    function keyOf(app) {
        return app.kind + "|" + app.target + "|" + app.arguments
    }

    function isSelected(app) {
        return selected[dialog.keyOf(app)] === true
    }

    function toggle(app) {
        var key = dialog.keyOf(app)
        var next = ({})
        if (dialog.pickMode) {
            // 挑选模式只回填一个应用：再点别的就换成它，再点一次取消。
            if (selected[key] !== true) {
                next[key] = true
            }
        } else {
            for (var existing in selected) {
                if (existing !== key) next[existing] = true
            }
            if (selected[key] !== true) next[key] = true
        }
        selected = next
    }

    function kindIcon(kind) {
        if (kind === "uwp") return "ic_fluent_window_20_regular"
        if (kind === "wsa") return "ic_fluent_phone_20_regular"
        if (kind === "wsl") return "ic_fluent_code_20_regular"
        return "ic_fluent_apps_20_regular"
    }

    function kindLabel(kind) {
        if (kind === "uwp") return qsTr("UWP")
        if (kind === "wsa") return qsTr("WSA")
        if (kind === "wsl") return qsTr("WSL")
        return qsTr("快捷方式")
    }

    function detailOf(app) {
        if (app.kind === "uwp") return app.target
        if (app.kind === "wsl") return app.arguments
        // WSA 的 target 是 WsaClient.exe，对用户没意义；显示快捷方式自己的路径。
        if (app.kind === "wsa") return app.source || app.target
        return app.target + (app.arguments.length > 0 ? " " + app.arguments : "")
    }

    function chosenApps() {
        return apps.filter(function (app) { return dialog.isSelected(app) })
    }

    function commit() {
        var chosen = chosenApps()
        if (chosen.length === 0) {
            ConfigManager.notify(qsTr("先选一个应用"), "warning")
            return
        }
        if (pickMode) {
            picked(chosen[0])
            accept()
            return
        }
        var added = 0
        for (var index = 0; index < chosen.length; ++index) {
            if (ConfigManager.addAppSlot(chosen[index], targetRow)) added += 1
        }
        if (added > 0) {
            ConfigManager.notify(qsTr("已添加 %1 个应用").arg(added), "success")
            accept()
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 10

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            AppTextField {
                id: searchField
                objectName: "startMenuSearchField"
                Layout.fillWidth: true
                placeholderText: qsTr("按名称搜索（支持正则表达式）…")
                onTextChanged: dialog.refreshFilter()
            }
            Button {
                text: qsTr("浏览 .lnk…")
                icon.name: "ic_fluent_folder_open_20_regular"
                onClicked: {
                    var path = ConfigManager.pickShortcut()
                    if (!path) return
                    var app = ConfigManager.parseShortcut(path)
                    if (!app.target) {
                        ConfigManager.notify(qsTr("这个快捷方式没有可启动的目标"), "warning")
                        return
                    }
                    dialog.apps = [app].concat(dialog.apps)
                    dialog.toggle(app)
                }
            }
            ToolButton {
                icon.name: "ic_fluent_arrow_sync_20_regular"
                ToolTip.text: qsTr("重新扫描")
                onClicked: dialog.reload()
            }
        }

        Text {
            objectName: "startMenuSearchHint"
            Layout.fillWidth: true
            // 不用 visible 绑定：ColumnLayout 里高度直接跟着文本走，空串时占 0 高。
            Layout.preferredHeight: text.length > 0 ? implicitHeight : 0
            opacity: text.length > 0 ? 1 : 0
            wrapMode: Text.Wrap
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: String(dialog.filterResult.message || "")
        }
        }

        Frame {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ListView {
                id: appList
                objectName: "startMenuAppList"
                anchors.fill: parent
                anchors.margins: 6
                clip: true
                spacing: 2
                model: dialog.visibleApps
                ScrollBar.vertical: ScrollBar {}

                delegate: Rectangle {
                    id: row

                    required property var modelData
                    readonly property var app: modelData || ({})
                    readonly property bool checked: dialog.isSelected(app)

                    width: appList.width
                    height: 64
                    radius: Theme.currentTheme.appearance.windowRadius
                    color: checked
                        ? Qt.rgba(Theme.currentTheme.colors.primaryColor.r,
                                  Theme.currentTheme.colors.primaryColor.g,
                                  Theme.currentTheme.colors.primaryColor.b, 0.14)
                        : (rowMouse.containsMouse
                           ? Theme.currentTheme.colors.subtleSecondaryColor : "transparent")

                    MouseArea {
                        id: rowMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: dialog.toggle(row.app)
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        spacing: 12

                        AppCheckBox {
                            checked: row.checked
                            onClicked: dialog.toggle(row.app)
                        }

                        // 预览缩略图：扫描阶段已经为所有类别缓存 96/256px PNG，
                        // 没有再退回类型图标。
                        AppIcon {
                            Layout.preferredWidth: 40
                            Layout.preferredHeight: 40
                            iconKey: (row.app.thumb || row.app.icon || "").length > 0
                                ? (row.app.thumb || row.app.icon)
                                : dialog.kindIcon(row.app.kind)
                            iconSize: 36
                            tint: Theme.currentTheme.colors.textColor
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignVCenter
                            spacing: 2

                            Text {
                                Layout.fillWidth: true
                                // 名称只占一行：高度用 RinUI 的 Body 行高，长名字统一走省略号，
                                // 不会把下面一行挤歪、也不会把行距撑成参差不齐。
                                Layout.preferredHeight: Theme.currentTheme.typography.bodyLineHeight
                                wrapMode: Text.NoWrap
                                maximumLineCount: 1
                                elide: Text.ElideRight
                                color: Theme.currentTheme.colors.textColor
                                text: row.app.name
                            }
                            Text {
                                Layout.fillWidth: true
                                Layout.preferredHeight: Theme.currentTheme.typography.captionLineHeight
                                wrapMode: Text.NoWrap
                                maximumLineCount: 1
                                elide: Text.ElideMiddle
                                typography: Typography.Caption
                                color: Theme.currentTheme.colors.textSecondaryColor
                                text: dialog.detailOf(row.app)
                            }
                        }

                        // 类型标签：Fluent 的浅底小胶囊，比裸文字更好认，也不抢名称的宽度。
                        Rectangle {
                            Layout.alignment: Qt.AlignVCenter
                            Layout.preferredWidth: kindText.implicitWidth + 14
                            Layout.preferredHeight: 20
                            radius: Theme.currentTheme.appearance.smallRadius
                            color: Theme.currentTheme.colors.subtleSecondaryColor

                            Text {
                                id: kindText
                                anchors.centerIn: parent
                                typography: Typography.Caption
                                color: Theme.currentTheme.colors.textSecondaryColor
                                text: dialog.kindLabel(row.app.kind)
                            }
                        }
                    }
                }
            }

            BusyIndicator {
                anchors.centerIn: parent
                // 窗口销毁时 ConfigManager 上下文属性会先变成 null，绑定重算不能裸读。
                visible: (typeof ConfigManager !== "undefined" && ConfigManager)
                    ? (ConfigManager.startMenuLoading && appList.count === 0) : false
                running: visible
            }

            Text {
                anchors.centerIn: parent
                visible: appList.count === 0
                    && (typeof ConfigManager !== "undefined" && ConfigManager
                        ? !ConfigManager.startMenuLoading : false)
                width: parent.width - 32
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: String(dialog.filterResult.message || "").length > 0
                    ? qsTr("按字面量也没有匹配到这个名称。")
                    : qsTr("没有匹配的应用名称。可以调整正则表达式，或手动选择 .lnk。")
            }
        }
    }

    footer: RowLayout {
        spacing: 8

        Text {
            Layout.alignment: Qt.AlignVCenter
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: qsTr("已选 %1 项").arg(dialog.selectedCount)
        }

        Item { Layout.fillWidth: true }

        Button {
            objectName: "startMenuCancelButton"
            text: qsTr("先别……")
            onClicked: dialog.reject()
        }

        Button {
            text: dialog.pickMode ? qsTr("使用这个应用") : qsTr("添加所选")
            highlighted: true
            enabled: dialog.selectedCount > 0
            onClicked: dialog.commit()
        }
    }
}
