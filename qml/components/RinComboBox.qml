import QtQuick 2.15
import QtQuick 2.15 as Q
import QtQuick.Controls.Basic 2.15 as Basic
import RinUI

// Qt Quick Controls 的 Basic ComboBox：原生 activated 信号正常发出，也没有
// RinUI 0.5.0 ComboBox 里那套内嵌输入框 + 自绘 ContextMenu 的额外开销
// （实测一个 RinUI ComboBox 比 Basic 多占约 10 MB 的离屏纹理/内存，设置页
// 一屏二十多个 ComboBox 就是几百 MB）。外观照 RinUI 的配色、圆角与底部
// 指示条自绘。调用方照旧用 model / currentIndex / onActivated(index)。
Basic.ComboBox {
    id: root

    padding: 0
    hoverEnabled: true
    implicitWidth: Math.max(contentItem.contentWidth + 44, 60)
    implicitHeight: 32
    font.pixelSize: Theme.currentTheme.typography.bodySize
    font.family: Utils.fontFamily

    background: Rectangle {
        radius: Theme.currentTheme.appearance.buttonRadius
        color: root.hovered || root.popup.visible
            ? Theme.currentTheme.colors.controlSecondaryColor
            : Theme.currentTheme.colors.controlColor
        opacity: root.enabled ? 1 : 0.5
        border.width: Theme.currentTheme.appearance.borderWidth
        border.color: root.popup.visible
            ? Theme.currentTheme.colors.primaryColor
            : Theme.currentTheme.colors.controlBorderColor

        Behavior on color {
            ColorAnimation { duration: Utils.appearanceSpeed; easing.type: Easing.OutQuart }
        }
    }

    contentItem: Text {
        leftPadding: 12
        rightPadding: 32
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        text: root.displayText
        color: root.enabled
            ? Theme.currentTheme.colors.textColor
            : Theme.currentTheme.colors.textSecondaryColor
        font: root.font
    }

    indicator: AppIcon {
        x: root.width - width - 10
        y: (root.height - height) / 2
        iconKey: "ic_fluent_chevron_down_20_regular"
        iconSize: 14
        tint: Theme.currentTheme.colors.textSecondaryColor
        opacity: root.enabled ? 1 : 0.5
    }

    delegate: Basic.ItemDelegate {
        id: item

        width: parent ? parent.width : root.width
        implicitHeight: 34
        padding: 0
        hoverEnabled: true
        highlighted: root.highlightedIndex === index

        contentItem: Text {
            leftPadding: 12
            rightPadding: 12
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            text: modelData
            color: Theme.currentTheme.colors.textColor
            font: root.font
        }

        background: Rectangle {
            radius: Theme.currentTheme.appearance.smallRadius
            color: item.highlighted || item.hovered
                ? Theme.currentTheme.colors.subtleSecondaryColor
                : "transparent"
        }
    }

    popup: Basic.Popup {
        y: root.height + 4
        width: root.width
        height: Math.min(contentItem.implicitHeight + 8, 260)
        padding: 4

        background: Rectangle {
            radius: Theme.currentTheme.appearance.windowRadius
            color: Theme.currentTheme.colors.backgroundColor
            border.width: 1
            border.color: Theme.currentTheme.colors.windowBorderColor
        }

        contentItem: Q.ListView {
            clip: true
            model: root.delegateModel
            currentIndex: root.highlightedIndex
            implicitHeight: contentHeight
        }
    }
}
