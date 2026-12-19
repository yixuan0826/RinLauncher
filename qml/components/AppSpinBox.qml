import QtQuick 2.15
import RinUI

// 数值输入框：纯 QtQuick 自绘，替代 RinUI 0.5.0 的 SpinBox。
//
// RinUI 的 SpinBox 首次加载就要常驻约 58 MB（内部还有 OpacityMask 图层与
// ToolButton），设置页只用了三个却要付整份类型缓存。这里用 Rectangle +
// TextInput + 两个箭头按钮画出同样的外观，属性与 RinUI 版保持兼容：
// from / to / stepSize / value / editable / textFromValue / valueFromText /
// valueModified()。
Item {
    id: root

    property real value: 0
    property real from: 0
    property real to: 99
    property real stepSize: 1
    property bool editable: true
    property var textFromValue: function (v) { return String(v) }
    property var valueFromText: function (t) { return parseFloat(t) }
    signal valueModified()

    // 内部同步 text 时用它防止回写 value。
    property bool _syncing: false

    implicitWidth: 124
    implicitHeight: 32
    opacity: enabled ? 1 : 0.45

    function clamp(v) {
        return Math.max(from, Math.min(to, v))
    }

    function displayText() {
        return String(textFromValue(value))
    }

    function syncText() {
        if (!_syncing) {
            _syncing = true
            input.text = displayText()
            _syncing = false
        }
    }

    function applyValue(next, notify) {
        if (isNaN(next)) {
            return
        }
        next = clamp(next)
        var changed = next !== value
        value = next
        syncText()
        if (notify && changed) {
            valueModified()
        }
    }

    function commitInput() {
        var parsed = Number(valueFromText(input.text))
        if (isNaN(parsed)) {
            syncText()
            return
        }
        applyValue(parsed, true)
    }

    onValueChanged: syncText()
    onFromChanged: syncText()
    onToChanged: syncText()
    Component.onCompleted: syncText()

    Rectangle {
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.buttonRadius
        color: input.activeFocus
            ? Theme.currentTheme.colors.controlInputActiveColor
            : mouse.containsMouse
                ? Theme.currentTheme.colors.controlSecondaryColor
                : Theme.currentTheme.colors.controlColor
        border.width: Theme.currentTheme.appearance.borderWidth
        border.color: Theme.currentTheme.colors.controlBorderColor

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            width: parent.width
            height: input.activeFocus
                ? Theme.currentTheme.appearance.borderWidth * 2
                : Theme.currentTheme.appearance.borderWidth
            radius: height / 2
            color: input.activeFocus
                ? Theme.currentTheme.colors.primaryColor
                : Theme.currentTheme.colors.textControlBorderColor
        }
    }

    TextInput {
        id: input

        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 68
        verticalAlignment: TextInput.AlignVCenter
        clip: true
        selectByMouse: true
        readOnly: !root.editable
        color: root.enabled ? Theme.currentTheme.colors.textColor
            : Theme.currentTheme.colors.textSecondaryColor
        selectionColor: Theme.currentTheme.colors.primaryColor
        selectedTextColor: Theme.currentTheme.colors.textOnAccentColor
        font.pixelSize: Theme.currentTheme.typography.bodySize
        font.family: Utils.fontFamily
        onEditingFinished: root.commitInput()
        onActiveFocusChanged: {
            if (!activeFocus) {
                root.commitInput()
            }
        }
        Keys.onUpPressed: root.applyValue(root.value + root.stepSize, true)
        Keys.onDownPressed: root.applyValue(root.value - root.stepSize, true)
    }

    Row {
        anchors.right: parent.right
        anchors.rightMargin: 2
        anchors.verticalCenter: parent.verticalCenter
        spacing: 0

        Repeater {
            model: [
                { icon: "ic_fluent_chevron_up_20_regular", delta: 1 },
                { icon: "ic_fluent_chevron_down_20_regular", delta: -1 }
            ]

            delegate: Item {
                id: stepButton

                required property var modelData

                width: 32
                height: 28
                opacity: root.editable ? 1 : 0.4

                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 2
                    radius: Theme.currentTheme.appearance.smallRadius
                    color: stepMouse.containsMouse
                        ? Theme.currentTheme.colors.subtleSecondaryColor
                        : "transparent"
                }

                AppIcon {
                    anchors.centerIn: parent
                    iconKey: stepButton.modelData.icon
                    iconSize: 14
                    tint: Theme.currentTheme.colors.textSecondaryColor
                }

                MouseArea {
                    id: stepMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: root.editable
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.applyValue(
                        root.value + root.stepSize * stepButton.modelData.delta, true)
                }
            }
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        z: -1
    }
}
