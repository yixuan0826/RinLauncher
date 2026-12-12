import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../../components"

// 设置 → 鸣谢：随包附带的三方项目，以及它们许可证的本地入口。
// 许可证文件由 rin_launcher 放在 assets/licenses/ 下，openLicense 交给系统默认程序打开。
Item {
    id: pageRoot

    // (名称, 一句介绍, 官网, 许可证键)。键必须与 rin_launcher/config_manager.py
    // 的 LICENSE_FILES 一致：QML 侧改名不会报错，只会静默打开失败。
    readonly property var credits: [
        {
            "name": "MiSans",
            "intro": qsTr("小米开源的中文字体，字重刻度按界面需要重新标定。"),
            "url": "https://hyperos.mi.com/font/",
            "key": "misans"
        },
        {
            "name": "RinUI",
            "intro": qsTr("Fluent Design 风格的 QML 控件库。"),
            "url": "https://ui.rinlit.cn",
            "key": "rinui"
        },
        {
            "name": "Lawnicons",
            "intro": qsTr("Linux 桌面的通用图标集。"),
            "url": "https://github.com/LawnchairLauncher/lawnicons",
            "key": "lawnicons"
        }
    ]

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
                iconKey: "ic_fluent_heart_20_regular"
                title: qsTr("随包附带")

                Repeater {
                    model: pageRoot.credits

                    // 高度跟着内容走：写死 56 时，长一点的介绍会把卡片底边顶穿。
                    // 左边名称 + 一句介绍，右边官网与许可证两个按钮。
                    delegate: Frame {
                        Layout.fillWidth: true
                        padding: 0
                        implicitHeight: Math.max(56, creditRow.implicitHeight + 24)

                        RowLayout {
                            id: creditRow
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            anchors.topMargin: 12
                            anchors.bottomMargin: 12
                            spacing: 10

                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 80
                                Layout.alignment: Qt.AlignVCenter
                                spacing: 2

                                Text {
                                    Layout.fillWidth: true
                                    font.weight: 630
                                    color: Theme.currentTheme.colors.textColor
                                    text: modelData.name
                                }

                                Text {
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: modelData.intro
                                }
                            }

                            Button {
                                Layout.alignment: Qt.AlignVCenter
                                text: qsTr("官网")
                                icon.name: "ic_fluent_open_20_regular"
                                onClicked: Qt.openUrlExternally(modelData.url)
                            }

                            Button {
                                Layout.alignment: Qt.AlignVCenter
                                text: qsTr("许可证")
                                icon.name: "ic_fluent_document_20_regular"
                                onClicked: ConfigManager.openLicense(modelData.key)
                            }
                        }
                    }
                }
            }

            SettingsGroup {
                iconKey: "ic_fluent_certificate_20_regular"
                title: qsTr("本项目许可证")

                FormRow {
                    label: "Rin Launcher"
                    description: "MIT"
                    Button {
                        text: qsTr("查看许可证")
                        icon.name: "ic_fluent_document_20_regular"
                        onClicked: ConfigManager.openLicense("rinlauncher")
                    }
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("其他依赖：pycaw、comtypes、pywinrt（MIT）、PyYAML（MIT）、"
                               + "pypinyin（MIT）、darkdetect（MIT）、pynput（LGPL-3.0）、"
                               + "watchdog（Apache-2.0）、pywin32（PSF-2.0）。Lawnicons 的图标为适配 Qt "
                               + "做过修改（补 viewBox），已按 Apache-2.0 §4(b) 在 "
                               + "assets/icons/lawnicons/NOTICE 中标注。")
                }
            }

            // 页底三行：三行独立的 Text（不是一整块），左对齐。
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("在此一并感谢为本项目提供灵感、技术和资金支持的朋友！")
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("RinLauncher，由 yixuan0826 和 DeepSeek 用❤️编写")
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("如果您觉得本项目用着还不错，还望 GitHub 上点亮 Star，谢谢！")
                }
            }
        }
    }
}
