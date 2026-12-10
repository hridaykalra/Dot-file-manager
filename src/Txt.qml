import QtQuick

Text {
    property int size: 14
    property bool strong: false
    color: AppStyle.text
    font.family: AppStyle.sans
    font.pixelSize: size
    font.weight: strong ? Font.DemiBold : Font.Normal
    textFormat: Text.PlainText
}
