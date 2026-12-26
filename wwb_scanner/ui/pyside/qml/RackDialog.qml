import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0

// Bands > Scan my rack: one button scans the tuning ranges of the receivers of a rack and chooses a
// frequency for every channel (wwb_scanner/rack.py). Not modal: the graph is looked at beside it, with
// the threshold the choice was made with as the line of Bands > Free ranges (changed there, the choice follows).
AppDialog {
    id: root
    property var aids
    property var settings               // rackUnits, own
    property var free                   // the window of the free ranges
    property var spectrumGraph          // the scan chosen on the graph
    property bool scanRunning: false
    property string uiLanguage: ''
    property var info: aids ? aids.rackInfo() : ({name: '', lo: 0, hi: 0, maxUnits: 4, groups: [], ranges: '', scanLo: 0, scanHi: 0})
    property var rows: []               // [{who, group, mhz, spare}]
    property string reportText: ''      // the whole result: what Copy takes
    property string notesText: ''       // the result without the frequencies of the list
    property string ownText: ''
    property string note: ''
    property bool waiting: false        // the scan this window asked for has not ended
    property bool chosen: false         // a result is shown: it follows the threshold, the receivers and the language
    property bool busy: false
    property var scan: spectrumGraph ? spectrumGraph.spectrum : null
    signal scanRequested(string ranges, real lo, real hi)     // ranges: as Bands writes them, '' for one

    title: qsTr("Scan my rack")
    modal: false
    closePolicy: Popup.CloseOnEscape
    parent: Overlay.overlay
    width: Math.min(460, parent ? parent.width - 20 : 460)
    height: Math.min(560, parent ? parent.height - 20 : 560)
    x: 10
    y: parent ? parent.height - height - 10 : 0

    function rangesText() {
        var parts = [];
        for (var i = 0; i < info.groups.length; i++)
            parts.push(info.groups[i].name + ' ' + info.groups[i].lo + '-' + info.groups[i].hi);
        return parts.join(', ');
    }
    function clear() {
        rows = [];
        reportText = '';
        notesText = '';
        ownText = '';
        chosen = false;
    }
    function startScan() {
        if (scanRunning)
            return;
        clear();
        note = '';
        waiting = true;
        scanRequested(info.ranges, info.scanLo, info.scanHi);
        startCheck.restart();
    }
    function pickFromGraph() {
        note = '';
        var t = scan ? aids.rackThreshold(scan) : null;
        if (t === null || t === undefined) {
            clear();
            note = scan ? qsTr("This scan has no measured points.") : qsTr("Choose a scan on the graph first.");
            return;
        }
        chosen = true;
        busy = true;
        free.pinned = true;
        free.setThreshold(Math.floor(t));      // whole dB, as the box of Free ranges; never above the suggestion
        busy = false;
        apply();
    }
    function apply() {
        if (!scan || !free.hasThreshold)
            return;
        var got = aids.rackPick(scan, settings.rackUnits, free.threshold);
        rows = got.rows;
        reportText = got.text;
        notesText = got.notes;
        ownText = got.own;
    }
    function setUnits(count) {
        settings.rackUnits = Math.max(1, Math.min(info.maxUnits, count));
        if (chosen)
            apply();
    }
    function useAsOwn() {
        if (ownText !== '')
            settings.own = ownText;
    }

    onScanRunningChanged: {
        if (scanRunning) {
            if (!waiting)
                clear();            // another scan: the list would not be of the scan on the graph
        } else if (waiting) {
            waiting = false;
            startCheck.stop();
            Qt.callLater(pickFromGraph);
        }
    }
    onScanChanged: if (!waiting && !scanRunning) clear()
    onUiLanguageChanged: if (chosen) apply()
    Connections {
        target: root.free
        function onThresholdChanged() { if (root.chosen && !root.busy) root.apply() }
    }
    Timer {
        id: startCheck
        interval: 3000
        onTriggered: {
            if (root.waiting && !root.scanRunning) {
                root.waiting = false;
                root.note = qsTr("The scan did not start: see the status line.");
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 8
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: root.info.name + ': ' + root.rangesText() + ' ' + qsTr("MHz")
        }
        RowLayout {
            Label { text: qsTr("Receivers in the rack:") }
            SpinBox {
                objectName: 'rackUnits'
                from: 1
                to: root.info.maxUnits
                value: root.settings ? root.settings.rackUnits : 2
                onValueModified: root.setUnits(value)
            }
            Item { Layout.fillWidth: true }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.8
            text: qsTr("Switch the microphones of the rack off before the scan.")
        }
        Button {
            id: scanButton
            objectName: 'rackScan'
            Layout.fillWidth: true
            implicitHeight: 40
            enabled: !root.scanRunning
            text: root.scanRunning ? qsTr("Scanning") : qsTr("Scan %1-%2 MHz and choose").arg(root.info.lo).arg(root.info.hi)
            palette.buttonText: '#ffffff'
            background: PrimaryBackground { control: scanButton; opacity: scanButton.enabled ? 1 : 0.45 }
            onClicked: root.startScan()
        }
        Button {
            objectName: 'rackFromGraph'
            Layout.fillWidth: true
            text: qsTr("From the scan on the graph")
            enabled: !!root.scan && !root.scanRunning
            ToolTip.visible: hovered
            ToolTip.text: qsTr("Chooses from the scan that is selected on the graph, a saved or imported one too")
            onClicked: root.pickFromGraph()
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            ColumnLayout {
                width: root.availableWidth - 20
                spacing: 2
                Repeater {
                    model: root.rows
                    RowLayout {
                        objectName: 'rackRow'
                        Layout.fillWidth: true
                        opacity: modelData.spare ? 0.7 : 1
                        Label {
                            text: modelData.who
                            Layout.preferredWidth: 120
                            elide: Text.ElideRight
                        }
                        Label {
                            text: modelData.group
                            Layout.preferredWidth: 60
                        }
                        Label {
                            objectName: 'rackFrequency'
                            text: modelData.mhz
                            font.family: 'monospace'
                            font.pointSize: modelData.spare ? 13 : 20
                            font.bold: !modelData.spare
                            horizontalAlignment: Text.AlignRight
                            Layout.fillWidth: true
                        }
                    }
                }
                Label {
                    objectName: 'rackReport'
                    Layout.fillWidth: true
                    Layout.topMargin: 8
                    wrapMode: Text.Wrap
                    opacity: 0.8
                    visible: text !== ''
                    text: root.notesText
                }
            }
        }
        Label {
            objectName: 'rackNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: text !== ''
            text: root.note
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            Button {
                objectName: 'rackToOwn'
                text: qsTr("To My frequencies")
                enabled: root.ownText !== ''
                ToolTip.visible: hovered
                ToolTip.text: qsTr("Replaces the list of My frequencies with these: they are drawn on the graph and can be watched")
                onClicked: root.useAsOwn()
            }
            Button {
                text: qsTr("Copy")
                enabled: root.reportText !== ''
                onClicked: root.aids.copy(root.reportText)
            }
            Button {
                text: qsTr("Close")
                onClicked: root.close()
            }
        }
    }
}
