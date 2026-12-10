import QtQuick 2.15
import RinUI

import ".."
import "../../components"

// 设置 → 通用。NavigationView 的一页：外框给标题，里面接分类页。
SettingsPageFrame {
    title: qsTr("通用")
    GeneralSettingsPage {
        anchors.fill: parent
        page: SettingsStore
    }
}
