import QtQuick 2.15

Item {
    id: root

    property string label: "CPU"
    property real value: 0
    property string detail: ""
    property color accent: "#24cfff"
    property string valueLabel: Math.round(value) + "%"

    implicitWidth: 112
    implicitHeight: 112

    Canvas {
        id: gaugeCanvas
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var cx = width / 2
            var cy = height / 2
            var radius = Math.min(width, height) * 0.39
            ctx.lineWidth = 7
            ctx.lineCap = "round"
            ctx.beginPath()
            ctx.strokeStyle = "#1b3150"
            ctx.arc(cx, cy, radius, 0, Math.PI * 2)
            ctx.stroke()
            var amount = Math.max(0, Math.min(100, root.value)) / 100
            ctx.beginPath()
            ctx.strokeStyle = root.accent
            ctx.shadowColor = root.accent
            ctx.shadowBlur = 9
            ctx.arc(cx, cy, radius, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * amount)
            ctx.stroke()
            ctx.shadowBlur = 0
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: -2
        text: root.valueLabel
        color: "#f3f8ff"
        font.pixelSize: 21
        font.bold: true
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.verticalCenter
        anchors.topMargin: 17
        text: root.label.toUpperCase()
        color: "#8ba8c5"
        font.pixelSize: 8
        font.bold: true
        font.letterSpacing: 1
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        text: root.detail
        color: "#7991ae"
        font.pixelSize: 9
        visible: root.detail.length > 0
    }

    onValueChanged: gaugeCanvas.requestPaint()
    Component.onCompleted: gaugeCanvas.requestPaint()
}
