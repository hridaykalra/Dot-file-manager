import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: view
    objectName: "backup-page"
    required property var host
    property var filtered: host.backups.filter(item => host.match([item.name, item.created, item.id].join(" "), host.query))
    property string selectedId: ""
    property var selected: host.backups.find(item => item.id === selectedId)

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: AppStyle.margin
        spacing: 17
        RowLayout {
            Layout.fillWidth: true
            Heading { Layout.fillWidth: true; title: qsTr("Backups"); summary: qsTr("The latest three automatic backups are kept. Create a manual backup to keep a recovery point longer.") }
            UiButton { primary: true; text: qsTr("Create backup"); glyph: "plus"; enabled: !backend.busy; onClicked: host.form("backup", qsTr("Create backup")) }
        }

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                id: history
                anchors.fill: parent; anchors.margins: 7
                clip: true
                spacing: 3
                model: view.filtered
                ScrollBar.vertical: ScrollBar {}
                delegate: Button {
                    id: backupRow
                    required property var modelData
                    width: ListView.view.width
                    height: AppStyle.compact ? 54 : 65
                    hoverEnabled: true
                    checkable: true
                    checked: view.selectedId === modelData.id
                    Accessible.name: modelData.name
                    onClicked: view.selectedId = modelData.id
                    Keys.onReturnPressed: if (!backend.busy) host.preview("restore", modelData.id)
                    background: Rectangle {
                        radius: 8
                        color: backupRow.checked || backupRow.hovered ? AppStyle.hover : "transparent"
                        border.color: backupRow.activeFocus ? AppStyle.focus : "transparent"
                    }
                    contentItem: RowLayout {
                        spacing: 12
                        Icon { name: "backup"; ink: AppStyle.focus }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Txt { Layout.fillWidth: true; text: backupRow.modelData.name; strong: true; elide: Text.ElideRight }
                            Txt {
                                text: host.humanDate(backupRow.modelData.created, true) + "  ·  " + qsTr("%1 entries").arg(backupRow.modelData.count)
                                size: 11; color: AppStyle.muted
                            }
                        }
                        Badge {
                            label: backupRow.modelData.legacy ? qsTr("Legacy") :
                                   backupRow.modelData.automatic ? qsTr("Automatic") : qsTr("Manual")
                        }
                        Icon { name: "chevron"; ink: AppStyle.faint }
                    }
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: { view.selectedId = backupRow.modelData.id; menu.popup() }
                    }
                }
                ColumnLayout {
                    visible: history.count === 0
                    anchors.centerIn: parent
                    spacing: 9
                    Icon { name: "backup"; ink: AppStyle.focus; Layout.alignment: Qt.AlignHCenter; Layout.preferredWidth: 33; Layout.preferredHeight: 33 }
                    Txt { text: host.query ? qsTr("No matching backups") : qsTr("No recovery points yet"); size: 19; strong: true; Layout.alignment: Qt.AlignHCenter }
                    Txt { visible: !host.query; text: qsTr("A backup is saved before each configuration write."); color: AppStyle.muted; size: 12; Layout.alignment: Qt.AlignHCenter }
                    UiButton {
                        visible: !host.query; text: qsTr("Create first backup"); glyph: "plus"; quiet: true
                        Layout.alignment: Qt.AlignHCenter; enabled: !backend.busy
                        onClicked: host.form("backup", qsTr("Create backup"))
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: !!view.selected
            Txt { Layout.fillWidth: true; text: view.selected?.name || ""; strong: true; elide: Text.ElideRight }
            UiButton { text: qsTr("Verify"); glyph: "shield"; enabled: !backend.busy; onClicked: backend.run("verify", {id: view.selectedId}) }
            UiButton { objectName: "restore-button"; text: qsTr("Review restore"); glyph: "diff"; primary: true; enabled: !backend.busy; onClicked: host.preview("restore", view.selectedId) }
            UiButton { glyph: "more"; hint: qsTr("Backup actions"); enabled: !backend.busy; onClicked: menu.popup() }
        }
    }
    Menu {
        id: menu
        MenuItem { text: qsTr("Review restore"); enabled: !!view.selected && !backend.busy; onTriggered: host.preview("restore", view.selectedId) }
        MenuItem { text: qsTr("Verify backup"); enabled: !!view.selected && !backend.busy; onTriggered: backend.run("verify", {id: view.selectedId}) }
        MenuItem {
            text: qsTr("Delete backup…")
            enabled: !!view.selected && !view.selected.legacy && !backend.busy
            onTriggered: host.confirm(qsTr("Delete backup?"), qsTr("Permanently remove %1 from backup history.").arg(view.selected.name),
                                      "deleteBackup", {id: view.selectedId}, qsTr("Delete backup"))
        }
    }
}
