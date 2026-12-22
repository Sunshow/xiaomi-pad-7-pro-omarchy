import QtQuick
import Quickshell
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "muyu.keyboard"

  visible: true
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰌌"
    tooltipText: "Toggle on-screen keyboard"
    horizontalMargin: 6
    verticalPadding: 6
    fixedWidth: Style.space(24)
    fixedHeight: root.barSize
    onPressed: function() {
      Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/muyu-wvkbd-toggle"])
    }
  }
}
