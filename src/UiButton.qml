import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: action
    property string glyph
    property bool primary: false
    property bool quiet: false
    property bool danger: false
    property string hint
    hoverEnabled: true
    activeFocusOnTab: true
    leftPadding: text.length ? 13 : 9
    rightPadding: leftPadding
    topPadding: 6
    bottomPadding: 6
    implicitHeight: AppStyle.compact ? 33 : 37
    Accessible.name: text || hint
    Accessible.description: hint
    opacity: enabled ? 1 : 0.42
    ToolTip.visible: hovered && hint.length > 0
    ToolTip.text: hint
    ToolTip.delay: 650

    contentItem: RowLayout {
        spacing: 8
        Icon {
            visible: action.glyph.length > 0
            name: action.glyph
            Layout.preferredWidth: 16
            Layout.preferredHeight: 16
            ink: action.primary ? AppStyle.accentInk : action.danger ? AppStyle.bad : AppStyle.focus
        }
        Txt {
            visible: action.text.length > 0
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: action.text
            strong: true
            size: 13
            color: action.primary ? AppStyle.accentInk : action.danger ? AppStyle.bad : AppStyle.text
        }
    }
    background: Rectangle {
        radius: 8
        color: action.primary ? (action.hovered ? Qt.lighter(AppStyle.accent, 1.13) : AppStyle.accent)
                              : action.hovered || action.down ? AppStyle.hover : action.quiet ? "transparent" : AppStyle.raised
        border.color: action.activeFocus ? (action.primary ? AppStyle.text : AppStyle.focus) : action.primary || action.quiet ? "transparent" : AppStyle.border
        border.width: 1
        Behavior on color { enabled: AppStyle.animations; ColorAnimation { duration: 105 } }
    }
}
