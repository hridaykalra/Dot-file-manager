import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "inspector"
    required property var host
    property var plan: ({})
    property var rows: plan.files || []
    property var selected: ({})
    property var current: null
    property var diff: ({})
    property bool compare: false
    property bool standalone: false
    property bool committing: false
    readonly property bool restoring: plan.mode === "restore" || plan.mode === "stock"
    readonly property bool fullSwitch: plan.mode === "activate"
    readonly property var packages: [...(plan.packages || []), ...(plan.aur || [])]
    readonly property var picked: rows.filter(row => !!selected[row.path]).map(row => row.path)
    readonly property var filters: [qsTr("All statuses"), ...Array.from(new Set(rows.map(row => row.status))).sort()]
    readonly property var displayed: rows.filter(row => (filter.currentIndex <= 0 || filter.currentText === row.status)
                                                 && host.match(row.path, search.text))
    readonly property var changed: rows.filter(row => row.selectable)
    readonly property bool themeReady: changed.every(row => row.optional || selected[row.path])
    readonly property var conflicts: rows.filter(row => row.status === "Conflict" || row.status === "Remove")
    readonly property var protectedFiles: rows.filter(row => row.status === "Protected" || row.status === "Untouched" || row.status === "Blocked")

    anchors.centerIn: parent
    width: Math.min(host.width - 48, 1090)
    height: Math.min(host.height - 55, 735)
    padding: 16
    modal: true
    closePolicy: backend.busy ? Popup.NoAutoClose : Popup.CloseOnEscape
    background: Panel { border.color: AppStyle.focus }
    onClosed: committing = false
    Connections {
        target: backend
        function onFailed() { dialog.committing = false }
    }

    function showPlan(payload) {
        standalone = false
        compare = false
        plan = payload
        title = payload.mode === "stock" ? qsTr("Restore original %1").arg(payload.name) :
                payload.mode === "restore" ? qsTr("Restore %1").arg(payload.name) : qsTr("Apply %1").arg(payload.name)
        selectRows(rows.filter(row => row.selected))
        current = null
        diff = ({})
        search.text = ""
        filter.currentIndex = 0
        open()
    }
    function showComparison(payload) {
        standalone = false
        compare = true
        plan = payload
        title = qsTr("Compare profiles")
        selected = ({})
        current = null
        diff = ({})
        search.text = ""
        filter.currentIndex = 0
        open()
    }
    function showDiff(payload) {
        if (!opened) {
            standalone = true
            compare = false
            plan = ({})
            title = payload.path ? "~/" + payload.path : qsTr("Configuration contents")
            open()
        }
        diff = payload
    }
    function inspect(row) {
        if (backend.busy || row.status === "Blocked")
            return
        current = row
        diff = ({})
        host.diff(row.path, plan.mode, compare ? plan.right : plan.id, compare ? plan.left : "")
    }
    function inspectFirstChange() {
        if (changed.length)
            inspect(changed.find(row => row.status === "Conflict") || changed[0])
    }
    function selectAllChanges() {
        selectRows(changed)
    }
    function selectRows(choices) {
        const copy = {}
        for (const row of choices) copy[row.path] = true
        selected = copy
    }
    function choose(path, checked) {
        const copy = Object.assign({}, selected)
        copy[path] = checked
        selected = copy
    }
    function applying() {
        committing = true
        backend.run("apply", {id: plan.id, mode: plan.mode, token: plan.token, paths: picked,
                              installDependencies: packages.length > 0})
    }

    header: ColumnLayout {
        spacing: 5
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 17
            Layout.leftMargin: 17
            Layout.rightMargin: 17
            Txt { text: dialog.title; size: 23; strong: true; Layout.fillWidth: true; elide: Text.ElideRight }
            UiButton { glyph: "close"; quiet: true; enabled: !backend.busy; hint: qsTr("Close"); onClicked: dialog.close() }
        }
        Txt {
            Layout.fillWidth: true
            Layout.leftMargin: 17
            Layout.rightMargin: 17
            visible: !dialog.compare && !dialog.standalone
            text: qsTr("%1 to change · %2 need review · %3 protected, blocked, or outside scope")
                  .arg(dialog.changed.length).arg(dialog.conflicts.length).arg(dialog.protectedFiles.length)
            color: AppStyle.muted; size: 12; wrapMode: Text.Wrap
        }
        Txt {
            Layout.fillWidth: true; Layout.leftMargin: 17; Layout.rightMargin: 17
            visible: !dialog.compare && !dialog.standalone && text.length > 0
            text: dialog.plan.issue || dialog.plan.notice || ""
            color: dialog.plan.issue ? AppStyle.warn : AppStyle.muted
            size: 12; wrapMode: Text.Wrap
        }
        Txt {
            Layout.fillWidth: true; Layout.leftMargin: 17; Layout.rightMargin: 17
            visible: dialog.packages.length > 0
            text: qsTr("Dependencies to install (%1). The confirmation lists the packages.").arg(dialog.packages.length)
            color: AppStyle.warn; size: 12; wrapMode: Text.Wrap
        }
    }
    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            visible: !dialog.standalone
            Field { id: search; placeholderText: qsTr("Find a path"); Layout.fillWidth: true }
            Picker {
                id: filter; model: dialog.filters; Layout.preferredWidth: 168
                Accessible.name: qsTr("Filter by status")
            }
            UiButton {
                text: qsTr("Clear selection"); quiet: true
                visible: !dialog.compare && !dialog.fullSwitch
                onClicked: dialog.selected = ({})
                enabled: !backend.busy && dialog.picked.length > 0
            }
            UiButton {
                objectName: "select-all-restore"
                text: qsTr("Select all changes"); quiet: true
                visible: !dialog.compare && !dialog.fullSwitch
                enabled: !backend.busy && dialog.changed.length > 0
                onClicked: dialog.selectAllChanges()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Panel {
                Layout.preferredWidth: dialog.width >= 955 ? 304 : 241
                Layout.fillHeight: true
                visible: !dialog.standalone
                color: AppStyle.field
                ListView {
                    id: files
                    anchors.fill: parent; anchors.margins: 5
                    model: dialog.displayed
                    clip: true
                    ScrollBar.vertical: ScrollBar {}
                    delegate: RowLayout {
                        id: fileRow
                        required property var modelData
                        height: AppStyle.compact ? 43 : 51
                        width: ListView.view.width
                        spacing: 2
                        CheckBox {
                            visible: !dialog.compare && (!dialog.fullSwitch || fileRow.modelData.optional)
                            checked: !!dialog.selected[fileRow.modelData.path]
                            enabled: fileRow.modelData.selectable && !backend.busy
                            Accessible.name: qsTr("Select %1").arg(fileRow.modelData.path)
                            onToggled: dialog.choose(fileRow.modelData.path, checked)
                        }
                        Button {
                            id: rowButton
                            Layout.fillWidth: true; Layout.fillHeight: true
                            hoverEnabled: true
                            onClicked: dialog.inspect(fileRow.modelData)
                            Accessible.name: fileRow.modelData.path
                            background: Rectangle {
                                color: dialog.current?.path === fileRow.modelData.path || rowButton.hovered ? AppStyle.hover : "transparent"
                                border.color: rowButton.activeFocus ? AppStyle.focus : "transparent"
                                radius: 6
                            }
                            contentItem: ColumnLayout {
                                spacing: 2
                                Txt {
                                    text: fileRow.modelData.path
                                    Layout.fillWidth: true; size: 11; strong: true; elide: Text.ElideMiddle
                                }
                                Txt {
                                    text: fileRow.modelData.status
                                    size: 11; color: host.statusInk(text)
                                }
                            }
                            ToolTip.visible: hovered
                            ToolTip.delay: 600
                            ToolTip.text: fileRow.modelData.path + (fileRow.modelData.reason ? "\n" + fileRow.modelData.reason : "")
                        }
                    }
                    Txt { visible: !files.count; anchors.centerIn: parent; text: qsTr("No matching files"); color: AppStyle.muted }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 100
                spacing: 6
                Txt {
                    Layout.fillWidth: true
                    visible: !!dialog.current
                    text: dialog.current ? "~/" + dialog.current.path : ""
                    size: 12; strong: true; elide: Text.ElideMiddle
                }
                Txt {
                    Layout.fillWidth: true
                    text: dialog.current?.reason || ""
                    visible: text.length > 0
                    wrapMode: Text.Wrap; color: AppStyle.muted; size: 11
                }
                Panel {
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    color: "#111320"
                    clip: true
                    Txt {
                        anchors.centerIn: parent
                        visible: !dialog.diff.left
                        text: backend.busy ? qsTr("Loading diff…") : qsTr("Select a file to inspect its contents")
                        color: "#a4abc3"; size: 13
                    }
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 1
                        visible: !!dialog.diff.left
                        spacing: 0
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 32
                            Layout.minimumHeight: 32
                            Layout.maximumHeight: 32
                            spacing: 0
                            Repeater {
                                model: [dialog.diff.leftLabel || qsTr("Live"), dialog.diff.rightLabel || qsTr("Profile")]
                                delegate: Rectangle {
                                    required property string modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1; Layout.fillHeight: true
                                    visible: index !== 0 || !dialog.diff.single
                                    color: "#202235"
                                    Txt { anchors.left: parent.left; anchors.leftMargin: 10; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; text: modelData; size: 12; strong: true; color: "#eef0ff"; elide: Text.ElideRight }
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            Layout.minimumHeight: 0
                            spacing: 0
                            DiffPane {
                                id: leftPane
                                visible: !dialog.diff.single
                                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true
                                snippet: dialog.diff.left || ""; partner: rightPane
                            }
                            Rectangle { visible: !dialog.diff.single; Layout.fillHeight: true; Layout.preferredWidth: 1; color: "#383b50" }
                            DiffPane {
                                id: rightPane
                                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true
                                snippet: dialog.diff.right || ""; partner: leftPane
                            }
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Txt {
                Layout.fillWidth: true
                visible: !dialog.compare && !dialog.standalone
                text: dialog.plan.theme && !dialog.themeReady
                      ? qsTr("Select all theme changes to continue.")
                      : qsTr("%1 selected. A backup is saved before writes.").arg(dialog.picked.length)
                wrapMode: Text.Wrap; size: 12; color: AppStyle.muted
            }
            Item { Layout.fillWidth: true; visible: dialog.compare || dialog.standalone }
            UiButton { text: qsTr("Close"); enabled: !backend.busy; onClicked: dialog.close() }
            UiButton {
                objectName: "apply-button"
                text: dialog.committing ? (dialog.restoring ? qsTr("Restoring…") : qsTr("Applying…"))
                      : dialog.plan.theme ? (dialog.restoring ? qsTr("Restore theme") : qsTr("Apply theme"))
                      : dialog.fullSwitch ? (dialog.packages.length ? qsTr("Install and switch") : qsTr("Switch profile"))
                      : dialog.picked.length ? (dialog.restoring ? qsTr("Restore selected") : qsTr("Apply selected")) : qsTr("Set active")
                primary: true
                visible: !dialog.compare && !dialog.standalone
                enabled: !backend.busy && !dialog.plan.issue && (dialog.plan.theme
                         ? dialog.themeReady
                         : dialog.fullSwitch ? (dialog.picked.length === dialog.changed.length
                                               && (dialog.changed.length > 0 || dialog.rows.some(row => row.status === "Unchanged")))
                         : dialog.picked.length > 0 ||
                         (dialog.plan.mode !== "restore" && dialog.changed.length === 0 && dialog.rows.some(row => row.status === "Unchanged")))
                onClicked: {
                    if (dialog.fullSwitch && !dialog.packages.length) {
                        dialog.applying()
                        return
                    }
                    const message = dialog.plan.theme ? qsTr("Apply the reviewed Omarchy theme change and save a rollback point?")
                        : dialog.packages.length ? qsTr("Install these dependencies and switch the full profile?\n\n%1%2")
                            .arg((dialog.plan.packages || []).join(", "))
                            .arg(dialog.plan.aur?.length ? qsTr("\n\nAUR packages run build scripts\n%1").arg(dialog.plan.aur.join(", ")) : "")
                        : dialog.conflicts.some(row => dialog.selected[row.path])
                        ? qsTr("Apply %1 selected changes, including the marked local replacements or removals?").arg(dialog.picked.length)
                        : qsTr("Continue with %1 selected file changes?").arg(dialog.picked.length)
                    host.confirm(dialog.title, message, "apply", {}, text)
                }
            }
        }
    }
}
