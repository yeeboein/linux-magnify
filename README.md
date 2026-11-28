# linux-magnify

**linux-magnify** brings a dock with **macOS-style magnification** to Linux: **linux-magnify magdoc**. Move the cursor across it and
the icons swell smoothly, with neighbours tapering off on a cosine curve and the
point under the cursor staying put, like the macOS Dock.

It is one standalone dock that runs on many desktops, so it does not depend on any
single DE's panel:

| Desktop / compositor | How it attaches | Running-app indicators & focus |
|---|---|---|
| **KDE Plasma 6 (Wayland)** | wlr-layer-shell | ✅ (built-in KWin script) |
| **KDE Plasma (X11)** | EWMH dock window | ✅ |
| **Hyprland** | wlr-layer-shell | ✅ (`hyprctl`) |
| **Sway / SwayFX** | wlr-layer-shell | ✅ (`swaymsg`) |
| **niri** | wlr-layer-shell | ✅ (`niri msg`) |
| river, Wayfire, labwc, COSMIC, other wlroots | wlr-layer-shell | launch only |
| **XFCE, Cinnamon, MATE, Budgie, LXQt, i3, Openbox** (X11) | EWMH dock window | ✅ |
| **GNOME** | GNOME Wayland has no layer-shell, so the dock uses XWayland automatically. It works best on "GNOME on Xorg" | ✅ on Xorg |

## Features

