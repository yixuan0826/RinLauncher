import QtQuick 2.15
import RinUI

import ".."
import "../../components"

SettingsPageFrame {
    title: qsTr("窗口")
    WindowSettingsPage {
        anchors.fill: parent
        page: SettingsStore
    }
}
