import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

// 强调色选择弹窗。RinUI 的 ColorPicker 很重，由调用方用 Loader 在点击时再加载。
AppDialog {
    id: dialog
    objectName: "colorPickerDialog"

    property color initialColor: "#0078d4"
    // 回填初始颜色时不要把 colorChanged 当成用户编辑。
    property bool syncing: true

    signal colorEdited(color value)

    title: qsTr("选择强调色")
    preferredWidth: 520
    preferredHeight: 560
    closeOnScrim: false

    onAboutToShow: {
        syncing = true
        picker.color = initialColor
        syncing = false
    }

    function openWith(value) {
        initialColor = value
        open()
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 8

        ColorPicker {
            id: picker
            Layout.fillWidth: true
            Layout.fillHeight: true
            onColorChanged: {
                if (!dialog.syncing) {
                    dialog.colorEdited(color)
                }
            }
        }
    }

    footer: RowLayout {
        spacing: 8

        Item { Layout.fillWidth: true }

        Button {
            objectName: "colorPickerCancelButton"
            text: qsTr("先别……")
            onClicked: dialog.reject()
        }

        Button {
            text: qsTr("使用这个颜色")
            highlighted: true
            onClicked: dialog.accept()
        }
    }
}
