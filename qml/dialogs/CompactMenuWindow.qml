import QtQuick 2.15
import QtQuick.Controls 2.15
import RinUI
import QtQuick.Window 2.15

import "../components"

// 小窗专用菜单：独立置顶窗口，定位与尺寸完全自己算。
//
// 为什么不用 QQC2 的 Menu（哪怕 popupType: Window）：启动台是置底、不抢焦点的
// 桌面挂件，Menu 在它上面 open 之后会被 Qt 立刻关掉，x/y 也会被重置成 0 ——
// 表现就是菜单闪一下就没了、或者整块跑到屏幕外。
//
// items 每项：{ icon, text, action, enabled, danger, separator }
Window {
    id: menuWindow

    objectName: "compactMenuWindow"

    property var items: []
    property rect screenArea: Qt.rect(0, 0, 0, 0)
    // 界面缩放系数，由 CompactWindow 传入；菜单是独立窗口，拿不到父级属性。
    property real scaleFactor: 1.0

    readonly property int pad: Math.round(4 * menuWindow.scaleFactor)
    readonly property int itemHeight: Math.round(34 * menuWindow.scaleFactor)
    readonly property int separatorHeight: Math.round(9 * menuWindow.scaleFactor)
    readonly property int menuWidth: Math.round(208 * menuWindow.scaleFactor)
    // 独立顶层窗口没有 RinUI 的窗口材质兜底。主题切换 / 首帧未就绪时，
    // Theme 里可能取到 null 或无效颜色，窗口会整块透明、只剩文字浮在桌面上。
    // 这里统一兜底成不透明底色，并校验主题色本身确实不透明。
    readonly property color surfaceColor: {
        try {
            var theme = Theme.currentTheme
            if (theme && theme.colors && theme.colors.backgroundColor) {
                var value = theme.colors.backgroundColor
                if (value.a !== undefined && value.a >= 0.99) {
                    return value
                }
            }
        } catch (error) {
            // 主题对象尚未创建 / 已销毁，走下面的固定色。
        }
        return "#202020"
    }
    readonly property color borderColor: {
        try {
            var theme = Theme.currentTheme
            if (theme && theme.colors && theme.colors.windowBorderColor) {
                return theme.colors.windowBorderColor
            }
        } catch (error) {
            // 同上。
        }
        return "#4a4a4a"
    }
    readonly property int surfaceRadius: {
        try {
            var theme = Theme.currentTheme
            if (theme && theme.appearance
                    && theme.appearance.windowRadius !== undefined) {
                return Math.round(theme.appearance.windowRadius
                                  * menuWindow.scaleFactor)
            }
        } catch (error) {
            // 同上。
        }
        return Math.round(8 * menuWindow.scaleFactor)
    }

    width: menuWidth
    // 高度直接按数据算：依赖 Column.implicitHeight 的话，items 赋值的那一帧
    // 布局还没算完，height 还是旧值，夹紧计算会直接把菜单压到屏幕外。
    height: measure(items)
    visible: false
    // 不透明窗口底色：即使 QML 背景矩形因为主题切换丢了一帧，窗口也不会
    // 变成整块透明。圆角由 Win10 的窗口 region / Win11 的 DWM 负责裁。
    color: surfaceColor
    // 用 Tool 而不是 Popup：Popup 类型的窗口一旦失去 active 就会自动关闭，
    // 而托盘右键时前台窗口是别人的，requestActivate() 不一定成功 —— 表现就是
    // 菜单闪一下立刻消失。Tool 是普通顶层窗口，关闭时机完全由下面控制。
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint

    // show() 那一帧 active 还是 false，立刻按「失焦」处理会把自己关掉。
    // 弹出后 150 ms 内不理会失焦；这段窗口期之后才认为「点别处了」。
    property bool closeOnBlur: false

    function measure(list) {
        var total = menuWindow.pad * 2
        var count = list ? list.length : 0
        for (var i = 0; i < count; ++i) {
            total += list[i].separator ? separatorHeight : itemHeight
        }
        return total
    }

    // 屏幕坐标；优先放在锚点上方，放不下翻到下方，再按可用区域夹紧。
    function openAt(screenX, screenY, list, area) {
        if (visible) {
            closeMenu()
            return
        }
        closeMenu()
        items = list
        screenArea = area
        var pad = menuWindow.pad
        var minX = area.x + pad
        var minY = area.y + pad
        var maxX = area.x + area.width - width - pad
        var maxY = area.y + area.height - height - pad
        var xPos = screenX - width
        var yPos = screenY - height - pad
        if (yPos < minY) {
            yPos = screenY + pad
        }
        x = Math.min(Math.max(xPos, minX), Math.max(minX, maxX))
        y = Math.min(Math.max(yPos, minY), Math.max(minY, maxY))
        present()
    }

    // 右键菜单：贴着鼠标出现，空间不够时向左 / 向上翻，不允许跑到屏幕外。
    function openAtCursor(screenX, screenY, list, area) {
        // 再按一次右键就收起，不用跑到别处点一下才能关。
        if (visible) {
            closeMenu()
            return
        }
        closeMenu()
        items = list
        screenArea = area
        var pad = menuWindow.pad
        var minX = area.x + pad
        var minY = area.y + pad
        var maxX = area.x + area.width - width - pad
        var maxY = area.y + area.height - height - pad
        var xPos = screenX + 2
        var yPos = screenY + 2
        if (xPos > maxX) {
            xPos = screenX - width - 2
        }
        if (yPos > maxY) {
            yPos = screenY - height - 2
        }
        x = Math.min(Math.max(xPos, minX), Math.max(minX, maxX))
        y = Math.min(Math.max(yPos, minY), Math.max(minY, maxY))
        present()
    }

    function present() {
        show()
        requestActivate()
        raise()
        closeOnBlur = false
        blurGuard.restart()
    }

    function closeMenu() {
        blurGuard.stop()
        closeOnBlur = false
        visible = false
        // 菜单项里存着捕获 slot 的 JS 闭包；关掉后清空，避免长期持有配置对象。
        items = []
    }

    function activate(index) {
        var item = items[index]
        closeMenu()
        if (item && item.action) {
            item.action()
        }
    }

    Timer {
        id: blurGuard
        interval: 150
        repeat: false
        onTriggered: menuWindow.closeOnBlur = true
    }

    // 窗口失焦（点别处）就收起；弹出瞬间的失焦由 blurGuard 挡掉。
    onActiveChanged: {
        if (!active && closeOnBlur) {
            closeMenu()
        }
    }

    Shortcut {
        sequences: ["Escape"]
        onActivated: menuWindow.closeMenu()
    }

    Rectangle {
        anchors.fill: parent
        radius: menuWindow.surfaceRadius
        color: menuWindow.surfaceColor
        border.width: 1
        border.color: menuWindow.borderColor
    }

    Column {
        id: contentColumn

        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: menuWindow.pad
        spacing: 0

        Repeater {
            model: menuWindow.items

            delegate: Item {
                id: rowItem

                required property int index
                required property var modelData

                readonly property int iconPx: Math.round(
                    16 * menuWindow.scaleFactor)

                width: contentColumn.width
                height: modelData.separator
                    ? menuWindow.separatorHeight : menuWindow.itemHeight

                Rectangle {
                    visible: !rowItem.modelData.separator
                    anchors.fill: parent
                    radius: Math.round(4 * menuWindow.scaleFactor)
                    color: rowMouse.containsMouse
                        ? Theme.currentTheme.colors.subtleSecondaryColor
                        : "transparent"
                }

                Rectangle {
                    visible: rowItem.modelData.separator === true
                    x: Math.round(8 * menuWindow.scaleFactor)
                    width: parent.width - Math.round(16 * menuWindow.scaleFactor)
                    height: 1
                    anchors.verticalCenter: parent.verticalCenter
                    color: Theme.currentTheme.colors.dividerBorderColor
                }

                Row {
                    visible: !rowItem.modelData.separator
                    anchors.left: parent.left
                    anchors.leftMargin: Math.round(10 * menuWindow.scaleFactor)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Math.round(10 * menuWindow.scaleFactor)

                    AppIcon {
                        width: rowItem.iconPx
                        height: rowItem.iconPx
                        iconKey: rowItem.modelData.icon || ""
                        iconSize: rowItem.iconPx
                        tint: rowItem.modelData.enabled === false
                            ? Theme.currentTheme.colors.textSecondaryColor
                            : (rowItem.modelData.danger
                               ? Theme.currentTheme.colors.systemCriticalColor
                               : Theme.currentTheme.colors.textColor)
                    }

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: Math.round(
                            Theme.currentTheme.typography.bodySize
                            * menuWindow.scaleFactor)
                        color: rowItem.modelData.enabled === false
                            ? Theme.currentTheme.colors.textSecondaryColor
                            : (rowItem.modelData.danger
                               ? Theme.currentTheme.colors.systemCriticalColor
                               : Theme.currentTheme.colors.textColor)
                        text: rowItem.modelData.text || ""
                    }
                }

                MouseArea {
                    id: rowMouse

                    anchors.fill: parent
                    hoverEnabled: !rowItem.modelData.separator
                    enabled: !rowItem.modelData.separator
                        && rowItem.modelData.enabled !== false
                    cursorShape: Qt.PointingHandCursor
                    onClicked: menuWindow.activate(rowItem.index)
                }
            }
        }
    }
}
