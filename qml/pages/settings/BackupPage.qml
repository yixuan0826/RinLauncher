import QtQuick 2.15
import RinUI

import ".."
import "../../components"

SettingsPageFrame {
    title: qsTr("备份")
    BackupSettingsPage {
        anchors.fill: parent
        page: SettingsStore
    }
}
