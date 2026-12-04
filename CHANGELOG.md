# Changelog

## Unreleased

**Changed**

- Export settings in one place: the Canvas HUD's **Export** panel holds
  what the saved image includes (composition guides, view mode and
  mirroring, the Crit notes legend) and Save image. The guides, view mode
  and library panels no longer repeat their own "Include in export".
- The Crit Library panel has three drawers and one search: Instruments
  (one row per instrument, by family; its variant in the properties row),
  Crit notes (shorthand, then notes by discipline) and Presets (built-in
  starting points, then yours). Built-in presets that only set a variant
  are no longer listed (ids saved in settings or shared files still
  work).
- Regions and treatments: rectangles, ellipses and lassos are regions
  whose treatments (outline, fill, hatch, dim the rest) change at any time
  without redrawing them, in the Treatments panel (was the Fill panel).
  A spotlight is a region that dims, so it can be filled or hatched, and
  any region can become a spotlight; switching a spotlight's shape keeps
  it in place.
- Line style and outline width for callouts and spotlights live in the
  properties row only, as for shapes; the critique panel keeps each tool's
  own settings.
- One tool rule for every drawing tool: a drag always draws something new,
  even over other annotations (an instrument tool used to move the
  instrument under the press instead), and a click on an annotation of the
  tool's own kind selects it without changing tools, its handles adjusting
  it. Holding Ctrl is Select until you let go, in any tool.
- Color and opacity follow the editing rule every other setting does.
  Recoloring a selection changes only the selection, not the color of
  your next brush stroke or shape; and right after drawing a shape, its
  tool still active, a new color or opacity applies to it as width and
  line style already did. A painted brush stroke keeps its color.
- [ and ] step the size the properties row shows: text size with Text,
  marker size with markers, outline width with shapes, spotlights and
  callouts. They no longer change the hidden brush size in those tools,
  and do nothing for instruments, whose line is fixed.
- Spotlights and callouts have the line style (solid, dotted, dashed) in
  the properties row, like shapes; a selection mixing them keeps it.
- On the compact toolbar, Proportion and Rhythm keep their opacity; their
  naming controls wait for a wider toolbar instead.
- Rhythm's even variant is called Equal, so it isn't confused with the
  Even button that re-spaces the marks.

**Added**

- A labelled diagram of the toolbar and a one-page map of the keys worth
  learning first, each in light and dark, on the README and at the top
  of the usage guide.
- Crit Library (experimental prototype, #37). The Library tool (L)
  places critique instruments, browsed by kind and by discipline.

  Proportion is a few live instruments (Ticks, Rod, Frame and Heads)
  instead of fixed canons, so it adapts to stylized art:
  - every division is its own handle; double-click the span to add one,
    a division to remove it; Parts adds or removes without moving the
    others, Even spaces them again;
  - the ends resize the whole instrument and keep the divisions in place;
  - parts read in units of the first part once they differ;
  - landmark names are optional (Names shows or hides them, never the
    measurements);
  - Heads mode keeps the head from the concept art, repeated down the
    body, with a handle on every landmark; Shift on an end fits a saved
    canon over a sculpt at another scale.

  More instruments: Rhythm (spacing against the average or a
  progression), Taper (taper, swell or even thickness), Shape (negative
  space, silhouette mass or a contour drawn freehand), Plane break (hard,
  soft or ridge), Bevel (chamfer, round or support loops), Light (key,
  rim or fill, with the shadow side), Flow's edge Loops and a Gradient
  falloff with its half-way handle. Also angle and tilt, alignment, flow,
  value, temperature and focus gradients, zones, form correction and
  shorthand tags.

  Any instrument on the canvas can be saved as your own preset. Labels
  stay upright and readable in a mirrored view.

  Notes are organized by discipline: Anatomy, Character Design, Box
  Modeling, Sculpting, Texturing, Materials, Lighting and Composition,
  plus disciplines of your own (saved in My library). A placed note's
  code, title, discipline and explanation can be rewritten on that note
  alone (double-click it or use Note). The library entry stays as it
  was, and Reset to library brings its words back.

  The notes legend (codes, discipline glyphs, titles and explanations)
  is drawn live in the right or bottom margin and follows the notes as
  you place, edit or remove them. Every note shows in full: the legend
  picks its columns, the margin side grows to fit, and past the
  margin's maximum the legend extends it on screen and in exports.
  Showing it and including it in exports are separate settings. It's
  never part of the drawing.

  The preset each instrument uses, label plates and the legend settings
  are saved between sessions.

  Library files from earlier builds still load: fixed proportions become
  live ones. Files are now written as format 2.

- Lasso selection: Rect or Lasso in the Select tool's properties row (Alt
  for the other one while dragging).
