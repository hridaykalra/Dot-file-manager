import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1190
    height: 820
    minimumWidth: 840
    minimumHeight: 590
    visible: true
    title: qsTr("Dot File Manager")
    color: AppStyle.canvas
    font.family: AppStyle.sans
    font.pixelSize: 14
    palette.window: AppStyle.canvas
    palette.windowText: AppStyle.text
    palette.base: AppStyle.field
    palette.alternateBase: AppStyle.raised
    palette.button: AppStyle.raised
    palette.buttonText: AppStyle.text
    palette.text: AppStyle.text
    palette.highlight: AppStyle.focus
    palette.highlightedText: AppStyle.accentInk
    palette.mid: AppStyle.border
    palette.toolTipBase: AppStyle.panel
    palette.toolTipText: AppStyle.text

    property int page: 0
    property var overview: backend.overview
    property var profiles: overview.profiles || []
    property var backups: overview.backups || []
    property var activity: overview.activity || []
    property var settings: overview.settings || ({})
    property var system: overview.system || ({})
    property var active: profiles.find(p => p.id === overview.active) || null
    property string profileId: ""
    property var profile: profiles.find(p => p.id === profileId) || null
    property string configId: ""
    property var configRows: []
    property var profileDetails: ({})
    property string query: ""
    property string pendingId: ""
    property string pendingActivation: ""
    property string errorText: ""
    property string toastText: ""
    property bool refreshView: false
    readonly property bool confirmOpen: confirmation.visible
    readonly property bool errorOpen: errorDialog.visible
    readonly property bool dialogOpen: editor.visible || inspector.visible || configEditor.visible || pluginDialog.visible
                                       || confirmation.visible || errorDialog.visible || helpDialog.visible
    property var sections: [
        {name: qsTr("Home"), icon: "home"},
        {name: qsTr("Profiles"), icon: "layers"},
        {name: qsTr("Configurations"), icon: "files"},
        {name: qsTr("Backups"), icon: "backup"},
        {name: qsTr("Settings"), icon: "settings"}
    ]
    readonly property string systemLabel: system.isOmarchy ? ("Omarchy " + (system.omarchy || "")).trim()
                                                           : (system.desktop || qsTr("Linux"))

    function humanDate(value, time) {
        if (!value) return qsTr("Unknown date")
        const date = new Date(value)
        return isNaN(date.getTime()) ? value : Qt.formatDateTime(date, time ? "MMM d, yyyy · HH:mm" : "MMM d, yyyy")
    }
    function match(value, needle) {
        return String(value || "").toLocaleLowerCase().includes(needle.trim().toLocaleLowerCase())
    }
    function fileCount(value) {
        return value === 1 ? qsTr("1 file") : qsTr("%1 files").arg(value)
    }
    function tint(kind) {
        return kind === "stock" ? "#83c9eb" : kind === "imported" ? AppStyle.accent :
               kind === "invalid" ? AppStyle.bad : "#80e2ba"
    }
    function kindLabel(kind) {
        return kind === "stock" ? qsTr("Stock") : kind === "imported" ? qsTr("Imported") :
               kind === "invalid" ? qsTr("Unavailable") : qsTr("Custom")
    }
    function contentLabel(profile) {
        switch (profile?.content) {
        case "omarchy-theme": return qsTr("Omarchy theme")
        case "omarchy-dotfiles": return qsTr("Omarchy dotfiles")
        case "hyprland": return qsTr("Hyprland dotfiles")
        case "desktop-shell": return qsTr("Desktop shell")
        case "application": return qsTr("App configuration")
        case "theme-collection": return qsTr("Theme collection")
        default: return kindLabel(profile?.kind)
        }
    }
    function statusInk(status) {
        if (["Create", "Present", "Unchanged"].includes(status)) return AppStyle.good
        if (["Local edits", "Conflict", "Remove"].includes(status)) return AppStyle.warn
        if (["Blocked", "Unavailable", "Missing"].includes(status)) return AppStyle.bad
        if (["Modify", "Differs", "Only left", "Only right"].includes(status)) return AppStyle.focus
        return AppStyle.muted
    }
    function selectProfile(pid) {
        profileId = pid
        profileDetails = ({})
        if (page === 1) syncView()
    }
    function showProfile(pid) {
        if (pid) profileId = pid
        if (page === 1) syncView()
        else page = 1
    }
    function showConfigs(pid) {
        if (configId !== (pid || "")) {
            configId = pid || ""
            configRows = []
        }
        if (page === 2) syncView()
        else page = 2
    }
    function syncView() {
        if (backend.busy) {
            refreshView = true
            return
        }
        refreshView = false
        if (page === 1 && profile && profile.kind !== "invalid") backend.run("details", {id: profileId})
        if (page === 2) backend.run("configs", {id: configId})
    }
    function preview(mode, pid) {
        backend.run("preview", {mode: mode, id: pid})
    }
    function switchProfile(pid) {
        if (!pid || backend.busy) return
        const target = profiles.find(p => p.id === pid)
        if (!target?.ready) {
            errorText = target?.caution || qsTr("This profile has no eligible configuration.")
            errorDialog.open()
            return
        }
        if (page === 1 && profileId !== pid) {
            profileId = pid
            profileDetails = ({})
            refreshView = true
        }
        pendingActivation = pid
        preview("activate", pid)
    }
    function diff(path, mode, pid, left) {
        backend.run("diff", {path: path, mode: mode || "", id: pid || "", left: left || ""})
    }
    function form(action, title, options) {
        editor.action = action
        editor.title = title
        editor.options = options || ({})
        editor.open()
    }
    function confirm(title, message, action, args, label) {
        confirmation.title = title
        confirmation.message = message
        confirmation.command = action
        confirmation.args = args
        confirmation.label = label
        confirmation.open()
    }
    function toast(message) {
        toastText = message
        toastTimer.restart()
    }
    function openImport() {
        form("folder", qsTr("Import profile"), {name: "", source: "", importMode: true})
    }
    function showPlugins(id, name) {
        pluginDialog.openFor(id, name)
    }

    onPageChanged: {
        query = ""
        syncView()
    }
    onClosing: close => {
        if (backend.busy) {
            close.accepted = false
            toast(qsTr("Wait for the current operation to finish"))
        } else if (configEditor.visible && configEditor.dirty) {
            close.accepted = false
            configEditor.requestClose(true)
        }
    }

    Component.onCompleted: backend.run("overview")
    Connections {
        target: backend
        function onOverviewChanged() {
            AppStyle.theme = settings.theme || "Dark"
            AppStyle.compact = settings.density === "Compact"
            AppStyle.animations = settings.animations !== false
            AppStyle.accent = settings.accent || (settings.theme === "Omarchy" ? backend.systemAccent : "#b4a1ff")
            if (!profiles.some(p => p.id === profileId)) {
                profileId = profiles.find(p => p.id === settings.default)?.id || active?.id || profiles.find(p => p.count > 0)?.id || profiles[0]?.id || ""
            }
            if (pendingId && profiles.some(p => p.id === pendingId)) profileId = pendingId
            pendingId = ""
            if (configId && !profiles.some(p => p.id === configId)) configId = ""
        }
        function onAccentChanged() {
            if (settings.theme === "Omarchy" && !settings.accent) AppStyle.accent = backend.systemAccent
        }
        function onFailed(reason) {
            pendingActivation = ""
            errorText = reason
            errorDialog.open()
            if (refreshView) syncView()
        }
        function onResult(command, payload) {
            if (payload.message) toast(payload.message)
            if (payload.refresh && payload.id && ["create", "folder", "git", "duplicate", "stock"].includes(command))
                pendingId = payload.id
            if (command === "overview") syncView()
            else if (command === "details" && payload.id === profileId) profileDetails = payload
            else if (command === "configs" && payload.id === configId) configRows = payload.files
            else if (command === "preview") {
                const direct = payload.mode === "activate" && pendingActivation === payload.id
                pendingActivation = ""
                const files = payload.files || []
                const review = payload.issue || payload.packages?.length || payload.aur?.length
                               || files.some(row => ["Conflict", "Modify", "Remove"].includes(row.status))
                if (direct && !review && (payload.theme || files.some(row => row.selectable || row.status === "Unchanged"))) {
                    backend.run("apply", {mode: payload.mode, id: payload.id, token: payload.token,
                                          paths: files.filter(row => row.selectable).map(row => row.path)})
                } else {
                    inspector.showPlan(payload)
                }
            }
            else if (command === "compare") inspector.showComparison(payload)
            else if (command === "diff") inspector.showDiff(payload)
            else if (command === "apply") inspector.close()
            else if (command === "edit-file") configEditor.showFile(payload)
            else if (command === "save-file") configEditor.saved()
            if (refreshView && !backend.busy && !payload.refresh && command !== "overview") syncView()
        }
        function onFolderPicked(folder) { if (editor.opened) editor.picked(folder) }
    }
    Shortcut { sequence: "Ctrl+K"; context: Qt.ApplicationShortcut; enabled: !window.dialogOpen; onActivated: search.forceActiveFocus() }
    Shortcut { sequence: "Ctrl+N"; context: Qt.ApplicationShortcut; enabled: !backend.busy && !window.dialogOpen; onActivated: window.form("create", qsTr("New profile")) }
    Shortcut { sequence: "Ctrl+I"; context: Qt.ApplicationShortcut; enabled: !backend.busy && !window.dialogOpen; onActivated: openImport() }
    Shortcut { sequence: "Ctrl+B"; context: Qt.ApplicationShortcut; enabled: !backend.busy && !window.dialogOpen; onActivated: window.form("backup", qsTr("Create backup")) }
    Shortcut { sequence: "Ctrl+R"; context: Qt.ApplicationShortcut; enabled: !backend.busy && !window.dialogOpen; onActivated: backend.run("overview") }
    Shortcut { sequence: "Ctrl+1"; context: Qt.ApplicationShortcut; enabled: !window.dialogOpen; onActivated: page = 0 }
    Shortcut { sequence: "Ctrl+2"; context: Qt.ApplicationShortcut; enabled: !window.dialogOpen; onActivated: page = 1 }
    Shortcut { sequence: "Ctrl+3"; context: Qt.ApplicationShortcut; enabled: !window.dialogOpen; onActivated: showConfigs("") }
    Shortcut { sequence: "Ctrl+4"; context: Qt.ApplicationShortcut; enabled: !window.dialogOpen; onActivated: page = 3 }
    Shortcut { sequence: "Ctrl+,"; context: Qt.ApplicationShortcut; enabled: !window.dialogOpen; onActivated: page = 4 }
    Shortcut { sequence: "Ctrl+Q"; context: Qt.ApplicationShortcut; onActivated: window.close() }
    Shortcut { sequence: "F1"; context: Qt.ApplicationShortcut; enabled: !window.dialogOpen; onActivated: helpDialog.open() }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: window.width >= 1020 ? 222 : 192
            color: AppStyle.sidebar
            Rectangle { width: 1; height: parent.height; anchors.right: parent.right; color: AppStyle.border }
            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 15
                anchors.rightMargin: 15
                anchors.topMargin: 24
                anchors.bottomMargin: 14
                spacing: 7
                RowLayout {
                    Layout.bottomMargin: 32
                    Layout.leftMargin: 3
                    spacing: 10
                    Mark { Layout.preferredWidth: 38; Layout.preferredHeight: 38 }
                    ColumnLayout {
                        spacing: 1
                        Txt { text: qsTr("Dot File Manager"); size: 15; strong: true }
                        Txt { text: qsTr("Desktop profiles"); size: 11; color: AppStyle.faint }
                    }
                }
                Repeater {
                    model: window.sections
                    delegate: Button {
                        id: nav
                        Layout.minimumWidth: 0
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        implicitHeight: AppStyle.compact ? 37 : 42
                        hoverEnabled: true
                        checkable: true
                        checked: window.page === index
                        Accessible.name: modelData.name
                        onClicked: {
                            if (index === 2) window.showConfigs("")
                            else window.page = index
                        }
                        background: Rectangle {
                            radius: 8
                            color: nav.checked ? AppStyle.raised : nav.hovered ? AppStyle.hover : "transparent"
                            border.color: nav.activeFocus ? AppStyle.focus : nav.checked ? AppStyle.border : "transparent"
                            Rectangle {
                                visible: nav.checked
                                x: 0
                                anchors.verticalCenter: parent.verticalCenter
                                width: 3; height: 20; radius: 2; color: AppStyle.focus
                            }
                        }
                        contentItem: RowLayout {
                            spacing: 10
                            Icon { name: nav.modelData.icon; ink: nav.checked ? AppStyle.focus : AppStyle.faint }
                            Txt { Layout.fillWidth: true; elide: Text.ElideRight; text: nav.modelData.name; strong: nav.checked; color: nav.checked ? AppStyle.text : AppStyle.muted }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 58
                    color: AppStyle.field
                    border.color: AppStyle.border
                    radius: 9
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 9
                        Icon { name: "terminal"; ink: AppStyle.focus }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1
                            Txt { Layout.fillWidth: true; text: window.systemLabel; size: 12; strong: true; elide: Text.ElideRight }
                            Txt { text: window.system.desktop || qsTr("Local desktop"); size: 11; color: AppStyle.faint }
                        }
                    }
                }
                UiButton { Layout.fillWidth: true; text: qsTr("Keyboard shortcuts"); glyph: "more"; quiet: true; hint: "F1"; onClicked: helpDialog.open() }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 64
                color: AppStyle.canvas
                z: 1
                Rectangle { height: 1; width: parent.width; anchors.bottom: parent.bottom; color: AppStyle.border }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: AppStyle.margin
                    anchors.rightMargin: AppStyle.margin
                    spacing: 10
                    Icon { name: window.sections[window.page].icon; ink: AppStyle.faint; Layout.preferredWidth: 16; Layout.preferredHeight: 16 }
                    Txt { text: window.sections[window.page].name; size: 13; strong: true }
                    Item { Layout.fillWidth: true }
                    Field {
                        id: search
                        Layout.preferredWidth: window.width >= 1020 ? 252 : 194
                        Layout.preferredHeight: 34
                        leftPadding: 32
                        rightPadding: 49
                        placeholderText: window.page === 2 ? qsTr("Find a file") : window.page === 3 ? qsTr("Search backups") : qsTr("Search profiles")
                        text: window.query
                        onTextEdited: {
                            const value = text
                            if (window.page === 0 || window.page === 4) window.page = 1
                            window.query = value
                        }
                        Keys.onEscapePressed: { window.query = ""; focus = false }
                        Icon { name: "search"; width: 15; height: 15; x: 10; anchors.verticalCenter: parent.verticalCenter }
                        Txt { text: "Ctrl K"; size: 10; color: AppStyle.faint; anchors.right: parent.right; anchors.rightMargin: 9; anchors.verticalCenter: parent.verticalCenter }
                    }
                    UiButton {
                        glyph: "refresh"; quiet: true
                        hint: qsTr("Refresh · Ctrl+R")
                        enabled: !backend.busy
                        onClicked: backend.run("overview")
                    }
                }
                ProgressBar {
                    visible: backend.busy
                    indeterminate: visible && AppStyle.animations
                    value: 0.5
                    height: 3
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    palette.highlight: AppStyle.focus
                }
            }
            Loader {
                Layout.fillWidth: true
                Layout.fillHeight: true
                sourceComponent: [dash, library, files, archive, prefs][window.page]
            }
        }
    }
    Component { id: dash; Dashboard { host: window } }
    Component { id: library; ProfilePage { host: window } }
    Component { id: files; ConfigPage { host: window } }
    Component { id: archive; BackupPage { host: window } }
    Component { id: prefs; SettingsPage { host: window } }

    Editor { id: editor; host: window }
    Inspector { id: inspector; host: window }
    ConfigEditor { id: configEditor; host: window }
    PluginDialog { id: pluginDialog; host: window }

    Dialog {
        id: confirmation
        objectName: "confirmation"
        property string message
        property string command
        property string label
        property var args
        anchors.centerIn: parent
        width: Math.min(470, window.width - 48)
        modal: true
        padding: 20
        background: Panel {}
        header: Txt { text: confirmation.title; size: 20; strong: true; padding: 20; bottomPadding: 0 }
        contentItem: ColumnLayout {
            spacing: 18
            ScrollView {
                id: confirmationScroll
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(confirmationText.implicitHeight, window.height * 0.48)
                contentWidth: availableWidth
                clip: true
                Txt {
                    id: confirmationText
                    width: confirmationScroll.availableWidth
                    text: confirmation.message
                    wrapMode: Text.WordWrap
                    color: AppStyle.muted
                }
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                UiButton { text: qsTr("Cancel"); onClicked: confirmation.close() }
                UiButton {
                    objectName: "confirm-button"
                    text: confirmation.label
                    danger: true
                    onClicked: {
                        const action = confirmation.command
                        const args = confirmation.args
                        confirmation.close()
                        if (action === "apply") inspector.applying()
                        else if (action === "discard-config") configEditor.discard(args.closeWindow)
                        else backend.run(action, args)
                    }
                }
            }
        }
    }
    Dialog {
        id: errorDialog
        objectName: "error-dialog"
        modal: true
        anchors.centerIn: parent
        width: Math.min(540, window.width - 52)
        padding: 20
        background: Panel {}
        header: Txt { text: qsTr("Action could not finish"); size: 20; strong: true; padding: 20; bottomPadding: 0 }
        contentItem: ColumnLayout {
            spacing: 16
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(errorMessage.implicitHeight + 8, 280)
                clip: true
                TextArea {
                    id: errorMessage
                    readOnly: true
                    selectByMouse: true
                    text: window.errorText
                    color: AppStyle.muted
                    wrapMode: Text.Wrap
                    background: null
                    padding: 0
                }
            }
            UiButton { text: qsTr("Dismiss"); Layout.alignment: Qt.AlignRight; onClicked: errorDialog.close() }
        }
    }
    Dialog {
        id: helpDialog
        anchors.centerIn: parent
        width: 380
        modal: true
        padding: 20
        background: Panel {}
        header: Txt { text: qsTr("Keyboard shortcuts"); size: 20; strong: true; padding: 20; bottomPadding: 0 }
        contentItem: ColumnLayout {
            spacing: 12
            Repeater {
                model: [[qsTr("Search"), "Ctrl K"], [qsTr("New profile"), "Ctrl N"], [qsTr("Import profile"), "Ctrl I"],
                        [qsTr("Create backup"), "Ctrl B"], [qsTr("Save configuration"), "Ctrl S"],
                        [qsTr("Refresh"), "Ctrl R"], [qsTr("Navigate sections"), "Ctrl 1–4"],
                        [qsTr("Settings"), "Ctrl ,"], [qsTr("Close application"), "Ctrl Q"]]
                delegate: RowLayout {
                    required property var modelData
                    Txt { text: modelData[0]; Layout.fillWidth: true }
                    Badge { label: modelData[1] }
                }
            }
            UiButton { text: qsTr("Close"); Layout.alignment: Qt.AlignRight; onClicked: helpDialog.close() }
        }
    }
    Panel {
        z: 9
        visible: toastText.length > 0
        anchors.right: parent.right; anchors.rightMargin: 28
        anchors.bottom: parent.bottom; anchors.bottomMargin: 24
        width: Math.min(toastLabel.implicitWidth + 58, window.width - 70)
        height: 48
        color: AppStyle.raised
        border.color: AppStyle.focus
        RowLayout {
            anchors.fill: parent; anchors.margins: 12
            Icon { name: "check"; ink: AppStyle.good }
            Txt { id: toastLabel; text: toastText; Layout.fillWidth: true; elide: Text.ElideRight }
        }
    }
    Timer { id: toastTimer; interval: 4500; onTriggered: toastText = "" }
}
