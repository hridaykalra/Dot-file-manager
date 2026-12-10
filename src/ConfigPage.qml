import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: view
    objectName: "configuration-page"
    required property var host
    property var choice: [{id: "", name: qsTr("Live configuration")}, ...host.profiles.filter(p => p.kind !== "invalid")]
    property var selected: null
    readonly property var categories: [qsTr("All categories"), ...Array.from(new Set(host.configRows.map(row => row.category))).sort()]
    readonly property var files: host.configRows.filter(row =>
        (categoryFilter.currentIndex <= 0 || row.category === categoryFilter.currentText)
        && host.match([row.path, row.category, row.status, row.reason].join(" "), host.query))
    function edit(row) {
        if (row?.editable && !backend.busy)
            backend.run("edit-file", {id: host.configId, path: row.path})
    }
    Connections {
        target: backend
        function onResult(command, payload) {
            if (command === "configs" && payload.id === host.configId && view.selected)
                view.selected = payload.files.find(row => row.path === view.selected.path) || null
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: AppStyle.margin
        spacing: 14
        Heading {
            Layout.fillWidth: true
            title: qsTr("Configurations")
            summary: qsTr("Edit configuration files, compare versions, and manage protection.")
        }
        RowLayout {
            Layout.fillWidth: true
            Picker {
                Layout.preferredWidth: 185
                model: view.choice; textRole: "name"; valueRole: "id"
                currentIndex: Math.max(0, view.choice.findIndex(p => p.id === host.configId))
                onActivated: { view.selected = null; host.showConfigs(currentValue) }
                enabled: !backend.busy
                Accessible.name: qsTr("Configuration source")
            }
            Picker {
                id: categoryFilter
                Layout.preferredWidth: 160
                model: view.categories
                Accessible.name: qsTr("Category filter")
            }
            Item { Layout.fillWidth: true }
            Txt { text: view.files.length === 1 ? qsTr("1 file") : qsTr("%1 files").arg(view.files.length); size: 12; color: AppStyle.faint }
        }
        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 7
                spacing: 0
                RowLayout {
                    Layout.fillWidth: true
                    Layout.margins: 9
                    Txt { text: qsTr("File"); Layout.fillWidth: true; size: 11; strong: true; color: AppStyle.faint }
                    Txt { text: qsTr("Management"); Layout.preferredWidth: 105; size: 11; strong: true; color: AppStyle.faint }
                    Txt { text: qsTr("Live status"); Layout.preferredWidth: 95; size: 11; strong: true; color: AppStyle.faint }
                }
                ListView {
                    id: listing
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: view.files
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Button {
                        id: fileRow
                        required property var modelData
                        width: ListView.view.width
                        height: AppStyle.rowHeight
                        hoverEnabled: true
                        checkable: true
                        checked: view.selected?.path === modelData.path
                        Accessible.name: modelData.path
                        onClicked: view.selected = modelData
                        onDoubleClicked: view.edit(modelData)
                        Keys.onReturnPressed: {
                            if (modelData.editable) view.edit(modelData)
                            else if (!backend.busy && modelData.status !== "Unavailable") host.diff(modelData.path, "", host.configId)
                        }
                        background: Rectangle {
                            radius: 8
                            color: fileRow.checked || fileRow.hovered ? AppStyle.hover : "transparent"
                            border.color: fileRow.activeFocus ? AppStyle.focus : "transparent"
                        }
                        contentItem: RowLayout {
                            spacing: 8
                            Icon { name: fileRow.modelData.reason ? "shield" : "files"; Layout.preferredWidth: 16; Layout.preferredHeight: 16 }
                            ColumnLayout {
                                Layout.fillWidth: true
                                Txt { Layout.fillWidth: true; text: fileRow.modelData.path.split("/").pop(); elide: Text.ElideRight; strong: true; size: 13 }
                                Txt {
                                    Layout.fillWidth: true; text: "~/" + fileRow.modelData.path + "  ·  " + fileRow.modelData.category
                                    elide: Text.ElideMiddle; color: AppStyle.faint; size: 11
                                }
                            }
                            Txt {
                                text: fileRow.modelData.reason ? qsTr("Protected") : fileRow.modelData.managed ? qsTr("Managed") : qsTr("Unmanaged")
                                Layout.preferredWidth: 105; color: fileRow.modelData.managed ? AppStyle.focus : AppStyle.muted; size: 12
                            }
                            Item {
                                Layout.preferredWidth: 87; Layout.preferredHeight: 23
                                Badge { label: fileRow.modelData.status; ink: host.statusInk(label) }
                            }
                        }
                        TapHandler {
                            acceptedButtons: Qt.RightButton
                            onTapped: { view.selected = fileRow.modelData; rowMenu.popup() }
                        }
                    }
                    Txt {
                        visible: !listing.count
                        anchors.centerIn: parent; color: AppStyle.muted
                        text: backend.busy ? qsTr("Reading configurations…") : qsTr("No configurations match this view")
                    }
                }
            }
        }
        Panel {
            Layout.fillWidth: true
            visible: !!view.selected
            implicitHeight: footer.implicitHeight + 20
            RowLayout {
                id: footer
                anchors.fill: parent; anchors.margins: 10
                spacing: 8
                ColumnLayout {
                    Layout.fillWidth: true
                    Txt {
                        Layout.fillWidth: true
                        text: view.selected?.path || ""
                        size: 12; strong: true; elide: Text.ElideMiddle
                    }
                    Txt {
                        Layout.fillWidth: true
                        text: view.selected?.reason || view.selected?.owner || ""
                        size: 11; color: AppStyle.faint; elide: Text.ElideRight
                    }
                }
                UiButton {
                    glyph: "diff"; text: host.configId ? qsTr("Compare with live") : qsTr("Read file")
                    enabled: !backend.busy && view.selected?.status !== "Unavailable"
                    onClicked: host.diff(view.selected.path, "", host.configId)
                }
                UiButton {
                    objectName: "config-edit-button"
                    glyph: "edit"; text: qsTr("Edit file"); primary: true
                    visible: !!view.selected?.editable
                    enabled: !backend.busy
                    onClicked: view.edit(view.selected)
                }
                UiButton { glyph: "more"; hint: qsTr("File actions"); enabled: !backend.busy; onClicked: rowMenu.popup() }
            }
        }
    }
    Menu {
        id: rowMenu
        MenuItem {
            text: qsTr("Edit file"); enabled: !!view.selected?.editable && !backend.busy
            onTriggered: view.edit(view.selected)
        }
        MenuItem {
            text: qsTr("Protect this path"); enabled: !!view.selected && !view.selected.reason && !backend.busy
            onTriggered: backend.run("protect", {path: view.selected.path})
        }
        MenuItem {
            text: view.selected?.included ? qsTr("Exclude from profile") : qsTr("Include in profile")
            enabled: !!host.configId && !!view.selected?.source && !view.selected?.reason && !backend.busy
            onTriggered: backend.run("enabled", {id: host.configId, path: view.selected.path, enabled: !view.selected.included})
        }
    }
}
