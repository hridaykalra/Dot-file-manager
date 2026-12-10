import QtQuick
import QtQuick.Layouts

Panel {
    property string label
    property string value
    property string glyph
    property string detail
    implicitHeight: AppStyle.compact ? 88 : 102
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            Txt { text: label; size: 12; color: AppStyle.muted; Layout.fillWidth: true; elide: Text.ElideRight }
            Icon { name: glyph; ink: AppStyle.focus; Layout.preferredWidth: 17; Layout.preferredHeight: 17 }
        }
        Txt { text: value; size: 23; strong: true; Layout.fillWidth: true; elide: Text.ElideRight }
        Txt { text: detail; color: AppStyle.faint; size: 11; Layout.fillWidth: true; elide: Text.ElideRight }
    }
}
