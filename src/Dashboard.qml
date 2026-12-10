import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id: dashboard
    required property var host
    property var usage: ({})
    property bool readingUsage: false
    property bool needsRefresh: true
    readonly property var liveFiles: usage.files || []
    readonly property var categories: managedCategories(liveFiles)
    readonly property int managedCount: categories.reduce((total, category) => total + category.count, 0)
    clip: true
    contentWidth: availableWidth
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

    function managedCategories(files) {
        const counts = {}
        for (const file of files) {
            if (file.managed)
                counts[file.category] = (counts[file.category] || 0) + 1
        }
        return Object.keys(counts).map(name => ({name: name, count: counts[name]}))
            .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
    }
    function refreshUsage() {
        if (!needsRefresh || backend.busy || !host.overview.profiles) return
        needsRefresh = false
        readingUsage = true
        backend.run("home-usage")
    }
    function formatBytes(value) {
        if (typeof value !== "number") return "—"
        const units = ["B", "KiB", "MiB", "GiB", "TiB"]
        let unit = 0
        while (value >= 1024 && unit < units.length - 1) {
            value /= 1024
            ++unit
        }
        return value.toLocaleString(Qt.locale(), "f", unit === 0 || value >= 100 ? 0 : 1) + " " + units[unit]
    }
    function categoryIcon(name) {
        if (name === "Window manager" || name === "Widgets") return "layers"
        if (name === "Shell" || name === "Terminal" || name === "Scripts") return "terminal"
        if (name === "System appearance") return "settings"
        return "files"
    }

    Component.onCompleted: Qt.callLater(refreshUsage)
    Connections {
        target: backend
        function onResult(command, payload) {
            if (command === "overview") dashboard.needsRefresh = true
            if (command === "home-usage") {
                dashboard.usage = payload
                dashboard.readingUsage = false
            }
            if (dashboard.needsRefresh) Qt.callLater(dashboard.refreshUsage)
        }
        function onFailed() {
            dashboard.readingUsage = false
            if (dashboard.needsRefresh) Qt.callLater(dashboard.refreshUsage)
        }
    }

    ColumnLayout {
        width: dashboard.availableWidth
        spacing: 0

        ColumnLayout {
            Layout.fillWidth: true
            Layout.margins: AppStyle.margin
            Layout.topMargin: AppStyle.compact ? 22 : 28
            spacing: 15

            Heading { Layout.fillWidth: true; title: qsTr("Home") }

            Panel {
                id: hero
                Layout.fillWidth: true
                Layout.preferredHeight: AppStyle.compact ? 182 : 214
                clip: true
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: AppStyle.panel }
                    GradientStop { position: 0.62; color: AppStyle.panel }
                    GradientStop {
                        position: 1
                        color: Qt.tint(AppStyle.panel, Qt.rgba(AppStyle.accent.r, AppStyle.accent.g, AppStyle.accent.b, AppStyle.light ? 0.12 : 0.13))
                    }
                }
                WorkspaceArtwork {
                    hero: true
                    seed: host.active?.id || "workspace"
                    ink: host.active ? host.tint(host.active.kind) : AppStyle.accent
                    anchors.top: parent.top; anchors.bottom: parent.bottom
                    anchors.right: parent.right; anchors.rightMargin: 6
                    width: parent.width * 0.48
                }
                ColumnLayout {
                    anchors.left: parent.left
                    anchors.leftMargin: 23
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width * 0.55
                    spacing: 8
                    RowLayout {
                        spacing: 7
                        Rectangle { width: 7; height: 7; radius: 4; color: host.active ? AppStyle.good : AppStyle.faint }
                        Txt { text: qsTr("Active profile"); color: AppStyle.muted; size: 12; strong: true }
                    }
                    Txt {
                        text: host.active?.name || qsTr("No profile applied")
                        size: hero.width >= 720 ? 36 : 27
                        strong: true; Layout.fillWidth: true; elide: Text.ElideRight
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 9
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            spacing: 3
                            Txt { text: qsTr("Mapped storage"); color: AppStyle.muted; size: 12 }
                            Txt {
                                Layout.fillWidth: true
                                text: dashboard.usage.id === (host.active?.id || "") ? dashboard.formatBytes(dashboard.usage.storage) : "—"
                                size: 23; strong: true; elide: Text.ElideRight
                            }
                            Txt { text: qsTr("Enabled profile files"); color: AppStyle.faint; size: 11; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                        Rectangle { Layout.preferredWidth: 1; Layout.preferredHeight: 40; color: AppStyle.border }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            spacing: 3
                            Txt { text: qsTr("Desktop RAM"); color: AppStyle.muted; size: 12 }
                            Txt {
                                Layout.fillWidth: true
                                text: dashboard.formatBytes(dashboard.usage.memory?.bytes)
                                size: 23; strong: true; elide: Text.ElideRight
                            }
                            Txt {
                                Layout.fillWidth: true
                                text: dashboard.usage.memory ? qsTr("Desktop services · %1").arg(dashboard.usage.memory.method)
                                    : dashboard.readingUsage ? qsTr("Measuring…") : qsTr("No session reading")
                                color: AppStyle.faint; size: 11; elide: Text.ElideRight
                            }
                            HoverHandler { id: ramHover }
                            ToolTip.visible: ramHover.hovered && !!dashboard.usage.memory
                            ToolTip.delay: 500
                            ToolTip.text: qsTr("Live memory for %1 in this desktop session.").arg((dashboard.usage.memory?.processes || []).join(", "))
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 3
                spacing: 12

                Panel {
                    id: configurationPanel
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    implicitHeight: configurationBody.implicitHeight + 24
                    ColumnLayout {
                        id: configurationBody
                        anchors.fill: parent; anchors.margins: 12
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Txt { text: qsTr("Managed configurations"); size: 16; strong: true; Layout.fillWidth: true; elide: Text.ElideRight }
                            UiButton { glyph: "chevron"; quiet: true; hint: qsTr("Open configurations"); onClicked: host.showConfigs("") }
                        }
                        Txt {
                            visible: dashboard.categories.length > 0
                            text: host.fileCount(dashboard.managedCount)
                            color: AppStyle.muted; size: 12
                        }
                        Repeater {
                            model: dashboard.categories
                            RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredHeight: 24
                                Icon { name: dashboard.categoryIcon(modelData.name); ink: AppStyle.focus; Layout.preferredWidth: 15; Layout.preferredHeight: 15 }
                                Txt { text: modelData.name; Layout.fillWidth: true; size: 12; elide: Text.ElideRight }
                                Rectangle {
                                    visible: configurationPanel.width > 320
                                    color: AppStyle.field; radius: 2
                                    Layout.preferredWidth: Math.min(56, configurationPanel.width * 0.14)
                                    Layout.preferredHeight: 4
                                    Rectangle {
                                        width: parent.width * modelData.count / dashboard.categories[0].count
                                        height: parent.height; radius: 2; color: AppStyle.focus; opacity: 0.65
                                    }
                                }
                                Txt { text: String(modelData.count); size: 12; strong: true; color: AppStyle.muted; Layout.leftMargin: 7 }
                            }
                        }
                        Txt {
                            visible: !dashboard.categories.length
                            text: dashboard.readingUsage ? qsTr("Reading managed files…") : host.overview.tracked
                                ? qsTr("No tracked files are currently eligible.")
                                : qsTr("Managed files appear here after you apply a profile.")
                            Layout.fillWidth: true; color: AppStyle.muted; size: 12; wrapMode: Text.Wrap
                        }
                        Item { Layout.fillHeight: true }
                    }
                }

                Panel {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    implicitHeight: backupBody.implicitHeight + 24
                    ColumnLayout {
                        id: backupBody
                        anchors.fill: parent; anchors.margins: 12
                        spacing: 7
                        RowLayout {
                            Layout.fillWidth: true
                            Txt { text: qsTr("Backups"); size: 16; strong: true; Layout.fillWidth: true }
                            UiButton { glyph: "chevron"; hint: qsTr("Open backup history"); quiet: true; onClicked: host.page = 3 }
                        }
                        Repeater {
                            model: host.backups.slice(0, 3)
                            RowLayout {
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true
                                Layout.preferredHeight: 34
                                Icon { name: "backup"; ink: index === 0 ? AppStyle.focus : AppStyle.faint; Layout.preferredWidth: 16; Layout.preferredHeight: 16 }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Txt { text: modelData.name; strong: index === 0; size: 12; Layout.fillWidth: true; elide: Text.ElideRight }
                                    Txt { text: host.humanDate(modelData.created, true); color: AppStyle.faint; size: 11; Layout.fillWidth: true; elide: Text.ElideRight }
                                }
                                Badge { visible: index === 0; label: qsTr("Latest"); ink: AppStyle.good }
                            }
                        }
                        Txt {
                            visible: !host.backups.length
                            text: qsTr("No backups yet. A recovery point is created before a configuration write.")
                            Layout.fillWidth: true; color: AppStyle.muted; size: 12; wrapMode: Text.Wrap
                        }
                        Item { Layout.fillHeight: true }
                    }
                }
            }

        }
    }
}
