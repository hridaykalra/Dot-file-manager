import QtQuick

Canvas {
    id: canvas
    property string seed: "dot"
    property color ink: AppStyle.accent
    property bool large: false
    implicitWidth: 44
    implicitHeight: 44
    onSeedChanged: requestPaint()
    onInkChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        const cx = width / 2, cy = height / 2, s = Math.min(width, height)
        const hash = seed.split("").reduce((v, c) => (v * 17 + c.charCodeAt(0)) % 991, 0)
        if (large) {
            const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, s * 0.63)
            glow.addColorStop(0, Qt.rgba(ink.r, ink.g, ink.b, 0.18))
            glow.addColorStop(1, Qt.rgba(ink.r, ink.g, ink.b, 0))
            ctx.fillStyle = glow
            ctx.fillRect(0, 0, width, height)
            ctx.strokeStyle = Qt.rgba(ink.r, ink.g, ink.b, 0.15)
            ctx.lineWidth = 1
            for (let x = cx % 19; x < width; x += 19) {
                for (let y = cy % 19; y < height; y += 19) {
                    if (Math.hypot((x - cx) * 0.7, y - cy) < s * 0.48)
                        ctx.strokeRect(x, y, 0.6, 0.6)
                }
            }
            ctx.save()
            ctx.translate(cx, cy)
            ctx.rotate(-0.27)
            ctx.scale(1.5, 0.72)
            for (let i = 0; i < 4; ++i) {
                ctx.beginPath()
                ctx.strokeStyle = Qt.rgba(ink.r, ink.g, ink.b, 0.45 - i * 0.075)
                ctx.arc(0, 0, s * (0.235 + 0.058 * i), 0, Math.PI * 2)
                ctx.stroke()
            }
            ctx.restore()
            ctx.fillStyle = ink
            for (let i = 0; i < 4; ++i) {
                ctx.beginPath()
                ctx.arc(cx + (i % 2 ? -1 : 1) * s * (0.34 + i * 0.065),
                        cy + (i < 2 ? 1 : -1) * s * (0.14 - 0.047 * i), i === 0 ? 3.5 : 1.9, 0, 7)
                ctx.fill()
            }
        } else {
            ctx.fillStyle = Qt.rgba(ink.r, ink.g, ink.b, 0.12)
            ctx.beginPath()
            ctx.roundedRect(0, 0, width, height, 10, 10)
            ctx.fill()
        }
        ctx.translate(cx, cy)
        ctx.rotate(large ? -0.06 : (hash % 5 - 2) * 0.12)
        ctx.lineWidth = large ? 1.6 : 1.25
        for (let i = 2; i >= 0; --i) {
            const x = s * (large ? 0.155 : 0.29)
            const y = s * (large ? 0.078 : 0.135)
            const level = (i - 1) * y * 0.70
            ctx.beginPath()
            ctx.moveTo(-x, level)
            ctx.lineTo(0, level - y)
            ctx.lineTo(x, level)
            ctx.lineTo(0, level + y)
            ctx.closePath()
            ctx.fillStyle = Qt.rgba(ink.r, ink.g, ink.b, 0.14 + (2 - i) * 0.065)
            ctx.strokeStyle = Qt.rgba(ink.r, ink.g, ink.b, 0.55 + (2 - i) * 0.18)
            ctx.fill()
            ctx.stroke()
        }
        ctx.fillStyle = ink
        ctx.beginPath()
        ctx.arc(0, -s * (large ? 0.09 : 0.14), large ? 3.0 : 1.8, 0, Math.PI * 2)
        ctx.fill()
    }
}