- Lasso shapes: a freehand outline in Shapes, with a fill and outline of
  its own like rectangles and ellipses.
- Lasso spotlights: dim everything outside a freehand region.
- Color backdrop: the capture fades toward a color of your choosing
  (Paper, Gray, Slate, the margin's color or any color) instead of only a
  white or black wash. The color is saved.
- UI Lab: Crit Library organization studies (three ways to separate
  instruments, notes and presets).

**Fixed**

- The Canvas HUD's compact layout on small or high-scale monitors kept
  its full width with the captions gone; it now narrows (the groups are
  re-measured).
- Long critiques stay responsive. On a canvas of 300 annotations, a brush
  stroke costs about 1.2 ms per pen event (was 3.1), moving a selection
  2.1 ms (was 5.5), and undo or the end of a drag about 35 ms (was 115 to
  140): every annotation's rendered layer is kept while it is unchanged,
  instrument labels are worked out once instead of on every frame and only
  those near the repaint are drawn, and a freehand outline is smoothed once
  per frame. Replaced captures no longer stay in memory (about 30 MB kept
  over eight captures, was 67 MB: the one kept for Ctrl+Z).
- Crit Library panel: the list of entries was unreadable with the dark
  appearance (a light background behind light text).
- A capture with annotations is never discarded by accident. R and
  Shift+R are ignored mid-stroke (they cleared the canvas while painting),
  and a new capture, or a tap after R, keeps the previous one: Ctrl+Z
  brings it back. Replacements are logged with their annotation count.
- Drawing and adjusting feel much faster:
  - Dotted lines are drawn as placed dots: about 4x faster on long
    curves, where Qt's dasher took around 40 ms per freehand outline.
  - Hatched fills use a texture: a negative-space shape took 670 ms per
    pen event, now about 1 ms.
  - Instruments render once per frame instead of per pen event, and
    repaint only the area they and their labels cover.
  - Rendered instruments are reused when the canvas is rebuilt, so
    letting go of a drag no longer pauses.
- Crit Library: saving a preset no longer fails now and then on Windows
  with "Access is denied". Windows refuses to replace a file while another
  process has it open for a moment, such as an antivirus scan of the file
  just written. Saving now retries for about a second. It failed about one
  save in 130 on a development machine.
- Crit Library: Save preset stays available after opening the library
  from the Select tool (L) or picking an entry to look at it. When saving
  is off, the panel says why.
- Crit Library: instruments and the notes legend redraw about three times
  faster. Labels and the legend are drawn once and reused instead of
  being laid out on every repaint.

**Build**

- `python -m ui_lab.docs_graphics` re-renders both graphics from their
  source page (`docs/images/src/`) and the real toolbar, measuring where
  each control sits so the callouts follow toolbar changes.
- UI Lab: production components only. The painted studies (palettes,
  margin, micrographics, applied A-D, Crit Library studies and organization,
  the interaction model) are retired, kept on the
  `archive/ui-lab-studies-2026-12` branch; the Panels page shows the
  Treatments and Export panels. The lab-only palettes left `theme.py`.
- UI Lab: the real Crit Library panel and every instrument are in the
  lab, its sandbox keeps its own library (it used the user's), and the
  Crit Library studies no longer crash.
- One segmented-button component (`ui_widgets.seg_button`) replaces 22
  hand-built copies across seven modules; every panel renders the same.
- `python -m tests.perf_bench` times drawing, placing and dragging per pen
  event against a recorded baseline (`tests/perf_baseline.json`), to catch
  performance regressions.

## v2.1.0 (pre-release)

The Technical Instrument interface, for public testing. A redesigned
toolbar, critique panels and Canvas HUD; critique tools in the properties
row with dotted geometry by default; shape fills; multi-selection and
movable drawings; an eraser that removes annotations whole; and a
typography panel with a curated set of fonts. Published as a pre-release:
v2.0.0 stays the latest stable release while the pen and mixed-DPI
hardware checks are outstanding (#33, and the known limitations in
[COMPATIBILITY.md](docs/COMPATIBILITY.md#known-limitations)).

**Changed**

- The Technical Instrument interface: CritOverlay's dot-matrix icons
  throughout the toolbar, Canvas HUD, pickers, More menu and Preferences,
  dotted from 150% scaling at every icon size; a standalone capsule drag
  handle; the critique panel and the View mode previews redrawn as
  technical illustrations.
- The critique panel is the one place for critique settings (markers,
  spotlights, callouts), selected annotations included. The properties row
  shows a critique chip that opens it, plus opacity, rotation and color;
  its old critique controls are gone.
- The View mode previews are one dot-matrix plate of the same scene:
  Original in its own colors, Grayscale as a halftone, Value groups as
  bands.
- Brush tiles and the brush chip show a designed specimen per brush,
  still painted by the brush engine.
- Geometry is dotted by default: rectangles, ellipses, lines, arrows,
  callout outlines and connectors, spotlight edges, numbered markers and
  composition guides start as 1.5 px dots. A line's width is now what is
  drawn, so dotted lines have exactly that dot size, on screen and in the
  export. Annotations already on the canvas keep their look.
- Shapes have their own line width (1.5 px to start), apart from the brush
  size.
- The properties row shows the three critique tools in place of the
  critique chip. Picking one opens its panel, the active one again closes
  or reopens it, and starting an annotation closes it. The panel no longer
  repeats the three tools.
- One editing rule for shapes and critique tools: a setting changes the
  next annotation, the one just made with the still-active tool and the
  next, or only the selected one.
- Each critique tool keeps its own outline width and line style.
- Marker settings (appearance, shape, size, number color, color, opacity)
  set up the next marker and leave the one just placed alone; select a
  marker to edit it.
- The marker Next control covers 1 to 99 and steps one number per drag
  step or scroll; higher numbers, up to 999, by typing.
- Callout connectors are the outer tangents of the source and view (their
  outer corners for rect callouts), on the canvas and in the critique
  panel's illustration alike.
- Text: Enter accepts, Shift+Enter breaks a line (Ctrl+Enter still
  accepts). Clicking an existing text with the Text tool edits it.
- The eraser removes annotations it touches whole (rectangles, ellipses,
  lines, arrows, text, callouts, spotlights, markers) and still erases
  drawings partly; one eraser stroke is one undo step.
- The Text tool's properties row: a font chip opening the typography
  panel in place of the font and weight lists, and rotation as a dot
  track (for every rotatable selection).
- The curated annotation fonts are IBM Plex Sans, IBM Plex Sans Condensed,
  IBM Plex Mono, IBM Plex Serif and Kalam. Barlow Condensed, Architects
  Daughter and Permanent Marker are still bundled, under More fonts, so
  existing text and saved choices keep their look.
- The toolbar and Canvas HUD identifiers read CO / 001 and CO / 002.
- Brush options shows the stabilizer and the brush cursor directly.
  Preferences keeps only app-wide settings (appearance, input diagnostic,
  startup, reset); the pressure response, stabilizer and brush cursor are
  in Brush options.

**Added**

- An Outline width for detail callouts and spotlight edges, separate from
  their size.
- Quick controls in the properties row: Zoom, Outline and Color for
  callouts; Dim, Outline and Color for spotlights; Size, Next, Opacity and
  Color for markers.
- Numbered markers come as a dotted outline (the default), a solid outline
  or filled, for circles and squares, with an outline width.
- Spotlight edges have a line style (Solid, Dotted, Dashed).
- Optional fills for rectangles and ellipses, with their own color and
  opacity, and fill-only shapes (outline off), from a Fill panel opened by
  the fill swatch in the properties row.
- The composition guides' width takes half-pixel steps.
- Multi-selection: Shift+click, marquee and Shift+marquee; move, delete,
  copy, paste and duplicate together; shared properties (line style,
  width, opacity, color, fill) edit every selected item, with mixed
  values shown as such. Each operation is one undo step.
- Freehand drawings can be selected and moved, alone or with others. The
  brush engine repaints them where they land, keeping texture, pressure
  and erased parts.
- The typography panel (click the Text tool again, or the font chip): a
  live specimen on cap-height and baseline guides, the curated families
  set in their own faces, More fonts (the other bundled families and the
  installed system fonts, filterable), real styles, size, opacity,
  alignment, rotation and color.
- IBM Plex Sans Condensed and IBM Plex Serif are bundled (SIL OFL 1.1).

**Fixed**

- The Margin chip's on tile sits under its icon.
- Changing the line style right after drawing a callout changed only the
  next callout; it now changes that one too.

**Settings**

- The geometric defaults are saved: line styles and outline widths of
  shapes, callouts and spotlights, the markers' outline width and
  appearance. Files from earlier versions start from dotted 1.5 px lines;
  Reset to factory defaults restores them.

## v2.0.0

A new production baseline: editable annotations, the libmypaint brush
engine, critique tools and a new interface (#32). It supersedes the v1.5.0
release candidates, which never became stable; everything they added
(centered capture, tray, global hotkey, one monitor at a time) is included.
v2.0.0 was published with its hardware checks still outstanding, by the
owner's decision; they're tracked in #33, with the known limitations in
[COMPATIBILITY.md](docs/COMPATIBILITY.md#known-limitations).

**Added**

- **Editable annotations:** rectangles, ellipses, lines, arrows and text.
  The Select tool (V) moves, resizes, rotates, recolors and restyles them,
  with copy, cut, paste, duplicate, delete, arrow-key nudging and Shift
  constraints. Edits keep stacking order and erased parts, and undo works
  per change.
- **Text** in six bundled fonts with real weights (IBM Plex Sans by default,
  IBM Plex Mono, Barlow Condensed, Kalam, Architects Daughter, Permanent
  Marker). Corner handles scale it, side handles set a wrap width.
- **Rotation** for rectangles, ellipses, text and spotlights: a handle or an
  angle field, with Shift snapping to 15°.
- **libmypaint brushes** for every freehand stroke, erasers included: Studio
  Pen, Pencil, Ink, Marker and Soft Brush, hard and soft erasers. Per-brush
  pressure controls, a Soft / Normal / Firm pressure response, tilt and one
  stabilizer setting. Alt + right-drag sets size and opacity on the canvas.
- **Critique tools** (K): numbered markers, spotlights (Single or Multiple,
  one shared dim) and magnified detail callouts with independent Zoom and
  Size. All are editable with Select and export at full resolution.
- **Composition guides** (G): grid, thirds, golden ratio and spiral, center
  lines, diagonals.
- **Image analysis:** grayscale, value groups, saturation, squint, exposure,
  contrast and a mirrored view. Non-destructive and on screen only unless
  included in the export. Hold O for the original, hold H to hide
  annotations.
- **Zoom and pan on a capture:** the mouse wheel zooms around the cursor,
  Ctrl+0 fits, Ctrl+1 shows actual pixels.
- **Whole-monitor capture** (Shift+R) next to area capture (R).
- New shortcuts: V, U, T, K, Shift+N (restart numbering), Shift+Delete
  (clear all, undoable), M (margin), Shift+B (backdrop), G, Shift+G,
  Shift+H, Tab (hide the toolbar), Ctrl+C / X / V / D, Delete.

**Changed**

- **One floating toolbar** with the tools, a capture group (area, whole
  monitor, save) and a properties row for the current tool. It docks above
  a new capture and remembers its position per monitor. Application
  commands (pass-through, next monitor, preferences, exit) moved to its
  More menu.
- **Canvas HUD** under the capture for the margin (on/off, linked or
  per-side widths, any color, opacity, four edge handles on the canvas),
  the backdrop, guides and analysis. It replaces the region button and
  menu.
- **Esc backs out one step** (panel, drag, shape in progress, selection)
  and otherwise hides to the tray. It no longer discards a capture; R,
  Shift+R or *Close capture* replace or close it.
- The pen keeps pressure across show, capture and monitor switch: the
  overlay takes the foreground, opts out of press-and-hold, and uses tool
  windows instead of Qt popups (Qt turns pen input into mouse input while
  a popup is open).
- Darker neutral interface palette with Lucide icons.
- **The eyedropper is removed** (I and Alt+click). The color picker covers
  it.

**Settings**

- Settings version 4. Older settings carry over: text bold becomes a font
  weight, retired fonts map to the bundled ones, the single margin width
  becomes four linked sides, and white/black margin colors become hex
  colors. Critique, guide and analysis settings last for the session only.

**Build**

- The brush engine is part of the build: `third_party/libmypaint/build_libmypaint.py`
  builds a self-contained `mypaint.dll` (static C runtime) from hash-pinned
  libmypaint 1.6.1, json-c 0.18 and mypaint-brushes 1.3.1 sources with
  MSVC and CMake. The spec refuses to build without it, `verify_build.py`
  checks it and its licenses, and the self-test checks that every brush
  paints. Fonts and Lucide icons are vendored with their licenses.
- CI builds `mypaint.dll` once per run in a cached `native` job and hands it
  to every test job and both builds.
- No new runtime dependencies: image analysis uses Qt only.
- CI runs once per change instead of up to three times. Branch pushes no
  longer trigger it (pull requests and `main` do), and a push to `main`
  skips validation when its pull request already passed lint, tests and
  both builds on the identical tree. Jobs run only when the changed files
  can affect them: docs-only changes get a new Markdown link check
  (`packaging/check_docs.py`), test-only changes skip the builds. A single
  `ci` job is now the required check. pip downloads are cached.
- The release workflow checks the tag, `APP_VERSION`, changelog section and
  that the tag is on `main` before building. It reuses a CI build of the
  same commit when one exists, builds once on windows-2025 when the tree
  was already fully validated, and runs all of CI otherwise.
- Fixed a broken link to the release checklist in `docs/BUILDING.md`.

## v1.5.0-rc.5 (pre-release)

Fifth release candidate for v1.5.0: the centered capture workflow (#23),
added by reopening the feature freeze for it. Everything listed under
rc.4, rc.3, rc.2 and rc.1 also applies. v1.4.2 stays the stable release
until the acceptance checks in #4 pass.

**Added**

- **Centered capture** (#23). The overlay now starts in area selection,
  like a snipping tool. A dragged area is captured as a still image and
  centered on the monitor as a drawing workspace, with the desktop dimmed
  around it; a plain click gives the existing live full-monitor drawing.
  Space+drag moves the capture with its margin and strokes. A capture too
  big for the monitor with its margin is shown scaled to fit; strokes are
  kept in the image's own coordinates, so the export keeps the capture's
  full resolution and the brush keeps its on-screen size. Changing the
  margin thickness recenters it, and F7 recenters it on the next monitor.
  The image and margin share whole-pixel edges at any scaling: captures are
  cropped from a full-monitor grab, because `QScreen.grabWindow` with a
  sub-rectangle rounds its size up at fractional scaling (401 x 301 logical
  px at 150% came back 602 x 452 with Qt 6.8.3), which put a seam of
  desktop pixels between image and margin.
- **F9 on a capture saves the image, margin and strokes** (#23), composed
  from the layers at the capture's resolution, with no toolbar, cursor or
  desktop.

**Changed**

- **Area selection captures instead of setting a live drawing region**
  (#23). R and the region button's *Capture area* start a capture; the live
  drawing region from rc.2 (#10) can no longer be set from the UI (its code
  is tracked in #26). The region button keeps the margin controls and *Full
  monitor*.
- **Capturing discards drawings made on the full monitor**, and a new
  capture replaces the previous one with its strokes.
- **Esc with a capture discards it and starts a new selection.** Without a
  capture, Esc hides to the tray, also during a selection (it used to only
  cancel the selection).
- **A saved F9 screenshot hides the overlay to the tray** (#23) with the
  capture, strokes, margin and undo history kept, opens the image in the
  default viewer, then opens Explorer with the file selected 1.2 s later so
  it lands in front (`AllowSetForegroundWindow`). Ctrl+Alt+D resumes the
  session instead of starting a new selection. A failed save leaves the
  overlay up and reports it. Without a tray icon the overlay stays up.
- **Pass-through (F8) with a capture** shows only your strokes, so you can
  see what you're clicking on underneath.
- The full-monitor F9 grab also hides the hover tip, open popups, the
  pass-through badge and any selection outline.

**Fixed**

- **Tray > Screenshot while the overlay was hidden left the toolbar
  hidden** when the overlay came back (#25). The toolbar's visibility was
  read with `isVisible()`, which is false for every child of a hidden
  window.
- The drawing-region margin is filled as one shape instead of four bands,
  which left part-filled pixels where the bands met at fractional scaling
  (#24). This affects the region code path still used by `--selftest`.

## v1.5.0-rc.4 (pre-release)

Fourth release candidate for v1.5.0: the app now lives in the tray (#14).
Everything listed under rc.3, rc.2 and rc.1 also applies. v1.4.2 stays the
stable release until the acceptance checks in #4 pass.

**Changed**

- **Esc hides the overlay to the tray instead of exiting; Exit is in the
  tray menu** (#14). Esc already left the process running in the tray in
  every earlier version, because the overlay is a `Qt::Tool` window and
  closing it never counted as the last window closing, while the README
  said Esc exits. Hiding now keeps strokes, undo history, region, margin,
  backdrop and pass-through, flushes settings, stops all timers and trims
  the working set. The toolbar's last button and Alt+F4 hide too. Without a
  tray icon, Esc still exits. `quitOnLastWindowClosed` is off, so closing a
  dialog while hidden can't end the app.

**Added**

- **Ctrl+Alt+D shows/hides the overlay from any app** (#14), via
  `RegisterHotKey` and a Qt native event filter (no new dependencies).
  Configurable as `[compat] hotkey` / `--hotkey`; `none` turns it off. A
  combination owned by another program is reported in a tray notification
  and the log; the app still starts.
- **One copy per session** (#14). A named mutex is checked before Qt loads;
  a second launch exits in about 0.1 s and brings the running copy's
  overlay to the front.
- **Start with Windows** in the tray menu, off by default (#14): a Startup
  folder shortcut that runs the app with the new `--hidden` flag. No
  registry writes.
- `--selftest` checks global hotkey delivery and that hide/show keeps
  strokes, region and placement.

## v1.5.0-rc.3 (pre-release)

Third release candidate for v1.5.0: fixes the annotation margin from rc.2.
Everything listed under rc.2 and rc.1 also applies. v1.4.2 stays the stable
release until the acceptance checks in #4 pass.

**Fixed**

- The annotation margin didn't appear after selecting a region (#13). It
  is off by default, and only a text button ("Annotation margin") turned it
  on, while thickness, color and opacity looked active and did nothing.
  - Adjusting any of them now turns the margin on.
  - The toggle reads "Margin: on/off".
  - The margin controls are disabled until an area is selected.
  - Margin changes repaint immediately. A restarting debounce timer meant
    nothing redrew while a slider was being dragged.
  - Rendering, clipping and DPI mapping were already correct.

## v1.5.0-rc.2 (pre-release)

Second release candidate for v1.5.0. It adds the drawing region and the
first CI-built release; everything listed under v1.5.0-rc.1 also applies.
v1.4.2 stays the stable release until the acceptance checks in #4 pass.

**Added**

- **Drawing region and annotation margin** (#10). Press R (or use the new
  region button on the toolbar) and drag a rectangle to limit drawing to
  part of the monitor.
  - Strokes start only inside the region and are clipped at its edge. The
    clip is display-only, so going back to the full monitor shows them
    again in full.
  - The backdrop covers only the region.
  - An optional margin around the region (thickness, white/black, opacity,
    independent of the backdrop intensity) takes handwritten notes.
  - F9 then saves exactly the region and margin at device resolution, with
    the margin rendered solid so no surrounding desktop is captured.
  - The region is kept in the overlay's logical coordinates, so it lines up
    at any scale (checked against native screen grabs at 200%, 175% and
    100%), and is moved inside a smaller monitor on F7.
  - Esc now cancels an area selection before it exits the app. Margin
    settings are saved; the region is per session.

**Fixed**

- The brush cursor ring could appear in a screenshot if the mouse moved
  during the capture delay.

**Build**

- GitHub Actions CI on every push and pull request (#7). It runs pyflakes,
  compiles with warnings as errors, and runs the unit tests on Windows
  Server 2022/2025 with Python 3.13, 3.12 (locked PySide6 6.8.3) and 3.9
  (PySide6 6.7.3). It also runs `packaging\build.bat` on both runners and
  uploads the zip and `SHA256SUMS.txt`.
- Pushing a version tag creates a draft release from the CI-built zip, only
  if every check passes and the tag matches `APP_VERSION` and the
  changelog. Publishing stays manual, after hardware acceptance for stable
  releases.

## v1.5.0-rc.1 (pre-release)

Hardening for school and work machines. This is a release candidate:
v1.4.2 stays the stable release until the hardware and lab-machine checks
in docs/COMPATIBILITY.md ("Manual validation required before release") are
done. What was tested where is in the same file.

**Changed**

- The overlay now covers **exactly one monitor**, on every display
  configuration, by design (#2). Qt keeps each monitor's physical origin and
  only scales its size, so one window stretched across monitors with display
  scaling was positioned with one monitor's ratio and landed offset from the
  screens: on a 200% + 175% + 100% setup, x=-2880..16580 px instead of
  0..11120. Strokes and the toolbar didn't line up with the pen or cursor.
  A window inside one monitor lines up exactly. It starts on the monitor
  under the mouse (`--screens primary` for the primary).
- Strokes on scaled monitors are drawn at the monitor's pixel density
  instead of at 100% and upscaled, so they're sharp at 150% or 200%.
- With Qt 6.8, pens are read only through Windows Ink. If a Wacom driver has
  "Use Windows Ink" off, the pen works as a mouse (no pressure) until it's
  turned on for CritOverlay.exe.

**Added**

- A **monitor button** on the toolbar (next to pass-through) that moves the
  overlay to the next monitor; **F7** and the tray do the same. The button
  only appears with more than one monitor, and its tooltip shows which
  monitor you're on. Annotations move with the overlay.
- `--safe-mode` (mouse input, primary monitor) and `--input mouse` for
  misbehaving tablet drivers.
- Pens whose driver reports zero pressure are detected and drawn at default
  width instead of hairlines.
- `--diagnose`: report with Windows build, GPUs, monitors and scales, input
  devices, paths, and policy hints (AppLocker, Controlled Folder Access,
  mark of the web). Also in the tray under Troubleshooting.
- `--selftest`: starts for real, tours every monitor with the monitor button
  (alignment, toolbar placement, canvas scale, drawing on each), clicks
  through the toolbar, runs pass-through on → monitor switch → off, checks
  capture and folder access, and exits 0 or 5.
- Inherited `QT_*` environment variables (often set machine-wide by Maya,
  Houdini, Nuke and similar) are cleared at startup and logged.
  `--keep-qt-env` keeps them.
- Portable mode and machine-wide defaults through `CritOverlay.ini` next to
  the exe.
- `CritOverlay-console.exe` beside the main exe, for diagnostics and
  `--debug` output.
- Every pass-through transition is logged with the Qt and native
  click-through state and the focused window, for reports of an
  unresponsive toolbar (#3).

**Fixed**

- Display hot-plug: unplugging the monitor the overlay is on moves it to the
  primary monitor. Plugging a monitor in leaves it where it is, with a toast
  pointing at F7. Bursts of display events (a projector connecting fires
  several) are handled once, after they settle.
- After any move, the app compares where Windows actually put the window
  with where it belongs, and re-places it natively once if they differ.
- Switching monitors in the middle of a stroke commits the stroke instead
  of carrying it across.
- A failure before the window appeared (missing DLL, broken Qt plugin,
  unwritable log folder) closed the windowed exe with no message at all.
  Startup is now guarded from the first line: a plain-language message box,
  a crash report file, and distinct exit codes, without needing Qt.
- Qt can hang invisibly inside startup when its platform plugin is unusable.
  A native watchdog now ends a startup stuck for 60 s, and the next launch
  says so.
- Screenshots failed outright when Pictures was blocked by Controlled Folder
  Access or redirected to an unavailable share. They now fall back to
  `%LOCALAPPDATA%\CritOverlay\Screenshots` (then `%TEMP%`) and say where they
  went. Known folders are resolved through Windows, so OneDrive/UNC
  redirection is followed.
- Logging, settings and crash reports fall back to other locations when
  `%LOCALAPPDATA%`/`%APPDATA%` aren't writable, instead of crashing.
- A hand-edited or corrupt settings file could stop the app starting
  (e.g. an unknown backdrop value) or give a near-invisible brush (an
  unparseable opacity read as 0). Values are now validated (#1).
- Win32 calls declare their argument and return types (pointer-sized
  `GetWindowLongPtrW`/`SetWindowLongPtrW`), and click-through failures are
  logged instead of ignored.
- `run.bat` failed from network (UNC) paths. It now uses `pushd`, and finds
  whichever installed Python has PySide6.

**Settings**

- Settings files now carry a version (`[meta] settings_version`, #1).
  Files from v1.0–v1.4.2 are stamped in place on first launch; brush
  settings are kept as they were. Files from a newer version are left alone,
  and read-only files still load.

**Build**

- Toolchain on **Python 3.13.17** (from 3.9, which is past end of life and
  was bundled into the app as its runtime), PySide6-Essentials 6.8.3 and
  PyInstaller 6.22.3, hash-pinned in `packaging/requirements-build.txt` and
  installed into a private venv. The build refuses Python versions outside
  3.12–3.13. Two builds of one commit are byte-identical.
- Post-build verification: static audit that every bundled binary only
  imports bundled or stock-Windows DLLs, plus self-tests in a scrubbed
  environment, a deliberately polluted one, and a non-ASCII path.
- Release zip with SHA-256 sums for IT allow-listing; Windows version
  resource on the exes.
- Dropped `Qt6Network.dll` and the TUIO network-input plugin from the
  bundle. Depends on PySide6-Essentials instead of the full PySide6.
- Unit tests under `tests/` (64, on two fake offscreen monitors for the
  monitor logic), run on Qt 6.7 and 6.8.

## v1.4.2

- Pass-through now actually passes clicks through. Qt's
  `WA_TransparentForMouseEvents` never reached the native
  `WS_EX_TRANSPARENT` style for this window's flags, so clicks kept landing
  on the overlay. Set directly via `SetWindowLongW` instead.

## v1.4.1

- Added a badge during pass-through that takes you back to drawing. Once you
  clicked into the app underneath, it took keyboard focus and F8 stopped
  reaching the overlay, which left killing the process as the only way out.
  The badge is its own top-level window, so it stays clickable.

## v1.4.0

- Fixed the stutter when dragging the brush sliders. Every setter forced a
  `QSettings.sync()` disk flush, on every tick of the drag. The write is now
  debounced, with an immediate flush on exit.
- The backdrop is a real layer instead of being baked into the same pixmap as
  your strokes. Erasing now takes strokes off it rather than punching through
  to the desktop.
- Added an eyedropper: toolbar button, `I` for a one-shot pick, or Alt+click
  to sample without leaving Brush or Eraser.

## v1.3.0

- Rewrote the in-progress stroke renderer to work incrementally. It used to
  re-smooth every point in the stroke and reallocate its whole offscreen
  buffer on each frame, so long strokes got slower the longer they got.
- Added a backdrop intensity slider (10 to 100%, defaults to 50%). It was
  hardcoded fully opaque before.
- Switched packaging from onefile to onedir and dropped Qt modules and DLLs
  the app never loads. Smaller, and it no longer unpacks itself to a temp
  directory on every launch.

## v1.2.0

- Fixed the eraser, which had been doing nothing visible. The canvas pixmap
  came back without an alpha channel, so `CompositionMode_Clear` was silently
  discarded.
- Translucent strokes no longer darken where a stroke overlaps itself at
  corners. Each stroke is flattened opaque first, then composited once at its
  own opacity.
- Strokes are resampled through a Catmull-Rom spline, so fast curves no
  longer facet.
- A plain click leaves a dot. It used to draw nothing at all.
- Mouse strokes get width variation from drawing speed, since a mouse reports
  a constant fake pressure.
- Screenshots capture the monitor under the cursor instead of compositing
  every monitor into one image, and open Explorer with the file selected.
- Added the backdrop toggle, a palette popup on the color swatch, and hover
  tips that render above the overlay (native tooltips can end up behind it).
- Default smoothing is now 0%.

## v1.1.1

- Fixed the toolbar ignoring pen taps. Tablet-to-mouse synthesis was disabled
  at startup to prevent duplicate strokes, but that synthesized click was the
  only way a pen tap reached the buttons. Synthesis is back on, and duplicate
  strokes are prevented in the tablet handler instead.

## v1.1.0

- Replaced the full-history redraw with a persistent canvas. Every pointer
  move used to repaint every point of every stroke across the whole
  multi-monitor desktop.
- Repaints are now scoped to the region that actually changed.
- The toolbar shows the active tool, color, and slider values, and stays in
  sync when you change them by hotkey. Undo and redo are greyed out when
  there's nothing to do.
- Renamed the brush size attribute, which was shadowing `QWidget.size()`.
- Rebuilt the toolbar as a compact icon bar, and replaced the pinned status
  banner with a toast.

## v1.0.0

Restructured the original single-file script into a package.

- Undo history is capped instead of growing for the life of the process.
- Replaced the debug logger, which appended to a file on the Desktop and
  flushed on every call, with a rotating logger under `%LOCALAPPDATA%`.
- The overlay covers all monitors and follows monitor hotplug. It used to
  cover only the primary one.
- Event handlers catch and log exceptions instead of taking the app down, and
  an excepthook shows anything that still gets through.
- Added pen eraser-tip detection, saved brush settings, a tray icon, and
  PyInstaller packaging.
