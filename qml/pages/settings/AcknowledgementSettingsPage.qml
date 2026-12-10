import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../../components"

// 设置 → 鸣谢：随包附带的三方项目，以及它们许可证的本地入口。
// 许可证文件由 rin_launcher 放在 assets/licenses/ 下，openLicense 交给系统默认程序打开。
Item {
    id: pageRoot

    // (名称, 许可证, 介绍, 在本项目中的作用)
    readonly property var credits: [
        {
            "name": "MiSans",
            "license": qsTr("MiSans 字体许可"),
            "intro": qsTr("小米开源的中文字体，字重刻度按界面需要重新标定。"),
            "role": qsTr("随包内置 Medium 与 Bold 两个字重做界面字体，接管 RinUI 硬编码的 Microsoft YaHei。")
        },
        {
            "name": "RinUI",
            "license": "MIT",
            "intro": qsTr("Fluent Design 风格的 QML 控件库。"),
            "role": qsTr("本项目的窗口、导航、控件与主题都基于它。")
        },
        {
            "name": "Lawnicons",
            "license": qsTr("见文件"),
            "intro": qsTr("Linux 桌面的通用图标集。"),
            "role": qsTr("给槽位匹配不到系统图标的条目兜底。")
        }
    ]

    // 四个许可证入口。键必须与 rin_launcher/config_manager.py 的 LICENSE_FILES 一致：
    // QML 侧改名不会报错，只会静默打开失败。
    readonly property var licenses: [
        {"name": qsTr("Rin Launcher"), "license": "MIT", "key": "rinlauncher"},
        {"name": "RinUI", "license": "MIT", "key": "rinui"},
        {"name": "Lawnicons", "license": qsTr("见文件"), "key": "lawnicons"},
        {"name": "MiSans", "license": qsTr("MiSans 字体许可"), "key": "misans"}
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

                    delegate: Frame {
                        Layout.fillWidth: true
                        implicitHeight: creditColumn.implicitHeight + 24

                        ColumnLayout {
                            id: creditColumn
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 4

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8

                                Text {
                                    font.weight: 630
                                    color: Theme.currentTheme.colors.textColor
                                    text: modelData.name
                                }

                                Item { Layout.fillWidth: true }

                                Text {
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: modelData.license
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                typography: Typography.Caption
                                color: Theme.currentTheme.colors.textSecondaryColor
                                text: modelData.intro
                            }

                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                typography: Typography.Caption
                                color: Theme.currentTheme.colors.textSecondaryColor
                                text: qsTr("在本项目：%1").arg(modelData.role)
                            }
                        }
                    }
                }
            }

            SettingsGroup {
                iconKey: "ic_fluent_certificate_20_regular"
                title: qsTr("许可证")

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("Rin Launcher 以 MIT 许可证发布。下面这些项目直接或间接地撑起了它，"
                               + "点击用系统默认程序打开随包附带的许可证原文。")
                }

                Repeater {
                    model: pageRoot.licenses

                    delegate: FormRow {
                        label: modelData.name
                        description: modelData.license
                        Button {
                            text: qsTr("查看许可证")
                            icon.name: "ic_fluent_open_20_regular"
                            onClicked: ConfigManager.openLicense(modelData.key)
                        }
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
        }
    }
}
