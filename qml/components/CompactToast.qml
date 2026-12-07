import QtQuick 2.15
import RinUI

// 小窗的简易 toast：常驻桌面的挂件没有 FloatLayer 那种容器，自绘一条更合适。
//
// 用法：``toast.show(qsTr("已复制"))``。重复调用会重置计时，不做队列 ——
// 小窗上同时多条提示本来就是噪音。
Rectangle {
    id: root

    property int displayMs: 2600
    // 界面缩放系数，由 CompactWindow 传入。
    property real scaleFactor: 1.0

    z: 900
    width: Math.min(textItem.implicitWidth + Math.round(24 * root.scaleFactor),
                    parent ? parent.width - Math.round(32 * root.scaleFactor) : 240)
    height: Math.round(32 * root.scaleFactor)
    radius: Math.round(
        Theme.currentTheme.appearance.windowRadius * root.scaleFactor)
    color: Theme.currentTheme.colors.primaryColor
    opacity: 0
    visible: opacity > 0

    function show(message) {
        textItem.text = message
        opacity = 1
        hideTimer.restart()
    }

    Behavior on opacity {
        NumberAnimation { duration: 160 }
    }

    Text {
        id: textItem
        anchors.centerIn: parent
        width: parent.width - Math.round(20 * root.scaleFactor)
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        color: "white"
        font.pixelSize: Math.round(
            Theme.currentTheme.typography.captionSize * root.scaleFactor)
        text: ""
    }

    Timer {
        id: hideTimer
        interval: root.displayMs
        onTriggered: root.opacity = 0
    }
}
