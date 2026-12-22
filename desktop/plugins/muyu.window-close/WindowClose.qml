import QtQuick
import Quickshell.Wayland
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "muyu.window-close"

  readonly property var toplevel: ToplevelManager.activeToplevel

  visible: toplevel !== null
  implicitWidth: visible ? button.implicitWidth : 0
  implicitHeight: visible ? button.implicitHeight : 0

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "✕"
    tooltipText: "Close window"
    active: true
    horizontalMargin: 8
    verticalPadding: 6
    fixedWidth: Style.space(32)
    fixedHeight: root.barSize
    onPressed: function() {
      if (root.toplevel) root.toplevel.close()
    }
  }
}
