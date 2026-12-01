import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15

ApplicationWindow {
    id: window
    visible: true
    width: 1280
    height: 720
    minimumWidth: 1040
    minimumHeight: 680
    visibility: Window.Maximized
    title: "Sentinel · Holographic System Console"
    color: "#040b17"

    property color cyan: "#32dcff"
    property color blue: "#178cff"
    property color mint: "#39e6b1"
    property color violet: "#a66cff"
    property color muted: "#7894b2"
    property var navigationItems: [
        { label: "Dashboard", icon: "◈" },
        { label: "Chat AI", icon: "◌" },
        { label: "System Control", icon: "⌘" },
        { label: "Applications", icon: "▦" },
        { label: "Files & Search", icon: "▱" },
        { label: "Network", icon: "◎" },
        { label: "Hardware", icon: "▣" },
        { label: "Performance", icon: "⌁" },
        { label: "Settings", icon: "⚙" },
        { label: "Memory", icon: "▤" },
        { label: "About", icon: "ⓘ" }
    ]

    background: Rectangle {
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#07152a" }
            GradientStop { position: 0.55; color: "#040b17" }
            GradientStop { position: 1.0; color: "#071225" }
        }

        Rectangle {
            width: 470
            height: 470
            radius: 235
            x: parent.width - width * 0.65
            y: -height * 0.5
            color: "#092d50"
            opacity: 0.12
        }

        Canvas {
            anchors.fill: parent
            opacity: 0.055
            onPaint: {
                var ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                ctx.strokeStyle = "#37cfff"
                ctx.lineWidth = 0.5
                for (var x = 0; x < width; x += 34) {
                    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, height); ctx.stroke()
                }
                for (var y = 0; y < height; y += 34) {
                    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke()
                }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: 208
            Layout.minimumWidth: 190
            color: "#071326"
            border.color: "#163550"
            border.width: 1

            Rectangle {
                width: 2
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.right: parent.right
                gradient: Gradient {
                    GradientStop { position: 0.0; color: window.cyan }
                    GradientStop { position: 0.45; color: "#12476d" }
                    GradientStop { position: 1.0; color: "#08172c" }
                }
                opacity: 0.75
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 9

                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 66
                    spacing: 10

                    Rectangle {
                        Layout.preferredWidth: 42
                        Layout.preferredHeight: 42
                        radius: 12
                        color: "#0c2741"
                        border.color: "#28cfff"
                        border.width: 1
                        Text {
                            anchors.centerIn: parent
                            text: "S"
                            color: window.cyan
                            font.pixelSize: 27
                            font.bold: true
                            font.italic: true
                        }
                        Rectangle {
                            anchors.fill: parent
                            radius: parent.radius
                            color: "transparent"
                            border.color: window.cyan
                            opacity: 0.2
                        }
                    }

                    ColumnLayout {
                        spacing: 1
                        Text {
                            text: "SENTINEL"
                            color: "#edf9ff"
                            font.pixelSize: 16
                            font.bold: true
                            font.letterSpacing: 1.2
                        }
                        Text {
                            text: "LOCAL SYSTEM ASSISTANT"
                            color: "#6d92b4"
                            font.pixelSize: 7
                            font.bold: true
                            font.letterSpacing: 1.1
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: "#163451"
                }

                Text {
                    text: "WORKSPACE"
                    color: "#5c7e9f"
                    font.pixelSize: 8
                    font.bold: true
                    font.letterSpacing: 1.4
                    Layout.leftMargin: 8
                    Layout.topMargin: 4
                }

                ListView {
                    id: navList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 4
                    model: window.navigationItems
                    delegate: Rectangle {
                        id: navItem
                        required property var modelData
                        width: navList.width
                        height: 39
                        radius: 9
                        property bool active: sentinel.currentPage === modelData.label
                        color: active ? "#123454" : navMouse.containsMouse ? "#0d2238" : "transparent"
                        border.width: active ? 1 : 0
                        border.color: "#237caf"

                        Rectangle {
                            visible: navItem.active
                            width: 3
                            height: 23
                            radius: 2
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            color: window.cyan
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 9
                            spacing: 10
                            Text {
                                text: modelData.icon
                                color: navItem.active ? window.cyan : "#7798b6"
                                font.pixelSize: 17
                                Layout.preferredWidth: 20
                                horizontalAlignment: Text.AlignHCenter
                            }
                            Text {
                                text: modelData.label
                                color: navItem.active ? "#f1f9ff" : "#aac0d5"
                                font.pixelSize: 11
                                font.bold: navItem.active
                                Layout.fillWidth: true
                            }
                            Rectangle {
                                visible: modelData.label !== "Dashboard" && modelData.label !== "Chat AI" && modelData.label !== "Files & Search"
                                width: 5
                                height: 5
                                radius: 3
                                color: "#49637d"
                            }
                        }

                        MouseArea {
                            id: navMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: sentinel.navigate(modelData.label)
                        }
                    }
                }

                GlowPanel {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 74
                    title: "LOCAL AI"
                    eyebrow: "OLLAMA · PRIVATE"
                    accent: window.mint
                    compactHeader: true
                    Column {
                        anchors.fill: parent
                        spacing: 5
                        Text {
                            text: "llama3.2:3b"
                            color: "#e4f5ff"
                            font.pixelSize: 10
                            font.bold: true
                        }
                        Row {
                            spacing: 5
                            Rectangle { width: 6; height: 6; radius: 3; color: window.mint; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: "RUNS ON THIS DEVICE"; color: "#7397b4"; font.pixelSize: 7; font.bold: true; font.letterSpacing: 0.65 }
                        }
                    }
                }

                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: "SENTINEL  ·  v1"
                    color: "#49647e"
                    font.pixelSize: 8
                    font.letterSpacing: 1
                }
            }
        }

        ColumnLayout {
            id: mainColumn
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 14
            spacing: 11

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 47
                spacing: 12

                ColumnLayout {
                    spacing: 2
                    Text {
                        text: sentinel.currentPage.toUpperCase()
                        color: "#eff8ff"
                        font.pixelSize: 18
                        font.bold: true
                        font.letterSpacing: 1
                    }
                    Text {
                        text: sentinel.currentPage === "Dashboard" ? "SYSTEM OVERVIEW · LIVE READINGS" : sentinel.currentPage === "Files & Search" ? "SUPPORTED WORKSPACE FILES · LOCAL READER" : sentinel.currentPage === "Settings" ? "WINDOWS STARTUP · TRAY · NOTIFICATIONS" : "SENTINEL CONTROL CENTER"
                        color: "#6685a3"
                        font.pixelSize: 8
                        font.letterSpacing: 1.15
                    }
                }

                Item { Layout.fillWidth: true }

                Column {
                    spacing: 0
                    Text {
                        id: clockText
                        text: Qt.formatDateTime(new Date(), "hh:mm:ss")
                        color: "#eaf7ff"
                        font.pixelSize: 20
                        font.bold: true
                        font.family: "Consolas"
                        horizontalAlignment: Text.AlignRight
                    }
                    Text {
                        id: dateText
                        text: Qt.formatDateTime(new Date(), "dddd, d MMMM yyyy")
                        color: "#6686a5"
                        font.pixelSize: 8
                        horizontalAlignment: Text.AlignRight
                    }
                }
                Timer {
                    interval: 1000
                    running: true
                    repeat: true
                    onTriggered: {
                        clockText.text = Qt.formatDateTime(new Date(), "hh:mm:ss")
                        dateText.text = Qt.formatDateTime(new Date(), "dddd, d MMMM yyyy")
                    }
                }

                Rectangle {
                    Layout.preferredWidth: 1
                    Layout.preferredHeight: 34
                    color: "#1c3a55"
                }

                Column {
                    spacing: 3
                    Row {
                        spacing: 6
                        Rectangle {
                            width: 7; height: 7; radius: 4
                            color: sentinel.healthAlerts.length > 0 ? "#ffbd5c" : window.mint
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: sentinel.systemStatus
                            color: "#d9edf8"
                            font.pixelSize: 9
                            font.bold: true
                        }
                    }
                    Text {
                        text: sentinel.hostName + "  ·  " + sentinel.operatingSystem
                        color: "#6887a2"
                        font.pixelSize: 8
                    }
                }

                Button {
                    text: "PROJECT  ▾"
                    Layout.preferredHeight: 35
                    onClicked: sentinel.selectProject()
                    background: Rectangle {
                        radius: 8
                        color: parent.hovered ? "#123754" : "#0b1b30"
                        border.color: "#1c688e"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: "#a8ddf2"
                        font.pixelSize: 8
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    ToolTip.visible: hovered
                    ToolTip.text: sentinel.selectedProject
                }
            }

            StackLayout {
                id: pageStack
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: sentinel.currentPage === "Dashboard" ? 0 : sentinel.currentPage === "Chat AI" ? 1 : sentinel.currentPage === "Files & Search" ? 2 : sentinel.currentPage === "Settings" ? 3 : 4

                ScrollView {
                    id: dashboardView
                    clip: true
                    ScrollBar.vertical.policy: ScrollBar.AsNeeded
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: dashboardView.availableWidth
                        spacing: 6

                        RowLayout {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 112
                            spacing: 10

                            GlowPanel {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1.3
                                Layout.fillHeight: true
                                title: "SYSTEM STATUS"
                                eyebrow: "SENTINEL MONITOR"
                                accent: sentinel.healthAlerts.length > 0 ? "#ffbd5c" : window.mint

                                RowLayout {
                                    anchors.fill: parent
                                    spacing: 13
                                    Rectangle {
                                        Layout.preferredWidth: 51
                                        Layout.preferredHeight: 51
                                        radius: 26
                                        color: "#0b332f"
                                        border.color: window.mint
                                        border.width: 1
                                        Text {
                                            anchors.centerIn: parent
                                            text: sentinel.healthAlerts.length > 0 ? "!" : "✓"
                                            color: sentinel.healthAlerts.length > 0 ? "#ffbd5c" : window.mint
                                            font.pixelSize: 27
                                            font.bold: true
                                        }
                                    }
                                    ColumnLayout {
                                        spacing: 5
                                        Text {
                                            text: sentinel.systemStatus
                                            color: sentinel.healthAlerts.length > 0 ? "#ffc568" : "#79f2c6"
                                            font.pixelSize: 18
                                            font.bold: true
                                        }
                                        Text {
                                            text: sentinel.healthSummary
                                            color: sentinel.healthAlerts.length > 0 ? "#ffc568" : "#89a9c3"
                                            font.pixelSize: 9
                                            wrapMode: Text.Wrap
                                            Layout.fillWidth: true
                                            maximumLineCount: 2
                                            elide: Text.ElideRight
                                        }
                                        Text {
                                            text: "LAST ACTIVE · " + sentinel.activeWindowText
                                            color: "#5fb1d2"
                                            font.pixelSize: 7
                                            elide: Text.ElideMiddle
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: "TEMPERATURE · " + sentinel.temperatureStatus
                                            color: "#7295ae"
                                            font.pixelSize: 7
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                }
                            }

                            GlowPanel {
                                Layout.preferredWidth: 168
                                Layout.fillHeight: true
                                title: "PROCESSOR"
                                compactHeader: true
                                accent: window.cyan
                                MetricGauge {
                                    anchors.centerIn: parent
                                    width: 72
                                    height: 72
                                    label: "CPU"
                                    value: sentinel.cpuUsage
                                    accent: window.cyan
                                }
                            }

                            GlowPanel {
                                Layout.preferredWidth: 168
                                Layout.fillHeight: true
                                title: "MEMORY"
                                compactHeader: true
                                accent: window.mint
                                MetricGauge {
                                    anchors.centerIn: parent
                                    width: 72
                                    height: 72
                                    label: "RAM"
                                    value: sentinel.memoryUsage
                                    detail: sentinel.memoryUsedText + " / " + sentinel.memoryTotalText
                                    valueLabel: Math.round(sentinel.memoryUsage) + "%"
                                    accent: window.mint
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 132
                            spacing: 10

                            GlowPanel {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1.35
                                Layout.fillHeight: true
                                title: "SYSTEM RESOURCES"
                                eyebrow: "LIVE · 48 SAMPLES"
                                accent: window.cyan

                                ColumnLayout {
                                    anchors.fill: parent
                                    spacing: 5
                                    Row {
                                        spacing: 15
                                        Repeater {
                                            model: [
                                                { label: "CPU", color: window.cyan },
                                                { label: "RAM", color: window.mint }
                                            ]
                                            delegate: Row {
                                                spacing: 5
                                                Rectangle { width: 6; height: 6; radius: 3; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                                                Text { text: modelData.label; color: "#8aa5bf"; font.pixelSize: 8 }
                                            }
                                        }
                                    }
                                    Canvas {
                                        id: resourceChart
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        onPaint: {
                                            var ctx = getContext("2d")
                                            ctx.clearRect(0, 0, width, height)
                                            ctx.strokeStyle = "#1a3551"
                                            ctx.lineWidth = 1
                                            for (var row = 0; row < 4; row++) {
                                                var gy = (height - 4) * row / 3 + 2
                                                ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(width, gy); ctx.stroke()
                                            }
                                            function drawLine(values, color) {
                                                if (!values || values.length < 2) return
                                                ctx.beginPath()
                                                ctx.strokeStyle = color
                                                ctx.lineWidth = 1.6
                                                ctx.shadowColor = color
                                                ctx.shadowBlur = 5
                                                for (var i = 0; i < values.length; i++) {
                                                    var x = width * i / (values.length - 1)
                                                    var y = height - 4 - (height - 8) * Math.max(0, Math.min(100, values[i])) / 100
                                                    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
                                                }
                                                ctx.stroke()
                                                ctx.shadowBlur = 0
                                            }
                                            drawLine(sentinel.cpuHistory, "#32dcff")
                                            drawLine(sentinel.memoryHistory, "#39e6b1")
                                        }
                                        Connections {
                                            target: sentinel
                                            function onMetricsChanged() { resourceChart.requestPaint() }
                                        }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: "CPU " + Math.round(sentinel.cpuUsage) + "%"; color: "#78bed7"; font.pixelSize: 8 }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "RAM " + Math.round(sentinel.memoryUsage) + "%"; color: "#78d4b2"; font.pixelSize: 8 }
                                    }
                                }
                            }

                            GlowPanel {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Layout.fillHeight: true
                                title: "NETWORK & CONNECTIVITY"
                                eyebrow: "ADAPTER MONITOR"
                                accent: "#54a7ff"

                                ColumnLayout {
                                    anchors.fill: parent
                                    spacing: 8
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: "◉"; color: "#4fcfff"; font.pixelSize: 22; Layout.preferredWidth: 30 }
                                        ColumnLayout {
                                            spacing: 2
                                            Text { text: sentinel.networkName; color: "#e2f1fc"; font.pixelSize: 10; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                            Text { text: sentinel.networkStatus; color: sentinel.networkStatus === "Connected" ? window.mint : "#ffbd5c"; font.pixelSize: 8 }
                                        }
                                        Item { Layout.fillWidth: true }
                                        Rectangle { width: 7; height: 7; radius: 4; color: sentinel.networkStatus === "Connected" ? window.mint : "#ffbd5c" }
                                    }
                                    Rectangle { Layout.fillWidth: true; height: 1; color: "#1d3a56" }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        ColumnLayout {
                                            spacing: 4
                                            Text { text: "↓  DOWNLOAD"; color: "#6d8daa"; font.pixelSize: 8; font.bold: true }
                                            Text { text: sentinel.downloadMbps.toFixed(2) + " Mbps"; color: "#8bdfff"; font.pixelSize: 15; font.bold: true }
                                        }
                                        Item { Layout.fillWidth: true }
                                        ColumnLayout {
                                            spacing: 4
                                            Text { text: "↑  UPLOAD"; color: "#6d8daa"; font.pixelSize: 8; font.bold: true }
                                            Text { text: sentinel.uploadMbps.toFixed(2) + " Mbps"; color: "#91eccb"; font.pixelSize: 15; font.bold: true }
                                        }
                                    }
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 112
                            spacing: 10

                            GlowPanel {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Layout.fillHeight: true
                                title: "PROCESSOR DETAILS"
                                accent: window.blue
                                ColumnLayout {
                                    anchors.fill: parent
                                    spacing: 4
                                    Text { text: sentinel.processorName; color: "#e4f2fd"; font.pixelSize: 9; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text { text: sentinel.processorCores; color: "#84a1bb"; font.pixelSize: 8; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text { text: "POWER  ·  " + sentinel.batteryStatus; color: "#b6d2e5"; font.pixelSize: 8; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                            }

                            GlowPanel {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Layout.fillHeight: true
                                title: "STORAGE"
                                accent: window.violet
                                ColumnLayout {
                                    anchors.fill: parent
                                    spacing: 7
                                    Repeater {
                                        model: sentinel.drives
                                        delegate: ColumnLayout {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            spacing: 3
                                            RowLayout {
                                                Layout.fillWidth: true
                                                Text { text: modelData.name; color: "#d9e9f5"; font.pixelSize: 9; font.bold: true }
                                                Item { Layout.fillWidth: true }
                                                Text { text: modelData.used.toFixed(0) + " / " + modelData.total.toFixed(0) + " GB"; color: "#7590aa"; font.pixelSize: 8 }
                                            }
                                            Rectangle {
                                                Layout.fillWidth: true
                                                height: 6
                                                radius: 3
                                                color: "#1b2d47"
                                                Rectangle {
                                                    width: parent.width * Math.max(0, Math.min(100, modelData.percent)) / 100
                                                    height: parent.height
                                                    radius: 3
                                                    color: window.violet
                                                }
                                            }
                                        }
                                    }
                                    Text {
                                        visible: sentinel.drives.length === 0
                                        text: "No accessible drives reported"
                                        color: "#738da7"
                                        font.pixelSize: 9
                                    }
                                }
                            }

                            GlowPanel {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1.25
                                Layout.fillHeight: true
                                title: "TOP PROCESSES"
                                accent: window.cyan
                                ColumnLayout {
                                    anchors.fill: parent
                                    spacing: 4
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: "PROCESS"; color: "#587792"; font.pixelSize: 7; font.bold: true; font.letterSpacing: 0.8 }
                                        Item { Layout.fillWidth: true }
                                        Text { text: "CPU"; color: "#587792"; font.pixelSize: 7; font.bold: true; font.letterSpacing: 0.8 }
                                    }
                                    Repeater {
                                        model: sentinel.processes
                                        delegate: RowLayout {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            Text { text: modelData.name; color: "#c5d8e8"; font.pixelSize: 8; elide: Text.ElideRight; Layout.fillWidth: true }
                                            Text { text: modelData.cpu.toFixed(1) + "%"; color: "#70c7e5"; font.pixelSize: 8; Layout.preferredWidth: 38; horizontalAlignment: Text.AlignRight }
                                        }
                                    }
                                    Text {
                                        visible: sentinel.processes.length === 0
                                        text: "No process details available"
                                        color: "#738da7"
                                        font.pixelSize: 9
                                    }
                                }
                            }
                        }

                        GlowPanel {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 46
                            accent: window.cyan
                            RowLayout {
                                anchors.fill: parent
                                spacing: 8
                                Text {
                                    text: "QUICK ACTIONS"
                                    color: "#7fa6c3"
                                    font.pixelSize: 8
                                    font.bold: true
                                    font.letterSpacing: 0.7
                                    Layout.preferredWidth: 90
                                }
                                Repeater {
                                    model: [
                                        { label: "Open Explorer", icon: "▱", action: "explorer" },
                                        { label: "Task Manager", icon: "▤", action: "task-manager" },
                                        { label: "Settings", icon: "⚙", action: "settings" },
                                        { label: "Screenshot", icon: "▣", action: "screenshot" },
                                        { label: "Control Panel", icon: "⌘", action: "control-panel" },
                                        { label: "Power Options", icon: "◉", action: "power-options" }
                                    ]
                                    delegate: Button {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        text: modelData.icon + "   " + modelData.label
                                        onClicked: sentinel.quickAction(modelData.action)
                                        background: Rectangle {
                                            radius: 8
                                            color: parent.hovered ? "#123654" : "#0b1b30"
                                            border.color: parent.hovered ? "#38cfff" : "#1b3d5a"
                                        }
                                        contentItem: Text {
                                            text: parent.text
                                            color: "#ccecff"
                                            font.pixelSize: 8
                                            horizontalAlignment: Text.AlignHCenter
                                            verticalAlignment: Text.AlignVCenter
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                Loader {
                    active: sentinel.currentPage === "Chat AI"
                    sourceComponent: chatPageComponent
                }

                Loader {
                    active: sentinel.currentPage === "Files & Search"
                    sourceComponent: fileBrowserPageComponent
                }

                Loader {
                    active: sentinel.currentPage === "Settings"
                    sourceComponent: windowsSettingsPageComponent
                }

                Rectangle {
                    color: "transparent"
                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: 12
                        Text {
                            text: "◈"
                            color: window.cyan
                            font.pixelSize: 45
                            horizontalAlignment: Text.AlignHCenter
                            Layout.alignment: Qt.AlignHCenter
                        }
                        Text {
                            text: sentinel.currentPage.toUpperCase()
                            color: "#eaf7ff"
                            font.pixelSize: 22
                            font.bold: true
                            font.letterSpacing: 1.7
                            Layout.alignment: Qt.AlignHCenter
                        }
                        Rectangle {
                            Layout.preferredWidth: 300
                            Layout.preferredHeight: 1
                            color: window.cyan
                            opacity: 0.4
                            Layout.alignment: Qt.AlignHCenter
                        }
                        Text {
                            text: "COMING SOON"
                            color: window.cyan
                            font.pixelSize: 9
                            font.bold: true
                            font.letterSpacing: 2.2
                            Layout.alignment: Qt.AlignHCenter
                        }
                        Text {
                            text: "This workspace is planned for a future Sentinel update.\nDashboard readings and chat are available now."
                            color: "#7f9bb6"
                            font.pixelSize: 11
                            horizontalAlignment: Text.AlignHCenter
                            lineHeight: 1.35
                            wrapMode: Text.Wrap
                            Layout.maximumWidth: 400
                            Layout.alignment: Qt.AlignHCenter
                        }
                    }
                }
            }

            Loader {
                id: dashboardChatDock
                visible: sentinel.currentPage === "Dashboard"
                active: visible
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? 160 : 0
                sourceComponent: chatPageComponent
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 18
                spacing: 7
                Rectangle { width: 5; height: 5; radius: 3; color: sentinel.busy ? window.cyan : window.mint; Layout.alignment: Qt.AlignVCenter }
                Text { text: sentinel.statusText; color: "#6785a2"; font.pixelSize: 8; elide: Text.ElideRight; Layout.fillWidth: true }
                Text { text: "LOCAL-FIRST · APPROVALS REQUIRED FOR ACTIONS"; color: "#506c85"; font.pixelSize: 7; font.letterSpacing: 0.7 }
            }
        }
    }

    Component {
        id: fileBrowserPageComponent
        RowLayout {
            spacing: 10

            GlowPanel {
                Layout.preferredWidth: 340
                Layout.minimumWidth: 290
                Layout.fillHeight: true
                title: "FILE LIBRARY"
                eyebrow: sentinel.selectedProject === "No project selected" ? "CHOOSE A WORKSPACE" : "LOCAL · FILTERED READER"
                accent: window.cyan

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8

                    TextField {
                        id: fileSearchInput
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34
                        placeholderText: sentinel.contentSearchEnabled ? "Search names and text contents..." : "Search names and folders..."
                        color: "#e5f4ff"
                        placeholderTextColor: "#5d7891"
                        font.pixelSize: 10
                        selectByMouse: true
                        onTextChanged: sentinel.searchFiles(text)
                        background: Rectangle {
                            radius: 8
                            color: "#061321"
                            border.color: fileSearchInput.activeFocus ? "#29bce7" : "#1d4864"
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        CheckBox {
                            id: contentSearchToggle
                            text: "SEARCH TEXT CONTENTS"
                            checked: sentinel.contentSearchEnabled
                            onToggled: sentinel.setContentSearchEnabled(checked)
                            font.pixelSize: 8
                            indicator: Rectangle {
                                implicitWidth: 14
                                implicitHeight: 14
                                x: contentSearchToggle.leftPadding
                                y: parent.height / 2 - height / 2
                                radius: 3
                                color: contentSearchToggle.checked ? "#0b3d4c" : "#061321"
                                border.color: contentSearchToggle.checked ? window.cyan : "#37556e"
                                Text {
                                    anchors.centerIn: parent
                                    visible: contentSearchToggle.checked
                                    text: "✓"
                                    color: window.cyan
                                    font.pixelSize: 10
                                    font.bold: true
                                }
                            }
                            contentItem: Text {
                                text: contentSearchToggle.text
                                color: contentSearchToggle.checked ? "#a8eaff" : "#829bb2"
                                font: contentSearchToggle.font
                                verticalAlignment: Text.AlignVCenter
                                leftPadding: contentSearchToggle.indicator.width + contentSearchToggle.spacing
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: "TEXT / CODE ONLY"
                            color: "#5f7c95"
                            font.pixelSize: 7
                            horizontalAlignment: Text.AlignRight
                            verticalAlignment: Text.AlignVCenter
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: sentinel.fileCountText
                            color: sentinel.fileListError ? "#ff9b91" : "#7797b3"
                            font.pixelSize: 8
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                        Button {
                            visible: sentinel.fileSearchActive
                            text: "CLEAR"
                            onClicked: fileSearchInput.clear()
                            background: Rectangle { radius: 6; color: parent.hovered ? "#263448" : "#142235"; border.color: "#34465d" }
                            contentItem: Text { text: parent.text; color: "#b3c4d5"; font.pixelSize: 7; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                        Button {
                            text: "REFRESH"
                            enabled: !sentinel.filesLoading
                            onClicked: sentinel.refreshFiles()
                            background: Rectangle { radius: 6; color: parent.hovered ? "#13334c" : "#0c2035"; border.color: "#254d69" }
                            contentItem: Text { text: parent.text; color: "#9ccbe0"; font.pixelSize: 7; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        ColumnLayout {
                            anchors.centerIn: parent
                            width: parent.width - 24
                            spacing: 10
                            visible: sentinel.selectedProject === "No project selected" || sentinel.filesLoading
                            Text {
                                text: sentinel.selectedProject === "No project selected"
                                    ? "SELECT A WORKSPACE"
                                    : sentinel.contentSearchEnabled && sentinel.fileSearchActive
                                        ? "SEARCHING FILE CONTENTS"
                                        : "SCANNING WORKSPACE"
                                color: "#dff5ff"
                                font.pixelSize: 12
                                font.bold: true
                                Layout.alignment: Qt.AlignHCenter
                            }
                            Text {
                                text: sentinel.selectedProject === "No project selected"
                                    ? "Choose a project or a folder in your user profile. Sentinel will list supported, readable files there."
                                        : sentinel.contentSearchEnabled && sentinel.fileSearchActive
                                            ? "Sentinel is scanning supported text files across nested folders. Files over 2 MB are skipped by content search but remain openable."
                                            : "Sentinel is scanning supported files through all nested folders. You can keep using the dashboard while this runs."
                                color: "#7f9bb6"
                                font.pixelSize: 9
                                wrapMode: Text.Wrap
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }
                            Button {
                                visible: sentinel.selectedProject === "No project selected"
                                text: "CHOOSE FOLDER"
                                Layout.alignment: Qt.AlignHCenter
                                onClicked: sentinel.selectProject()
                                background: Rectangle { radius: 7; color: parent.hovered ? "#144466" : "#0c2c48"; border.color: "#2baad4" }
                                contentItem: Text { text: parent.text; color: "#bfefff"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            }
                        }

                        ListView {
                            id: fileList
                            anchors.fill: parent
                            visible: sentinel.selectedProject !== "No project selected"
                            clip: true
                            spacing: 5
                            model: sentinel.fileEntries
                            boundsBehavior: Flickable.StopAtBounds
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                            delegate: Rectangle {
                                required property var modelData
                                width: fileList.width
                                height: 54
                                radius: 8
                                property bool selected: sentinel.selectedFilePath === modelData.path
                                color: selected ? "#12324c" : fileMouse.containsMouse ? "#0d2238" : "#08172a"
                                border.width: 1
                                border.color: selected ? "#258db8" : "#18364f"

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 10
                                    anchors.rightMargin: 9
                                    anchors.topMargin: 7
                                    anchors.bottomMargin: 6
                                    spacing: 2
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 6
                                        Text {
                                            text: modelData.name
                                            color: "#e1f2ff"
                                            font.pixelSize: 9
                                            font.bold: true
                                            elide: Text.ElideMiddle
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            visible: sentinel.fileSearchActive && modelData.matchType !== undefined
                                            text: modelData.matchType ? modelData.matchType.toUpperCase() : ""
                                            color: modelData.matchType === "Contents" ? window.mint : window.cyan
                                            font.pixelSize: 6
                                            font.bold: true
                                        }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 8
                                        Text {
                                            text: modelData.path
                                            color: "#7895ae"
                                            font.pixelSize: 7
                                            elide: Text.ElideMiddle
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: modelData.extension + " · " + modelData.sizeText
                                            color: modelData.overReadLimit ? "#ffbf66" : "#55c9ea"
                                            font.pixelSize: 7
                                        }
                                    }
                                }
                                MouseArea {
                                    id: fileMouse
                                    anchors.fill: parent
                                    enabled: !sentinel.fileEditing && !sentinel.fileEditLoading && !sentinel.fileSaving
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: sentinel.openFile(modelData.path)
                                }
                            }

                            Text {
                                anchors.centerIn: parent
                                visible: fileList.count === 0 && !sentinel.filesLoading
                                text: sentinel.fileListError
                                    ? "The file list could not be loaded. See status below."
                                    : sentinel.fileSearchError
                                        ? "Content search failed. See status below."
                                        : sentinel.fileSearchActive
                                            ? "No supported files match this search."
                                            : "No supported readable files were found in this workspace."
                                color: sentinel.fileListError || sentinel.fileSearchError ? "#ff9b91" : "#718da7"
                                font.pixelSize: 9
                            }
                        }
                    }
                }
            }

            GlowPanel {
                Layout.fillWidth: true
                Layout.minimumWidth: 400
                Layout.fillHeight: true
                title: "READ & UNDERSTAND"
                eyebrow: sentinel.selectedFilePath ? "SELECTED · " + sentinel.selectedFilePath.split("/").pop() : "SELECT A FILE TO PREVIEW IT"
                accent: window.mint

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: sentinel.fileEditing ? "EDITING WORKSPACE FILE" : sentinel.selectedFilePath ? "FILE PREVIEW" : "SUPPORTED FILE PREVIEW"
                            color: "#85a8c4"
                            font.pixelSize: 8
                            font.bold: true
                            font.letterSpacing: 0.7
                            Layout.fillWidth: true
                        }
                        Text {
                            text: sentinel.fileSaving ? "SAVING..." : sentinel.fileEditLoading ? "LOADING..." : sentinel.fileEditing ? "UNSAVED EDIT" : sentinel.selectedFileReady ? "READY TO ASK" : sentinel.selectedFileLoading ? "READING..." : sentinel.selectedFileError ? "COULD NOT READ" : "NO FILE SELECTED"
                            color: sentinel.fileSaving || sentinel.fileEditLoading || sentinel.fileEditing ? window.cyan : sentinel.selectedFileReady ? window.mint : sentinel.selectedFileError ? "#ff9b91" : "#7791aa"
                            font.pixelSize: 7
                            font.bold: true
                        }
                        Button {
                            visible: sentinel.selectedFileEditable || sentinel.fileEditLoading
                            enabled: !sentinel.fileSaving && !sentinel.fileEditLoading
                            text: sentinel.fileEditLoading ? "LOADING..." : sentinel.fileEditing ? "CANCEL EDIT" : "EDIT"
                            onClicked: {
                                if (sentinel.fileEditing) {
                                    sentinel.cancelFileEdit()
                                } else {
                                    sentinel.beginFileEdit()
                                }
                            }
                            background: Rectangle { radius: 6; color: parent.hovered ? "#123b55" : "#0d2a42"; border.color: "#2d83a8" }
                            contentItem: Text { text: parent.text; color: "#b8eaff"; font.pixelSize: 7; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                        Button {
                            visible: sentinel.selectedFilePath.length > 0 && !sentinel.fileEditing
                            text: "CLEAR"
                            onClicked: sentinel.clearSelectedFile()
                            background: Rectangle { radius: 6; color: parent.hovered ? "#263448" : "#142235"; border.color: "#34465d" }
                            contentItem: Text { text: parent.text; color: "#b3c4d5"; font.pixelSize: 7; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                    }

                    ScrollView {
                        id: filePreviewScroll
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        ScrollBar.vertical.policy: ScrollBar.AsNeeded
                        TextArea {
                            id: filePreviewText
                            width: filePreviewScroll.availableWidth
                            visible: !sentinel.fileEditing
                            text: sentinel.selectedFileContent
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.Wrap
                            color: "#bfd4e6"
                            placeholderText: sentinel.selectedFilePath && sentinel.selectedFileReady ? "This file is empty or contains no extractable text." : "File contents will appear here. Choose a supported file from the list."
                            placeholderTextColor: "#627f98"
                            font.family: "Consolas"
                            font.pixelSize: 9
                            background: Item {}
                        }
                        TextArea {
                            id: fileEditorText
                            width: filePreviewScroll.availableWidth
                            visible: sentinel.fileEditing
                            readOnly: sentinel.fileSaving
                            text: sentinel.fileEditDraft
                            onTextChanged: sentinel.updateFileEditDraft(text)
                            onVisibleChanged: {
                                if (visible) {
                                    text = sentinel.fileEditDraft
                                    forceActiveFocus()
                                }
                            }
                            selectByMouse: true
                            wrapMode: TextEdit.NoWrap
                            color: "#d8eaff"
                            placeholderText: "Edit this text file..."
                            placeholderTextColor: "#627f98"
                            font.family: "Consolas"
                            font.pixelSize: 9
                            background: Item {}
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 38
                        spacing: 7
                        TextField {
                            id: fileQuestionInput
                            visible: !sentinel.fileEditing && !sentinel.fileEditLoading
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            enabled: sentinel.selectedProject !== "No project selected" && !sentinel.busy
                            placeholderText: sentinel.selectedFileReady ? "Ask about this file or workspace..." : "Ask about this workspace..."
                            color: "#e5f4ff"
                            placeholderTextColor: "#5d7891"
                            font.pixelSize: 9
                            selectByMouse: true
                            onAccepted: {
                                if (sentinel.selectedFileReady)
                                    sentinel.askAboutSelectedFile(text)
                                else
                                    sentinel.askAboutWorkspace(text)
                                text = ""
                            }
                            background: Rectangle { radius: 8; color: "#061321"; border.color: fileQuestionInput.activeFocus ? "#29bce7" : "#1d4864" }
                        }
                        Button {
                            visible: !sentinel.fileEditing && !sentinel.fileEditLoading
                            text: "ASK FILE"
                            enabled: sentinel.selectedFileReady && !sentinel.busy
                            Layout.fillHeight: true
                            onClicked: {
                                sentinel.askAboutSelectedFile(fileQuestionInput.text)
                                fileQuestionInput.text = ""
                            }
                            background: Rectangle { radius: 8; color: parent.enabled ? (parent.hovered ? "#176650" : "#10483f") : "#152638"; border.color: parent.enabled ? "#39e6b1" : "#263b4e" }
                            contentItem: Text { text: parent.text; color: parent.enabled ? "#c5ffed" : "#718394"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                        Button {
                            visible: !sentinel.fileEditing && !sentinel.fileEditLoading
                            text: "ASK FOLDER"
                            enabled: sentinel.selectedProject !== "No project selected" && !sentinel.busy
                            Layout.fillHeight: true
                            onClicked: {
                                sentinel.askAboutWorkspace(fileQuestionInput.text)
                                fileQuestionInput.text = ""
                            }
                            background: Rectangle { radius: 8; color: parent.enabled ? (parent.hovered ? "#123b55" : "#0d2a42") : "#152638"; border.color: parent.enabled ? "#2d83a8" : "#263b4e" }
                            contentItem: Text { text: parent.text; color: parent.enabled ? "#b8eaff" : "#718394"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                        Button {
                            visible: sentinel.fileEditing
                            text: sentinel.fileSaving ? "SAVING..." : "SAVE FILE"
                            enabled: !sentinel.fileSaving
                            Layout.fillHeight: true
                            onClicked: sentinel.saveSelectedFile(fileEditorText.text)
                            background: Rectangle { radius: 8; color: parent.enabled ? (parent.hovered ? "#176650" : "#10483f") : "#152638"; border.color: parent.enabled ? "#39e6b1" : "#263b4e" }
                            contentItem: Text { text: parent.text; color: parent.enabled ? "#c5ffed" : "#718394"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                    }
                    Text {
                        text: sentinel.selectedFilePath && !sentinel.selectedFileEditable && !sentinel.fileEditing
                            ? (sentinel.fileEditError ? "Direct edit unavailable: " + sentinel.fileEditError : "This format is preview-only here. You can still ask about the file or its whole folder.")
                            : sentinel.fileEditLoading
                                ? "Loading the editable text. This may take a moment for a larger file."
                            : sentinel.fileSearchActive && sentinel.fileSearchIncomplete
                            ? "Content search could not inspect every text file (for example, files over 2 MB); results may be partial. Open a file to read it individually."
                            : sentinel.fileSearchIncomplete
                                ? "Some content-search results may be partial. Open a file to read it individually."
                                : "Search supported files across all nested folders, or search text/code contents. ASK FOLDER shares relevant content; direct text-file saves require approval."
                        color: "#607d96"
                        font.pixelSize: 7
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
            }
        }
    }

    Component {
        id: chatPageComponent
        Rectangle {
            objectName: "chatPanel"
            color: "#09182b"
            radius: 13
            border.width: 1
            border.color: "#1c5674"
            clip: true

            Rectangle {
                height: 1
                width: parent.width * 0.45
                color: window.cyan
                opacity: 0.75
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 11
                spacing: 7

                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 25
                    RowLayout {
                        spacing: 7
                        Rectangle { width: 6; height: 6; radius: 3; color: window.cyan; Layout.alignment: Qt.AlignVCenter }
                        Text { text: "SENTINEL AI"; color: "#a6eaff"; font.pixelSize: 9; font.bold: true; font.letterSpacing: 1 }
                        Text { text: "·"; color: "#496982"; font.pixelSize: 10 }
                        Text { text: sentinel.busy ? (sentinel.queueCount > 0 ? "PROCESSING · " + sentinel.queueCount + " QUEUED" : "PROCESSING") : "READY"; color: sentinel.busy ? window.cyan : window.mint; font.pixelSize: 7; font.bold: true; font.letterSpacing: 0.8 }
                    }
                    Item { Layout.fillWidth: true }
                    Text { text: sentinel.selectedProject; color: "#6988a4"; font.pixelSize: 8; elide: Text.ElideMiddle; Layout.maximumWidth: 250 }
                    Button {
                        visible: sentinel.queueCount > 0
                        text: "CLEAR QUEUE"
                        onClicked: sentinel.clearQueuedTasks()
                        background: Rectangle { radius: 6; color: parent.hovered ? "#4a2b35" : "#291e2c"; border.color: "#7a4456" }
                        contentItem: Text { text: parent.text; color: "#e5b4c4"; font.pixelSize: 7; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Button {
                        text: "NEW CHAT"
                        enabled: !sentinel.busy
                        onClicked: sentinel.newConversation()
                        background: Rectangle { radius: 6; color: parent.hovered ? "#13334c" : "#0c2035"; border.color: "#254d69" }
                        contentItem: Text { text: parent.text; color: "#9ccbe0"; font.pixelSize: 7; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }

                ListView {
                    id: messageList
                    objectName: "messageList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 5
                    model: sentinel.messages
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    delegate: Item {
                        required property var modelData
                        width: messageList.width
                        height: messageBubble.height + 2
                        Rectangle {
                            id: messageBubble
                            property bool isUser: modelData.role === "user"
                            anchors.left: isUser ? undefined : parent.left
                            anchors.right: isUser ? parent.right : undefined
                            width: Math.min(messageList.width * 0.88, messageText.implicitWidth + 26)
                            height: messageText.implicitHeight + 16
                            radius: 9
                            color: isUser ? "#103150" : "#0d2238"
                            border.width: 1
                            border.color: isUser ? "#216995" : "#1d3a55"
                            Text {
                                id: messageText
                                anchors.fill: parent
                                anchors.margins: 8
                                text: modelData.content.length === 0 ? (modelData.state === "queued" ? "Queued…" : "Working…") : modelData.content
                                color: messageBubble.isUser ? "#e1f4ff" : "#c8d9e8"
                                font.pixelSize: 9
                                wrapMode: Text.Wrap
                                textFormat: Text.PlainText
                            }
                        }
                    }

                    onCountChanged: Qt.callLater(function() { positionViewAtEnd() })
                }

                RowLayout {
                    objectName: "composerRow"
                    Layout.fillWidth: true
                    Layout.minimumHeight: 37
                    Layout.maximumHeight: 37
                    Layout.preferredHeight: 37
                    spacing: 7
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        radius: 9
                        color: "#061321"
                        border.color: messageInput.activeFocus ? "#29bce7" : "#1d4864"
                        TextField {
                            id: messageInput
                            objectName: "messageInput"
                            anchors.fill: parent
                            anchors.leftMargin: 11
                            anchors.rightMargin: 8
                            placeholderText: "Type your request…"
                            color: "#e5f4ff"
                            placeholderTextColor: "#5d7891"
                            font.pixelSize: 10
                            selectByMouse: true
                            background: Item {}
                            enabled: true
                            onAccepted: {
                                sentinel.sendMessage(text)
                                text = ""
                            }
                        }
                    }
                    Button {
                        text: "MIC"
                        enabled: sentinel.voiceAvailable && !sentinel.busy
                        Layout.preferredWidth: 48
                        Layout.fillHeight: true
                        onClicked: sentinel.startVoiceInput()
                        ToolTip.visible: hovered
                        ToolTip.text: sentinel.voiceAvailable ? "Dictate one request" : "Install requirements-voice.txt to enable voice input"
                        background: Rectangle { radius: 8; color: parent.enabled ? (parent.hovered ? "#12354e" : "#0a2034") : "#0a1624"; border.color: parent.enabled ? "#275776" : "#1a2c3d" }
                        contentItem: Text { text: parent.text; color: parent.enabled ? "#8ed7ed" : "#52697d"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Button {
                        text: sentinel.busy ? "QUEUE" : "➤"
                        enabled: messageInput.text.trim().length > 0
                        Layout.preferredWidth: 48
                        Layout.fillHeight: true
                        onClicked: {
                            sentinel.sendMessage(messageInput.text)
                            messageInput.text = ""
                        }
                        background: Rectangle { radius: 8; color: parent.enabled ? (parent.hovered ? "#21bddd" : "#1389bd") : "#18324a"; border.color: parent.enabled ? "#4ce4ff" : "#243d55" }
                        contentItem: Text { text: parent.text; color: parent.enabled ? "#f1fcff" : "#647b91"; font.pixelSize: parent.text === "QUEUE" ? 7 : 15; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
        }
    }

    Component {
        id: windowsSettingsPageComponent
        ScrollView {
            id: windowsSettingsView
            clip: true
            ScrollBar.vertical.policy: ScrollBar.AsNeeded
            contentWidth: availableWidth

            ColumnLayout {
                width: windowsSettingsView.availableWidth
                spacing: 10

                GlowPanel {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 336
                    title: "WINDOWS INTEGRATION"
                    eyebrow: "CURRENT USER · OPTIONAL CONTROLS"
                    accent: window.cyan

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 14
                        spacing: 9

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 3
                                Text { text: "Start with Windows"; color: "#e8f6ff"; font.pixelSize: 11; font.bold: true }
                                Text {
                                    Layout.fillWidth: true
                                    text: "Launch Sentinel when you sign in. This adds or removes its entry in your current-user startup registry."
                                    color: "#819db7"
                                    font.pixelSize: 9
                                    wrapMode: Text.Wrap
                                }
                            }
                            Switch {
                                checked: sentinel.startWithWindows
                                enabled: sentinel.windowsSupported
                                onToggled: sentinel.setStartWithWindows(checked)
                            }
                        }

                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#1a3852" }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 3
                                Text { text: "Minimize to notification area on close"; color: "#e8f6ff"; font.pixelSize: 11; font.bold: true }
                                Text {
                                    Layout.fillWidth: true
                                    text: "Keep Sentinel running when you close its window. Use the tray icon to reopen or quit it."
                                    color: "#819db7"
                                    font.pixelSize: 9
                                    wrapMode: Text.Wrap
                                }
                            }
                            Switch {
                                checked: sentinel.minimizeToTray
                                enabled: sentinel.windowsSupported && (sentinel.trayAvailable || sentinel.minimizeToTray)
                                onToggled: sentinel.setMinimizeToTray(checked)
                            }
                        }

                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#1a3852" }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 3
                                Text { text: "Windows notifications"; color: "#e8f6ff"; font.pixelSize: 11; font.bold: true }
                                Text {
                                    Layout.fillWidth: true
                                    text: "Show new system-condition alerts and notify when a queued chat request finishes while the window is hidden."
                                    color: "#819db7"
                                    font.pixelSize: 9
                                    wrapMode: Text.Wrap
                                }
                            }
                            Switch {
                                checked: sentinel.windowsNotifications
                                enabled: sentinel.windowsSupported && (sentinel.trayAvailable || sentinel.windowsNotifications)
                                onToggled: sentinel.setWindowsNotifications(checked)
                            }
                        }

                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#1a3852" }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            Rectangle {
                                width: 7
                                height: 7
                                radius: 4
                                color: sentinel.trayAvailable ? window.mint : "#ffbd5c"
                            }
                            Text {
                                Layout.fillWidth: true
                                text: sentinel.trayAvailable
                                    ? "Notification-area icon is active. Right-click it for quick controls."
                                    : "No notification-area icon is available. Tray options stay disabled."
                                color: sentinel.trayAvailable ? "#82e9c2" : "#ffc568"
                                font.pixelSize: 8
                                wrapMode: Text.Wrap
                            }
                        }
                    }
                }

                GlowPanel {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 86
                    title: "WINDOW CLOSE BEHAVIOR"
                    compactHeader: true
                    accent: window.violet
                    Text {
                        anchors.fill: parent
                        anchors.margins: 13
                        text: sentinel.minimizeToTray && sentinel.trayAvailable
                            ? "Closing the window hides Sentinel in the notification area; background monitoring and queued work continue. Choose Quit Sentinel from the tray menu to exit."
                            : "Closing the window exits Sentinel. If a request is running, Sentinel asks you to wait or return to the dashboard."
                        color: "#94abc1"
                        font.pixelSize: 9
                        wrapMode: Text.Wrap
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
    }

    Dialog {
        id: approvalDialog
        modal: true
        title: "APPROVAL REQUIRED"
        width: Math.min(window.width - 40, 570)
        standardButtons: Dialog.NoButton
        property string requestId: ""
        property string requiredPhrase: "YES"
        property bool rejectedAlready: false
        anchors.centerIn: Overlay.overlay
        onRejected: sentinel.resolveConfirmation(requestId, "")

        background: Rectangle {
            radius: 14
            color: "#0a1c30"
            border.color: "#35cafa"
            border.width: 1
        }

        header: Rectangle {
            color: "#0c2740"
            implicitHeight: 43
            radius: 14
            Text {
                anchors.left: parent.left
                anchors.leftMargin: 17
                anchors.verticalCenter: parent.verticalCenter
                text: "REVIEW BEFORE APPROVING"
                color: "#c9f0ff"
                font.pixelSize: 10
                font.bold: true
                font.letterSpacing: 1
            }
        }

        contentItem: ColumnLayout {
            spacing: 10
            Text {
                id: approvalDetails
                Layout.fillWidth: true
                text: ""
                color: "#b7cadb"
                font.pixelSize: 10
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
            }
            Text {
                Layout.fillWidth: true
                text: "Type “" + approvalDialog.requiredPhrase + "” exactly to approve."
                color: "#82d8f1"
                font.pixelSize: 9
                font.bold: true
            }
            TextField {
                id: approvalInput
                Layout.fillWidth: true
                placeholderText: approvalDialog.requiredPhrase
                color: "#f0faff"
                placeholderTextColor: "#68849c"
                background: Rectangle { radius: 7; color: "#061321"; border.color: approvalInput.activeFocus ? "#36d7ff" : "#27516d" }
                onAccepted: approveButton.clicked()
            }
            Text {
                id: approvalError
                text: "The phrase does not match. Nothing was approved."
                color: "#ff8f88"
                font.pixelSize: 9
                visible: false
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button {
                    text: "CANCEL"
                    onClicked: {
                        sentinel.resolveConfirmation(approvalDialog.requestId, "")
                        approvalDialog.close()
                    }
                    background: Rectangle { radius: 7; color: parent.hovered ? "#263448" : "#142235"; border.color: "#34465d" }
                    contentItem: Text { text: parent.text; color: "#b3c4d5"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
                Button {
                    id: approveButton
                    text: "APPROVE"
                    onClicked: {
                        if (approvalInput.text === approvalDialog.requiredPhrase) {
                            sentinel.resolveConfirmation(approvalDialog.requestId, approvalInput.text)
                            approvalDialog.close()
                        } else {
                            approvalError.visible = true
                        }
                    }
                    background: Rectangle { radius: 7; color: parent.hovered ? "#139bc5" : "#0c668e"; border.color: "#36d7ff" }
                    contentItem: Text { text: parent.text; color: "#effbff"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: requestRunningDialog
        modal: true
        title: "REQUEST IN PROGRESS"
        width: Math.min(window.width - 40, 430)
        standardButtons: Dialog.NoButton
        anchors.centerIn: Overlay.overlay

        background: Rectangle {
            radius: 12
            color: "#0a1c30"
            border.color: "#2d83a8"
            border.width: 1
        }

        contentItem: ColumnLayout {
            spacing: 12
            Text {
                Layout.fillWidth: true
                text: sentinel.busy
                    ? "Sentinel is waiting for the current request to finish. You can close the app when the response is done."
                    : sentinel.fileEditing && !sentinel.fileSaving
                        ? "Save or cancel the open file edit before closing Sentinel."
                        : "Sentinel is finishing a file scan, search, read, or save. You can close the app when that work is done."
                color: "#c2d6e7"
                font.pixelSize: 10
                wrapMode: Text.Wrap
            }
            Button {
                text: "CONTINUE WORKING"
                Layout.alignment: Qt.AlignRight
                onClicked: requestRunningDialog.close()
                background: Rectangle { radius: 7; color: parent.hovered ? "#123b55" : "#0d2a42"; border.color: "#2d83a8" }
                contentItem: Text { text: parent.text; color: "#b8eaff"; font.pixelSize: 8; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
    }

    Connections {
        target: sentinel
        function onConfirmationRequested(requestId, phrase, summary) {
            approvalDialog.requestId = requestId
            approvalDialog.requiredPhrase = phrase
            approvalDetails.text = summary
            approvalInput.text = ""
            approvalError.visible = false
            approvalDialog.open()
        }
    }

    Connections {
        target: sentinel
        function onBusyChanged() {
            if (sentinel.busy) {
                window.title = "Sentinel · Working…"
            } else {
                window.title = "Sentinel · Holographic System Console"
            }
        }
    }

    onClosing: function(close) {
        if (sentinel.minimizeToTray && sentinel.trayAvailable) {
            close.accepted = false
            sentinel.hideToTray()
            return
        }
        if (sentinel.busy || sentinel.fileWorkBusy) {
            close.accepted = false
            requestRunningDialog.open()
        }
    }
}
