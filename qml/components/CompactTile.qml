import QtQuick 2.15
import QtQuick.Controls 2.15
import RinUI

// 小窗里的一格：图标在上、单行标题在下。
Item {
    id: tile

    property var slot: null
    // 界面缩放系数，由 CompactRow 传入。
    property real scaleFactor: 1.0

    signal activated(var slot)
    // 右键菜单：坐标是全局屏幕坐标（mapToGlobal），菜单窗口直接使用。
    signal contextMenuRequested(var slot, real x, real y)

    readonly property bool empty: !slot
    // 引用了被停用的条目时，Python 那边就不会把这一格解析出来，所以这里只兜底。
    readonly property bool disabled: slot ? slot.enabled === false : false
    // 格子只有 50~76px，字号得再收一点，否则「启动台设置」这种五字标题
    // 会折成 4+1 两行，第二行孤零零一个字很难看。
    readonly property int labelSize: Math.round(
        Theme.currentTheme.typography.captionSize * tile.scaleFactor)
    // 标题最多两行。行高用 RinUI 的 Caption 行高（16px），别自己估。
    readonly property int labelLineHeight: Math.round(
        Theme.currentTheme.typography.captionLineHeight * tile.scaleFactor)
    readonly property int labelBlock: labelLineHeight * 2
    // 图标给两行标题让位：剩下的空间里取大（但不超过原来的比例），至少 14。
    readonly property real iconSize: Math.max(
        Math.round(14 * tile.scaleFactor),
        Math.min(Math.round(width * 0.36),
                 height - labelBlock - Math.round(13 * tile.scaleFactor)))

    width: 76
    height: width
    opacity: empty ? 0.3 : disabled ? 0.45 : 1

    // 按下去时整格缩一点，「按到了」有个即时反馈；时长跟着动画总开关走。
    scale: pointer.pressed && !tile.empty ? 0.93 : 1
    Behavior on scale {
        NumberAnimation { duration: Utils.animationSpeedFaster; easing.type: Easing.OutCubic }
    }

    Rectangle {
        anchors.fill: parent
        radius: Math.round(
            Theme.currentTheme.appearance.windowRadius * tile.scaleFactor)
        // Fluent 2：悬停用 subtle fill secondary，按下再暗一档。
        color: pointer.pressed
            ? Theme.currentTheme.colors.subtleTertiaryColor
            : (pointer.hovered
               ? Theme.currentTheme.colors.subtleSecondaryColor : "transparent")
        border.width: pointer.hovered || tile.empty ? 1 : 0
        border.color: tile.empty
            ? Theme.currentTheme.colors.cardBorderColor
            : Theme.currentTheme.colors.primaryColor

        Behavior on color {
            ColorAnimation { duration: Utils.animationSpeedFaster; easing.type: Easing.OutCubic }
        }
    }

    Column {
        anchors.centerIn: parent
        width: parent.width - Math.round(6 * tile.scaleFactor)
        spacing: Math.round(5 * tile.scaleFactor)

        AppIcon {
            anchors.horizontalCenter: parent.horizontalCenter
            iconKey: tile.slot ? tile.slot.icon : ""
            iconSize: tile.iconSize
            placeholder: "ic_fluent_add_20_regular"
            // 悬停时图标轻微放大：格子平时是透明底，光靠背景变色在云母上不够明显。
            scale: pointer.hovered && !tile.empty ? 1.08 : 1

            Behavior on scale {
                NumberAnimation {
                    duration: Utils.animationSpeedFaster
                    easing.type: Easing.OutCubic
                }
            }
            tint: tile.empty || tile.disabled
                ? Theme.currentTheme.colors.textSecondaryColor
                : Theme.currentTheme.colors.textColor
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            // 每格只有 50~76px，标题四五个字就装不下，允许折成两行，
            // 免得变成「打开配置…」这种读不出意思的省略号。长单词 / 网址
            // 没有空格可断，用 WrapAtWordBoundaryOrAnywhere 兜住。
            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
            maximumLineCount: 2
            elide: Text.ElideRight
            lineHeightMode: Text.FixedHeight
            lineHeight: tile.labelLineHeight
            font.pixelSize: tile.labelSize
            color: Theme.currentTheme.colors.textColor
            text: tile.slot ? tile.slot.name : ""
        }
    }

    // 提权条目给个小盾牌角标，和完整窗口里的语义对齐。
    AppIcon {
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Math.round(2 * tile.scaleFactor)
        visible: !!tile.slot && tile.slot.admin === true
        iconKey: "ic_fluent_shield_20_regular"
        iconSize: Math.round(11 * tile.scaleFactor)
        tint: Theme.currentTheme.colors.textSecondaryColor
    }

    MouseArea {
        id: pointer
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton

        onClicked: function (mouse) {
            if (tile.empty) {
                return
            }
            if (mouse.button === Qt.RightButton) {
                var global = mapToGlobal(mouse.x, mouse.y)
                tile.contextMenuRequested(tile.slot, global.x, global.y)
            } else if (mouse.button === Qt.LeftButton) {
                tile.activated(tile.slot)
            }
        }
    }
}
