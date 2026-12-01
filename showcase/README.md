# Showcase

An onboarding and feature showcase for Crit Overlay, filmed from the real
app. This folder is separate from the application: it is never packaged,
and nothing here changes `crit_overlay/`.

Work in progress on `exp/onboarding-showcase`. Two of its sections,
"Reading the toolbar" and "Keys worth learning first", graduated to the
usage guide; their source and renderer are on `main`
(`docs/images/src/`, `python -m ui_lab.docs_graphics`). `site/index.html`
still carries its own copy of both for the page as a whole.

## How the assets are made

`stage.py` runs the real `Overlay` on Qt's offscreen platform, on one fake
1440 x 900 monitor at 200%. A synthetic desktop (an image viewer showing the
piece under review) stands in for `QScreen.grabWindow`, so captures go
through the app's own grab, crop and fit. Input is synthetic Windows Ink
pen and mouse events sent to the app's own handlers, so brush strokes come
from libmypaint with real pressure. Frames are `QWidget.grab()` of the
overlay composited over the desktop. Pointers are painted on afterwards,
because a window grab doesn't include the cursor.

```
python -m showcase.scenes            # every scene, into showcase/out/
python -m showcase.scenes hero capture
```

It needs a staged `mypaint.dll` (see the repository's `CLAUDE.md`) and
`ffmpeg` on `PATH` for the GIF and MP4 loops.

## The work under review

All CC0, credited in [art/CREDITS.md](art/CREDITS.md) and staged by
`pieces.py`: a figure master study (Carpeaux, *Ugolino*), an industrial
design review (a drill render), a lookdev material pass (a megaphone
render) and a composition study (Cole, *The Oxbow*).

## Outputs (`showcase/out/`)

| File | What it shows |
|---|---|
| `hero-light.png`, `hero-dark.png` | Master study of *Ugolino*: gesture, pyramid, a detail callout, margin notes (2880 x 1800) |
| `export.png` | What F9 saves from the drill review |
| `loop-capture.*` | R: drag a region around the drill render; the capture docks under the toolbar |
| `loop-markup.*` | Drill design review: axes, a red-line palm swell, an arrow, markers, margin notes |
| `loop-critique.*` | Megaphone lookdev: spotlight on the enamel, a callout on its wear, with notes |
| `loop-analysis.*` | *The Oxbow*: thirds, golden spiral, grayscale, value groups |
| `toolbar-*.png`, `hud-*.png`, `panel-*.png` | The chrome on its own, transparent, at 2x |

Each loop comes as a GIF (for Markdown and GitHub) and an MP4 (for web
pages). `site/index.html` is the showcase page built from them.
