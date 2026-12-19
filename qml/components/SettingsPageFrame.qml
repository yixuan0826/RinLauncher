import QtQuick 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../pages"

// NavigationView 里一页设置的外框：顶部标题 + 下面接分类页。
//
// 标题与分类页内部的 Flickable 用同一套宽度公式，否则标题会比卡片偏 8 px。
Item {
    id: frame

    property string title: ""
    default property alias pageContent: slot.data

    readonly property real contentWidth: Math.min(width - 48, 860)
    readonly property real contentX: Math.max(24, (width - contentWidth) / 2)

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: 76

            Text {
                x: frame.contentX
                width: frame.contentWidth
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 18
                typography: Typography.Title
                color: Theme.currentTheme.colors.textColor
                text: frame.title
            }
        }

        Item {
            id: slot
            Layout.fillWidth: true
            Layout.fillHeight: true

            // NavigationView 每次切页都会新建页面，分类页自己不会重读配置。
            // 子项落位后统一补一次 reload，否则控件停在构造时的默认值上
            //（例如缩放条会一直显示 from: 80）。
            onChildrenChanged: Qt.callLater(frame.reload)
        }
    }

    // 状态层重读配置后由窗口调这里，转给里面那一页。
    // 回填控件时把 syncing 置真：分类页里的 Switch/ComboBox 被赋默认值时会触发
    // onCheckedChanged/onActivated 之类的处理器，不挡住就会把旧值/默认值写回配置。
    function reload() {
        for (var i = 0; i < slot.children.length; ++i) {
            var child = slot.children[i]
            if (child && typeof child.reload === "function") {
                var wasSyncing = SettingsStore.syncing
                SettingsStore.syncing = true
                try {
                    child.reload()
                } finally {
                    SettingsStore.syncing = wasSyncing
                }
                return
            }
        }
    }
}
