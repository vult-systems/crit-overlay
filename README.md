# Crit Overlay

Visual critique and annotation for artists, educators and creative teams. Capture any part of the screen, mark it up with a pen or mouse, and save the result at full resolution. It runs on top of whatever you're reviewing: a render, a Photoshop file, Maya, a video, a browser.

- Portable: no installer, no admin rights, nothing else to install.
- Windows 10 (1809 or later) or Windows 11, 64-bit. Pen pressure and tilt through Windows Ink.

## Download and quick start

Download the latest zip from [Releases](https://github.com/vult-systems/crit-overlay/releases), extract it and run `CritOverlay.exe`.

1. Drag a rectangle around the work to capture it (Shift+R takes the whole monitor), or click once to draw over the live screen.
2. Mark it up with brushes, shapes, text and critique tools.
3. Press **F9** to save. The image opens, and Explorer shows the file ready to share.
4. Press **Esc** to hide to the tray. **Ctrl+Alt+D** brings back the same session.

## What it does

**Capture.** A captured area becomes a still image centered on the monitor. Zoom and pan around it, add a margin for written notes (any color, each side sized on its own) and a backdrop for busy pages. Exports keep the image's own resolution.

**Draw and annotate.** Pressure- and tilt-sensitive brushes from the libmypaint engine (Studio Pen, Pencil, Ink, Marker, Soft Brush, hard and soft erasers), rectangles, ellipses, lines, arrows and text in a curated set of IBM Plex faces and a handwritten one, plus any installed font. The Select tool moves, resizes, rotates and restyles annotations, moves drawings, and edits several at once. The eraser removes annotations whole and erases drawings partly. Full undo and redo.

**Critique.** Numbered markers, spotlights that dim the rest of the image, and magnified detail callouts. Composition guides (grid, thirds, golden ratio and spiral, center lines, diagonals) and non-destructive image analysis (grayscale, value groups, saturation, squint, exposure, contrast, mirror) stay on screen unless you include them in the export.

**Fit the room.** One monitor at a time, lined up at its own scaling; F7 moves to the next, from laptop to projector. Pass-through (F8) lets you click into the app underneath. Lives in the tray, with a global hotkey and optional Start with Windows.

## Keyboard shortcuts

New here? Start with the [keys worth learning first](docs/USAGE.md#keys-worth-learning-first) and the labelled guide to [reading the toolbar](docs/USAGE.md#reading-the-toolbar).

| Key | Action |
|---|---|
| V / B / E / T | Select, brush, eraser, text |
| U / K | Cycle shapes, cycle critique tools |
| [ / ] | Size |
| Ctrl+Z / Ctrl+Shift+Z | Undo, redo |
| R / Shift+R | Capture an area, the whole monitor |
| Space + drag | Pan the capture |
| Ctrl+0 / Ctrl+1 | Fit the capture, actual pixels |
| M / Shift+B | Margin, backdrop |
| G / Shift+G / Shift+H | Guides, grayscale, mirror |
| F7 / F8 / F9 | Next monitor, pass-through, save |
| Esc | Back out one step, then hide to the tray |
| Ctrl+Alt+D | Show or hide from any app |

Every shortcut, the toolbar and Canvas HUD, monitors, capture and margin details, and command-line options are in the [usage guide](docs/USAGE.md).

## Documentation

- [Usage](docs/USAGE.md): [reading the toolbar](docs/USAGE.md#reading-the-toolbar), [keys worth learning first](docs/USAGE.md#keys-worth-learning-first), tools, critique, capture and margin, tray and hotkey, monitors, options, file locations
- [Compatibility](docs/COMPATIBILITY.md): tested hardware and known limitations
- [Deployment](docs/DEPLOYMENT.md): school and work machines
- [Troubleshooting](docs/TROUBLESHOOTING.md): problems and fixes
- [Building](docs/BUILDING.md): standalone builds, CI, releases, running from source
- [Changelog](CHANGELOG.md)

## License

MIT. See [LICENSE](LICENSE).

Built with [Qt for Python](https://doc.qt.io/qtforpython/) (PySide6, LGPLv3) and packaged with [PyInstaller](https://pyinstaller.org/). Bundles [libmypaint](https://github.com/mypaint/libmypaint) (ISC), [json-c](https://github.com/json-c/json-c) (MIT), [mypaint-brushes](https://github.com/mypaint/mypaint-brushes) (CC0), [Phosphor](https://phosphoricons.com) icons (MIT), the Inter, IBM Plex Sans, IBM Plex Sans Condensed, IBM Plex Mono, IBM Plex Serif, Barlow Condensed, Kalam and Architects Daughter fonts (SIL Open Font License 1.1) and Permanent Marker (Apache 2.0). Each license ships alongside it.