- Smooth, frame-synced magnification (cosine falloff, configurable size and spread)
- **Only magdoc:** your original panels and docks are hidden all the time while linux-magnify is enabled, also across logins, and come back when you turn linux-magnify off (see [below](#your-original-panels))
- **Copies your panel:** the pinned apps and the launcher ("home") icon come from your existing panel or dock
- **Start menu:** the home button (and the Meta key on Plasma) opens linux-magnify's own start menu, built with Quickshell. It opens just above the dock, so the dock never covers it
- Shows only pinned apps and open apps, with running-app dots
- **Pin your own apps:** right-click any icon to pin or unpin it, or manage the list in linux-magnify Settings
- **Hiding modes:** always visible, hide when a window covers the dock, always auto-hide, or the same as your original panel. Push the pointer against the screen edge to bring a hidden dock back.
- **linux-magnify Settings** (Quickshell) with an on/off switch: every option, applied live
- **Update notifications:** linux-magnify tells you when a new version is out, and installs it with one click
- Position on the bottom, top, left or right edge, any monitor
- App-name label above the hovered icon, and a bounce when an app launches
- **Works like a normal dock:** click an app to bring it to the front, click it again to minimize it, middle-click for a new window. One dot per open window (up to three).
- **Window previews:** hover an open app to see a thumbnail of each of its windows. Click one to switch to it, × (or middle-click) to close it. Clicking an app with several windows shows them all; scrolling over an icon cycles through them.
- Input passes through the transparent part of the dock, so only the shelf and icons take clicks

## Install

1. Install the dependencies. Package names vary a little between distro releases.

   ```bash
   # Arch / Manjaro / EndeavourOS
   sudo pacman -S gtk4 gtk4-layer-shell python-gobject python-cairo python-xlib
   ```
   ```bash
   # Fedora
   sudo dnf install gtk4 gtk4-layer-shell python3-gobject python3-cairo python3-xlib
   ```
   ```bash
   # Debian 13 / Ubuntu 24.10+
   sudo apt install gir1.2-gtk-4.0 gir1.2-gtk4layershell-1.0 python3-gi python3-gi-cairo python3-xlib
   ```
   ```bash
   # openSUSE Tumbleweed
   sudo zypper install typelib-1_0-Gtk-4_0 typelib-1_0-Gtk4LayerShell-1_0 python3-gobject-cairo python3-xlib
   ```

   `gtk4-layer-shell` is needed on Wayland and `python-xlib` on X11.

   For **window-preview thumbnails on KDE Plasma**, also install a C compiler
   (Arch: `sudo pacman -S --needed base-devel`). The installer builds a tiny helper,
   `linux-magnify-shot`, and registers it with KWin, which only gives window screenshots to
   programs it trusts. Without it, previews show the app icon and window title. On Hyprland
   and Sway, thumbnails use `grim` (`sudo pacman -S grim`).

   **Quickshell** (recommended) gives you the linux-magnify start menu and the Quickshell settings app.
   On Arch it's `sudo pacman -S quickshell` (or the `quickshell-git` AUR package). Without it,
   the home button opens KRunner on Plasma and the settings open in a GTK window.

2. Install linux-magnify:

   ```bash
   ./install.sh
   ```

   This puts the `linux-magnify` command in `~/.local/bin` (with `magdoc` as a short alias),
   writes a starter config, and can enable autostart for desktops that read
   `~/.config/autostart`.

   Or run it straight from the checkout:

   ```bash
   python3 -m linux_magnify
   ```

### Hyprland

Add to `~/.config/hypr/hyprland.conf`:

```ini
exec-once = linux-magnify
bind = SUPER, SPACE, exec, linux-magnify --menu   # optional: open the linux-magnify start menu

# Optional: blur behind the shelf (layer namespace is "magdoc").
# Rule syntax differs between Hyprland versions; this is the classic form.
layerrule = blur, magdoc
layerrule = ignorezero, magdoc
```

### Sway

```ini
exec linux-magnify
bindsym $mod+space exec linux-magnify --menu
```

### KDE Plasma

Run `./install.sh` and answer yes to autostart, or use the switch in linux-magnify Settings. Then:

- Your Plasma panels are removed (after backing up their exact configuration), so they can't pop up when you touch a screen edge or open a menu, and they don't flash at login.
- Their pinned apps and launcher icon are copied to linux-magnify.
- The **Meta key** opens the linux-magnify start menu, since Plasma's own menu (Kickoff) lived in the removed panel.
- Running-app dots, click-to-focus and window dodging use a small KWin script that linux-magnify loads itself.

Turning linux-magnify off (`linux-magnify --disable`, or the switch in linux-magnify Settings) puts the panels back exactly as they were and restarts plasmashell. Any other desktop changes you made in the meantime, such as your wallpaper or desktop widgets, are kept.

## linux-magnify Settings

Open **linux-magnify Settings** from your app menu or the start menu, right-click any dock icon and pick **linux-magnify Settings…**, or run:

```bash
linux-magnify --settings
```

It's a Quickshell app that follows your Plasma colour scheme. If Quickshell isn't installed, a GTK version opens instead, and `linux-magnify --settings --gtk` forces the GTK one.

- **General:** the **Enable linux-magnify magdoc** switch starts linux-magnify and turns on autostart. Turning it off stops linux-magnify and brings your original panels back. Also position, monitor, hiding mode, labels, open apps, and which original panels to hide.
- **Appearance:** icon size, magnification, spread, animation speed, spacing, colours, and the icon theme. By default this follows the icon pack chosen in your system settings, and changes along with it.
- **Apps:** pinned apps. Add, remove and reorder them, or copy them from your original panel again.
- **Home button:** show or hide it, and override its icon or command.
- **Updates:** the installed and latest versions, **Check Now** and **Update Now**, and whether to be notified about new versions.

Changes apply to the running dock immediately. You can also turn linux-magnify off from the start menu (**Turn Off magdoc**) or by right-clicking the home button.

## Updates

linux-magnify checks GitHub a minute after it starts and then every six hours. When a new version is out, it shows a notification with **Update now** and **Details** buttons, and the start menu shows **Update linux-magnify**. Updating downloads the new version, installs it like `./install.sh` (keeping your settings and autostart choice), and restarts the dock. Turn the notifications off in linux-magnify Settings → Updates, or set `notify = false` under `[updates]` in the config.

## Commands

| Command | What it does |
|---|---|
| `linux-magnify` | Start the dock |
| `linux-magnify --settings` | Open linux-magnify Settings |
| `linux-magnify --menu` | Open or close the start menu (bind it to a key on Hyprland/Sway) |
| `linux-magnify --update` | Download and install the latest linux-magnify, then restart the dock |
| `linux-magnify --check-updates` | Check whether a new linux-magnify is available |
| `linux-magnify --enable` | Start linux-magnify and turn on autostart |
| `linux-magnify --disable` | Stop linux-magnify, turn off autostart and bring your original panels back |
| `linux-magnify --restore-panels` | Bring the original panels back without turning off autostart |

## Your original panels

While linux-magnify is enabled, the desktop's own panels and docks are hidden **all the time**. Quitting the dock (for example at logout) doesn't bring them back; only turning linux-magnify off does.

| Desktop | What happens |
|---|---|
| KDE Plasma | Panels are removed after their configuration is backed up, and the Meta key opens the linux-magnify menu |
| Cinnamon, MATE, Xfce | Panels switch to auto-hide |
| GNOME / Ubuntu | The Dash to Dock / Ubuntu Dock extension is turned off |
| Plank, Latte, nwg-dock, Cairo-Dock and other docks | Stopped, then started again when linux-magnify is turned off |
| Waybar, Polybar, tint2 and other bars | Stopped too (with the default "Every panel and dock") |

Choose **Panels on the dock's edge** or **Don't hide anything** in linux-magnify Settings (General → Hide the original panels) to keep some panels.

Everything changed is recorded in `~/.local/state/linux-magnify/` before it's changed, so a crash can't lose your setup. If you ever uninstall linux-magnify, or need your panels back, run:

```bash
linux-magnify --disable
```

The pinned apps are copied from the Plasma task manager, the Cinnamon, Xfce or GNOME favourites, Plank or nwg-dock. They stay in sync with your panel until you change the list yourself.

## Hiding

`hide_mode` (General → Hiding in the settings app):

- **Same as original panel** (`auto`): copies your panel's setting, read before the panel is hidden
- **Always visible** (`never`): reserves space so maximised windows stop above the dock
- **Hide when a window covers it** (`dodge`)
- **Always auto-hide** (`always`)

When the dock is hidden, push the pointer against the screen edge to show it. Dodging needs window positions, which come from KWin (Plasma, through a small KWin script the dock loads), Hyprland, Sway, or any X11 window manager.

## Configure

Edit `~/.config/linux-magnify/config.toml`. The dock reloads it when you save.
See [`data/config.example.toml`](data/config.example.toml) for every option.

```toml
[dock]
position = "bottom"
icon_size = 48
magnification = 2.0   # 1.0 disables the effect
spread = 3.0          # icons affected on each side
hide_mode = "auto"    # auto | never | dodge | always

[apps]
pinned = ["org.kde.dolphin", "firefox", "org.kde.konsole",
          { name = "htop", exec = "kitty htop", icon = "utilities-system-monitor" }]
```

Command-line overrides:

```bash
linux-magnify --position left --magnification 2.5 --icon-size 56
```

Use `--backend x11` to force XWayland, for example on a compositor without layer-shell.

## How it works

- `linux_magnify/magnify.py` holds the pure math, which is unit tested. Each icon's
  scale comes from its distance to the cursor, measured against the *resting*
  layout so there's no feedback jitter. The grown row is then shifted so the
  cursor's relative position along it stays fixed.
- `linux_magnify/dock.py` is a GTK4 widget. It draws the shelf and icons with
  `GtkSnapshot`, animates in a frame-clock tick callback (it only runs while
  something is moving), and updates the surface's input region every frame.
- On Wayland the window becomes a `wlr-layer-shell` surface anchored to a screen
  edge. The program re-execs itself with `LD_PRELOAD=libgtk4-layer-shell.so`,
  which that library requires. On X11 it is marked `_NET_WM_WINDOW_TYPE_DOCK`
  with struts and positioned through python-xlib.
- `linux_magnify/windows.py` gets the open windows and their positions from the
  compositor (a KWin script on Plasma, hyprctl, swaymsg, niri, or EWMH on X11) and
  matches them to icons by desktop id, `StartupWMClass` or executable name.
- `linux_magnify/panels.py` hides and restores the original panel and copies its
  pinned apps; `linux_magnify/home.py` finds its launcher icon and menu.
- `linux_magnify/panels.py` also removes and restores Plasma panels: it backs up
  `plasma-org.kde.plasma.desktop-appletsrc` and `plasmashellrc`, and on restore merges
  back only the removed panels' sections before restarting plasmashell.
- `linux_magnify/qml/menu.qml` is the start menu and `linux_magnify/qml/settings.qml`
  the settings app (Quickshell). The settings app reads and writes the config through
  `linux-magnify --config-json` / `--config-set`; `linux_magnify/settings.py` is the GTK fallback.
- The dock owns the D-Bus name `io.github.linux_magnify.Dock` (`ToggleMenu` for the
  Meta key, `Windows` for the KWin script).

## Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT
