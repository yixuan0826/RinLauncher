import QtQuick 2.15
import RinUI

import ".."
import "../../components"

SettingsPageFrame {
    title: qsTr("存储")
    StorageSettingsPage {
        anchors.fill: parent
        page: SettingsStore
    }
}
