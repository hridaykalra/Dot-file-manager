import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: editor
    objectName: "profile-form"
    required property var host
    property string action
    property var options: ({})
    readonly property bool importing: !!options.importMode
    readonly property bool exporting: action === "export"
    readonly property bool mapping: action === "mapping"
    readonly property bool attaching: action === "attach"
    readonly property bool comparison: action === "compare"
    readonly property bool creating: action === "create"
    readonly property bool github: creating && method.currentIndex === 1
    readonly property var repository: github ? githubRepository(githubLink.text) : null
    property string suggestedName
    property bool cloning: false
    readonly property bool named: !mapping && !comparison && !attaching
    readonly property bool describing: ["create", "stock", "rename", "folder", "git"].includes(action)
    readonly property bool location: importing || exporting || mapping || attaching
    readonly property string dispatch: github || (importing && method.currentIndex === 0) ? "git" : action
    readonly property var alternatives: creating ? [qsTr("Local configuration"), qsTr("GitHub repository")] :
        importing ? [qsTr("Git repository"), qsTr("Local folder")] : comparison ?
        host.profiles.filter(p => p.id !== options.id && p.kind !== "invalid"
                                  && (p.content === "omarchy-theme") === (host.profile?.content === "omarchy-theme")) : []
    readonly property var backupSource: [{id: "", name: qsTr("Default scope")}, {id: "@live", name: qsTr("Discovered live files")},
                                        ...host.profiles.filter(p => p.kind !== "invalid")]

    anchors.centerIn: parent
    width: Math.min(505, host.width - 55)
    padding: 20
    modal: true
    closePolicy: cloning ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: Panel {}
    header: Txt { text: editor.title; size: 21; strong: true; padding: 20; bottomPadding: 0 }
    onOpened: {
        method.currentIndex = 0
        githubLink.clear()
        suggestedName = ""
        nameField.text = options.name || ""
        description.text = options.description || ""
        source.text = options.source || ""
        destination.text = ""
        capture.checked = host.settings.capture !== false
        selector.currentIndex = 0
        if (importing) source.forceActiveFocus()
        else if (named) nameField.forceActiveFocus()
        else if (mapping || attaching) source.forceActiveFocus()
        else method.forceActiveFocus()
    }

    function picked(folder) {
        source.text = folder
        if (importing && !nameField.text) nameField.text = folder.replace(/\/$/, "").split("/").pop()
    }

    function githubRepository(value) {
        const input = value.trim()
        const web = /^(?:https?:\/\/)?(?:www\.)?github\.com\/([a-z\d-]+)\/([a-z\d._-]+)\/?(?:[?#][^\s]*)?$/i.exec(input)
        const ssh = /^(?:git@github\.com:|ssh:\/\/git@github\.com\/)([a-z\d-]+)\/([a-z\d._-]+)\/?$/i.exec(input)
        const match = web || ssh
        if (!match) return null
        const name = match[2].replace(/\.git$/i, "")
        if (!name || name === "." || name === "..") return null
        return {
            name: name,
            url: ssh ? "git@github.com:" + match[1] + "/" + name + ".git"
                     : "https://github.com/" + match[1] + "/" + name + ".git"
        }
    }

    function suggestGitHubName() {
        const next = (github ? githubRepository(githubLink.text)?.name : "") || ""
        if (!nameField.text.trim() || nameField.text === suggestedName)
            nameField.text = next
        suggestedName = next
    }

    function submit() {
        if (!submitButton.enabled) return
        if (github) {
            cloning = true
            backend.run("git", {
                name: nameField.text.trim(),
                description: description.text,
                source: repository.url,
                discoverMappings: true
            })
            return
        }
        let args = {
            id: options.id || "", name: nameField.text.trim(), description: description.text,
            source: source.text.trim(), destination: destination.text.trim(), capture: capture.checked
        }
        if (comparison) args = {left: options.id, right: method.currentValue}
        if (exporting) args.destination = source.text.trim().replace(/\/$/, "") + "/" + nameField.text.trim()
        if (action === "backup") args.profile = selector.currentValue || ""
        if (dispatch === "git") {
            cloning = true
            const githubSource = githubRepository(args.source)
            if (githubSource) args.source = githubSource.url
            backend.run(dispatch, args)
            return
        }
        close()
        backend.run(dispatch, args)
    }

    Connections {
        target: backend
        function onResult(command, payload) {
            if (editor.cloning && command === "git") {
                editor.cloning = false
                editor.host.query = ""
                editor.close()
            }
        }
        function onFailed() { editor.cloning = false }
    }

    contentItem: ColumnLayout {
        spacing: 11
        Txt {
            Layout.fillWidth: true
            color: AppStyle.muted; size: 13; wrapMode: Text.Wrap
            visible: text.length > 0
            text: editor.attaching ? qsTr("Copy a regular file from your live configuration into this profile.") :
                  editor.mapping ? qsTr("Folders expand into individual file mappings. Enter paths relative to the profile and your home directory.") :
                  editor.exporting ? qsTr("Exports eligible mapped files into a new portable folder. Review the exported contents before sharing them.") :
                  editor.github ? qsTr("Download the repository and discover its configuration mappings. The files will be ready when you switch to this profile.") :
                  editor.importing ? qsTr("Copies files into the profile library. Apply changes later from a reviewed preview.") :
                  editor.action === "stock" ? qsTr("Capture supported files from the current desktop into a protected stock profile.") :
                  editor.action === "backup" ? qsTr("Save the current contents of files in the selected scope.") :
                  editor.comparison ? qsTr("Compare %1 against another profile.").arg(editor.options.name || "") : ""
        }
        Picker {
            id: method
            objectName: "profile-source"
            Layout.fillWidth: true
            visible: editor.creating || editor.importing || editor.comparison
            enabled: !editor.cloning
            model: editor.alternatives
            textRole: editor.comparison ? "name" : ""
            valueRole: editor.comparison ? "id" : ""
            Accessible.name: editor.comparison ? qsTr("Compare against") : qsTr("Profile source")
            onActivated: {
                if (!editor.creating) return
                editor.suggestGitHubName()
                if (editor.github) githubLink.forceActiveFocus()
            }
        }
        Txt { visible: editor.github; text: qsTr("GitHub repository link"); size: 12; color: AppStyle.muted }
        Field {
            id: githubLink
            objectName: "profile-github-link"
            visible: editor.github
            readOnly: editor.cloning
            Layout.fillWidth: true
            Accessible.name: qsTr("GitHub repository link")
            placeholderText: "https://github.com/owner/repository"
            onTextChanged: if (editor.github) editor.suggestGitHubName()
            onAccepted: editor.submit()
        }
        Txt {
            visible: editor.github && !!githubLink.text.trim() && !editor.repository
            text: qsTr("Paste the repository’s main GitHub link.")
            color: AppStyle.warn
            Layout.fillWidth: true
            size: 12
            wrapMode: Text.Wrap
        }
        Txt { visible: editor.named; text: editor.exporting ? qsTr("New folder name") : qsTr("Name"); size: 12; color: AppStyle.muted }
        Field {
            id: nameField
            objectName: "profile-name"
            Layout.fillWidth: true
            visible: editor.named
            readOnly: editor.cloning
            placeholderText: editor.action === "backup" ? qsTr("Manual backup") : qsTr("Enter a name")
            onAccepted: if (submitButton.enabled) editor.submit()
        }
        Txt { visible: editor.describing; text: qsTr("Description"); size: 12; color: AppStyle.muted }
        Field { id: description; visible: editor.describing; readOnly: editor.cloning; Layout.fillWidth: true; placeholderText: qsTr("Optional") }
        Txt {
            visible: editor.location
            text: editor.attaching ? qsTr("Home-relative path") : editor.mapping ? qsTr("Profile source") : editor.dispatch === "git" ? qsTr("Git repository URL") :
                  editor.exporting ? qsTr("Parent folder") : qsTr("Profile folder")
            size: 12; color: AppStyle.muted
        }
        RowLayout {
            Layout.fillWidth: true
            visible: editor.location
            Field {
                id: source; Layout.fillWidth: true
                placeholderText: editor.attaching ? ".config/hypr/hyprland.lua" : editor.mapping ? "hypr/hyprland.lua" : editor.dispatch === "git" ? "https://github.com/user/dotfiles" : backend.home()
                readOnly: editor.cloning
                onTextEdited: {
                    if (!editor.importing) return
                    const next = editor.githubRepository(text)?.name
                                 || text.trim().replace(/\/$/, "").split("/").pop().replace(/\.git$/, "")
                    if (!nameField.text.trim() || nameField.text === editor.suggestedName)
                        nameField.text = next
                    editor.suggestedName = next
                }
            }
            UiButton { text: qsTr("Browse"); glyph: "folder"; visible: !editor.mapping && !editor.attaching && editor.dispatch !== "git"; onClicked: backend.pickFolder() }
        }
        Txt {
            visible: editor.mapping && !!editor.options.folder
            text: editor.options.folder || ""; size: 11; color: AppStyle.faint
            Layout.fillWidth: true; elide: Text.ElideMiddle
        }
        Txt { visible: editor.mapping; text: qsTr("Home destination"); size: 12; color: AppStyle.muted }
        Field { id: destination; visible: editor.mapping; Layout.fillWidth: true; placeholderText: ".config/hypr/hyprland.lua" }
        CheckBox {
            id: capture
            visible: editor.creating && !editor.github
            text: qsTr("Capture supported live configuration files")
        }
        Picker {
            id: selector
            visible: editor.action === "backup"
            Layout.fillWidth: true
            model: editor.backupSource
            textRole: "name"; valueRole: "id"
            Accessible.name: qsTr("Backup scope")
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            Layout.topMargin: 6
            UiButton { text: qsTr("Cancel"); enabled: !editor.cloning; onClicked: editor.close() }
            UiButton {
                id: submitButton
                objectName: "profile-form-submit"
                text: editor.cloning ? qsTr("Importing…") : editor.github || editor.importing ? qsTr("Import profile") : editor.exporting ? qsTr("Export profile") :
                      editor.comparison ? qsTr("Compare") : editor.mapping ? qsTr("Add mapping") : qsTr("Save")
                primary: true
                enabled: !backend.busy
                         && (!editor.github || !!editor.repository)
                         && (!editor.named || nameField.text.trim().length > 0 || editor.action === "backup")
                         && (!editor.location || source.text.trim().length > 0)
                         && (!editor.mapping || destination.text.trim().length > 0)
                         && (!editor.exporting || (!nameField.text.includes("/") && nameField.text !== "." && nameField.text !== ".."))
                onClicked: editor.submit()
            }
        }
    }
}
