import QtQuick
import QtQuick.Controls

Switch {
    id: toggle
    property string hint
    Accessible.description: hint
    opacity: enabled ? 1 : 0.55
    hoverEnabled: true
    ToolTip.visible: hovered && hint.length > 0
    ToolTip.text: hint
    ToolTip.delay: 550
    implicitHeight: 30
    leftPadding: 0
    indicator: Rectangle {
        implicitWidth: 38; implicitHeight: 22; radius: 11
        x: toggle.leftPadding
        y: (toggle.height - height) / 2
        color: toggle.checked ? AppStyle.accent : AppStyle.field
        border.color: toggle.activeFocus ? AppStyle.focus : toggle.checked ? AppStyle.accent : AppStyle.border
        Rectangle {
            width: 14; height: 14; radius: 7
            y: 4; x: toggle.checked ? 20 : 4
            color: toggle.checked ? AppStyle.accentInk : AppStyle.muted
            Behavior on x { enabled: AppStyle.animations; NumberAnimation { duration: 105 } }
        }
    }
}
