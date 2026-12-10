import QtQuick 2.15
import RinUI

import ".."
import "../../components"

SettingsPageFrame {
    title: qsTr("通知")
    NotificationSettingsPage {
        anchors.fill: parent
        page: SettingsStore
    }
}
