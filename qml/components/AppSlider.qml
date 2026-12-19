import QtQuick 2.15
import RinUI

// 滑杆：纯 QtQuick 自绘，替代 RinUI 0.5.0 的 Slider。
//
// RinUI 的 Slider 首次加载常驻约 23 MB（构造时还会刷 TypeError），设置页只用到
// 两根。属性与 Qt Quick Controls 的 Slider 对齐：from / to / stepSize / value /
// moved()。
Item {
    id: root

    property real from: 0
    property real to: 1
    property real stepSize: 0
    property real value: 0
    property real handleSize: 16
    property real trackHeight: 4
    readonly property bool pressed: dragArea.pressed
    signal moved()

    readonly property real ratio: to > from
        ? Math.max(0, Math.min(1, (value - from) / (to - from))) : 0

    implicitWidth: 240
    implicitHeight: 32
    opacity: enabled ? 1 : 0.45

    function setFromPosition(px) {
        if (to <= from || !enabled) {
            return
        }
        var span = Math.max(1, width - handleSize)
        var ratio = Math.max(0, Math.min(1, (px - handleSize / 2) / span))
        var next = from + ratio * (to - from)
        if (stepSize > 0) {
            next = from + Math.round((next - from) / stepSize) * stepSize
        }
        next = Math.max(from, Math.min(to, next))
        if (next !== value) {
            value = next
            moved()
        }
    }

    Rectangle {
        id: track

        anchors.verticalCenter: parent.verticalCenter
        x: root.handleSize / 2
        width: Math.max(0, root.width - root.handleSize)
        height: root.trackHeight
        radius: root.trackHeight / 2
        color: Theme.currentTheme.colors.controlBorderStrongColor

        Rectangle {
            width: root.ratio * parent.width
            height: parent.height
            radius: parent.radius
            color: Theme.currentTheme.colors.primaryColor
        }
    }

    Rectangle {
        width: root.handleSize
        height: root.handleSize
        radius: width / 2
        x: root.ratio * Math.max(0, root.width - root.handleSize)
        anchors.verticalCenter: parent.verticalCenter
        color: Theme.currentTheme.colors.primaryColor
        border.width: 1
        border.color: Theme.currentTheme.colors.backgroundAcrylicColor
    }

    MouseArea {
        id: dragArea
        anchors.fill: parent
        hoverEnabled: true
        enabled: root.enabled
        cursorShape: Qt.PointingHandCursor
        onPressed: function (mouse) { root.setFromPosition(mouse.x) }
        onPositionChanged: function (mouse) {
            if (pressed) {
                root.setFromPosition(mouse.x)
            }
        }
    }
}
