import QtQuick
import QtQuick.Controls

ComboBox {
    id: box
    implicitHeight: 38
    font.family: AppStyle.sans
    font.pixelSize: 13
    leftPadding: 11
    rightPadding: 32
    indicator: Icon {
        name: "chevron"
        width: 14; height: 14; rotation: 90
        ink: box.hovered ? AppStyle.focus : AppStyle.muted
        x: box.width - width - 11; y: (box.height - height) / 2
    }
    contentItem: Txt {
        text: box.displayText
        size: 13
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    background: Rectangle {
        radius: 8
        color: box.hovered ? AppStyle.hover : AppStyle.raised
        border.color: box.activeFocus ? AppStyle.focus : AppStyle.border
    }
    delegate: ItemDelegate {
        id: option
        required property var modelData
        required property int index
        width: box.width
        highlighted: box.highlightedIndex === index
        contentItem: Txt {
            text: box.textRole ? option.modelData[box.textRole] || "" : String(option.modelData)
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle { color: option.highlighted ? AppStyle.hover : "transparent"; radius: 6 }
    }
    popup: Popup {
        y: box.height + 4
        width: box.width
        implicitHeight: Math.min(286, choices.contentHeight + 8)
        padding: 4
        background: Panel { color: AppStyle.raised }
        contentItem: ListView {
            id: choices
            clip: true
            model: box.popup.visible ? box.delegateModel : null
            currentIndex: box.highlightedIndex
            ScrollBar.vertical: ScrollBar {}
        }
    }
}
