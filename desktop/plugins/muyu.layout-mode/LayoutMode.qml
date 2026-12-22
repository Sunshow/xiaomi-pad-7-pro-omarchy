import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "muyu.layout-mode"

  readonly property var monitor: {
    var window = root.QsWindow.window
    var screen = window ? window.screen : null
    return screen ? Hyprland.monitorFor(screen) : Hyprland.focusedMonitor
  }
  readonly property string monitorName: root.monitor ? root.monitor.name : ""
  readonly property int workspaceId: root.monitor && root.monitor.activeWorkspace
    ? root.monitor.activeWorkspace.id : -1

  property string mode: "dwindle"
  property bool stale: false
  property int generation: 0
  property int procWorkspace: -1
  property int procGeneration: 0

  function modeLabel(value) {
    if (value === "scrolling") return "Scrolling"
    if (value === "floating") return "Floating"
    if (value === "dwindle") return "Tiling"
    if (!value) return "Tiling"
    return value.charAt(0).toUpperCase() + value.slice(1)
  }

  readonly property string label: modeLabel(root.mode)
  readonly property string tooltip: {
    var raw = root.label.toLowerCase() !== root.mode ? " (" + root.mode + ")" : ""
    return "Workspace layout: " + root.label + raw + " — click to cycle"
  }

  function refresh() {
    root.generation++
    root.readMode()
  }

  function readMode() {
    if (proc.running) {
      root.stale = true
      return
    }
    if (root.workspaceId === -1) return
    root.procWorkspace = root.workspaceId
    root.procGeneration = root.generation
    proc.command = ["omarchy-hyprland-workspace-layout-current", String(root.procWorkspace)]
    proc.running = true
  }

  // The layout commands act on the focused workspace, so a click on another
  // monitor's bar focuses that monitor first.
  function cycleLayout() {
    if (!root.bar) return
    var command = "omarchy-hyprland-workspace-layout-toggle"
    if (root.monitor && !root.monitor.focused) {
      command = "hyprctl dispatch "
        + Util.shellQuote("hl.dsp.focus({ monitor = \"" + root.monitorName + "\" })")
        + " >/dev/null && " + command
    }
    root.bar.run(command)
  }

  Component.onCompleted: refresh()
  onMonitorChanged: refresh()

  Connections {
    target: root.monitor
    function onActiveWorkspaceChanged() { root.refresh() }
  }

  Connections {
    target: Hyprland
    function onRawEvent(event) {
      var name = event ? String(event.name) : ""
      if (name === "configreloaded") root.refresh()
      else if (name === "workspacev2" || name === "moveworkspacev2" || name === "changeworkspaceid") {
        Hyprland.refreshMonitors()
        Hyprland.refreshWorkspaces()
        root.refresh()
      }
    }
  }

  Process {
    id: proc
    stdout: StdioCollector {
      onStreamFinished: {
        var value = text.trim()
        if (!value || root.procGeneration !== root.generation) return
        root.mode = value
      }
    }
    onExited: {
      if (!root.stale) return
      root.stale = false
      Qt.callLater(root.readMode)
    }
  }

  ShellIpc {
    target: "muyu.layout-mode"
    function refresh(): void { root.broadcast("refresh") }
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.label
    fontSize: Style.font.caption
    horizontalMargin: 6
    tooltipText: root.tooltip
    onPressed: function(button) {
      if (button === Qt.LeftButton) root.cycleLayout()
    }
  }
}
