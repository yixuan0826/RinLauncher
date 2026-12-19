import QtQuick 2.15
import Qt5Compat.GraphicalEffects

// 随包单色 SVG 图标的着色层。单独成文件，由 AppIcon 仅在确实需要时用 Loader
// 加载：否则每个 AppIcon 都会常驻一个 ColorOverlay（字体图标根本用不到），
// 而且首次加载 Qt5Compat 着色层就要多占几 MB。
ColorOverlay {
    id: overlay

    property color tint: "#ffffff"

    color: tint
}
