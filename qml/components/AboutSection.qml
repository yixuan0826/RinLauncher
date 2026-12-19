import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../components"

// 「关于」分类的内容：版本卡、运行环境、构建信息、诊断信息。
// 鸣谢与许可证 1.2.10 起单独成一页（pages/settings/AcknowledgementSettingsPage.qml）。
ColumnLayout {
    id: aboutSection

    property var runtime: ({})

    readonly property string repoUrl: "https://github.com/yixuan0826/RinLauncher"

    Layout.fillWidth: true
    spacing: 16

    // ── 主卡片 ──
    // 高度跟着内容走：写死数字时，加上一行说明或多一行按钮就会被卡片底边裁掉。
    Frame {
        Layout.fillWidth: true
        Layout.preferredHeight: mainRow.implicitHeight + 40

        RowLayout {
            id: mainRow
            anchors.fill: parent
            anchors.margins: 20
            spacing: 20

            AppIcon {
                Layout.alignment: Qt.AlignVCenter
                iconKey: "url:" + Qt.resolvedUrl("../../assets/icon.png")
                iconSize: 64
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 6

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        font.weight: 630
                        font.pixelSize: Theme.currentTheme.typography.subtitleSize
                        color: Theme.currentTheme.colors.textColor
                        text: qsTr("Rin Launcher")
                    }
                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("v%1").arg(aboutSection.runtime.version || "-")
                    }
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: Theme.currentTheme.colors.textSecondaryColor
                    // 这里原来是一句「常驻桌面右下角的启动台小窗，配独立的启动台
                    // 编辑窗口与设置窗口」—— 用户已经打开关于页了，再把产品名
                    // 解释一遍属于自说自话。改成一句真正的说明。
                    text: qsTr("常驻桌面右下角，点一下就启动。")
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Button {
                        text: qsTr("项目仓库")
                        icon.name: "ic_fluent_open_20_regular"
                        onClicked: Qt.openUrlExternally(aboutSection.repoUrl)
                    }
                }
            }
        }
    }

    // ── 运行环境 ──
    SettingsGroup {
        iconKey: "ic_fluent_desktop_20_regular"
        title: qsTr("运行环境")

        FormRow {
            label: qsTr("程序版本")
            Text {
                color: Theme.currentTheme.colors.textColor
                text: aboutSection.runtime.version || "-"
            }
        }
        FormRow {
            label: qsTr("Python")
            Text {
                color: Theme.currentTheme.colors.textColor
                text: aboutSection.runtime.python || "-"
            }
        }
        FormRow {
            label: qsTr("Qt / PySide6")
            Text {
                color: Theme.currentTheme.colors.textColor
                text: qsTr("%1 / %2")
                    .arg(aboutSection.runtime.qt || "-")
                    .arg(aboutSection.runtime.pyside || "-")
            }
        }
        FormRow {
            label: qsTr("系统")
            Text {
                color: Theme.currentTheme.colors.textColor
                text: aboutSection.runtime.osVersion || "-"
            }
        }
        FormRow {
            label: qsTr("配置目录")
            Text {
                Layout.fillWidth: true
                wrapMode: Text.NoWrap
                elide: Text.ElideMiddle
                color: Theme.currentTheme.colors.textSecondaryColor
                text: aboutSection.runtime.configDir || "-"
            }
            ToolButton {
                icon.name: "ic_fluent_folder_open_20_regular"
                ToolTip.text: qsTr("打开")
                onClicked: ConfigManager.openConfigFolder()
            }
        }
    }

    // ── 构建信息 ──
    // 字段来自构建期写入的 install-manifest.json；源码模式整组隐藏。
    BuildInfoSection {
        Layout.fillWidth: true
        buildInfo: aboutSection.runtime.buildInfo || ({})
    }

    // ── 诊断信息 ──
    // 排查启动路径用的字段（Exe / 安装目录 / 自启动）默认收起：日常看关于页
    // 只需要版本和许可，展开才看路径，免得把整页撑长。
    SettingsGroup {
        iconKey: "ic_fluent_bug_20_regular"
        title: qsTr("诊断信息")

        Expander {
            objectName: "aboutDiagnostics"
            Layout.fillWidth: true
            // 内边距和行距跟 SettingsGroup 的卡片对齐，展开后不会挤成一坨。
            contentPadding: 12
            contentSpacing: 12
            text: qsTr("启动与路径详情")
            expanded: false

            FormRow {
                label: qsTr("构建通道")
                Text {
                    color: Theme.currentTheme.colors.textColor
                    text: aboutSection.runtime.branch || "Release"
                }
            }
            FormRow {
                label: qsTr("开发代号")
                Text {
                    color: Theme.currentTheme.colors.textColor
                    text: aboutSection.runtime.codename || "-"
                }
            }
            FormRow {
                label: qsTr("Windows Build")
                Text {
                    color: Theme.currentTheme.colors.textColor
                    text: aboutSection.runtime.windowsBuild || "-"
                }
            }
            FormRow {
                label: qsTr("Exe")
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.NoWrap
                    elide: Text.ElideMiddle
                    horizontalAlignment: Text.AlignRight
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: aboutSection.runtime.executable || "-"
                }
            }
            FormRow {
                label: qsTr("安装目录")
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.NoWrap
                    elide: Text.ElideMiddle
                    horizontalAlignment: Text.AlignRight
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: aboutSection.runtime.appDir || "-"
                }
            }
            FormRow {
                label: qsTr("自启动")
                Text {
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("%1（系统 %2）")
                        .arg(aboutSection.runtime.startupMode || "off")
                        .arg(aboutSection.runtime.startupState || "-")
                }
            }
            FormRow {
                label: qsTr("诊断文本")
                description: qsTr("版本、路径与启动方式，反馈问题时一起附上")
                Button {
                    text: qsTr("复制")
                    icon.name: "ic_fluent_copy_20_regular"
                    onClicked: ConfigManager.copyDiagnostics()
                }
            }
        }
    }

    Component.onCompleted: reload()

    function reload() {
        runtime = ConfigManager.getRuntimeInfo()
    }
}
