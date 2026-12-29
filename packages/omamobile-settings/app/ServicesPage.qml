// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import "."
// Services (backends/services.sh): what runs behind Wi-Fi, Bluetooth, sound and cellular, and a way to start one again
// after a crash. One line sums it up; a service that isn't installed isn't listed.
ColumnLayout {
    id: page
    spacing: 14
    property var services: []
    property string status: qsTr("Checking the services...")
    property bool busy: true
    property string starting: ""     // the id being started, "" otherwise
    property int reqId: -1
    property bool failed: false      // a failed start stays on screen until the next tap; a refresh does not erase it
    readonly property var titles: ({ network: qsTr("Network manager"), wifilogin: qsTr("Wi-Fi sign-in"), bluetooth: qsTr("Bluetooth"),
        sound: qsTr("Sound"), soundroutes: qsTr("Sound outputs and inputs"), modem: qsTr("Modem"), phone: qsTr("Calls and texts"), data: qsTr("Mobile data") })
    function title(id) { return titles[id] || id }
    function detail(s) {
        const again = s.restarts === 1 ? qsTr("restarted by itself once")
            : s.restarts > 1 ? qsTr("restarted by itself %1 times").arg(s.restarts) : ""
        if (s.state === "ok") return again ? qsTr("Running, %1").arg(again) : qsTr("Running")
        if (s.state === "busy") return qsTr("Starting or stopping")
        if (s.state === "off") return qsTr("Off")
        if (s.fix === "reboot") return qsTr("Stopped working. Restart the phone to start it again.")
        return s.restarts > 1 ? qsTr("Keeps stopping, %1").arg(again) : qsTr("Stopped working")
    }
    function apply(r) {
        const wasStart = starting
        busy = false; starting = ""
        // an answer without a list (the runner's own error, a kill) keeps the last known list on screen
        if (r.services !== undefined) {
            const next = []
            for (let i = 0; i < r.services.length; i++) next.push(r.services[i])
            if (JSON.stringify(next) !== JSON.stringify(services)) services = next
        }
        if (r.error) {
            if (wasStart !== "") { failed = true; status = qsTr("%1: %2.").arg(title(wasStart)).arg(r.error) }
            else if (!failed) status = r.error
            return
        }
        if (failed) return
        const down = services.filter(s => s.state === "failed").map(s => title(s.id))
        status = down.length > 0 ? qsTr("Needs attention: %1").arg(down.join(", ")) : qsTr("Everything that is on is running.")
    }
    function start(id) { failed = false; busy = true; starting = id; status = qsTr("Starting %1...").arg(title(id)); reqId = actions.run("services", ["start", id]) }
    function refresh() { if (!busy) { busy = true; reqId = actions.run("services", ["get"]) } }
    Connections { target: actions; function onFinished(tool, r, id) { if (tool === "services" && id === page.reqId) page.apply(r) } }
    Component.onCompleted: reqId = actions.run("services", ["get"])
    Timer { interval: 5000; repeat: true; running: page.visible && Qt.application.state === Qt.ApplicationActive; onTriggered: page.refresh() }

    SettingsLabel { objectName: "servicesStatus"; text: page.status; font.weight: Font.DemiBold; color: backend.foreground; wrapMode: Text.Wrap; Layout.fillWidth: true }
    Flickable {
        Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: width; contentHeight: list.implicitHeight; clip: true
        boundsBehavior: Flickable.StopAtBounds
        ColumnLayout {
            id: list
            width: parent.width
            spacing: 14
            Repeater {
                model: page.services
                delegate: RowLayout {
                    id: row
                    required property var modelData
                    Layout.fillWidth: true; spacing: 12
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 2
                        SettingsLabel { text: page.title(row.modelData.id); color: backend.foreground; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        SettingsLabel { text: page.detail(row.modelData); color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true }
                    }
                    SettingsButton {
                        objectName: "start-" + row.modelData.id
                        visible: row.modelData.fix === "start"
                        text: page.starting === row.modelData.id ? qsTr("Starting...") : qsTr("Start again")
                        enabled: page.starting === ""
                        onClicked: page.start(row.modelData.id)
                    }
                }
            }
        }
    }
}
