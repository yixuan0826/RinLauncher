import QtQuick 2.15
import RinUI

import ".."
import "../../components"

SettingsPageFrame {
    title: qsTr("个性化")
    PersonalizationSettingsPage {
        anchors.fill: parent
        page: SettingsStore
    }
}
