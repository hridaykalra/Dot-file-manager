import QtQuick
import QtQuick.Layouts

ColumnLayout {
    property string title
    property string summary
    spacing: 5
    Txt { text: title; size: 33; strong: true; Layout.fillWidth: true; elide: Text.ElideRight }
    Txt { visible: summary.length > 0; text: summary; size: 14; color: AppStyle.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
}
