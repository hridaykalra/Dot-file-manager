import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: view
    required property var host
    property var filtered: host.profiles.filter(p => host.match([p.name, host.contentLabel(p), p.source, p.id].join(" "), host.query))
    property var selected: host.profile
    property bool ready: selected && selected.kind !== "invalid" && !backend.busy
    function canSwitch(profile) {
        return !!profile?.ready && !backend.busy
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: AppStyle.margin
        spacing: 17
        RowLayout {
            Layout.fillWidth: true
            Heading {
                title: qsTr("Profiles")
                summary: qsTr("Switch saves edits to the active profile’s managed files and creates a backup before replacing files.")
                Layout.fillWidth: true
            }
            UiButton { text: qsTr("Import"); glyph: "download"; enabled: !backend.busy; onClicked: host.openImport() }
            UiButton { objectName: "profile-new-button"; text: qsTr("New profile"); glyph: "plus"; primary: true; enabled: !backend.busy; onClicked: host.form("create", qsTr("New profile")) }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 14
            Panel {
                Layout.preferredWidth: view.width > 835 ? 306 : 245
                Layout.fillHeight: true
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 7
                    spacing: 4
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.margins: 9
                        Txt { text: qsTr("Library"); strong: true; Layout.fillWidth: true }
                        Txt { text: filtered.length; size: 12; color: AppStyle.faint }
                    }
                    ListView {
                        id: library
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 3
                        model: filtered
                        ScrollBar.vertical: ScrollBar {}
                        delegate: Item {
                            id: profileRow
                            required property var modelData
                            readonly property bool selected: host.profileId === modelData.id
                            width: ListView.view.width
                            height: AppStyle.compact ? 57 : 64
                            Rectangle {
                                anchors.fill: parent
                                color: profileRow.selected || profileName.hovered || rowSwitch.hovered ? AppStyle.hover : "transparent"
                                radius: 9
                                border.color: profileName.activeFocus ? AppStyle.focus : profileRow.selected ? AppStyle.border : "transparent"
                            }
                            RowLayout {
                                anchors.fill: parent
                                anchors.rightMargin: 7
                                spacing: 3
                                Button {
                                    id: profileName
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    hoverEnabled: true
                                    leftPadding: 8
                                    rightPadding: 4
                                    Accessible.name: profileRow.modelData.name
                                    onClicked: host.selectProfile(profileRow.modelData.id)
                                    ToolTip.visible: hovered && titleLabel.truncated
                                    ToolTip.text: profileRow.modelData.name
                                    ToolTip.delay: 650
                                    background: null
                                    contentItem: RowLayout {
                                        spacing: 8
                                        Mark {
                                            Layout.preferredWidth: 34; Layout.preferredHeight: 34
                                            seed: profileRow.modelData.id
                                            ink: host.tint(profileRow.modelData.kind)
                                            Rectangle {
                                                visible: profileRow.modelData.default
                                                anchors.top: parent.top; anchors.right: parent.right
                                                width: 6; height: 6; radius: 3
                                                color: AppStyle.focus
                                            }
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 4
                                            Txt { id: titleLabel; Layout.fillWidth: true; text: profileRow.modelData.name; size: 13; strong: true; elide: Text.ElideRight }
                                            Txt {
                                                Layout.fillWidth: true
                                                text: qsTr("%1 · %2").arg(host.contentLabel(profileRow.modelData)).arg(host.fileCount(profileRow.modelData.count))
                                                size: 11; color: AppStyle.muted; elide: Text.ElideRight
                                            }
                                        }
                                    }
                                }
                                UiButton {
                                    id: rowSwitch
                                    objectName: "library-switch-" + profileRow.modelData.id
                                    Layout.preferredHeight: 30
                                    text: !profileRow.modelData.ready ? qsTr("Why unavailable?")
                                          : profileRow.modelData.content === "omarchy-theme" ? qsTr("Apply theme")
                                          : profileRow.modelData.active ? qsTr("Reapply") : qsTr("Switch")
                                    leftPadding: 9
                                    rightPadding: 9
                                    hint: profileRow.modelData.ready ? qsTr("Review %1").arg(profileRow.modelData.name)
                                                                      : profileRow.modelData.caution
                                    Accessible.name: hint
                                    enabled: !backend.busy
                                    onClicked: host.switchProfile(profileRow.modelData.id)
                                }
                            }
                            TapHandler {
                                acceptedButtons: Qt.RightButton
                                onTapped: { host.selectProfile(profileRow.modelData.id); menu.popup() }
                            }
                        }
                        Txt {
                            visible: !library.count
                            anchors.centerIn: parent
                            text: host.query ? qsTr("No matching profiles") : qsTr("Create or import a profile")
                            color: AppStyle.muted
                        }
                    }
                    UiButton {
                        Layout.fillWidth: true
                        visible: !host.profiles.some(p => p.kind === "stock" && !p.caution)
                        text: qsTr("Capture stock"); glyph: "shield"; quiet: true
                        enabled: !backend.busy
                        onClicked: host.form("stock", qsTr("Capture stock"), {name: qsTr("Stock Omarchy")})
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                ScrollView {
                    id: detailsScroll
                    anchors.fill: parent; anchors.margins: 1
                    contentWidth: availableWidth
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    visible: !!view.selected
                    clip: true
                    ColumnLayout {
                        width: detailsScroll.availableWidth
                        spacing: 0
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.margins: 18
                            spacing: 12
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 11
                                Mark {
                                    Layout.preferredWidth: 52; Layout.preferredHeight: 52
                                    seed: view.selected ? view.selected.id : ""
                                    ink: host.tint(view.selected ? view.selected.kind : "")
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 5
                                    Txt {
                                        Layout.fillWidth: true
                                        text: view.selected ? view.selected.name : ""
                                        size: 22; strong: true; elide: Text.ElideRight
                                    }
                                    RowLayout {
                                        Badge { label: host.contentLabel(view.selected); ink: host.tint(view.selected ? view.selected.kind : "") }
                                        Badge { visible: !!view.selected?.active; label: qsTr("Active"); ink: AppStyle.good }
                                        Badge { visible: !!view.selected?.installed && !view.selected.active; label: qsTr("Installed"); ink: AppStyle.muted }
                                        Badge { visible: !!view.selected?.default; label: qsTr("Default"); ink: AppStyle.focus }
                                    }
                                }
                                UiButton { objectName: "profile-actions-button"; glyph: "more"; hint: qsTr("Profile actions"); enabled: view.ready; onClicked: menu.popup() }
                            }
                            Txt {
                                Layout.fillWidth: true
                                visible: !!view.selected?.description
                                text: view.selected?.description || ""
                                color: AppStyle.muted; wrapMode: Text.Wrap
                            }
                            Txt {
                                Layout.fillWidth: true; wrapMode: Text.Wrap
                                visible: !!view.selected?.caution
                                text: view.selected?.caution || ""
                                color: AppStyle.warn; size: 12
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 8
                                UiButton {
                                    objectName: "profile-switch-button"
                                    text: !view.selected?.ready ? qsTr("Why unavailable?")
                                          : view.selected.content === "omarchy-theme" ? qsTr("Apply theme")
                                          : view.selected.active ? qsTr("Reapply profile") : qsTr("Switch to profile")
                                    hint: view.selected?.ready ? qsTr("Review affected files before applying.")
                                                               : (view.selected?.caution || "")
                                    glyph: "arrow"; primary: true
                                    enabled: !!view.selected && !backend.busy
                                    onClicked: host.switchProfile(host.profileId)
                                }
                                UiButton {
                                    objectName: "profile-plugin-button"
                                    text: qsTr("Plugin"); glyph: "layers"
                                    hint: qsTr("Manage this profile’s Omarchy plugins and widgets.")
                                    visible: view.selected?.content !== "omarchy-theme"
                                    enabled: view.ready && !backend.busy
                                    onClicked: host.showPlugins(host.profileId, view.selected.name)
                                }
                            }
                            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: AppStyle.border }
                            GridLayout {
                                columns: 2
                                Layout.fillWidth: true
                                columnSpacing: 15; rowSpacing: 9
                                Txt { text: qsTr("Source"); color: AppStyle.faint; size: 12 }
                                Txt { Layout.fillWidth: true; text: view.selected?.source || ""; size: 12; wrapMode: Text.WrapAnywhere }
                                Txt { text: qsTr("Created"); color: AppStyle.faint; size: 12 }
                                Txt { text: host.humanDate(view.selected?.created, false); size: 12 }
                                Txt { text: qsTr("Version"); color: AppStyle.faint; size: 12; visible: !!view.selected?.version }
                                Txt { text: view.selected?.version || ""; size: 12; visible: !!view.selected?.version }
                                Txt { text: qsTr("Profile ID"); color: AppStyle.faint; size: 12 }
                                Txt { text: view.selected?.id || ""; size: 12; font.family: AppStyle.mono }
                            }
                            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: AppStyle.border }
                            RowLayout {
                                visible: view.selected?.content !== "omarchy-theme"
                                Layout.fillWidth: true
                                Txt { text: qsTr("File mappings"); strong: true; Layout.fillWidth: true }
                                UiButton {
                                    text: qsTr("Add"); glyph: "plus"; quiet: true
                                    enabled: view.ready && view.selected.kind !== "stock"
                                    onClicked: host.form("mapping", qsTr("Add mapping"), {id: host.profileId, folder: host.profileDetails.folder})
                                }
                            }
                            Txt {
                                Layout.fillWidth: true; wrapMode: Text.Wrap
                                visible: view.selected?.content !== "omarchy-theme" && !(host.profileDetails.mappings || []).length
                                text: qsTr("Add a mapping from a profile file or folder to a path in your home directory.")
                                size: 12; color: AppStyle.muted
                            }
                            Repeater {
                                model: host.profileDetails.mappings || []
                                delegate: RowLayout {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    Icon { name: "files"; Layout.preferredWidth: 16; Layout.preferredHeight: 16 }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Txt { text: modelData.destination; Layout.fillWidth: true; elide: Text.ElideMiddle; size: 12; strong: true }
                                        Txt { text: modelData.source; Layout.fillWidth: true; elide: Text.ElideMiddle; size: 11; color: AppStyle.faint }
                                    }
                                    UiButton {
                                        glyph: "close"; hint: qsTr("Remove mapping"); quiet: true
                                        visible: view.selected?.kind !== "stock"; enabled: view.ready
                                        onClicked: host.confirm(qsTr("Remove mapping?"), modelData.source + " → ~/" + modelData.destination,
                                                                "unmap", {id: host.profileId, index: index}, qsTr("Remove mapping"))
                                    }
                                }
                            }
                            Txt {
                                visible: (host.profileDetails.suggestions || []).length > 0
                                text: qsTr("Discovered mappings")
                                strong: true; size: 13
                                Layout.topMargin: 9
                            }
                            Repeater {
                                model: host.profileDetails.suggestions || []
                                delegate: RowLayout {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Txt { text: modelData.destination; Layout.fillWidth: true; elide: Text.ElideMiddle; size: 12 }
                                        Txt { text: modelData.source; Layout.fillWidth: true; elide: Text.ElideMiddle; size: 11; color: AppStyle.faint }
                                    }
                                    UiButton {
                                        text: qsTr("Add"); glyph: "plus"; quiet: true; enabled: view.ready
                                        onClicked: backend.run("mapping", {id: host.profileId, source: modelData.source,
                                                               destination: modelData.destination})
                                    }
                                }
                            }
                        }
                    }
                }
                Txt { visible: !view.selected; anchors.centerIn: parent; text: qsTr("Select a profile to view its details"); color: AppStyle.muted }
            }
        }
    }

    Menu {
        id: menu
        objectName: "profile-actions-menu"
        MenuItem {
            objectName: "preview-button"
            text: view.selected?.content === "omarchy-theme" ? qsTr("Preview theme") : qsTr("Preview switch")
            enabled: view.canSwitch(view.selected)
            onTriggered: host.preview("activate", host.profileId)
        }
        MenuItem {
            objectName: "profile-inspect-item"
            text: qsTr("Inspect files")
            enabled: view.ready
            onTriggered: host.showConfigs(host.profileId)
        }
        MenuItem {
            text: qsTr("Restore original stock…")
            visible: view.selected?.kind === "stock"
            enabled: view.canSwitch(view.selected)
            onTriggered: host.preview("stock", host.profileId)
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Compare profiles…")
            enabled: view.ready && host.profiles.some(p => p.id !== view.selected.id && p.kind !== "invalid"
                                    && (p.content === "omarchy-theme") === (view.selected.content === "omarchy-theme"))
            onTriggered: host.form("compare", qsTr("Compare profiles"), {id: host.profileId, name: view.selected.name})
        }
        MenuItem {
            text: qsTr("Set as default")
            enabled: view.ready && !view.selected?.default
            onTriggered: backend.run("default", {id: host.profileId})
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Rename or edit description…"); enabled: view.ready
            onTriggered: host.form("rename", qsTr("Edit profile"), {id: host.profileId, name: view.selected.name, description: view.selected.description})
        }
        MenuItem {
            text: qsTr("Duplicate…"); enabled: view.ready
            onTriggered: host.form("duplicate", qsTr("Duplicate profile"), {id: host.profileId, name: qsTr("%1 copy").arg(view.selected.name)})
        }
        MenuItem {
            text: qsTr("Capture a live file…")
            enabled: view.ready && view.selected?.kind !== "stock" && !view.selected?.legacy
            onTriggered: host.form("attach", qsTr("Capture a live file"), {id: host.profileId})
        }
        MenuItem {
            text: qsTr("Export…"); enabled: view.ready
            onTriggered: host.form("export", qsTr("Export profile"), {id: host.profileId, source: host.settings.exportFolder || backend.home(), name: view.selected.name})
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Remove from library…")
            enabled: view.ready && view.selected?.kind !== "stock" && !view.selected?.active
            onTriggered: host.confirm(qsTr("Remove profile?"), qsTr("Hide %1 from the library. Its source files will stay in storage.").arg(view.selected.name),
                                      "delete", {id: host.profileId}, qsTr("Remove profile"))
        }
    }
}
