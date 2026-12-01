// Renders the widget on a made-up desktop for the README and marketplace
// images. Nothing reads this session's windows or workspaces: the staged
// widget's Hyprland and Wayland active-window sources are plain properties,
// set here to a fictional window (PID 0, so no process is looked up). The
// desktop is a full-screen layer holding the theme's wallpaper and a
// stand-in for the Omarchy bar, laid out like Omarchy's default one with
// the widget after the workspaces; the appearance panel opens beneath it as
// it does on a real bar. Run through scripts/render-preview.py, which sets
// the device scale.
//
// PREVIEW_SHOT is "desktop" (the desktop and, separately, the open panel)
// or "bar" (the bar's left section alone, panel closed). PREVIEW_WINDOW is
// the fictional window as JSON: { title, class, settings }.
import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui

ShellRoot {
  id: shell

  readonly property string outDir: Quickshell.env("PREVIEW_OUT")
  readonly property string wallpaper: Quickshell.env("PREVIEW_WALLPAPER") || ""
  readonly property string shotKind: Quickshell.env("PREVIEW_SHOT") || "desktop"
  readonly property var window: JSON.parse(Quickshell.env("PREVIEW_WINDOW") || "{}")

  // ---- Stand-in for the bar the widget sits in, with the properties the
  // shell's plugin bar state gives a widget. A bar widget gets no app
  // library, so the widget resolves icons from the icon theme itself.
  QtObject {
    id: fakeBar
    property string position: "top"
    property bool vertical: false
    property real barSize: Style.bar.sizeHorizontal
    property var activePopout: null
    property color barForeground: Commons.Color.bar.text
    property color foreground: Commons.Color.bar.text
    property color background: Commons.Color.bar.background
    property color urgent: Commons.Color.bar.active
    property bool foregroundAnimationEnabled: false
    property string fontFamily: Style.font.family
    property var shell: QtObject {
      property var appLibrary: null
      function updateEntryInline(id, entry) { return true }
    }
    function run(command) {}
    function requestPopout(key) { activePopout = key }
    function releasePopout(key) { if (activePopout === key) activePopout = null }
    function showTooltip(item, text) {}
    function hideTooltip(item) {}
  }

  // A glyph in the bar, drawn the way Omarchy's workspaces and status icons are.
  component BarGlyph: Text {
    property bool dim: false
    width: Style.bar.iconSlot
    height: fakeBar.barSize
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    color: Commons.Color.bar.text
    opacity: dim ? 0.5 : 1
    font.family: Style.font.family
    font.pixelSize: Style.bar.iconFont
  }

  PanelWindow {
    id: desktop
    anchors { top: true; left: true; right: true; bottom: true }
    exclusionMode: ExclusionMode.Ignore
    color: Commons.Color.background
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "active-window-preview"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    Item {
      id: desktopContent
      anchors.fill: parent

      Image {
        anchors.fill: parent
        source: shell.wallpaper ? "file://" + shell.wallpaper : ""
        fillMode: Image.PreserveAspectCrop
        asynchronous: false
        smooth: true
        mipmap: true
      }

      Rectangle {
        id: barStrip
        anchors { top: parent.top; left: parent.left; right: parent.right }
        height: fakeBar.barSize
        color: Commons.Color.bar.background

        // The left section: the Omarchy menu, workspaces 1 to 5 with the
        // third shown (tiled) and the first three occupied, then the widget.
        Row {
          id: leftSide
          anchors { left: parent.left; leftMargin: Style.space(8); top: parent.top; bottom: parent.bottom }

          // The Omarchy menu button, as the menu plugin draws it.
          BarIconButton {
            height: parent.height
            bar: fakeBar
            text: "\ue900"
            fontFamily: "omarchy"
          }
          Row {
            height: parent.height
            spacing: Style.space(1)
            rightPadding: Style.spaceReal(1.5)
            Repeater {
              model: 5
              BarGlyph {
                required property int index
                width: Style.space(20)
                text: index === 2 ? "󱓻" : String(index + 1)
                dim: index > 2
              }
            }
          }

          Loader {
            id: loader
            height: parent.height
            source: Qt.resolvedUrl("plugin/BarWidget.qml")
            onLoaded: {
              item.bar = fakeBar
              item.settings = Object.assign({ id: "crmne.active-window" }, shell.window.settings || {})
              item.hyprlandToplevel = {
                title: shell.window.title,
                wayland: null,
                lastIpcObject: { "class": shell.window["class"], initialClass: shell.window["class"], pid: 0 }
              }
            }
          }
        }

        Text {
          anchors.centerIn: parent
          text: "Tuesday 14:32"
          color: Commons.Color.bar.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
        }

        Row {
          anchors { right: parent.right; rightMargin: Style.space(8); top: parent.top; bottom: parent.bottom }
          BarGlyph { text: "󰂯" }
          BarGlyph { text: "󰕾" }
          BarGlyph { text: "󰈀" }
          BarGlyph { text: String.fromCodePoint(0xF0425) }
        }
      }
    }
  }

  readonly property var widget: loader.item

  function findByProperty(item, name) {
    if (!item) return null
    if (item[name] !== undefined && item.hasOwnProperty && item.hasOwnProperty(name)) return item
    var kids = item.data || item.children || []
    for (var i = 0; i < kids.length; i++) {
      var found = findByProperty(kids[i], name)
      if (found) return found
    }
    return null
  }

  function popupWindow() {
    return shell.findByProperty(widget, "coordinatorKey")
  }

  function cardItem() {
    var popup = shell.popupWindow()
    var card = popup ? popup.contentItem[0] : null
    while (card && card.borderSpec === undefined) card = card.parent
    return card
  }

  // Grabs come out at the window's device scale, so as sharp as the screen.
  function grab(item, name, next) {
    item.grabToImage(function(result) {
      result.saveToFile(shell.outDir + "/" + name + ".png")
      next()
    })
  }

  function done() {
    if (widget) widget.close()
    Qt.quit()
  }

  function start() {
    if (!widget || !widget.desktopEntry) { begin.start(); return }
    if (shotKind === "desktop") {
      // The panel as a click opens it, without the Hyprland focus grab a
      // click-opened panel holds, so the live session keeps its focus.
      shell.popupWindow().triggerMode = "hover"
      widget.open()
    }
    settle.start()
  }

  function capture() {
    var card = shell.cardItem()
    if (shotKind === "desktop" && (!card || card.height < 100)) { settle.start(); return }
    var origin = desktopContent.mapToGlobal(0, 0)
    var w = widget.mapToGlobal(0, 0)
    var geometry = {
      shot: shotKind,
      entry: String(widget.desktopEntry.name || ""),
      icon: String(widget.iconSource),
      widget: { x: w.x - origin.x, y: w.y - origin.y, width: widget.width, height: widget.height },
      left: { width: leftSide.width + Style.space(8) * 2 },
      desktop: { width: desktop.width, height: desktop.height }, bar: { height: barStrip.height }
    }
    if (shotKind === "bar") {
      console.log("PREVIEW-GEOMETRY " + JSON.stringify(geometry))
      shell.grab(barStrip, "bar", shell.done)
      return
    }
    // The desktop and the card are separate windows: grab both and log
    // where the card sits on the desktop, for render-preview.py to stack.
    // The popup sits where its anchor puts it on the desktop window.
    var popup = shell.popupWindow()
    geometry.card = { x: popup.anchor.rect.x, y: popup.anchor.rect.y, width: card.width, height: card.height }
    console.log("PREVIEW-GEOMETRY " + JSON.stringify(geometry))
    shell.grab(desktopContent, "desktop", function() { shell.grab(card, "card", shell.done) })
  }

  Timer { id: settle; interval: 900; onTriggered: shell.capture() }
  Timer { id: begin; interval: 1200; running: true; onTriggered: shell.start() }
}
