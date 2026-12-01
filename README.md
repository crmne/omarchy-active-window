# crmne Active Window for Omarchy

A native Quattro/Quickshell active-window widget with the focused
application's actual desktop icon and its window title.

![The Active Window widget in a stand-in Omarchy bar on the Everforest wallpaper, showing a made-up Typora document, with its right-click appearance panel open](preview.png)

![The widget's bar section in the Everforest, Tokyo Night, Gruvbox and Catppuccin Latte themes, the last one icon-only, all with made-up window titles](preview-bar.png)

The previews show the actual widget and appearance panel, loaded the way
Omarchy's shell loads plugins, in a stand-in for the Omarchy bar. The windows
and workspaces are synthetic: the widget is fed a made-up window title instead
of Hyprland's active window, and the icons are those of installed apps
(Typora, Chromium and Obsidian) from the system icon theme. Each image uses a
stock Omarchy theme generated into a throwaway home directory. To regenerate
them on an Omarchy machine, run `scripts/render-preview.py` in a Wayland
session; the bar is on screen for a few seconds while it renders.

Icon lookup uses three pieces of runtime information, in order to handle both
normal applications and Chromium web apps:

- the active Wayland/Hyprland application class;
- Hyprland's initial class and process ID;
- the running process executable from `/proc/<pid>/exe`.

Those values are matched against Freedesktop desktop entries, including
`StartupWMClass`, and the matched entry's themed icon is rendered. An entry
whose icon is a file path is shown only once that path is known to be a
regular file; until then the generic application icon stands in. Linux
Wayland windows do not carry a portable embedded icon themselves, so this is
the standard reliable route to the icon belonging to the running app.

## Install

```bash
omarchy plugin add https://github.com/crmne/omarchy-active-window.git --enable --yes
omarchy bar move crmne.active-window --section left --after omarchy.workspaces
```

## Requirements

- Omarchy Quattro with its Quickshell-based shell.
- Hyprland and standard Freedesktop desktop entries for application matching.

There are no additional packages, services, or helper scripts.

## Remove

```bash
omarchy plugin remove crmne.active-window --yes
```

For local development, put or link this repository at
`~/.config/omarchy/plugins/crmne.active-window` and run:

```bash
omarchy-shell shell rescanPlugins
omarchy plugin enable crmne.active-window --section left --after omarchy.workspaces
```

The Omarchy bar settings UI exposes icon saturation from 0% (grayscale) through
100% (the original icon) to 200% (boosted), plus icon size, title width, an
icon-only toggle, and a toggle for the width animation.

The widget slides to its new width when the title changes. Turn off **Animate
width changes** to resize it instantly. On Omarchy 4.5 and later it also
resizes instantly while Omarchy's animations are off (`omarchy toggle
animations`).

Left click activates the window the label shows, middle click closes that
same window, and right click opens an appearance panel. The panel previews
and persists saturation, icon size, title width, the icon-only toggle, and the
width animation toggle directly in `shell.json`. **Reset to defaults** returns
all of them to their defaults at once.

## Tests

```bash
node --test tests/
python3 tests/widget.py
```

The Node tests check that the widget's defaults match `manifest.json` and how
a reset treats stored settings. The widget test needs the installed Omarchy
shell and Quickshell. It loads the actual widget and Omarchy UI components
offscreen with a synthetic window, checks the width animation, the
appearance panel's controls, that clicks act on the window the label shows,
and that an icon path is loaded only when it is a regular file, and records
settings writes instead of saving them.
