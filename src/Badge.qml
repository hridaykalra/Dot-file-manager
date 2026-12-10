import QtQuick

Rectangle {
    property string label
    property color ink: AppStyle.muted
    color: Qt.rgba(ink.r, ink.g, ink.b, 0.10)
    border.color: Qt.rgba(ink.r, ink.g, ink.b, 0.22)
    radius: 5
    implicitWidth: caption.implicitWidth + 14
    implicitHeight: 23
    Txt { id: caption; anchors.centerIn: parent; text: label; color: ink; size: 11; strong: true }
}
