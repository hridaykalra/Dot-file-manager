import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: manager
    objectName: "plugin-dialog"
    required property var host
    property string profileId
    property string profileName
    property string category: "plugin"
    property var inventory: null
    property var plan: null
    property string request
    readonly property var rows: (inventory?.rows || []).filter(row => row.kind === category)
    anchors.centerIn: parent
    width: Math.min(650, host.width - 36)
    height: Math.min(590, host.height - 42)
    modal: true
    padding: 16
    closePolicy: Popup.CloseOnEscape
    background: Panel {}

    function openFor(id, name) {
        profileId = id
        profileName = name
        category = "plugin"
        inventory = null
        open()
        send("plugin-list", {id: id})
    }
    onCategoryChanged: componentList.positionViewAtBeginning()
    function send(command, args) {
        if (backend.busy)
            return
        request = command
        backend.run(command, args)
    }
    function applyPlan() {
        const args = plan.category ? {id: profileId, category: plan.category, token: plan.token}
                                   : {id: profileId, key: plan.key, enabled: plan.enabled, token: plan.token}
        plan = null
        send("plugin-apply", args)
    }

    Connections {
        target: backend
        function onResult(command, payload) {
            if (command !== manager.request || payload.id !== manager.profileId)
                return
            manager.request = ""
            if (!manager.visible)
                return
            if (command === "plugin-plan") {
                if (!payload.token)
                    return
                manager.plan = payload
                if (payload.category || payload.related.length)
                    dependencies.open()
                else
                    manager.applyPlan()
            } else {
                manager.inventory = payload
            }
        }
        function onFailed() {
            if (manager.request) {
                manager.request = ""
                manager.inventory = null
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: 12
        Txt {
            text: qsTr("Plugins and widgets")
            size: 23; strong: true
        }
        Txt {
            Layout.fillWidth: true
            text: manager.profileName
            color: AppStyle.muted; elide: Text.ElideRight
        }
        Txt {
            Layout.fillWidth: true
            visible: !!manager.inventory && !manager.inventory.reason
            text: manager.inventory?.live ? qsTr("Changes apply to the active desktop.")
                                       : qsTr("Changes apply when you switch to this profile.")
            size: 12; color: AppStyle.faint; wrapMode: Text.Wrap
        }
        RowLayout {
            Layout.fillWidth: true
            UiButton {
                objectName: "plugins-tab"
                text: qsTr("Plugins"); primary: manager.category === "plugin"
                hint: qsTr("Show the bar and shell plugins for this profile.")
                onClicked: manager.category = "plugin"
            }
            UiButton {
                objectName: "widgets-tab"
                text: qsTr("Widgets"); primary: manager.category === "widget"
                hint: qsTr("Show widgets that can be placed on the bar or in its tray.")
                onClicked: manager.category = "widget"
            }
            Item { Layout.fillWidth: true }
            UiButton {
                objectName: "restore-component-defaults"
                text: qsTr("Restore defaults")
                hint: manager.category === "plugin" ? qsTr("Restore this profile’s original plugin settings and bar selection.")
                                                   : qsTr("Restore this profile’s original widget positions and settings.")
                enabled: !!manager.inventory && !manager.inventory.reason && !backend.busy
                onClicked: manager.send("plugin-plan", {id: manager.profileId, category: manager.category})
            }
            UiButton {
                glyph: "refresh"; hint: qsTr("Reload the current plugin and widget settings.")
                quiet: true; enabled: !backend.busy
                onClicked: manager.send("plugin-list", {id: manager.profileId})
            }
        }
        Txt {
            Layout.fillWidth: true
            visible: !manager.rows.length
            text: manager.request ? qsTr("Loading components…")
                  : manager.inventory ? (manager.inventory.reason || qsTr("No components in this tab."))
                  : qsTr("Refresh to load the component list.")
            color: AppStyle.muted; wrapMode: Text.Wrap
        }
        ListView {
            id: componentList
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 6
            clip: true
            model: manager.rows
            ScrollBar.vertical: ScrollBar {}
            delegate: Panel {
                id: row
                required property var modelData
                width: ListView.view.width - 12
                implicitHeight: componentDetails.implicitHeight + 20
                height: implicitHeight
                color: AppStyle.raised
                RowLayout {
                    id: componentDetails
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 10
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 3
                        Txt { Layout.fillWidth: true; text: row.modelData.name; strong: true; wrapMode: Text.Wrap }
                        Txt {
                            Layout.fillWidth: true
                            visible: text.length > 0
                            text: row.modelData.reason || row.modelData.description
                                  || (row.modelData.name !== row.modelData.id ? row.modelData.id : "")
                            size: 12; color: AppStyle.muted; wrapMode: Text.Wrap
                        }
                    }
                    Toggle {
                        objectName: row.modelData.key
                        Layout.preferredWidth: 38
                        Accessible.name: row.modelData.name
                        checked: row.modelData.enabled
                        enabled: !backend.busy && !row.modelData.reason
                        hint: row.modelData.bar
                              ? (row.modelData.enabled ? qsTr("Switch back to the previous or original bar.")
                                                       : qsTr("Select this bar for this profile."))
                              : (row.modelData.enabled ? qsTr("Turn this component off for this profile.")
                                                       : qsTr("Turn this component on for this profile."))
                        onToggled: {
                            const desired = checked
                            checked = Qt.binding(() => row.modelData.enabled)
                            manager.send("plugin-plan", {id: manager.profileId, key: row.modelData.key, enabled: desired})
                        }
                    }
                }
            }
        }
        UiButton {
            text: qsTr("Close")
            hint: qsTr("Close the component manager. Confirmed changes are already saved.")
            Layout.alignment: Qt.AlignRight
            onClicked: manager.close()
        }
    }

    Dialog {
        id: dependencies
        objectName: "plugin-dependencies"
        anchors.centerIn: Overlay.overlay
        width: Math.min(500, manager.host.width - 44)
        modal: true
        closePolicy: Popup.CloseOnEscape
        padding: 16
        background: Panel {}
        contentItem: ColumnLayout {
            spacing: 12
            Txt {
                Layout.fillWidth: true
                text: manager.plan?.category === "plugin" ? qsTr("Restore plugin defaults?")
                      : manager.plan?.category === "widget" ? qsTr("Restore widget defaults?")
                      : manager.plan?.bar ? qsTr("Switch the active bar?")
                      : manager.plan?.enabled ? qsTr("Enable required components?") : qsTr("Disable dependent components?")
                size: 19; strong: true; wrapMode: Text.Wrap
            }
            Txt {
                Layout.fillWidth: true
                text: manager.plan?.category === "plugin"
                      ? qsTr("Restore the plugins and bar selection from this profile’s original files. Any affected components are listed below.")
                      : manager.plan?.category === "widget"
                      ? qsTr("Restore widget settings and positions from this profile’s original files. Any affected components are listed below.")
                      : manager.plan?.bar ? qsTr("Omarchy uses one bar at a time. Review the related changes before switching.")
                      : manager.plan?.enabled
                      ? qsTr("%1 needs the following components. Enable them too?").arg(manager.plan.name)
                      : qsTr("These components depend on %1 and may stop working. Disable them too?").arg(manager.plan?.name || "")
                color: AppStyle.muted; wrapMode: Text.Wrap
            }
            ScrollView {
                Layout.fillWidth: true
                visible: !!manager.plan?.related.length
                Layout.preferredHeight: Math.min(dependencyNames.implicitHeight + 8, 190)
                contentWidth: availableWidth
                clip: true
                Txt {
                    id: dependencyNames
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: (manager.plan?.related || []).map(row =>
                        "•  " + (row.target ? qsTr("Enable %1") : qsTr("Disable %1")).arg(
                            (row.kind === "widget" ? qsTr("%1 (widget)") : qsTr("%1 (plugin)")).arg(row.name))
                    ).join("\n")
                }
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                UiButton {
                    objectName: "plugin-cancel-dependencies"
                    text: qsTr("Cancel")
                    hint: qsTr("Keep the current settings.")
                    onClicked: dependencies.close()
                }
                UiButton {
                    objectName: "plugin-confirm-dependencies"
                    text: manager.plan?.category ? qsTr("Restore defaults")
                          : manager.plan?.bar ? qsTr("Switch bar")
                          : manager.plan?.enabled ? qsTr("Enable all") : qsTr("Disable all")
                    hint: qsTr("Apply the proposed changes to this profile.")
                    primary: !danger; danger: !manager.plan?.enabled && !manager.plan?.category && !manager.plan?.bar
                    enabled: !backend.busy
                    onClicked: {
                        dependencies.close()
                        manager.applyPlan()
                    }
                }
            }
        }
    }
}
