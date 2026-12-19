import QtQuick 2.15
import RinUI

// 进度条：纯 QtQuick 自绘，替代 RinUI 0.5.0 的 ProgressBar（首次加载约 28 MB）。
Item {
    id: root

    property real from: 0
    property real to: 1
    property real value: 0

    readonly property real ratio: to > from
        ? Math.max(0, Math.min(1, (value - from) / (to - from))) : 0

    implicitHeight: 4
    implicitWidth: 200

    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        height: 4
        radius: 2
        color: Theme.currentTheme.colors.controlBorderStrongColor
    }

    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: root.ratio * root.width
        height: 4
        radius: 2
        color: Theme.currentTheme.colors.primaryColor

        Behavior on width {
            NumberAnimation { duration: Utils.animationSpeed; easing.type: Easing.OutCubic }
        }
    }
}
