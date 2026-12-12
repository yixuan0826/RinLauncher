import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../components"
import "../dialogs"

// 启动台设置。
//
// 小窗现在有三块：一块最多 10 格的「双行面板」、一块存储/磁盘区，以及底部的
// 系统控制条（音量 / Wi-Fi / 热点）。面板上的每一格都是独立编辑的。
Item {
    id: launcherSettings
    objectName: "launcherSettingsPage"

    readonly property int rowPanel: 0
    readonly property int rowStorage: 1
    // 容量以后端为准，别在两处各写一个 10。
    readonly property int panelCapacity: ConfigManager
        ? ConfigManager.getLauncherPanelUsage().capacity : 10

    // 两块的解析结果（含名称/图标/目标），小窗拿的是同一份数据。
    // 界面上显示的是「解析后」的列表（引用失效的槽位被后端跳过了），而编辑 /
    // 删除 / 移动都要用「原始列表」里的下标 —— 结果里的 rowIndex 就是那座桥。
    property var allSlots: []
    property var panelSlots: []
    property var storageSlots: []
    // 原始面板槽位数：超过 10 格时配置里还在，但小窗只显示前 10 格。
    property int panelSlotCount: 0
    property string storagePath: ""
    property var storage: ({})
    // 搜索面板：非空时把两块列表换成搜索结果（支持拼音与首字母）。
    property string searchQuery: ""
    readonly property bool searching: searchQuery.trim().length > 0
    property var searchResults: []

    // 由编辑窗口交过来：小窗右键「编辑」要打开的格子。窗口可能在页面加载前
    // 就收到请求，所以按属性变化处理，不依赖信号连接时序。
    property var pendingEdit: null

    onPendingEditChanged: {
        if (!pendingEdit) {
            return
        }
        var target = pendingEdit
        pendingEdit = null
        openSlotEditor(Number(target.row), Number(target.index))
    }

    // 「磁盘」下拉：文件夹用上面的浏览按钮，盘根可以直接在这里选。
    property var storageDrives: []
    readonly property var storageDriveLabels: [qsTr("选择一块磁盘…")].concat(
        storageDrives.map(function (drive) {
            return drive.label + "（" + drive.path.replace(/\\$/, "") + "）"
        }))

    RinToast {
        id: toast
    }

    Connections {
        target: ConfigManager

        function onShowToast(message, severity) {
            toast.show(message, severity)
        }
    }

    SlotEditorDialog {
        id: slotEditor
        objectName: "slotEditorDialog"
        onSaved: launcherSettings.reload()
    }

    StartMenuDialog {
        id: startMenuDialog
        objectName: "startMenuDialog"
        targetRow: launcherSettings.rowPanel
        onAccepted: launcherSettings.reload()
    }

    // ------------------------------------------------------------------
    // 界面
    // ------------------------------------------------------------------
    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 64
            Layout.leftMargin: 24
            Layout.rightMargin: 24
            spacing: 10

            // 这里原来有一个 46px 的应用图标块加一行 Title 字号的大标题，
            // 和窗口 TitleBar 上的「启动台设置」重复 —— 一页两个标题，还白吃
            // 掉一行高度。既然窗口只有一个页面，标题交给 TitleBar 就够了，
            // 省下的空间让搜索框能铺开。
            TextField {
                id: searchField
                objectName: "slotSearchField"
                Layout.fillWidth: true
                Layout.maximumWidth: 420
                placeholderText: qsTr("搜索应用（支持全拼与首字母）")
                text: launcherSettings.searchQuery
                onTextChanged: {
                    launcherSettings.searchQuery = text
                    launcherSettings.refreshSearch()
                }
            }

            Item { Layout.fillWidth: true }

            Button {
                text: qsTr("从开始菜单添加")
                icon.name: "ic_fluent_add_20_regular"
                highlighted: true
                onClicked: startMenuDialog.open()
            }

            ToolButton {
                icon.name: "ic_fluent_arrow_sync_20_regular"
                ToolTip.text: qsTr("从磁盘重新加载配置")
                ToolTip.visible: hovered
                ToolTip.delay: 500
                onClicked: ConfigManager.reloadConfig()
            }
        }

        Flickable {
            id: scroller
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: width
            contentHeight: contentColumn.implicitHeight + 48
            ScrollBar.vertical: ScrollBar {}

            ColumnLayout {
                id: contentColumn
                x: Math.max(24, (scroller.width - width) / 2)
                width: Math.min(scroller.width - 48, 920)
                spacing: 18

                // ── 搜索结果 ──
                SettingsGroup {
                    visible: launcherSettings.searching
                    iconKey: "ic_fluent_search_20_regular"
                    title: qsTr("搜索结果（%1）").arg(launcherSettings.searchResults.length)

                    Text {
                        Layout.fillWidth: true
                        visible: launcherSettings.searchResults.length === 0
                        wrapMode: Text.Wrap
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("没有匹配的格子。可以试试全拼（如 qidongtai）或首字母（qdt）。")
                    }

                    SlotSearchResults {
                        slots: launcherSettings.searchResults
                        onRunRequested: function (slot) {
                            ConfigManager.runLauncherSlot(slot)
                        }
                        onEditRequested: function (slot) {
                            var raw = launcherSettings.filterRaw(slot.row)[slot.rowIndex]
                            if (raw) {
                                slotEditor.openFor(slot.row, slot.rowIndex, raw)
                            }
                        }
                    }
                }

                // ── 面板 ──
                SettingsGroup {
                    visible: !launcherSettings.searching
                    iconKey: "ic_fluent_dock_row_20_regular"
                    title: qsTr("应用面板")

                    // 一句话讲清这组管什么：三组并排时，光看标题分不出
                    // 「应用面板」和「存储与磁盘」在小窗上的位置关系。
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("小窗主面板上的格子。这里的顺序就是小窗里的显示顺序，最多 %1 格。")
                            .arg(launcherSettings.panelCapacity)
                    }

                    // 配置里手动塞了超过 10 格时说明一声：小窗只会显示前 10 格。
                    Text {
                        Layout.fillWidth: true
                        visible: launcherSettings.panelSlotCount > launcherSettings.panelCapacity
                        wrapMode: Text.Wrap
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.systemCautionColor
                        text: qsTr("配置里有 %1 格，小窗只显示前 %2 格。")
                            .arg(launcherSettings.panelSlotCount)
                            .arg(launcherSettings.panelCapacity)
                    }

                    SlotListEditor {
                        objectName: "panelSlotList"
                        slots: launcherSettings.panelSlots
                        capacity: launcherSettings.panelCapacity
                        emptyHint: qsTr("面板还是空的，加一格就能在小窗上看到。")
                        unit: qsTr("格")
                        onAddRequested: slotEditor.openFor(launcherSettings.rowPanel, -1, null)
                        onEditRequested: launcherSettings.editSlot(launcherSettings.rowPanel, index)
                        onRemoveRequested: launcherSettings.removeSlot(launcherSettings.rowPanel, index)
                        onMoveRequested: launcherSettings.moveSlot(
                                             launcherSettings.rowPanel, index, delta)
                    }
                }

                // ── 存储与磁盘 ──
                SettingsGroup {
                    visible: !launcherSettings.searching
                    iconKey: "ic_fluent_hard_drive_20_regular"
                    title: qsTr("存储与磁盘")

                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("小窗第三行的存储卡与 U 盘卡。存储位置决定点「存储」时打开哪个目录。")
                    }

                    FormRow {
                        label: qsTr("存储位置")
                        labelWidth: 88

                        TextField {
                            id: storageField
                            objectName: "storagePathField"
                            Layout.fillWidth: true
                            Layout.maximumWidth: 320
                            placeholderText: qsTr("留空 = 用户主目录")
                            text: launcherSettings.storagePath
                            // 敲完（回车或失焦）才落盘，不用每敲一个字写一次。
                            onEditingFinished: launcherSettings.setStoragePath(text)
                        }
                        Button {
                            text: qsTr("浏览…")
                            icon.name: "ic_fluent_folder_open_20_regular"
                            onClicked: {
                                var picked = ConfigManager.pickFolder()
                                if (picked.length > 0) {
                                    launcherSettings.setStoragePath(picked)
                                }
                            }
                        }
                        ToolButton {
                            icon.name: "ic_fluent_open_20_regular"
                            ToolTip.text: qsTr("打开这个目录")
                            onClicked: {
                                var current = storageField.text.length > 0
                                    ? storageField.text
                                    : launcherSettings.storage.path
                                ConfigManager.openPath(current)
                            }
                        }
                    }

                    FormRow {
                        label: qsTr("磁盘")
                        labelWidth: 88
                        description: qsTr("把卡片固定到某块盘；小窗显示卷标")

                        RinComboBox {
                            objectName: "storageDrivePicker"
                            Layout.fillWidth: true
                            Layout.maximumWidth: 320
                            model: launcherSettings.storageDriveLabels
                            currentIndex: -1
                            onActivated: function (index) {
                                if (index > 0 && index <= launcherSettings.storageDrives.length) {
                                    launcherSettings.setStoragePath(
                                        launcherSettings.storageDrives[index - 1].path)
                                }
                            }
                        }
                    }

                    SlotListEditor {
                        objectName: "storageSlotList"
                        // 存储行固定卡片（存储位置 + U 盘）不占槽位；这里只兜底
                        // 老配置遗留的 path 入口，不能增删移。
                        locked: true
                        slots: launcherSettings.storageSlots
                        emptyHint: qsTr("还没有磁盘入口。")
                        unit: qsTr("个入口")
                        onAddRequested: slotEditor.openFor(launcherSettings.rowStorage, -1, null)
                        onEditRequested: launcherSettings.editSlot(launcherSettings.rowStorage, index)
                        onRemoveRequested: launcherSettings.removeSlot(launcherSettings.rowStorage, index)
                        onMoveRequested: launcherSettings.moveSlot(
                                             launcherSettings.rowStorage, index, delta)
                    }
                }
            }
        }
    }

    Component.onCompleted: {
        reload()
    }

    Connections {
        target: ConfigManager

        function onLauncherChanged() {
            launcherSettings.reload()
        }
    }

    // ------------------------------------------------------------------
    // 数据
    // ------------------------------------------------------------------
    function reload() {
        // 一次取全，再按块分好 —— 比每块各调一次少几倍的解析。
        var slots = ConfigManager.getLauncherSlots()
        allSlots = slots
        panelSlots = filterRow(slots, rowPanel)
        storageSlots = filterRow(slots, rowStorage)
        panelSlotCount = filterRaw(rowPanel).length
        storagePath = ConfigManager.getLauncherStoragePath()
        storage = ConfigManager.getStorageInfo()
        storageDrives = ConfigManager.getDrives()
        syncStorageField()
        refreshSearch()
    }

    function refreshSearch() {
        searchResults = searching ? ConfigManager.searchSlots(searchQuery) : []
    }

    function filterRow(slots, row) {
        return slots.filter(function (item) { return item.row === row })
    }

    // 输入框只在值真的变了时回填，免得把用户正在敲的内容顶掉。
    function syncStorageField() {
        if (storageField.text !== storagePath) {
            storageField.text = storagePath
        }
    }

    // ------------------------------------------------------------------
    // 交互
    // ------------------------------------------------------------------
    // 打开某一格的编辑器（index 是界面上解析后的序号）。
    function editSlot(row, index) {
        if (row === rowStorage) {
            return
        }
        var shown = shownSlot(row, index)
        if (shown) {
            openSlotEditor(row, shown.rowIndex)
        }
    }

    // 按「原始列表」下标打开编辑器；index 为 -1 表示新增。
    function openSlotEditor(row, index) {
        if (row === rowStorage) {
            return
        }
        if (index < 0) {
            slotEditor.openFor(row, -1, null)
            return
        }
        var raw = filterRaw(row)[index]
        if (raw) {
            slotEditor.openFor(row, index, raw)
        }
    }

    // 界面上第 index 个（解析后）对应的槽位；同时带着它在原始列表里的下标。
    function shownSlot(row, index) {
        var shown = filterRow(allSlots, row)
        return 0 <= index && index < shown.length ? shown[index] : null
    }

    function moveSlot(row, index, delta) {
        var shown = shownSlot(row, index)
        if (shown) {
            ConfigManager.moveLauncherSlot(row, shown.rowIndex, delta)
        }
    }

    function filterRaw(row) {
        return ConfigManager.getRawLauncherSlots().filter(function (item) {
            return item.row === row
        })
    }

    function removeSlot(row, index) {
        if (row === rowStorage) {
            return
        }
        var shown = shownSlot(row, index)
        if (!shown) {
            return
        }
        var name = String(shown.label || shown.name || "")
        confirmRemove.message = name.length > 0
            ? qsTr("确定要移除「%1」这一格吗？").arg(name)
            : qsTr("确定要移除这一格吗？")
        confirmRemove.callback = function () {
            ConfigManager.deleteLauncherSlot(row, shown.rowIndex)
        }
        confirmRemove.open()
    }

    function setStoragePath(path) {
        path = String(path || "").trim()
        if (path === storagePath) {
            return
        }
        ConfigManager.setLauncherStoragePath(path)
    }

    property ConfirmDialog confirmRemove: ConfirmDialog {
        // 默认的 420px 在窄窗口下会被裁掉一截。
        width: 360
    }
}
