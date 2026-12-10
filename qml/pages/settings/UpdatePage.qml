import QtQuick 2.15
import RinUI

import ".."
import "../../components"

SettingsPageFrame {
    title: qsTr("更新")
    UpdateSettingsPage {
        anchors.fill: parent
        page: SettingsStore
    }
}
