import QtQuick
import QtQuick.Controls

Flickable {
    id: pane
    property string snippet
    property var partner: null
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    contentWidth: Math.max(width, content.implicitWidth + 20)
    contentHeight: Math.max(height, Math.ceil(content.contentHeight) + 20)
    onContentYChanged: {
        if (partner && Math.abs(partner.contentY - contentY) > 0.5)
            partner.contentY = Math.min(contentY, Math.max(0, partner.contentHeight - partner.height))
    }
    ScrollBar.vertical: ScrollBar {}
    ScrollBar.horizontal: ScrollBar {}
    TextEdit {
        id: content
        x: 9; y: 9
        readOnly: true
        textFormat: TextEdit.RichText
        font.family: AppStyle.mono
        font.pixelSize: 12
        text: pane.snippet
        color: "#bbc6d8"
        selectByMouse: true
        wrapMode: TextEdit.NoWrap
    }
}
