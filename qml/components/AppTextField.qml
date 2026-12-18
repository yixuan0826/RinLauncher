import QtQuick 2.15
import QtQuick.Controls.Basic 2.15 as Basic
import RinUI

// 输入框：Qt Quick Controls 的 Basic TextField，按 RinUI 的配色、圆角与底部
// 指示条自绘背景。
//
// 为什么不用 RinUI 0.5.0 的 TextField：它每个实例都内嵌一个 TextInputMenu
// （ContextMenu + 阴影图层），实测 10 个输入框要多占约 80 MB 内存/离屏纹理；
// 设置页一屏就有十来个输入框。这里不带右键菜单，一个输入框只占约 0.2 MB。
Basic.TextField {
    id: root

    // 聚焦且有内容时显示清空按钮（与 RinUI 原版一致）。
    property bool clearEnabled: true

    selectByMouse: true
    width: 160

    font.pixelSize: Theme.currentTheme.typography.bodySize
    font.family: Utils.fontFamily

    selectionColor: Theme.currentTheme.colors.primaryColor
    color: Theme.currentTheme.colors.textColor
    placeholderTextColor: Theme.currentTheme.colors.textSecondaryColor

    leftPadding: 12
    rightPadding: (clearEnabled && clearButton.visible ? 28 : 12)
    topPadding: 4
    bottomPadding: 7

    background: Rectangle {
        radius: Theme.currentTheme.appearance.buttonRadius
        color: root.activeFocus
            ? Theme.currentTheme.colors.controlInputActiveColor
            : root.hovered
                ? Theme.currentTheme.colors.controlSecondaryColor
                : Theme.currentTheme.colors.controlColor
        border.width: Theme.currentTheme.appearance.borderWidth
        border.color: Theme.currentTheme.colors.controlBorderColor

        Behavior on color {
            ColorAnimation { duration: Utils.animationSpeed; easing.type: Easing.OutQuint }
        }

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            width: parent.width
            height: root.activeFocus
                ? Theme.currentTheme.appearance.borderWidth * 2
                : Theme.currentTheme.appearance.borderWidth
            radius: height / 2
            color: root.activeFocus
                ? Theme.currentTheme.colors.primaryColor
                : Theme.currentTheme.colors.textControlBorderColor
        }
    }

    Item {
        id: clearButton

        visible: root.clearEnabled && root.text.length > 0 && root.activeFocus
                 && root.width >= 80
        anchors.right: parent.right
        anchors.rightMargin: 6
        anchors.verticalCenter: parent.verticalCenter
        width: 22
        height: 22

        Rectangle {
            anchors.fill: parent
            radius: Theme.currentTheme.appearance.smallRadius
            color: clearMouse.containsMouse
                ? Theme.currentTheme.colors.subtleSecondaryColor
                : "transparent"
        }

        AppIcon {
            anchors.centerIn: parent
            iconKey: "ic_fluent_dismiss_20_regular"
            iconSize: 14
            tint: Theme.currentTheme.colors.textSecondaryColor
        }

        MouseArea {
            id: clearMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.text = ""
        }
    }
}
