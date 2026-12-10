import QtQuick 2.15
import RinUI

import ".."
import "../../components"

// 关于页不依赖 SettingsStore（它没有 page 属性），只接标题与外框。
SettingsPageFrame {
    title: qsTr("关于与鸣谢")
    AboutSettingsPage {
        anchors.fill: parent
    }
}
