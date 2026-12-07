import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../../components"

// 设置 → 窗口：启动台界面缩放与窗口贴角偏移。
// 偏移原本在「个性化」里，属于窗口几何而不是外观，1.2.8 起单独成页。
Item {
    id: pageRoot

    property var page

    Flickable {
        id: flick
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: content.implicitHeight + 48
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: content
            x: Math.max(24, (flick.width - width) / 2)
            width: Math.min(flick.width - 48, 860)
            spacing: 18

            SettingsGroup {
                title: qsTr("界面缩放")
                iconKey: "ic_fluent_resize_20_regular"

                FormRow {
                    label: qsTr("启动台缩放")
                    description: qsTr("整块界面一起缩放，含格子、字号、窗口尺寸与圆角（80% – 140%）")
                    SpinBox {
                        id: scaleBox
                        Layout.preferredWidth: 160
                        from: 80
                        to: 140
                        stepSize: 5
                        // 配置里存的是 1.0 这类系数，控件用百分数更好读。
                        textFromValue: function (value) { return value + "%" }
                        valueFromText: function (text) { return parseInt(text) }
                        onValueModified: {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("windowScale", value / 100.0)
                        }
                    }
                }
            }

            SettingsGroup {
                title: qsTr("窗口位置")
                iconKey: "ic_fluent_window_20_regular"

                FormRow {
                    label: qsTr("贴角")
                    description: qsTr("小窗停靠的桌面角落")
                    RinComboBox {
                        id: cornerCombo
                        Layout.preferredWidth: 180
                        model: [qsTr("右下"), qsTr("左下")]
                        onActivated: function (index) {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("windowCorner",
                                index === 1 ? "bottom-left" : "bottom-right")
                        }
                    }
                }

                FormRow {
                    label: qsTr("X 轴偏移")
                    description: qsTr("像素；正数向右")
                    SpinBox {
                        id: offsetXBox
                        Layout.preferredWidth: 160
                        from: -2000
                        to: 2000
                        stepSize: 1
                        onValueModified: {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("windowOffsetX", value)
                        }
                    }
                }

                FormRow {
                    label: qsTr("Y 轴偏移")
                    description: qsTr("像素；正数向下")
                    SpinBox {
                        id: offsetYBox
                        Layout.preferredWidth: 160
                        from: -2000
                        to: 2000
                        stepSize: 1
                        onValueModified: {
                            if (!pageRoot.page || pageRoot.page.syncing) return
                            pageRoot.page.apply("windowOffsetY", value)
                        }
                    }
                }
            }
        }
    }

    // 配置回读：由 SettingsPage.reloadSettings() 统一调用。
    function reload() {
        var model = (pageRoot.page && pageRoot.page.model) || ({})
        var scale = Number(model.windowScale || 1.0)
        if (!isFinite(scale)) scale = 1.0
        scaleBox.value = Math.round(Math.max(0.8, Math.min(1.4, scale)) * 100)
        cornerCombo.currentIndex = model.windowCorner === "bottom-left" ? 1 : 0
        offsetXBox.value = Number(model.windowOffsetX || 0)
        offsetYBox.value = Number(model.windowOffsetY || 0)
    }
}
