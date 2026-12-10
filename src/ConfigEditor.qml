import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: editor
    objectName: "config-editor"
    required property var host
    property var document: ({})
    property string originalText
    readonly property bool dirty: contents.text !== originalText
    anchors.centerIn: parent
    width: Math.min(host.width - 36, 1040)
    height: Math.min(host.height - 42, 700)
    modal: true
    padding: 16
    closePolicy: Popup.NoAutoClose
    background: Panel { border.color: AppStyle.border }

    function showFile(file) {
        document = file
        originalText = file.text
        contents.text = file.text
        open()
    }
    function save() {
        if (dirty && !backend.busy)
            backend.run("save-file", {id: document.id, path: document.path, token: document.token, text: contents.text})
    }
    function requestClose(closeWindow) {
        if (backend.busy)
            return
        if (dirty) {
            host.confirm(qsTr("Discard changes?"), qsTr("Your edits to %1 will be lost.").arg(document.path.split("/").pop()),
                         "discard-config", {closeWindow: closeWindow}, qsTr("Discard changes"))
        } else {
            close()
        }
    }
    function discard(closeWindow) {
        contents.text = originalText
        close()
        if (closeWindow)
            host.close()
    }
    function saved() {
        originalText = contents.text
        close()
    }

    onOpened: contents.forceActiveFocus()
    Shortcut {
        sequences: [StandardKey.Save]
        enabled: editor.opened && !host.confirmOpen && !host.errorOpen && !backend.busy
        onActivated: editor.save()
    }
    Shortcut {
        sequence: "Escape"
        enabled: editor.opened && !host.confirmOpen && !host.errorOpen
        onActivated: editor.requestClose(false)
    }

    header: ColumnLayout {
        spacing: 5
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 16
            Layout.leftMargin: 16
            Layout.rightMargin: 16
            Txt {
                text: editor.document.path?.split("/").pop() || ""
                size: 23; strong: true; Layout.fillWidth: true; elide: Text.ElideMiddle
            }
            Badge {
                label: editor.document.profile ? editor.document.profile : qsTr("Live configuration")
                ink: editor.document.profile ? AppStyle.focus : AppStyle.good
            }
        }
        Txt {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            Layout.rightMargin: 16
            text: "~/" + (editor.document.path || "")
            color: AppStyle.muted; size: 12; elide: Text.ElideMiddle
        }
    }
    contentItem: ColumnLayout {
        spacing: 12
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            background: Panel { color: AppStyle.field; border.color: contents.activeFocus ? AppStyle.focus : AppStyle.border }
            TextArea {
                id: contents
                objectName: "config-editor-contents"
                Accessible.name: qsTr("Configuration contents")
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.NoWrap
                selectByMouse: true
                readOnly: backend.busy
                color: AppStyle.text
                font.family: AppStyle.mono
                font.pixelSize: 14
                padding: 12
                background: null
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Txt {
                Layout.fillWidth: true
                text: editor.document.profile ? qsTr("Saves a profile copy of this file.") : qsTr("A backup is created before saving.")
                size: 12; color: AppStyle.muted; wrapMode: Text.Wrap
            }
            UiButton { text: qsTr("Cancel"); enabled: !backend.busy; onClicked: editor.requestClose(false) }
            UiButton {
                objectName: "config-save-button"
                text: qsTr("Save file"); glyph: "check"; primary: true; hint: qsTr("Save file · Ctrl+S")
                enabled: editor.dirty && !backend.busy
                onClicked: editor.save()
            }
        }
    }
}
