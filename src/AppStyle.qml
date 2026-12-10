pragma Singleton
import QtQuick

QtObject {
    property string theme: "Dark"
    property bool compact: false
    property bool animations: true
    property color accent: "#b4a1ff"
    readonly property bool light: theme === "Light"
    readonly property bool midnight: theme === "Midnight"
    readonly property color canvas: light ? "#f0f1f7" : midnight ? "#090a12" : "#101119"
    readonly property color sidebar: light ? "#e8eaf2" : midnight ? "#0c0d17" : "#141520"
    readonly property color panel: light ? "#fafaff" : midnight ? "#121321" : "#191b29"
    readonly property color raised: light ? "#eeeff7" : midnight ? "#181b2c" : "#222437"
    readonly property color field: light ? "#e9eaf3" : "#111320"
    readonly property color hover: light ? "#e3e3f2" : "#272a41"
    readonly property color border: light ? "#d5d7e4" : "#2d3045"
    readonly property color text: light ? "#202337" : "#eef0ff"
    readonly property color muted: light ? "#545a72" : "#a4abc3"
    readonly property color faint: light ? "#606881" : "#838ba6"
    readonly property real luminance: accent.r * 0.2126 + accent.g * 0.7152 + accent.b * 0.0722
    readonly property color focus: light ? Qt.darker(accent, 1.7) : luminance < 0.42 ? Qt.tint(accent, "#77ffffff") : accent
    readonly property color accentInk: luminance < 0.45 ? "#ffffff" : "#141126"
    readonly property color good: light ? "#14734e" : "#80e2ba"
    readonly property color warn: light ? "#845400" : "#f0bc80"
    readonly property color bad: light ? "#9c2743" : "#ff9db0"
    readonly property int radius: 13
    readonly property int rowHeight: compact ? 47 : 57
    readonly property int margin: compact ? 25 : 34
    readonly property string sans: "Adwaita Sans"
    readonly property string mono: "Adwaita Mono"
}
