import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI

import "../components"

// 「构建信息」：构建期写进 install-manifest.json 的一组字段。
//
// 排版照 Inkeys 的「自动构建详情信息」：顶部两个可点击的链接卡片（本地构建时
// CI/CD 那张换成警示卡），下面一块左对齐单列、等宽、空行分组的纯文本。字段区
// 不套外层卡片，避免卡片套卡片。buildInfo 整个取不到时整组隐藏，不留空行。
ColumnLayout {
    id: section

    property var buildInfo: ({})

    readonly property bool hasBuildInfo: buildInfo !== null
        && buildInfo !== undefined
        && typeof buildInfo === "object"
        && Object.keys(buildInfo).length > 0

    readonly property bool hasCiRun: section.hasBuildInfo
        && String(buildInfo.ciRunUrl || "").length > 0

    // 「CI 构建」和「用户本地打包」要能一眼分开：CI 才有 run 链接，
    // 本地构建没有，但两者的构建字段都是真值。
    readonly property string buildType: String(buildInfo.buildType || "")
    readonly property bool isDevBuild: buildType === "dev"
    // 用户本地打的包没有 CI run 链接，也没有官方分发保证：顶部第一张卡要换成警示。
    readonly property bool isLocalBuild: buildType === "local"
    readonly property string buildTypeLabel: {
        switch (buildType) {
        case "ci":
            return qsTr("CI 构建")
        case "local":
            return qsTr("本地构建")
        case "dev":
            return qsTr("开发模式运行")
        }
        return section.field("buildType")
    }

    readonly property string repoUrl: "https://github.com/yixuan0826/RinLauncher"
    readonly property string releasesUrl:
        "https://github.com/yixuan0826/RinLauncher/releases/latest"
    // 警示卡配色：caution 令牌深浅主题各有一套（本地构建提示不能写死颜色）。
    readonly property color cautionColor: Theme.currentTheme.colors.systemCautionColor

    // 缺字段时给一个统一的占位符，不让整行变成 "标签: "。
    function field(key) {
        var value = section.hasBuildInfo ? section.buildInfo[key] : ""
        if (value === undefined || value === null) {
            return "—"
        }
        var text = String(value)
        return text.length > 0 ? text : "—"
    }

    // 空字符串元素就是分组用的空行。
    readonly property string buildText: [
        qsTr("构建来源: %1").arg(section.buildTypeLabel),
        qsTr("构建分支: %1").arg(section.field("branch")),
        qsTr("构建提交: %1").arg(section.field("commit")),
        qsTr("构建提交者: %1").arg(section.field("commitAuthor")),
        qsTr("构建时间: %1").arg(section.field("buildTime")),
        "",
        qsTr("构建系统: %1").arg(section.field("buildOs")),
        qsTr("构建环境: %1").arg(section.field("runner")),
        qsTr("程序版本: %1").arg(section.field("version")),
        qsTr("文件版本: %1").arg(section.field("fileVersion")),
        "",
        qsTr("Python: %1").arg(section.field("python")),
        qsTr("PySide6: %1").arg(section.field("pyside6")),
        qsTr("Nuitka: %1").arg(section.field("nuitka")),
        qsTr("UPX: %1").arg(section.field("upx"))
    ].join("\n")

    Layout.fillWidth: true
    spacing: 12
    // 源码直接跑（dev）没有构建可言，整组隐藏；本地打包虽然有 manifest，
    // 但没有 CI run 链接，照样显示字段，顶部那张卡换成「本地构建」警示。
    visible: section.hasBuildInfo && !section.isDevBuild

    ZoneHeader {
        Layout.fillWidth: true
        iconKey: "ic_fluent_code_20_regular"
        title: qsTr("构建信息")
    }

    // ── CI/CD：跑出这个包的那次 Actions ──
    Frame {
        id: ciCard
        Layout.fillWidth: true
        Layout.preferredHeight: 72
        hoverable: false
        visible: section.hasCiRun && !section.isLocalBuild
        color: ciMouse.containsMouse
            ? Theme.currentTheme.colors.controlSecondaryColor
            : Theme.currentTheme.colors.cardColor

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 16
            spacing: 12

            AppIcon {
                Layout.alignment: Qt.AlignVCenter
                iconKey: "ic_fluent_arrow_sync_20_regular"
                iconSize: 20
                tint: Theme.currentTheme.colors.textColor
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 2

                Text {
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("CI/CD")
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.NoWrap
                    elide: Text.ElideMiddle
                    typography: Typography.Caption
                    font.family: "Consolas"
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: section.buildInfo.ciRunUrl || ""
                }
            }

            AppIcon {
                Layout.alignment: Qt.AlignVCenter
                iconKey: "ic_fluent_chevron_right_20_regular"
                iconSize: 16
                tint: Theme.currentTheme.colors.textSecondaryColor
            }
        }

        MouseArea {
            id: ciMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: Qt.openUrlExternally(section.buildInfo.ciRunUrl)
        }
    }

    // ── 本地构建：不是官方分发的包，提醒去 Releases 拿官方构建 ──
    Frame {
        id: localCard
        Layout.fillWidth: true
        Layout.preferredHeight: 72
        hoverable: false
        visible: section.isLocalBuild
        // 低 alpha 的 caution 底 + 同色描边：深浅主题下都读得出来是警示，
        // 又不会像整块纯色那样刺眼。
        color: Qt.rgba(section.cautionColor.r, section.cautionColor.g,
                       section.cautionColor.b,
                       localMouse.containsMouse ? 0.18 : 0.10)
        border.width: 1
        border.color: section.cautionColor

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 16
            spacing: 12

            AppIcon {
                Layout.alignment: Qt.AlignVCenter
                iconKey: "ic_fluent_warning_20_regular"
                iconSize: 20
                tint: section.cautionColor
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 2

                Text {
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("本地构建")
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("非官方分发版本，请到 GitHub Releases 下载官方构建以确保使用安全")
                }
            }

            AppIcon {
                Layout.alignment: Qt.AlignVCenter
                iconKey: "ic_fluent_chevron_right_20_regular"
                iconSize: 16
                tint: Theme.currentTheme.colors.textSecondaryColor
            }
        }

        MouseArea {
            id: localMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: Qt.openUrlExternally(section.releasesUrl)
        }
    }

    // ── 构建仓库 ──
    Frame {
        id: repoCard
        Layout.fillWidth: true
        Layout.preferredHeight: 72
        hoverable: false
        color: repoMouse.containsMouse
            ? Theme.currentTheme.colors.controlSecondaryColor
            : Theme.currentTheme.colors.cardColor

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 16
            spacing: 12

            AppIcon {
                Layout.alignment: Qt.AlignVCenter
                iconKey: "ic_fluent_code_20_regular"
                iconSize: 20
                tint: Theme.currentTheme.colors.textColor
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 2

                Text {
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("构建仓库")
                }

                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.NoWrap
                    elide: Text.ElideMiddle
                    typography: Typography.Caption
                    font.family: "Consolas"
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: section.repoUrl
                }
            }

            AppIcon {
                Layout.alignment: Qt.AlignVCenter
                iconKey: "ic_fluent_chevron_right_20_regular"
                iconSize: 16
                tint: Theme.currentTheme.colors.textSecondaryColor
            }
        }

        MouseArea {
            id: repoMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: Qt.openUrlExternally(section.repoUrl)
        }
    }

    // ── 字段区：左对齐单列，等宽，空行分组 ──
    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 4
        textFormat: Text.PlainText
        wrapMode: Text.NoWrap
        typography: Typography.Caption
        font.family: "Consolas"
        // Caption 自己的行高偏紧，这里放宽到 1.55 倍，长块读起来不挤。
        // 没设 lineHeightMode 时默认按倍数算（19 倍行距），会把关于页撑到几千像素。
        lineHeightMode: Text.FixedHeight
        lineHeight: Math.round(Theme.currentTheme.typography.captionSize * 1.55)
        color: Theme.currentTheme.colors.textSecondaryColor
        text: section.buildText
    }
}
