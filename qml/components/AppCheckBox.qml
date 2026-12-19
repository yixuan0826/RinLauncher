import QtQuick 2.15
import RinUI

// 复选框：纯 QtQuick 自绘，替代 RinUI 0.5.0 的 CheckBox。
//
// 只发出信号、不自己改 checked：checked 交给调用方用绑定驱动（row.checked 或
// 配置模型），避免点击时把 QML 绑定写掉，之后数据变了勾选状态还停在旧值。
// 点一下：先发 clicked()（StartMenuDialog 用），再发 toggled(!checked)（通知页用）。
Item {
    id: root

    property string text: ""
    property bool checked: false
    signal clicked()
    signal toggled(bool value)

    implicitWidth: row.implicitWidth
    implicitHeight: 28
    opacity: enabled ? 1 : 0.45

    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        spacing: 8

        Rectangle {
            id: box
            anchors.verticalCenter: parent.verticalCenter
            width: 20
            height: 20
            radius: Theme.currentTheme.appearance.buttonRadius
            color: root.checked
                ? Theme.currentTheme.colors.primaryColor
                : mouse.containsMouse
                    ? Theme.currentTheme.colors.controlTertiaryColor
                    : Theme.currentTheme.colors.controlSecondaryColor
            border.width: Theme.currentTheme.appearance.borderWidth
            border.color: root.checked
                ? "transparent"
                : Theme.currentTheme.colors.controlBorderStrongColor

            AppIcon {
                anchors.centerIn: parent
                visible: root.checked
                iconKey: "ic_fluent_checkmark_20_filled"
                iconSize: 12
                tint: Theme.currentTheme.colors.textOnAccentColor
            }
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: root.text
            color: Theme.currentTheme.colors.textColor
            font.pixelSize: Theme.currentTheme.typography.bodySize
            font.family: Utils.fontFamily
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        enabled: root.enabled
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            root.clicked()
            root.toggled(!root.checked)
        }
    }
}
