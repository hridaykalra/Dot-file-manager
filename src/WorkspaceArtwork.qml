import QtQuick

Canvas {
    id: artwork
    property string seed
    property color ink: AppStyle.accent
    property color ground: AppStyle.field
    property color line: AppStyle.border
    property bool hero: false
    onSeedChanged: requestPaint()
    onInkChanged: requestPaint()
    onGroundChanged: requestPaint()
    onLineChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()

    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        if (width < 1 || height < 1) return
        const hash = seed.split("").reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 997, 7)
        const cx = width * (hero ? 0.55 : 0.56)
        const cy = height * (hero ? 0.50 : 0.51)
        const unit = Math.min(width * 0.87, height * (hero ? 1.42 : 2.38))
        function tint(alpha) { return Qt.rgba(ink.r, ink.g, ink.b, alpha) }
        function rounded(x, y, w, h, radius, fill, stroke) {
            ctx.beginPath()
            ctx.roundedRect(x, y, w, h, radius, radius)
            ctx.fillStyle = fill
            ctx.fill()
            if (stroke) {
                ctx.strokeStyle = stroke
                ctx.stroke()
            }
        }
        const bloom = ctx.createRadialGradient(cx, cy, 0, cx, cy, unit * 0.72)
        bloom.addColorStop(0, tint(hero ? 0.28 : 0.21))
        bloom.addColorStop(1, tint(0))
        ctx.fillStyle = bloom
        ctx.fillRect(0, 0, width, height)

        const grid = hero ? 16 : 10
        for (let x = cx % grid; x < width; x += grid) {
            for (let y = cy % grid; y < height; y += grid) {
                const distance = Math.hypot((x - cx) * 0.78, y - cy)
                if (distance < unit * 0.66) {
                    ctx.fillStyle = tint(0.40 - distance / (unit * 2))
                    ctx.fillRect(x, y, 1, 1)
                }
            }
        }

        ctx.save()
        ctx.translate(cx, cy)
        ctx.rotate(hash % 2 ? -0.085 : 0.075)
        ctx.lineWidth = hero ? 1.15 : 0.8
        const panelHeight = unit * 0.51
        rounded(-unit * 0.35, -panelHeight * 0.68, unit * 0.76, panelHeight, 9, ground, tint(0.26))
        rounded(-unit * 0.46, -panelHeight * 0.44, unit * 0.84, panelHeight, 9, ground, tint(0.64))
        const left = -unit * 0.46
        const top = -panelHeight * 0.44
        const bar = panelHeight * 0.18
        ctx.beginPath()
        ctx.moveTo(left, top + bar)
        ctx.lineTo(left + unit * 0.84, top + bar)
        ctx.strokeStyle = line
        ctx.stroke()
        for (let dot = 0; dot < 3; ++dot) {
            ctx.beginPath()
            ctx.arc(left + unit * (0.044 + dot * 0.026), top + bar / 2, hero ? 2.2 : 1.25, 0, Math.PI * 2)
            ctx.fillStyle = tint(0.70 - dot * 0.17)
            ctx.fill()
        }
        const split = hash % 3 === 0 ? 0.27 : 0.20
        rounded(left + unit * 0.025, top + bar + unit * 0.027, unit * split, panelHeight * 0.67, 4, tint(0.10), null)
        for (let row = 0; row < 5; ++row) {
            const py = top + bar + unit * (0.063 + row * 0.053)
            const indent = row % 3 === 1 ? 0.033 : 0
            const length = unit * (0.16 + ((hash + 29 * row) % 8) * 0.032)
            rounded(left + unit * (split + 0.075 + indent), py, length, hero ? 2.5 : 1.5, 1, tint(0.25 + (row % 3) * 0.14), null)
            if (row < 4)
                rounded(left + unit * 0.055, py, unit * (row % 2 ? 0.095 : 0.12), hero ? 2 : 1.2, 1, tint(row === 0 ? 0.7 : 0.31), null)
        }
        ctx.restore()
    }
}
