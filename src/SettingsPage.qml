import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id: view
    required property var host
    clip: true
    contentWidth: availableWidth
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    property var defaults: [{id: "", name: qsTr("Automatic")}, ...host.profiles.filter(p => p.kind !== "invalid")]

    ColumnLayout {
        width: view.availableWidth
        spacing: 0
        ColumnLayout {
            Layout.fillWidth: true
            Layout.margins: AppStyle.margin
            spacing: 17
            RowLayout {
                Layout.fillWidth: true
                Heading { Layout.fillWidth: true; title: qsTr("Settings"); summary: qsTr("Customize the app and set rules for file protection.") }
                UiButton {
                    text: qsTr("Save settings"); glyph: "check"; primary: true; enabled: !backend.busy
                    onClicked: backend.run("settings", {
                        theme: themeBox.currentText, accent: accent.text.trim(), density: density.currentText,
                        animations: motion.checked, exclusions: exclusions.text, default: defaultBox.currentValue,
                        capture: captureCurrent.checked, exportFolder: exportFolder.text.trim(), autoMap: autoMap.checked,
                        backupScope: scope.currentIndex === 1 ? "live" : "managed"
                    })
                }
            }
            Panel {
                Layout.fillWidth: true
                implicitHeight: appearance.implicitHeight + 32
                ColumnLayout {
                    id: appearance
                    anchors.fill: parent; anchors.margins: 16
                    spacing: 10
                    Txt { text: qsTr("Appearance"); size: 17; strong: true }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; columnSpacing: 18; rowSpacing: 8
                        Txt { text: qsTr("Theme"); Layout.fillWidth: true }
                        Picker {
                            id: themeBox
                            Layout.preferredWidth: 190
                            model: ["Dark", "Midnight", "Light", "Omarchy"]
                            currentIndex: Math.max(0, model.indexOf(host.settings.theme || "Dark"))
                            Accessible.name: qsTr("Theme")
                        }
                        Txt { text: qsTr("Accent override"); Layout.fillWidth: true }
                        Field {
                            id: accent
                            text: host.settings.accent || ""
                            placeholderText: qsTr("#RRGGBB · optional")
                            Layout.preferredWidth: 190
                        }
                        Txt { text: qsTr("Interface density"); Layout.fillWidth: true }
                        Picker {
                            id: density
                            Layout.preferredWidth: 190
                            model: ["Comfortable", "Compact"]
                            currentIndex: host.settings.density === "Compact" ? 1 : 0
                            Accessible.name: qsTr("Interface density")
                        }
                        Txt { text: qsTr("Animations"); Layout.fillWidth: true }
                        Toggle { id: motion; checked: host.settings.animations !== false; Accessible.name: qsTr("Animations") }
                    }
                }
            }
            Panel {
                Layout.fillWidth: true
                implicitHeight: workflow.implicitHeight + 32
                ColumnLayout {
                    id: workflow
                    anchors.fill: parent; anchors.margins: 16
                    spacing: 10
                    Txt { text: qsTr("Profiles and backups"); size: 17; strong: true }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; columnSpacing: 18; rowSpacing: 8
                        Txt { text: qsTr("Default profile"); Layout.fillWidth: true }
                        Picker {
                            id: defaultBox
                            Layout.preferredWidth: 215
                            model: view.defaults; textRole: "name"; valueRole: "id"
                            currentIndex: Math.max(0, view.defaults.findIndex(p => p.id === host.settings.default))
                            Accessible.name: qsTr("Default profile")
                        }
                        Txt { text: qsTr("Default manual backup scope"); Layout.fillWidth: true }
                        Picker {
                            id: scope
                            Layout.preferredWidth: 215
                            model: [qsTr("Active profile"), qsTr("Discovered live files")]
                            currentIndex: host.settings.backupScope === "live" ? 1 : 0
                            Accessible.name: qsTr("Default manual backup scope")
                        }
                        Txt { text: qsTr("Capture live files for new profiles"); Layout.fillWidth: true }
                        Toggle { id: captureCurrent; checked: host.settings.capture !== false; Accessible.name: qsTr("Capture live files for new profiles") }
                        Txt { text: qsTr("Add discovered mappings on import"); Layout.fillWidth: true }
                        Toggle { id: autoMap; checked: host.settings.autoMap !== false; Accessible.name: qsTr("Add discovered mappings on import") }
                        Txt { text: qsTr("Default export folder"); Layout.fillWidth: true }
                        Field {
                            id: exportFolder
                            Layout.preferredWidth: 215
                            text: host.settings.exportFolder || ""
                            placeholderText: backend.home()
                        }
                    }
                    Txt {
                        Layout.fillWidth: true; wrapMode: Text.Wrap
                        text: qsTr("Switches and restores always create an automatic backup. You can choose a different scope for any manual backup.")
                        color: AppStyle.muted; size: 12
                    }
                }
            }
            Panel {
                Layout.fillWidth: true
                implicitHeight: rules.implicitHeight + 32
                ColumnLayout {
                    id: rules
                    anchors.fill: parent; anchors.margins: 16
                    spacing: 9
                    Txt { text: qsTr("File protection"); size: 17; strong: true }
                    Txt {
                        Layout.fillWidth: true
                        text: qsTr("Enter one home-relative path or wildcard per line, for example .config/hypr/*.local.lua.")
                        wrapMode: Text.Wrap; color: AppStyle.muted; size: 12
                    }
                    ScrollView {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 103
                        clip: true
                        background: Rectangle { radius: 8; color: AppStyle.field; border.color: exclusions.activeFocus ? AppStyle.focus : AppStyle.border }
                        TextArea {
                            id: exclusions
                            color: AppStyle.text
                            font.family: AppStyle.mono
                            font.pixelSize: 12
                            placeholderText: ".config/hypr/local.lua"
                            placeholderTextColor: AppStyle.faint
                            text: (host.settings.exclusions || []).join("\n")
                            Accessible.name: qsTr("Protected paths")
                        }
                    }
                    Txt { text: qsTr("Built-in protections"); strong: true; size: 12 }
                    Txt {
                        Layout.fillWidth: true; wrapMode: Text.WrapAnywhere; color: AppStyle.faint; size: 11
                        text: (host.overview.protected || []).join("  ·  ")
                    }
                    Txt {
                        visible: (host.overview.removed || []).length > 0
                        text: qsTr("Removed profiles")
                        strong: true; size: 12
                    }
                    Repeater {
                        model: host.overview.removed || []
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Txt { Layout.fillWidth: true; text: modelData.name; elide: Text.ElideRight }
                            UiButton {
                                text: qsTr("Return to library"); enabled: !backend.busy
                                onClicked: backend.run("recoverProfile", {id: modelData.id})
                            }
                        }
                    }
                }
            }
        }
    }
}
