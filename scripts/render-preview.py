#!/usr/bin/env python3
"""Render the README and marketplace images from the plugin's real UI.

scripts/preview/shell.qml shows the real widget on a made-up desktop (a
stock theme's wallpaper under a stand-in for the Omarchy bar) and grabs it.
The widget is a staged copy of BarWidget.qml whose Hyprland and Wayland
active-window sources are plain properties, fed a fictional window, so
nothing reads this session's windows. The icon is the matching installed
app's own, from the system icon theme. Each run uses a stock Omarchy theme,
generated with Omarchy's own templates into a throwaway HOME, so the images
never show the theme in use here; fonts still come from ~/.config.

Quickshell is scaled to draw at exactly 3x device pixels, with nothing
resampled. It needs a running Wayland session, since the desktop is a
layer-shell surface: it is on screen for a few seconds.

    preview.png        the bar on a desktop, with the appearance panel open.
                       The marketplace card shows only a band from the
                       middle, about 2.7 times as wide as it is tall, so the
                       bar sits in that band, below a title.
    preview-bar.png    the bar's left section in several themes.

    scripts/render-preview.py [--only hero|bar]... [--keep DIR]
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parent.parent
OMARCHY = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"))
SHELL = OMARCHY / "shell"
THEMES = OMARCHY / "themes"
SCALE = 3

HERO_THEME, HERO_WALLPAPER = "everforest", "1-tree-tops.webp"
DEFAULTS = {"iconSaturation": 100, "iconSize": 16, "maxWidth": 280, "showTitle": True, "animateWidth": True}
# Invented titles. The classes are installed apps, so the icons are theirs.
HERO_WINDOW = {"title": "garden-plan.md - Typora", "class": "typora", "settings": DEFAULTS}
BAR_ROWS = [
    ("everforest", {"title": "garden-plan.md - Typora", "class": "typora", "settings": DEFAULTS}),
    ("tokyo-night", {"title": "Seed swap sign-up - Chromium", "class": "chromium", "settings": DEFAULTS}),
    ("gruvbox", {"title": "Allotment rota - Field Notes - Obsidian", "class": "obsidian", "settings": DEFAULTS}),
    ("catppuccin-latte", {"title": "Seed swap sign-up - Chromium", "class": "chromium",
                          "settings": dict(DEFAULTS, showTitle=False)}),
]


def monitor_scale():
    monitors = json.loads(subprocess.check_output(["hyprctl", "monitors", "-j"]))
    focused = next((m for m in monitors if m.get("focused")), monitors[0])
    return float(focused["scale"])


def theme_colors(theme):
    colors = {}
    for line in (THEMES / theme / "colors.toml").read_text().splitlines():
        m = re.match(r'\s*([a-z_]+)\s*=\s*"(#[0-9A-Fa-f]{6})"', line)
        if m:
            colors[m.group(1)] = m.group(2)
    return colors


def fake_home(work, theme):
    """A HOME whose current theme is a stock one, rendered from templates."""
    home = Path(tempfile.mkdtemp(prefix=f"home-{theme}.", dir=work))
    state = home / ".local/state/omarchy/current"
    (state / "next-theme").mkdir(parents=True)
    (home / ".config").symlink_to(Path.home() / ".config")
    (home / ".local/share").symlink_to(Path.home() / ".local/share")
    for name in ("colors.toml", "shell.toml"):
        if (THEMES / theme / name).exists():
            shutil.copy(THEMES / theme / name, state / "next-theme" / name)
    subprocess.run([str(OMARCHY / "bin/omarchy-theme-set-templates")], check=True, stdout=subprocess.DEVNULL,
                   env=dict(os.environ, HOME=str(home), OMARCHY_PATH=str(OMARCHY)))
    if (THEMES / theme / "shell.toml").exists():
        shutil.copy(THEMES / theme / "shell.toml", state / "next-theme/shell.toml")
    (state / "next-theme").rename(state / "theme")
    return home


def stage_widget(target):
    """The real widget and its scripts, with the active window settable."""
    target.mkdir()
    text = (ROOT / "BarWidget.qml").read_text()
    for old, new in [
        ("readonly property var waylandToplevel: ToplevelManager.activeToplevel", "property var waylandToplevel: null"),
        ("readonly property var hyprlandToplevel: Hyprland.activeToplevel", "property var hyprlandToplevel: null"),
    ]:
        if text.count(old) != 1:
            sys.exit(f"BarWidget.qml changed, cannot stage: {old}")
        text = text.replace(old, new)
    (target / "BarWidget.qml").write_text(text)
    for script in ROOT.glob("*.js"):
        shutil.copy(script, target)


def run(work, theme, shot, window, wallpaper=None):
    """Runs the harness once; returns its output directory and geometry."""
    home = fake_home(work, theme)
    cfg = Path(tempfile.mkdtemp(prefix=f"cfg-{theme}-{shot}.", dir=work))
    (cfg / "Commons").symlink_to(SHELL / "Commons")
    (cfg / "Ui").symlink_to(SHELL / "Ui")
    stage_widget(cfg / "plugin")
    shutil.copy(ROOT / "scripts/preview/shell.qml", cfg / "shell.qml")
    out = cfg / "out"
    out.mkdir()
    env = dict(os.environ, HOME=str(home), PREVIEW_OUT=str(out), PREVIEW_SHOT=shot,
               PREVIEW_WINDOW=json.dumps(window), PREVIEW_WALLPAPER=str(wallpaper or ""),
               QT_SCALE_FACTOR=f"{SCALE / monitor_scale():.6f}")
    log = subprocess.run(["timeout", os.environ.get("PREVIEW_TIMEOUT", "90s"), "quickshell", "-p", str(cfg), "--no-color"],
                         env=env, capture_output=True, text=True)
    text = log.stdout + log.stderr
    # A script error in the plugin is a bug even when an image comes out.
    errors = [line for line in text.splitlines()
              if re.search(r"TypeError|ReferenceError|SyntaxError|is not a function|is not defined|not attached to a window|Unable to assign|Error loading", line)]
    if errors:
        sys.exit("QML errors while rendering:\n" + "\n".join(errors))
    geometry = None
    for line in text.splitlines():
        if "PREVIEW-GEOMETRY " in line:
            geometry = json.loads(line.split("PREVIEW-GEOMETRY ", 1)[1])
    names = ["desktop", "card"] if shot == "desktop" else ["bar"]
    if geometry is None or any(not (out / f"{n}.png").exists() for n in names):
        sys.exit(f"render failed for {theme} {shot}\n{text}")
    print(f"{theme} {shot}: {geometry['entry']} ({geometry['icon']})", file=sys.stderr)
    return out, geometry


def font(size, weight="Regular"):
    for family in (f"IBM Plex Sans:style={weight}", f"sans:style={weight}"):
        path = subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True)
        if path:
            return ImageFont.truetype(path, size)


def rgb(hex_):
    return tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))


def rounded(image, radius, corners=(True, True, True, True)):
    """Rounds the chosen corners: top left, top right, bottom left, bottom right."""
    w, h = image.size
    big = 4  # drawn large and scaled down, for a smooth edge
    mask = Image.new("L", (w * big, h * big), 255)
    draw = ImageDraw.Draw(mask)
    r = radius * big
    spots = ((0, 0), (w * big - r, 0), (0, h * big - r), (w * big - r, h * big - r))
    for on, (x, y), (cx, cy) in zip(corners, spots, ((r, r), (0, r), (r, 0), (0, 0))):
        if on:
            draw.rectangle((x, y, x + r, y + r), fill=0)
            draw.ellipse((x + cx - r, y + cy - r, x + cx + r, y + cy + r), fill=255)
    image = image.convert("RGBA")
    image.putalpha(mask.resize((w, h), Image.LANCZOS))
    return image


def shadow(canvas, box, radius, blur, opacity):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius, fill=(0, 0, 0, int(255 * opacity)))
    canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def hero(work):
    """The bar on a desktop, the appearance panel open beneath it, under a title."""
    wallpaper = THEMES / HERO_THEME / "backgrounds" / HERO_WALLPAPER
    out, g = run(work, HERO_THEME, "desktop", HERO_WINDOW, wallpaper)
    desk = Image.open(out / "desktop.png").convert("RGBA")
    card = Image.open(out / "card.png").convert("RGBA")
    desk.alpha_composite(card, (round(g["card"]["x"] * SCALE), round(g["card"]["y"] * SCALE)))

    W, H, left, top = 2560, 1600, 180, 360
    colors = theme_colors(HERO_THEME)
    canvas = Image.open(wallpaper).convert("RGB")
    scale = max(W / canvas.width, H / canvas.height)
    canvas = canvas.resize((round(canvas.width * scale), round(canvas.height * scale)), Image.LANCZOS)
    canvas = canvas.crop(((canvas.width - W) // 2, (canvas.height - H) // 2, (canvas.width - W) // 2 + W, (canvas.height - H) // 2 + H))
    canvas = canvas.filter(ImageFilter.GaussianBlur(40))
    canvas = Image.blend(canvas, Image.new("RGB", (W, H), rgb(colors["background"])), 0.72).convert("RGBA")

    # The screen's top left corner: the left of the bar and the panel.
    view = desk.crop((0, 0, W - left, H - top))
    view = rounded(view, 30, (True, False, False, False))
    shadow(canvas, (left, top, W + 60, H + 60), 30, 36, 0.55)
    canvas.alpha_composite(view, (left, top))

    draw = ImageDraw.Draw(canvas)
    draw.text((left, 118), "Active Window + Icon", font=font(92, "SemiBold"), fill=rgb(colors["foreground"]))
    draw.text((left + 4, 236), "The focused window's title and app icon in the Omarchy bar.",
              font=font(40), fill=rgb(colors["foreground"]) + (170,))
    return canvas.convert("RGB")


def bar_strip(work):
    """The bar's left section in several themes, each on its own bar."""
    rows = []
    for theme, window in BAR_ROWS:
        out, g = run(work, theme, "bar", window)
        bar = Image.open(out / "bar.png").convert("RGBA")
        rows.append((theme, window, bar.crop((0, 0, round(g["left"]["width"] * SCALE), bar.height))))
    pad, gap, label_h, inner = 64, 36, 60, 18
    width = 2 * pad + max(r[2].width for r in rows) + 120
    height = pad + sum(label_h + r[2].height + 2 * inner for r in rows) + gap * (len(rows) - 1) + pad
    hero_colors = theme_colors(HERO_THEME)
    canvas = Image.new("RGBA", (width, height), tuple(max(0, c - 8) for c in rgb(hero_colors["background"])) + (255,))
    draw = ImageDraw.Draw(canvas)
    label = font(30)
    y = pad
    for theme, window, image in rows:
        name = theme.replace("-", " ").title()
        if not window["settings"].get("showTitle", True):
            name += ", icon only"
        draw.text((pad, y), name, font=label, fill=rgb(hero_colors["foreground"]) + (190,))
        y += label_h
        bar = Image.new("RGBA", (width - 2 * pad, image.height + 2 * inner), rgb(theme_colors(theme)["background"]) + (255,))
        bar.alpha_composite(image, (0, inner))
        canvas.alpha_composite(rounded(bar, 14), (pad, y))
        y += bar.height + gap
    return canvas.convert("RGB")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", help="keep the work directory here")
    parser.add_argument("--only", choices=["hero", "bar"], action="append")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="active-window-preview."))
    try:
        jobs = {"hero": ("preview.png", hero), "bar": ("preview-bar.png", bar_strip)}
        for key in args.only or jobs:
            name, make = jobs[key]
            image = make(work)
            image.save(ROOT / name, optimize=True)
            print(f"{name}: {image.width}x{image.height}")
    finally:
        if args.keep:
            shutil.copytree(work, args.keep, dirs_exist_ok=True, symlinks=True)
        shutil.rmtree(work)


if __name__ == "__main__":
    main()
