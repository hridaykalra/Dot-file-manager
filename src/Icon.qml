import QtQuick

Canvas {
    id: icon
    property string name
    property color ink: AppStyle.muted
    implicitWidth: 19
    implicitHeight: 19
    onNameChanged: requestPaint()
    onInkChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.scale(width / 24, height / 24)
        ctx.strokeStyle = ink
        ctx.lineWidth = 1.55
        ctx.lineJoin = "round"
        ctx.lineCap = "round"
        function line(points) {
            ctx.beginPath()
            ctx.moveTo(points[0], points[1])
            for (let i = 2; i < points.length; i += 2)
                ctx.lineTo(points[i], points[i + 1])
            ctx.stroke()
        }
        function ring(x, y, r) {
            ctx.beginPath()
            ctx.arc(x, y, r, 0, Math.PI * 2)
            ctx.stroke()
        }
        switch (name) {
        case "home":
            line([3, 11, 12, 3, 21, 11, 19, 11, 19, 20, 14, 20, 14, 15, 10, 15, 10, 20, 5, 20, 5, 11, 3, 11]); break
        case "layers":
            line([3, 8, 12, 3, 21, 8, 12, 13, 3, 8])
            line([3, 12, 12, 17, 21, 12]); line([3, 16, 12, 21, 21, 16]); break
        case "files":
            line([6, 3, 15, 3, 20, 8, 20, 21, 6, 21, 6, 3]); line([15, 3, 15, 8, 20, 8])
            line([9, 12, 16, 12]); line([9, 16, 16, 16]); break
        case "backup":
            line([4, 8, 4, 20, 20, 20, 20, 8]); ctx.strokeRect(3, 4, 18, 4)
            line([9, 12, 15, 12]); break
        case "settings":
            line([12, 2, 15, 5, 19, 5, 19, 9, 22, 12, 19, 15, 19, 19, 15, 19,
                  12, 22, 9, 19, 5, 19, 5, 15, 2, 12, 5, 9, 5, 5, 9, 5, 12, 2])
            ring(12, 12, 3.1); break
        case "search":
            ring(10, 10, 6); line([14.7, 14.7, 21, 21]); break
        case "plus":
            line([5, 12, 19, 12]); line([12, 5, 12, 19]); break
        case "arrow":
            line([4, 12, 20, 12, 14, 6]); line([20, 12, 14, 18]); break
        case "chevron":
            line([9, 5, 16, 12, 9, 19]); break
        case "upload":
            line([12, 16, 12, 4, 7, 9]); line([12, 4, 17, 9]); line([4, 15, 4, 21, 20, 21, 20, 15]); break
        case "download":
            line([12, 3, 12, 16, 7, 11]); line([12, 16, 17, 11]); line([4, 15, 4, 21, 20, 21, 20, 15]); break
        case "shield":
            line([12, 3, 20, 6, 20, 12, 18, 17, 12, 21, 6, 17, 4, 12, 4, 6, 12, 3])
            line([8, 12, 11, 15, 16, 9]); break
        case "clock":
            ring(12, 12, 9); line([12, 6, 12, 12, 16, 14]); break
        case "terminal":
            ctx.strokeRect(3, 5, 18, 14); line([6, 9, 9, 12, 6, 15]); line([11, 15, 16, 15]); break
        case "check":
            line([4, 12, 10, 18, 20, 7]); break
        case "close":
            line([6, 6, 18, 18]); line([18, 6, 6, 18]); break
        case "more":
            ring(5, 12, 0.8); ring(12, 12, 0.8); ring(19, 12, 0.8); break
        case "refresh":
            ctx.beginPath(); ctx.arc(12, 12, 8, -0.65, 5.08); ctx.stroke()
            line([20, 4, 20, 10, 14, 10]); break
        case "folder":
            line([3, 19, 3, 5, 10, 5, 12, 8, 21, 8, 21, 19, 3, 19]); break
        case "edit":
            line([4, 16, 15, 5, 19, 9, 8, 20, 4, 20, 4, 16])
            line([13, 7, 17, 11]); break
        case "diff":
            line([9, 3, 9, 21]); line([16, 3, 16, 21]); line([4, 7, 12, 7]); line([16, 15, 21, 15]); break
        default:
            ring(12, 12, 8); ring(12, 12, 3)
        }
    }
}
