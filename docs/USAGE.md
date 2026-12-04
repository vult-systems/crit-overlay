# Using Crit Overlay

## Reading the toolbar

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/toolbar-anatomy-dark.png">
  <img src="images/toolbar-anatomy-light.png" width="1024" alt="The Crit Overlay toolbar with its controls labelled. Top row, left to right: Select (V), Brush (B), Eraser (E), Shapes (U), Text (T), Critique (K), Undo (Ctrl+Z), Redo, History (drag to scrub), Clear all (Shift+Delete), Area (R), Monitor (Shift+R), Save (F9) and More. The properties row below follows the current tool; for the brush it holds the brush chip (click to choose), Size ([ and ]), Opacity (Alt+right-drag) and Color.">
</picture>

The top row holds the tools and actions; the row under it shows the
current tool's settings. The [Toolbar and Canvas HUD](#toolbar-and-canvas-hud)
section has the details.

## Keys worth learning first

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/keys-first-dark.png">
  <img src="images/keys-first-light.png" width="1024" alt="Keys worth learning first. Capture: R captures an area, Shift+R the whole monitor, F9 saves and opens, Ctrl+Alt+D shows or hides from any app, F7 moves to the next monitor. Draw: V select and edit, B brush, E eraser, U shapes (press again to cycle), T text, K critique tools, [ and ] size down and up. View: M margin, G composition guides, Shift+G grayscale, hold Space and drag to pan, Ctrl+0 fit to screen. Recover: Ctrl+Z undo (Ctrl+Shift+Z redoes), Esc backs out one step and then hides without discarding, F8 pass-through to the app below, Tab hides the toolbar, Shift+Delete clears all (undoable).">
</picture>

