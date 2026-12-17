import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

// 迷你模式：单行工具条（前三个面板格 + 存储 + U 盘 + 更多）。
//
// 整条是胶囊：外层窗口高度由 CompactWindow 按缩放算，内部卡片取窗口高度减去
// 上下留白，圆角取卡片半高。没有设备时 U 盘卡置灰但不隐藏，位置保持稳定。
Item {
    id: root

    property var panelSlots: []
    property var storage: ({})
    property var usbDevices: []
    // 界面缩放系数，由 CompactWindow 传入。
    property real scaleFactor: 1.0

    signal slotActivated(var slot)
    signal slotContextRequested(var slot, real x, real y)
    signal storageActivated()
    signal storageContextRequested(real x, real y)
    signal usbContextRequested(real x, real y)
    // 传的是锚点 item：菜单要靠它算屏幕坐标。
    signal moreRequested(var anchor)

    readonly property int gap: Math.round(6 * root.scaleFactor)
    readonly property int cardSide: Math.round(44 * root.scaleFactor)
    readonly property int cardRadius: Math.round(22 * root.scaleFactor)
    readonly property int iconPx: Math.round(20 * root.scaleFactor)
    readonly property int captionPx: Math.round(
        Theme.currentTheme.typography.captionSize * root.scaleFactor)

    RowLayout {
        anchors.fill: parent
        anchors.margins: root.gap
        spacing: root.gap

        // 前三个固定应用：只显示图标，不显示文字。
        Repeater {
            model: root.panelSlots.slice(0, 3)

            delegate: Frame {
                Layout.preferredWidth: root.cardSide
                Layout.preferredHeight: root.cardSide
                padding: 0
                radius: root.cardRadius
                border.width: 0
                color: miniMouse.containsMouse
                    ? Theme.currentTheme.colors.subtleSecondaryColor
                    : Theme.currentTheme.colors.cardColor

                AppIcon {
                    anchors.centerIn: parent
                    iconKey: modelData.icon || "ic_fluent_apps_20_regular"
                    iconSize: Math.round(22 * root.scaleFactor)
                    tint: Theme.currentTheme.colors.textColor
                    placeholder: "ic_fluent_apps_20_regular"
                }

                MouseArea {
                    id: miniMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: function (mouse) {
                        if (mouse.button === Qt.RightButton) {
                            var global = mapToGlobal(mouse.x, mouse.y)
                            root.slotContextRequested(modelData, global.x, global.y)
                        } else {
                            root.slotActivated(modelData)
                        }
                    }
                }

                ToolTip.text: modelData.name || ""
                ToolTip.visible: miniMouse.containsMouse
            }
        }

        // 固定存储位置：与 Wi-Fi 开关同样的卡片样式。
        Frame {
            Layout.preferredWidth: Math.round(96 * root.scaleFactor)
            Layout.preferredHeight: root.cardSide
            padding: 0
            radius: root.cardRadius
            border.width: 0
            color: storageMouse.containsMouse
                ? Theme.currentTheme.colors.subtleSecondaryColor
                : Theme.currentTheme.colors.cardColor

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: root.gap
                anchors.rightMargin: root.gap
                anchors.topMargin: Math.round(4 * root.scaleFactor)
                anchors.bottomMargin: Math.round(4 * root.scaleFactor)
                spacing: root.gap

                AppIcon {
                    Layout.alignment: Qt.AlignVCenter
                    iconKey: "ic_fluent_storage_20_regular"
                    iconSize: root.iconPx
                    tint: Theme.currentTheme.colors.textColor
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 0
                    Text {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        font.pixelSize: root.captionPx
                        font.weight: 630   // Bold
                        color: Theme.currentTheme.colors.textColor
                        text: root.storage.label || qsTr("存储")
                    }
                    Text {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        font.pixelSize: root.captionPx - 1
                        color: Theme.currentTheme.colors.textSecondaryColor
                        // 卡片只有 96px：副标题只放容量数字，「剩余」交给上方的
                        // ToolTip，否则整句会被省略号吃掉后半段。
                        text: root.storage.available
                            ? String(root.storage.free)
                            : qsTr("不可用")
                    }
                }
            }

            MouseArea {
                id: storageMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: function (mouse) {
                    if (mouse.button === Qt.RightButton) {
                        var global = mapToGlobal(mouse.x, mouse.y)
                        root.storageContextRequested(global.x, global.y)
                    } else {
                        root.storageActivated()
                    }
                }
            }
            ToolTip.text: String(root.storage.path || "")
            ToolTip.visible: storageMouse.containsMouse
        }

        // U 盘快捷开关：没有设备时置灰禁用，不隐藏，位置稳定。
        Frame {
            Layout.preferredWidth: Math.round(96 * root.scaleFactor)
            Layout.preferredHeight: root.cardSide
            padding: 0
            radius: root.cardRadius
            border.width: 0
            opacity: root.usbDevices.length > 0 ? 1 : 0.55
            color: usbMouse.containsMouse && root.usbDevices.length > 0
                ? Theme.currentTheme.colors.subtleSecondaryColor
                : Theme.currentTheme.colors.cardColor

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: root.gap
                anchors.rightMargin: root.gap
                anchors.topMargin: Math.round(4 * root.scaleFactor)
                anchors.bottomMargin: Math.round(4 * root.scaleFactor)
                spacing: root.gap

                AppIcon {
                    Layout.alignment: Qt.AlignVCenter
                    iconKey: "ic_fluent_usb_plug_20_regular"
                    iconSize: root.iconPx
                    tint: Theme.currentTheme.colors.textColor
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 0
                    Text {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        font.pixelSize: root.captionPx
                        font.weight: 630   // Bold
                        color: Theme.currentTheme.colors.textColor
                        text: root.usbDevices.length > 0
                            ? (root.usbDevices[0].name || qsTr("U 盘"))
                            : qsTr("U 盘")
                    }
                    Text {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        font.pixelSize: root.captionPx - 1
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: root.usbDevices.length > 0
                            ? String(root.usbDevices[0].free || "?")
                            : qsTr("没有检测到")
                    }
                }
            }

            MouseArea {
                id: usbMouse
                anchors.fill: parent
                hoverEnabled: true
                enabled: root.usbDevices.length > 0
                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: function (mouse) {
                    if (mouse.button === Qt.RightButton) {
                        if (root.usbDevices.length === 0) {
                            return
                        }
                        var global = mapToGlobal(mouse.x, mouse.y)
                        root.usbContextRequested(global.x, global.y)
                    } else {
                        ConfigManager.openRemovableDrive()
                    }
                }
            }
            ToolTip.text: root.usbDevices.length > 0
                ? qsTr("%1 · 剩余 %2")
                    .arg(root.usbDevices[0].name || "U 盘")
                    .arg(root.usbDevices[0].free || "?")
                : qsTr("没有检测到 U 盘")
            ToolTip.visible: usbMouse.containsMouse
        }

        Item { Layout.fillWidth: true }

        ToolButton {
            id: moreButton
            objectName: "compactMiniMoreButton"
            Layout.preferredWidth: Math.round(36 * root.scaleFactor)
            Layout.preferredHeight: Math.round(36 * root.scaleFactor)
            Layout.alignment: Qt.AlignVCenter
            icon.name: "ic_fluent_more_vertical_20_regular"
            ToolTip.text: qsTr("更多")
            ToolTip.visible: hovered
            onClicked: root.moreRequested(moreButton)
        }
    }
}
