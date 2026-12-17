import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

// 小窗第三行：存储位置卡 + 固定的 U 盘卡 + 老配置遗留的磁盘路径卡。
//
// 卡片宽度「单卡铺开、多卡等宽、再多就横向滚动」；盒子高度与底部的系统控制条
// 同一节奏。数据由 CompactWindow 在 reload / refreshLive 里喂。
Item {
    id: root
    objectName: "storageRow"

    // 存储位置（getStorageInfo / refreshStorageInfo 的返回值）。
    property var storage: ({})
    // 存储行槽位（row === 1）：老配置遗留的 path 入口。
    property var slots: []
    // 可移动磁盘（getRemovableDevices 的返回值）：固定卡片，不来自槽位配置。
    property var usbDevices: []
    // 界面缩放系数，由 CompactWindow 传入。
    property real scaleFactor: 1.0

    signal storageActivated()
    signal slotActivated(var slot)
    signal storageContextRequested(real x, real y)
    signal usbContextRequested(real x, real y)

    readonly property int gap: Math.round(8 * root.scaleFactor)
    readonly property int cardPadding: Math.round(12 * root.scaleFactor)
    readonly property int cardIconSize: Math.round(24 * root.scaleFactor)
    // 名称最多两行（U 盘名常常比卡片还宽）。行高用 RinUI 的 BodyStrong / Caption
    // 行高，和 CompactTile 的两行标题同一套写法，不要自己估。
    readonly property int nameLineHeight: Math.round(
        Theme.currentTheme.typography.bodyStrongLineHeight * root.scaleFactor)
    readonly property int captionLineHeight: Math.round(
        Theme.currentTheme.typography.captionLineHeight * root.scaleFactor)
    readonly property int lineGap: Math.round(2 * root.scaleFactor)
    readonly property int meterHeight: Math.round(4 * root.scaleFactor)
    // 三张卡片共用同一个高度：按最高的那张（U 盘卡：名称两行 + 占用信息一行 +
    // 占用条）预留，再与旧的死值 66 取大保底。只让 U 盘卡自己长高的话，第三行
    // 会参差不齐。
    readonly property int cardHeight: Math.max(
        Math.round(66 * root.scaleFactor),
        root.nameLineHeight * 2 + root.captionLineHeight + root.meterHeight
            + root.lineGap * 2 + root.gap * 2)
    // 卡片长高多少，第三行就跟着长多少；旧版 72 - 66 = 6 的余量保持不变。
    implicitHeight: Math.max(Math.round(72 * root.scaleFactor),
                             root.cardHeight + Math.round(6 * root.scaleFactor))

    // 至少两张卡（存储 + U 盘），超过两张就等宽压缩，再多横向滚动。
    // 之前统一 202，两张卡就会顶出可视区、还剩半截在滚动里。
    readonly property real cardWidth: {
        var count = 2 + root.slots.length
        return Math.max(Math.round(160 * root.scaleFactor),
                        Math.min(Math.round(202 * root.scaleFactor),
                                 (scroller.width - (count - 1) * gap) / count))
    }

    function slotDetail(slot) {
        if (!slot) return ""
        if (slot.kind === "path" && slot.pathType === "file") {
            return slot.exists === false ? qsTr("文件不可用") : String(slot.path || "")
        }
        return slot.exists === false ? qsTr("路径不可用") : String(slot.path || "")
    }

    Flickable {
        id: scroller
        anchors.fill: parent
        clip: true
        contentWidth: content.implicitWidth
        contentHeight: height
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentWidth > width + 1

        Row {
            id: content
            x: Math.max(0, (scroller.width - implicitWidth) / 2)
            y: Math.max(0, (scroller.height - implicitHeight) / 2)
            spacing: root.gap

            // 固定的存储卡片（不是槽位，第三行的头一张）。
            Frame {
                width: root.cardWidth
                height: root.cardHeight
                padding: 0
                radius: Math.round(
                    Theme.currentTheme.appearance.windowRadius * root.scaleFactor)
                // 云母已经定义了卡片的边界，再描一圈边就显得脏。
                border.width: 0

                MouseArea {
                    anchors.fill: parent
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

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: root.cardPadding
                    anchors.rightMargin: root.cardPadding
                    anchors.topMargin: root.gap
                    anchors.bottomMargin: root.gap
                    spacing: Math.round(10 * root.scaleFactor)

                    AppIcon {
                        Layout.alignment: Qt.AlignVCenter
                        iconKey: "ic_fluent_storage_20_regular"
                        iconSize: root.cardIconSize
                        tint: Theme.currentTheme.colors.textColor
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                        spacing: Math.round(3 * root.scaleFactor)

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Math.round(6 * root.scaleFactor)

                            Text {
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                                font.pixelSize: Math.round(
                                    Theme.currentTheme.typography.bodyStrongSize
                                    * root.scaleFactor)
                                font.weight: 630   // Bold
                                color: Theme.currentTheme.colors.textColor
                                text: root.storage.label || qsTr("存储位置")
                            }

                            Text {
                                font.pixelSize: Math.round(
                                    Theme.currentTheme.typography.captionSize
                                    * root.scaleFactor)
                                color: Theme.currentTheme.colors.textSecondaryColor
                                // 这一行很窄：带上总量会把左边的目录名挤成
                                // 「w...e」，总量留给提示气泡，进度条本身也表达了占比。
                                text: root.storage.available
                                    ? qsTr("剩余 %1").arg(root.storage.free)
                                    : qsTr("容量未知")
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: Math.round(6 * root.scaleFactor)
                            radius: Math.round(3 * root.scaleFactor)
                            color: Theme.currentTheme.colors.controlSecondaryColor

                            Rectangle {
                                height: parent.height
                                radius: parent.radius
                                width: parent.width * Math.min(100,
                                    Math.max(0, root.storage.percent || 0)) / 100
                                color: Theme.currentTheme.colors.primaryColor

                                // 占用率每 2.5 秒重读一次，直接赋宽度会一跳一跳。
                                Behavior on width {
                                    NumberAnimation {
                                        duration: 260
                                        easing.type: Easing.OutCubic
                                    }
                                }
                            }
                        }
                    }
                }

                ToolTip.text: root.storage.available
                    ? qsTr("%1\n剩余 %2 / 共 %3")
                        .arg(root.storage.path)
                        .arg(root.storage.free)
                        .arg(root.storage.total)
                    : String(root.storage.path || "")
            }

            // U 盘卡片：内置功能，固定跟在存储卡后面。不占槽位、不可增删改，
            // 没插盘时留一张灰卡，位置和顺序都不变。
            Frame {
                id: usbCard
                objectName: "storageUsbCard"

                readonly property var device: root.usbDevices.length > 0
                    ? root.usbDevices[0] : null
                readonly property int percent: device
                    ? Math.round(Number(device.percent || 0)) : 0

                width: root.cardWidth
                height: root.cardHeight
                padding: 0
                radius: Math.round(
                    Theme.currentTheme.appearance.windowRadius * root.scaleFactor)
                border.width: 0
                opacity: device ? 1 : 0.55

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: usbCard.device !== null
                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: function (mouse) {
                        if (mouse.button === Qt.RightButton) {
                            if (!usbCard.device) {
                                return
                            }
                            var global = mapToGlobal(mouse.x, mouse.y)
                            root.usbContextRequested(global.x, global.y)
                        } else {
                            ConfigManager.openRemovableDrive()
                        }
                    }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: root.cardPadding
                    anchors.rightMargin: root.cardPadding
                    spacing: Math.round(10 * root.scaleFactor)

                    AppIcon {
                        Layout.alignment: Qt.AlignVCenter
                        iconKey: "ic_fluent_usb_plug_20_regular"
                        iconSize: root.cardIconSize
                        tint: usbCard.device
                            ? Theme.currentTheme.colors.textColor
                            : Theme.currentTheme.colors.textSecondaryColor
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                        spacing: root.lineGap

                        Text {
                            Layout.fillWidth: true
                            // U 盘名常常比卡片还宽：允许折成两行，第二行还放不下
                            // 再省略，别像单行时那样只剩「SanDisk…」看不出型号。
                            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                            maximumLineCount: 2
                            elide: Text.ElideRight
                            lineHeightMode: Text.FixedHeight
                            lineHeight: root.nameLineHeight
                            font.pixelSize: Math.round(
                                Theme.currentTheme.typography.bodyStrongSize
                                * root.scaleFactor)
                            font.weight: 630   // Bold
                            color: Theme.currentTheme.colors.textColor
                            text: usbCard.device
                                ? (usbCard.device.name || qsTr("U 盘"))
                                : qsTr("U 盘")
                        }
                        Text {
                            Layout.fillWidth: true
                            elide: Text.ElideMiddle
                            font.pixelSize: Math.round(
                                Theme.currentTheme.typography.captionSize
                                * root.scaleFactor)
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: usbCard.device
                                ? qsTr("剩余 %1").arg(usbCard.device.free || "?")
                                : qsTr("没有检测到")
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: root.meterHeight
                            radius: Math.round(2 * root.scaleFactor)
                            visible: usbCard.device !== null && usbCard.percent > 0
                            color: Theme.currentTheme.colors.controlSecondaryColor

                            Rectangle {
                                height: parent.height
                                radius: parent.radius
                                width: parent.width
                                    * Math.min(100, Math.max(0, usbCard.percent)) / 100
                                color: Theme.currentTheme.colors.primaryColor

                                Behavior on width {
                                    NumberAnimation {
                                        duration: 260
                                        easing.type: Easing.OutCubic
                                    }
                                }
                            }
                        }
                    }
                }

                ToolTip.text: usbCard.device
                    ? qsTr("%1\n剩余 %2 / 共 %3 · %4 个分区")
                        .arg(usbCard.device.name || qsTr("U 盘"))
                        .arg(usbCard.device.free || "?")
                        .arg(usbCard.device.total || "?")
                        .arg(usbCard.device.partitions
                            ? usbCard.device.partitions.length : 1)
                    : qsTr("没有检测到 U 盘")
            }

            // 磁盘槽位：老配置遗留的 path 入口；U 盘由上面的固定卡片承接。
            Repeater {
                model: root.slots

                delegate: Frame {
                    id: diskCard

                    width: root.cardWidth
                    height: root.cardHeight
                    padding: 0
                    radius: Math.round(
                        Theme.currentTheme.appearance.windowRadius * root.scaleFactor)
                    border.width: 0
                    opacity: modelData.exists === false ? 0.55 : 1

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.slotActivated(modelData)
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: root.cardPadding
                        anchors.rightMargin: root.cardPadding
                        spacing: Math.round(10 * root.scaleFactor)

                        AppIcon {
                            Layout.alignment: Qt.AlignVCenter
                            iconKey: modelData.icon || ""
                            iconSize: root.cardIconSize
                            tint: modelData.exists === false
                                ? Theme.currentTheme.colors.textSecondaryColor
                                : Theme.currentTheme.colors.textColor
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignVCenter
                            spacing: Math.round(2 * root.scaleFactor)

                            Text {
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                                font.pixelSize: Math.round(
                                    Theme.currentTheme.typography.bodyStrongSize
                                    * root.scaleFactor)
                                font.weight: 630   // Bold
                                color: Theme.currentTheme.colors.textColor
                                text: modelData.name || qsTr("磁盘")
                            }
                            Text {
                                Layout.fillWidth: true
                                elide: Text.ElideMiddle
                                font.pixelSize: Math.round(
                                    Theme.currentTheme.typography.captionSize
                                    * root.scaleFactor)
                                color: Theme.currentTheme.colors.textSecondaryColor
                                text: root.slotDetail(modelData)
                            }

                            // U 盘与磁盘都给出占用条；多分区容量由后端合并。
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: Math.round(4 * root.scaleFactor)
                                radius: Math.round(2 * root.scaleFactor)
                                visible: modelData.exists !== false
                                    && Number(modelData.percent || 0) > 0
                                color: Theme.currentTheme.colors.controlSecondaryColor

                                Rectangle {
                                    height: parent.height
                                    radius: parent.radius
                                    width: parent.width
                                        * Math.min(100, Math.max(0,
                                            Number(modelData.percent || 0))) / 100
                                    color: Theme.currentTheme.colors.primaryColor

                                    Behavior on width {
                                        NumberAnimation {
                                            duration: 260
                                            easing.type: Easing.OutCubic
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