Every shortcut is listed under [Controls](#controls).

## Controls

**Tools**

| Key | Action |
|---|---|
| V | Select: move, resize, rotate and restyle annotations |
| B | Brush (click the toolbar button again to choose a brush) |
| E | Eraser (click again for hard or soft) |
| U | Shapes: rectangle, ellipse, lasso, line, arrow (press again to cycle) |
| T | Text (click again for typography). Enter accepts, Shift+Enter breaks a line, Esc cancels |
| K | Critique tools: numbered marker, spotlight, detail callout (press again to cycle) |
| L | Crit Library: the last instrument (press again for the library panel) |
| [ / ] | Size down / up: whatever size the properties row shows (brush, outline width, text, marker) |
| Alt + right-drag | Size (sideways) and opacity (up and down) on the canvas, for brushes, erasers and shapes |
| Shift | While drawing or dragging a handle: constrain shapes, lines and angles (rotation snaps to 15°) |
| Ctrl (held) | Select, in any tool, until you let go: click, drag to move, marquee (with the brush or eraser, only when you press on an annotation) |

**Editing**

| Key | Action |
|---|---|
| Ctrl+Z / Ctrl+Shift+Z | Undo / redo |
| Ctrl+C / Ctrl+X / Ctrl+V | Copy, cut, paste the selected annotation |
| Ctrl+D | Duplicate the selection |
| Delete | Delete the selection |
| Arrow keys | Nudge the selection (Shift for bigger steps) |
| Shift+Delete | Clear all annotations (Ctrl+Z brings them back) |
| Shift+N | Restart marker numbering at 1 |

**Capture and view**

| Key | Action |
|---|---|
| R | Capture an area (drag a rectangle; a plain click draws on the live screen instead). Replaces the current capture |
| Shift+R | Capture the whole monitor |
| Space + drag | Pan the capture, with its margin and notes |
| Mouse wheel | Zoom around the cursor (on a capture) |
| Ctrl+0 / Ctrl+1 | Fit the capture to the screen / actual pixels |
| Ctrl+= / Ctrl+- | Zoom in / out |
| M | Margin on or off |
| Shift+B | Backdrop: off, white, black, color |
| G | Show or hide composition guides |
| Shift+G | Grayscale |
| Shift+H | Mirror the view |
| Hold O | Show the original image (analysis off) |
| Hold H | Show the image without annotations |
| Tab | Hide or show the toolbar (drawing and shortcuts keep working) |

**App**

| Key | Action |
|---|---|
| F7 | Move the overlay to the next monitor |
| F8 | Toggle pass-through |
| F9 | Save: the capture with its margin and notes, otherwise the monitor under the cursor. Then hides to the tray and opens the image |
| Esc | Back out one step (close a panel, cancel a drag or a shape, deselect). Otherwise hide to the tray, keeping the capture and history |
| Ctrl+Alt+D | Show or hide the overlay from any app (global; [configurable](#tray-hotkey-and-startup)) |
| Ctrl+Shift+I | Pen input diagnostic (pressure, tilt, device) |

F8 and F9 are Qt shortcuts, so they need the overlay to have keyboard
focus. Once you click into another app during pass-through, use the badge at
the top of the screen to get back.

## Toolbar and Canvas HUD

The **toolbar** floats over the overlay and docks above a new capture. Drag
its grip to move it (remembered per monitor; double-click the grip to
reset). Its top row holds the tools, undo and redo, Clear all, the capture
group (area, whole monitor, save) and the **More** menu. The row under it
shows the current tool's properties: brush and size, opacity, color, font,
rotation and so on.

The **More** menu has Close capture (back to drawing on the live screen),
Fit and Actual pixels, the screenshots folder, pass-through, Hide
interface, Next monitor, Preferences and Exit. **Preferences** holds the
app-wide settings: appearance, the input diagnostic, Start with Windows and
the factory reset. How the brush feels is in **Brush options** (click the
Brush tool again): the brushes, size, opacity, per-brush pressure controls,
the pressure response (Soft, Normal, Firm), the stabilizer and the brush
cursor.

The **Canvas HUD** sits under a capture (at the bottom of the screen
without one). It holds the margin, the backdrop, composition guides and
image analysis.

## Annotations

- **Brushes** use the libmypaint engine: Studio Pen, Pencil, Ink, Marker
  and Soft Brush, plus hard and soft erasers. Pressure drives size and
  opacity (each brush has its own pressure settings), and tilt-aware
  brushes respond to pen tilt. Erasers remove strokes from the image and
  the margin alike.
- **The eraser** erases drawings partly, as always, and removes any
  annotation it touches whole: rectangles, ellipses, lines, arrows, text,
  callouts, spotlights and markers. Touching means what is drawn: an
  outline, or inside a filled shape, marker, spotlight or callout. Passing
  through the empty middle of an outline doesn't count. One stroke of the
  eraser is one undo step.
- **Shapes and text** stay editable. With **Select** (V), click one to
  move it, drag a corner to resize, drag the round handle (or type an
  angle) to rotate, and change its color, size or font from the properties
  row. Text side handles set a wrap width. Edits keep the stacking order and
  anything erased across them.
- **Geometry is dotted by default:** rectangles, ellipses, lines, arrows,
  callouts, spotlight edges, markers and composition guides start as 1.5 px
  dots. Solid and Dashed are in the properties row for every tool with an
  outline (markers have their own look). **Width** sets the line width,
  apart from the brush size; a dotted line's dots are exactly that wide,
  on screen and in the export.
  These defaults are saved; Reset to factory defaults brings back dotted
  1.5 px lines.
- **Lasso** (in Shapes, U cycles to it): draw a freehand outline. It closes
  on its own. It moves and resizes with Select, its whole outline scaling
  with it.
- **Regions and treatments.** A rectangle, ellipse or lasso is a region.
  What it does is its treatments, changed at any time without redrawing
  it: the chip at the end of the properties row opens the **Treatments**
  panel. **Outline** (in the row's color, width and line style), **Fill**
  (its own color and opacity), **Hatch** (diagonal or crossed lines, for
  negative space or a plane) and **Dim the rest** (a spotlight: everything
  outside dims, at the one strength all spotlights share). The outline
  turns off only while something else shows the region. Set with nothing
  selected, treatments apply to the next region; everything starts with
  just the outline.
- **One editing rule** for every setting, color and opacity included:
  with nothing to edit, a setting (color, opacity, line style, width, a
  tool's options) applies to the next annotation. Right after you draw one,
  while its tool is still active, it changes that annotation and the next
  ones. With annotations selected, it changes only those: the next brush
  stroke or shape keeps the color it had. Every edit is one undo step.
  Brush strokes and markers are the exceptions: a color or opacity chosen
  after painting a stroke is for the next stroke, and marker settings
  always set up the next marker, so the one you just placed stays as it is
  until you select it.
- **Text:** click to type; Enter accepts, Shift+Enter starts a new line
  and Esc cancels. Click an existing text with the Text tool (or
  double-click it with Select) to edit it. Tool shortcuts type as letters
  while you edit.
- **Typography:** click the Text tool again, or the font chip in the
  properties row, for the typography panel: a live specimen, the family,
  its real styles, size, opacity, alignment, rotation (for a selected
  text) and color. The row keeps the font chip, size, alignment, opacity
  and color.
- **Fonts:** IBM Plex Sans (default), IBM Plex Sans Condensed, IBM Plex
  Mono, IBM Plex Serif and Kalam, with their real weights. **More fonts**
  lists Barlow Condensed, Architects Daughter and Permanent Marker (still
  bundled) and every font installed on the computer, with a filter.
- **One tool rule.** In every drawing tool a drag draws something new,
  even over other annotations. A click on an annotation of the tool's own
  kind (a shape with a shape tool, a marker with the marker tool, an
  instrument with an instrument tool, a text with Text) selects it without
  changing tools: its handles adjust it and the properties row edits it
  alone. A click on empty canvas lets it go. To move something, or reach
  another kind, use Select (V) or hold **Ctrl**: Select until you let go,
  then back to your tool.
- **Selecting several:** with Select, Shift+click adds or removes one, and
  dragging from empty canvas draws a marquee around what you want
  (Shift+drag adds to the selection). **Rect** or **Lasso** in the
  properties row (with nothing selected) sets which; Alt+drag uses the
  other one for that drag. A lasso catches what it crosses or surrounds. Click empty canvas to clear it.
  Drag any selected item, or use the arrow keys, to move them all; Delete,
  Ctrl+C, Ctrl+X, Ctrl+V and Ctrl+D work on all of them. The properties
  row shows what they have in common (line style, width, opacity, color,
  fill) and changes all of them; different values show as MIXED. Each
  change is one undo step.
- **Drawings** (freehand strokes) select and move like annotations, alone
  or with others, keeping their brush texture, pressure and anything
  erased from them. They don't resize or rotate.

## Critique tools

Press **K** (it cycles the three) or use the critique button on the
toolbar. The properties row shows all three tools: Detail callout,
Spotlight and Numbered marker. Picking one opens its **critique panel**,
with a diagram of what it will do and the tool's own settings; click the
active tool again to close or reopen the panel. Starting an annotation closes the panel
and keeps the tool. With a marker, spotlight or callout selected, the panel
shows and edits that one.

The properties row holds what every annotation with an outline shares,
line style and outline width among it, plus quick controls sharing one
state with the panel: Zoom for callouts, Dim for spotlights, Size and Next
for markers. The panel keeps what is the tool's own: a callout's shape,
view size and connectors; a spotlight's shape, edge and Single or
Multiple; a marker's look and numbering.

- **Numbered markers** count up as you place them. Shift+N restarts at 1.
  **Next** steps one number at a time when you drag or scroll it, over
  1 to 99; click it to type a higher number (up to 999).
  Markers work anywhere. They come as a dotted outline (the default), a
  solid outline or filled, in circles or squares. Auto numbers contrast
  with a filled marker and take an outlined marker's color.
- **Spotlights** dim everything outside the shapes you draw: an ellipse,
  a rectangle, or a **Lasso** drawn freehand around an irregular form. A
  spotlight is a region whose treatment is Dim the rest, so it can also be
  filled or hatched, and any rectangle, ellipse or lasso becomes one with
  Dim the rest. Switching its shape in the panel keeps it where it is.
  *Single* keeps one spotlight; *Multiple* lets several share one dim.
  They can be moved, resized and rotated with Select.
- **Detail callouts** magnify part of the image in a separate view, with
  independent Zoom and Size. Drag the source or the view to place them.
- **Outline** sets the line width of callout rings and connectors,
  spotlight edges and outlined markers, apart from their size. Each tool
  keeps its own, and its own line style.
- All three export at full resolution. Spotlights and callouts need a
  capture.

## Crit Library (experimental)

A prototype on the `feat/crit-library` branch (#37), not in a release yet.
The **Library** tool (**L**, after the critique tool) places critique
instruments. Click it again to open the Crit Library panel.

**Proportion**

Proportion is a few live instruments rather than fixed canons. They adapt
to the artwork, so a stylized character is measured as it is drawn.

- **Ticks** (the default) and **Rod** measure along a span, **Frame**
  divides a box both ways, and **Heads** measures a character's height in
  heads.
- **Every division is its own handle.** Drag one onto the art; the
  others stay where they are. Shift snaps a part to quarter multiples of
  the first part.
- **Double-click** the span to add a division there, or a division to
  remove it. On a frame, double-click a side to add a row, the top or
  bottom to add a column.
- **Parts** in the properties row adds a division in the longest part or
  removes the one you moved last. **Even** spaces them evenly again.
- The **ends** (a frame's corners) resize the whole instrument. The
  divisions keep their relative places.
- Parts are numbered while they are equal. Once they differ, each reads
  in units of the first part (a head, a window), and so does the total.
- **Landmark names** (Crown, Chin, Navel...) are typed in the properties
  row, one per stop by commas. **Names** shows or hides them without
  hiding the divisions or the measurements.
- **Heads:** drag from crown to soles, then move the chin handle to the
  chin on the art. The head repeats down the body and the height reads
  in heads, fractions included.
  - The end handles change the height and keep the head unit; Shift on an
    end keeps the canon instead, to fit a saved character over a sculpt
    at another scale.
  - Landmarks are typed as `1 Chin, 4 Crotch` (positions in heads). Each
    has its own handle; double-click the axis to add one.
  - The side handle sets the guide width.
- Save any configuration as a preset: it keeps the divisions, names and
  settings as fitted.

**Other instruments**

- **Angle** measures the angle between two arms or a tilt from level.
- **Alignment** draws a line across the image through two points, or a
  measured segment.
- **Rhythm** marks repeated features (windows, fingers, spikes). **Equal**
  shows how far each gap is off the average, **Grow** the step from one
  gap to the next. Its marks move, add and remove like divisions.
- **Taper** shows how a limb, horn or strap should narrow along its
  spine, with the ratio: **Taper**, **Bulge** (a swell in the middle) or
  **Even** thickness. The side handles set the widths.
- **Shape** is drawn freehand: **Negative** space (hatched), a
  **Silhouette** mass, or a **Contour** as it should be, to compare with
  the drawing.
- **Form** shows a correction: the current contour dotted, the corrected
  one drawn, with push arrows.
- **Plane break** marks where one plane turns into the next, with
  hachures down the plane that turns away: **Hard**, **Soft** or a
  **Ridge**. The side handle sets which way and how far.
- **Bevel** draws an edge's profile in a callout: **Chamfer**, **Round**
  or support **Loops**. The corner handle sizes it.
- **Flow** is a curve with chevrons, an arrow, dashes, or **Loops** (how
  edge loops should run around the form).
- **Gradient** marks a value, temperature, focus or **Falloff** ramp. Its
  middle handle sets where the change is half way.
- **Light** shows where a key, rim or fill light comes from and the side
  of the form it lights. The handle at the form sizes it.
- **Zone** marks an area with hatch, cross-hatch, wear stipple, material
  breakup or edge wear.
- **Tag** places shorthand on a leader. Tags with a code or an
  explanation are crit notes.

**Placing and adjusting**

- Drag to place an instrument. The new one is selected, and its handles
  adjust it without changing tools.
- A click on an instrument selects it. A drag places another, even over
  an instrument; only its handles adjust it. Move it with Select or Ctrl.
  Press Esc to deselect first if your drag would start on a handle.
- Labels stay upright and readable in a mirrored view and a mirrored
  export. **Label plates** in the panel sets them on paper instead of a
  thin halo.

**The library**

- Three drawers and one search across them:
  - **Instruments:** one row per instrument, by family (Measurement, Form,
    Surface, Direction). Its variant (Ticks or Rod, Hard or Soft, Key or
    Rim...) is picked in the properties row once it is armed.
  - **Crit notes:** the one-word shorthand, then the written notes by
    discipline: Anatomy, Character Design, Box Modeling, Sculpting,
    Texturing, Materials, Lighting, Composition and General. Click a
    heading to fold it. The notes legend settings are here too.
  - **Presets:** built-in starting points with content of their own (the
    8-heads landmarks, face thirds, labelled zones, a wear gradient), then
    yours. **Save preset** is here.
- Presets from earlier builds that only set a variant are no longer listed;
  a saved setting or shared file that names one still works.
- **+ New** adds a discipline of your own, saved in `My library.json`. A
  preset saved while a discipline is picked is filed under it. **Delete
  this discipline** removes one of your own; entries filed under it keep
  it.
- Select any instrument and use **Save preset** (Presets drawer; the
  panel opens there when an instrument is selected) to keep it in
  `My library.json`, in the `Library` folder next to the settings file.
  The instrument selected when the panel opened stays the one to save
  while you browse. If saving is off,
  the panel says why.
- Other `*.json` library files in that folder load read-only, with any
  disciplines they define. Files from earlier builds load as they are:
  fixed proportions become live ones.
- A placed note can be rewritten on that note alone: use **Note** in the
  properties row or double-click it. You can change its code, title,
  discipline and explanation. The library entry is unchanged, and
  **Reset to library** brings its words back.
- The preset each instrument uses, label plates and the legend settings
  are saved between sessions.

**Notes legend**

The legend lists the notes on the canvas with their codes, discipline
glyphs, titles and full explanations. It updates as you place, edit or
remove notes. **Show in the margin** and the **Right** or **Bottom**
margin are in the library's Crit notes drawer; whether it goes into the
saved image is the Canvas HUD's **Export** panel. They are independent.

- Every note shows in full. The legend picks its columns and grows its
  margin side to fit.
- Past the margin's maximum it extends the margin, on screen and in the
  export.
- It is never part of the drawing.

**Known limitations**

- Instruments don't rotate, and the eraser removes them whole.
- A freehand Shape moves as a whole; it has no handles.
- In the compact toolbar, Proportion and Rhythm leave out the names
  field and opacity.
- Tag labels that run into a right margin can overlap the legend.
- There is no editing of preset names, and no lab-wide library folder.
- Untested with a pen and on real multi-monitor or mixed-DPI hardware.

## Guides and image analysis

Both are in the Canvas HUD and need a capture. Neither changes the image.

- **Composition guides** (G): grid, rule of thirds, golden ratio and golden
  spiral, center lines and diagonals. Guides combine; each has its own
  settings, and they share a color, width and opacity.
- **Image analysis:** one view at a time (original, grayscale, value groups,
  saturation), plus squint, exposure and contrast adjustments and a
  mirrored view. Hold **O** to compare with the original.
- Guides and analysis show on screen only, unless you tick them in the
  **Export** panel. Their settings last until you quit.
- **Export** (the last chip in the Canvas HUD) is the one place for what
  the saved image includes beyond the capture and its annotations: the
  composition guides and the view mode while they are shown, and the Crit
  notes legend. The margin and backdrop are saved as shown. **Save image**
  (F9) is there too.

## Capture and margin

Each time the overlay appears it asks for an area, the way a snipping tool
does:

- **Drag a rectangle** with the pen or mouse around what you want to mark
  up, such as a render in a viewer or a reference image. It's captured as a
  still image and centered on the monitor, with the desktop dimmed around
  it. Where you selected it doesn't matter. **Shift+R** captures the whole
  monitor in one step.
- **Click once** instead of dragging to draw live over the whole monitor.
  **Esc** during the selection hides the overlay. Capturing an area
  discards drawings made on the live screen, so save those with F9 first.
- **Zoom and pan:** the mouse wheel zooms around the cursor, Space + drag
  pans, Ctrl+0 fits the capture to the screen and Ctrl+1 shows actual
  pixels. Zoom is display only: annotations are stored in the image's own
  coordinates, and the saved file keeps the capture's full resolution.
- **Margin** (M, or the margin controls in the Canvas HUD): a band around
  the capture for handwritten notes. Drag its edge handles on the canvas,
  or open the ruler for exact widths, all sides linked or each on its own.
  Any color, with its own opacity. Adjusting it turns it on.
- **Backdrop** (Shift+B): the capture fades toward white, black or a
  **color** of your choosing (Paper, Gray, Slate, the margin's color, or
  any color), under your annotations, so notes stand out on busy pages.
  Its strength (how far it fades) is set in the Canvas HUD. The color is
  saved; the backdrop itself starts off.
- **Your work is never discarded by a new capture.** R and Shift+R are
  ignored while you are drawing a stroke. When a new capture (or a click
  for full-monitor drawing) replaces a capture with annotations, it is
  kept: Ctrl+Z, once the new canvas has nothing left to undo, brings it
  back, and the new one is kept in its place if it has work.
- **F9** saves the image, margin and annotations at the resolution the
  image was captured at. Nothing else goes in: no toolbar, cursor or
  desktop. The margin is saved solid in its color, even if it's translucent
  on screen. The overlay then hides to the tray, the image opens in your
  default viewer, and Explorer opens with the file selected. **Ctrl+Alt+D**
  brings back the same capture with its notes and undo history.
- **Esc** never discards a capture. **R** or **Shift+R** replaces it;
  *Close capture* in the More menu goes back to the live screen.
- **Pass-through (F8)** with a capture hides the image and margin and
  shows only your annotations, so you can see what you click on underneath.
- Image and margin edges line up on whole screen pixels at any display
  scaling and any zoom, so there's no seam between them.
- Margin, backdrop, brush, text and pressure settings are saved. A capture
  lasts until you replace it, close it or quit.

### Tray, hotkey and startup

- **Hiding isn't quitting.** Esc, Exit in the More menu, Alt+F4 and a saved
  screenshot hide the overlay; annotations, undo history, the capture,
  margin, backdrop and pass-through are all still there when it comes back.
  With a capture, showing it again comes back to that capture; without one,
  it starts a new area selection. While hidden it uses no CPU and gives back
  the memory it isn't using.
- **Exit** from the tray menu ends the app. On a machine with no
  notification area (some locked-down kiosks), Esc exits instead, since
  there'd be no way back.
- **Ctrl+Alt+D** toggles the overlay from anywhere. To change it, set
  `hotkey` in `[compat]` (`CritOverlay.ini` next to the exe, or your own
  settings file) or pass `--hotkey`, e.g. `hotkey = Ctrl+Shift+F10`. Ctrl,
  Alt or Win is required; `none` turns it off. If another program already
  uses the combination, Crit Overlay still starts, says so in a tray
  notification, and the tray icon works as usual.
- **One copy at a time.** Starting it again while it runs (even hidden)
  just brings the running overlay to the front.
- **Start with Windows** (Preferences or the tray menu, off by default) puts
  a shortcut in your Startup folder that starts it hidden in the tray at
  logon. No registry changes; untick it, or delete the shortcut, to undo.

Left-clicking the tray icon hides and shows the overlay. Its right-click
menu has pass-through, screenshot, move to next monitor, Start with
Windows, a Troubleshooting submenu (diagnostics report, log folder), and
Exit.

## Monitors

The overlay always covers exactly one monitor. This is a deliberate design
choice. Before v1.5, one window was stretched across every monitor. On any
setup with display scaling (a 150% laptop plus a projector, a 4K tablet
display at 200%), Qt can't place a stretched window accurately, so the
toolbar and strokes ended up offset from the screen. A window inside one
monitor always lines up and renders at that monitor's real resolution.

- It starts on the monitor under the mouse (`--screens primary` to always
  start on the primary monitor).
- **F7**, *Next monitor* in the More menu, or the tray menu moves it to the
  next monitor, left to right.
- Your annotations move with it, so you can mark up on the laptop and then
  move the drawing to the projector.
- Plugging a projector in leaves the overlay where it is, and a toast says F7
  switches. If the monitor the overlay is on is unplugged, it moves to the
  primary monitor. Resolution or scaling changes keep it on the same monitor.
- With a capture, F7 moves it to the next monitor and centers it there.
- Full-monitor screenshots (F9 without a capture) capture the monitor under
  the cursor.

## Options

Command-line flags, or the same keys in a `[compat]` section of
`CritOverlay.ini` next to the exe (see `CritOverlay.ini.example`):

| Flag | |
|---|---|
| `--safe-mode` | Mouse input and primary monitor only. First thing to try when something's wrong. |
| `--input mouse` | Ignore tablet events; for drivers that cause doubled or stuck strokes |
| `--screens cursor/primary` | Which monitor to start on (default: the one under the mouse) |
| `--portable` | Keep settings, logs and screenshots beside the exe |
| `--screenshot-dir DIR` | Where screenshots go first |
| `--hotkey KEYS` | Global show/hide hotkey (default `Ctrl+Alt+D`; `none` turns it off) |
| `--hidden` | Start hidden in the tray (what Start with Windows uses; command line only) |
| `--debug` | Verbose logging |
| `--diagnose` | Write a compatibility report and open it |
| `--selftest` | Start, exercise the overlay automatically, report, exit (0 = pass) |

`CritOverlay-console.exe --help` lists everything.

## Logs and settings

- Logs: `%LOCALAPPDATA%\CritOverlay\logs\crit_overlay.log`, rotated and
  capped around 4 MB. Crash reports, `faulthandler.log` and diagnostics
  reports go in the same folder. The first strokes after each show are
  logged (input device and pressure range, no image content) to help
  diagnose pen problems.
- Settings: `%APPDATA%\CritOverlay\Crit Overlay.ini`. Settings from v1.x
  carry over.
- Screenshots: `Pictures\CritOverlay\`, or
  `%LOCALAPPDATA%\CritOverlay\Screenshots\` if Pictures can't be written to.

Each falls back to another location if the usual one isn't writable. Problems
and fixes are in [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
