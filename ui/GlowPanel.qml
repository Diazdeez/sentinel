import QtQuick 2.15

Rectangle {
    id: root

    property string title: ""
    property string eyebrow: ""
    property color accent: "#38dfff"
    property bool compactHeader: false
    default property alias content: panelBody.data

    radius: 13
    color: "#0a1930"
    border.width: 1
    border.color: Qt.rgba(accent.r, accent.g, accent.b, 0.27)
    clip: true

    gradient: Gradient {
        GradientStop { position: 0.0; color: "#10233e" }
        GradientStop { position: 0.48; color: "#0a1930" }
        GradientStop { position: 1.0; color: "#071426" }
    }

    Rectangle {
        width: parent.width * 0.34
        height: 1
        anchors.left: parent.left
        anchors.top: parent.top
        color: accent
        opacity: 0.8
    }

    Rectangle {
        width: 34
        height: 2
        anchors.right: parent.right
        anchors.top: parent.top
        color: accent
        opacity: 0.65
    }

    Column {
        id: panelHeading
        visible: root.title.length > 0
        spacing: 2
        anchors.left: parent.left
        anchors.leftMargin: 15
        anchors.top: parent.top
        anchors.topMargin: compactHeader ? 10 : 13

        Text {
            visible: root.eyebrow.length > 0
            text: root.eyebrow.toUpperCase()
            color: root.accent
            font.pixelSize: 8
            font.bold: true
            font.letterSpacing: 1.4
        }

        Text {
            text: root.title
            color: "#e9f5ff"
            font.pixelSize: root.compactHeader ? 12 : 14
            font.bold: true
            font.letterSpacing: 0.25
        }
    }

    Item {
        id: panelBody
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: panelHeading.visible ? panelHeading.bottom : parent.top
        anchors.bottom: parent.bottom
        anchors.leftMargin: 14
        anchors.rightMargin: 14
        anchors.topMargin: panelHeading.visible ? 9 : 12
        anchors.bottomMargin: 12
    }

    Rectangle {
        width: 3
        height: 25
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12
        color: accent
        opacity: 0.52
    }
}
