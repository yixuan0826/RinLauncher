import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI
// 与 ConfirmDialog 相同：QtQuick.Window 放最后，确保 Window 是 Qt 的顶层窗口。
import QtQuick.Window 2.15

// 离线包安装确认：必须手动输入完整短语，才能点“确认”。
//
// 独立顶层窗口，理由同 ConfirmDialog：设置窗口里的页面可能被滚走、被导航
// 切换销毁，而这个弹窗要稳稳出现在屏幕正中并拿到键盘焦点。
// 校验只认「去掉首尾空白后精确相等」，不做包含匹配，防止误触或粘贴绕过。
Window {
    id: riskDialog
    objectName: "riskConfirmDialog"

    // 要用户输入的短语（由 updater.riskPhrase 提供，QML 侧不写死）。
    property string phrase: ""
    property var callback: null

    readonly property string typed: String(input.text || "").trim()
    readonly property bool matches: riskDialog.phrase.length > 0
                                        && riskDialog.typed === riskDialog.phrase

    readonly property int cardWidth: 480
    readonly property int cardHeight: Math.max(240, content.implicitHeight + 48)

    width: cardWidth
    height: cardHeight
    visible: false
    color: "transparent"
    title: qsTr("离线包安装确认")
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    transientParent: null

    function centerOnScreen() {
        var sw = Screen.desktopAvailableWidth > 0
            ? Screen.desktopAvailableWidth : Screen.width
        var sh = Screen.desktopAvailableHeight > 0
            ? Screen.desktopAvailableHeight : Screen.height
        x = Math.round(Screen.virtualX + (sw - width) / 2)
        y = Math.round(Screen.virtualY + (sh - height) / 2)
    }

    function open() {
        centerOnScreen()
        show()
        raise()
        requestActivate()
        input.forceActiveFocus()
    }

    function accept() {
        if (!matches) {
            return
        }
        hide()
        if (callback) {
            callback()
        }
    }

    function reject() {
        hide()
    }

    // text = 风险说明；confirmPhrase = 必须逐字输入的短语。
    function ask(text, confirmPhrase, action) {
        message.text = String(text || "")
        phrase = String(confirmPhrase || "")
        callback = action
        input.text = ""
        open()
    }

    Shortcut {
        sequences: ["Escape"]
        onActivated: riskDialog.reject()
    }

    Rectangle {
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundColor
        border.width: 1
        border.color: Theme.currentTheme.colors.windowBorderColor

        // 吃掉落在卡片上的点击，别穿透到底下的窗口。
        MouseArea {
            anchors.fill: parent
        }
    }

    ColumnLayout {
        id: content

        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: 24
        anchors.rightMargin: 24
        spacing: 12

        Text {
            Layout.fillWidth: true
            elide: Text.ElideRight
            color: Theme.currentTheme.colors.textColor
            font.pixelSize: Theme.currentTheme.typography.bodyStrongSize + 2
            font.weight: 630   // Bold
            text: qsTr("离线包安装确认")
        }

        Text {
            id: message
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Theme.currentTheme.colors.textColor
            font.pixelSize: Theme.currentTheme.typography.bodySize
            text: qsTr("安装本地 zip 会直接覆盖当前程序文件；安装失败时可能无法启动，"
                + "建议先备份数据目录。确认要继续时，请输入下面的短语：")
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Theme.currentTheme.colors.textSecondaryColor
            font.family: "Consolas"
            font.pixelSize: Theme.currentTheme.typography.bodySize
            text: riskDialog.phrase
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 40
            radius: Theme.currentTheme.appearance.smallRadius
            color: Theme.currentTheme.colors.cardColor
            border.width: 1
            border.color: riskDialog.matches
                ? Theme.currentTheme.colors.primaryColor
                : Theme.currentTheme.colors.cardBorderColor

            // TextInput 没有 placeholderText（那是 TextField 的属性），
            // 这里用独立 Text 占位，不引进 TextField —— 免得和 RinUI 的同名类型撞车。
            Text {
                objectName: "riskPhrasePlaceholder"
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                visible: input.text.length === 0
                color: Theme.currentTheme.colors.textSecondaryColor
                opacity: 0.65
                font.pixelSize: Theme.currentTheme.typography.bodySize
                text: qsTr("在这里逐字输入确认短语")
            }

            TextInput {
                id: input
                objectName: "riskPhraseInput"
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                verticalAlignment: TextInput.AlignVCenter
                selectByMouse: true
                clip: true
                color: Theme.currentTheme.colors.textColor
                font.pixelSize: Theme.currentTheme.typography.bodySize
                onAccepted: riskDialog.accept()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Item { Layout.fillWidth: true }
            Button {
                text: qsTr("取消")
                onClicked: riskDialog.reject()
            }
            Button {
                text: qsTr("确认")
                highlighted: true
                enabled: riskDialog.matches
                onClicked: riskDialog.accept()
            }
        }
    }
}
