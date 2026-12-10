import QtQuick
import QtQuick.Controls

TextField {
    id: field
    color: AppStyle.text
    placeholderTextColor: AppStyle.faint
    selectionColor: AppStyle.focus
    selectedTextColor: AppStyle.accentInk
    font.family: AppStyle.sans
    font.pixelSize: 14
    leftPadding: 12
    rightPadding: 12
    implicitHeight: 39
    background: Rectangle {
        color: AppStyle.field
        border.color: field.activeFocus ? AppStyle.focus : AppStyle.border
        radius: 8
    }
}
