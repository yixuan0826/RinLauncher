import QtQuick 2.15
import RinUI

// 强调色色块按钮：只画色块与十六进制文本。
// 原来的 RinUI DropDownColorPicker 会把 ColorPicker + Flyout + Canvas + 多层
// OpacityMask 常驻在个性化页里（首次进入约 90 MB）；颜色选择器改成点击后按需
// 加载（见 dialogs/ColorPickerDialog.qml）。
Item {
    id: root

    property color color: "#0078d4"
    signal clicked()

    implicitWidth: 150
    implicitHeight: 32
    opacity: enabled ? 1 : 0.5

    Rectangle {
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.buttonRadius
        color: mouse.containsMouse
            ? Theme.currentTheme.colors.controlSecondaryColor
            : Theme.currentTheme.colors.controlColor
        border.width: Theme.currentTheme.appearance.borderWidth
        border.color: Theme.currentTheme.colors.controlBorderColor
    }

    Row {
        anchors.centerIn: parent
        spacing: 8

        Rectangle {
            objectName: "accentSwatch"
            width: 32
            height: 22
            radius: Theme.currentTheme.appearance.smallRadius
            color: root.color
            border.width: 1
            border.color: Theme.currentTheme.colors.dividerBorderColor
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: String(root.color).toUpperCase()
            color: Theme.currentTheme.colors.textColor
            font.pixelSize: 12
            font.family: Utils.fontFamily
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        enabled: root.enabled
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
