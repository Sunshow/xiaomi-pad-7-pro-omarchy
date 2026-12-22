import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// Bottom-edge / keyboard-top-edge swipe toggles for wvkbd.
// Both the keyboard and these strips live on the layer-shell "top" layer, so
// the overlay screensaver still covers them. The strips are recreated after
// every keyboard state change so they sit above the freshly mapped wvkbd
// surface.
ShellRoot {
  id: root

  readonly property string home: Quickshell.env("HOME")
  readonly property var targetScreen: Quickshell.screens.length > 0 ? Quickshell.screens[0] : null
  readonly property int edgeHeight: 16
  readonly property int swipeThreshold: 22
  property bool keyboardVisible: false
  property int keyboardHeight: 360
  property bool stateLoaded: false

  FileView {
    id: stateFile
    path: root.home + "/.local/state/muyu-wvkbd-visible"
    watchChanges: true
    printErrors: false
    onLoaded: root.applyState(text())
    onLoadFailed: root.keyboardVisible = false
    onFileChanged: reload()
  }

  function applyState(text) {
    var lines = String(text).split("\n")
    var nextVisible = (lines[0] || "").trim() === "1"
    var height = parseInt((lines[1] || "").trim(), 10)
    if (height > 0)
      root.keyboardHeight = height
    root.keyboardVisible = nextVisible
    root.stateLoaded = true
    root.scheduleRecreate()
  }

  function toggleKeyboard() {
    Quickshell.execDetached([root.home + "/.local/bin/muyu-wvkbd-toggle"])
  }

  function scheduleRecreate() {
    bottomLoader.active = false
    topLoader.active = false
    recreateTimer.restart()
  }

  Timer {
    id: recreateTimer
    interval: 90
    onTriggered: {
      bottomLoader.active = true
      topLoader.active = true
    }
  }

  Loader {
    id: bottomLoader
    active: true
    sourceComponent: bottomEdgeComponent
  }

  Loader {
    id: topLoader
    active: true
    sourceComponent: topEdgeComponent
  }

  component EdgeSwipe: PanelWindow {
    id: edge
    property bool downwardOnly: false
    property bool showHandle: true
    property bool narrow: false
    property int bottomMargin: 0

    screen: root.targetScreen
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: downwardOnly ? "muyu-kbd-gesture-top" : "muyu-kbd-gesture-bottom"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    anchors {
      bottom: true
      left: true
      right: !narrow
    }
    margins {
      left: narrow && root.targetScreen
        ? Math.round((root.targetScreen.width - 220) / 2)
        : 0
      bottom: bottomMargin
    }
    implicitWidth: narrow ? 220 : 0
    implicitHeight: root.edgeHeight

    Rectangle {
      visible: edge.showHandle
      anchors.horizontalCenter: parent.horizontalCenter
      anchors.verticalCenter: parent.verticalCenter
      width: 56
      height: 4
      radius: 2
      color: "#dfede5"
      opacity: 0.35
    }

    MouseArea {
      anchors.fill: parent
      acceptedButtons: Qt.AllButtons
      preventStealing: true
      property real pressY: 0
      property bool fired: false

      onPressed: function(mouse) {
        pressY = mouse.y
        fired = false
      }
      onPositionChanged: function(mouse) {
        if (fired)
          return
        var dy = mouse.y - pressY
        if (edge.downwardOnly ? dy >= root.swipeThreshold
                              : Math.abs(dy) >= root.swipeThreshold) {
          fired = true
          root.toggleKeyboard()
        }
      }
      onReleased: fired = false
      onCanceled: fired = false
    }
  }

  Component {
    id: bottomEdgeComponent
    EdgeSwipe {
      downwardOnly: false
      showHandle: !root.keyboardVisible
    }
  }

  Component {
    id: topEdgeComponent
    EdgeSwipe {
      visible: root.keyboardVisible
      downwardOnly: true
      showHandle: true
      narrow: true
      bottomMargin: root.keyboardHeight - root.edgeHeight
    }
  }
}
