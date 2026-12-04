# CLAUDE.md

Crit Overlay is a transparent drawing overlay for Windows 10/11. It is built with PySide6 and the libmypaint brush engine and shipped as a self-contained PyInstaller onedir build, released as a zip from CI. v2.0.0 is the latest stable release and v2.1.0 a pre-release; new work builds on v2.1.0. The global standards apply; this file holds what's specific to this repo and wins where they differ.

## Commands

```
python third_party/libmypaint/build_libmypaint.py --if-needed   # stage mypaint.dll first (VS 2022 C++ tools + CMake)
python -m unittest discover -s tests -t .                  # unit tests (offscreen Qt, fake monitors)
python -m pip install --require-hashes --only-binary=:all: -r packaging/requirements-lint.txt
python -m pyflakes crit_overlay packaging tests ui_lab      # lint, as CI runs it
python -W error -m compileall -q -f crit_overlay packaging tests ui_lab
python packaging/check_docs.py                              # Markdown links and anchors
python -m crit_overlay --selftest                           # real run from source; exit 0 = pass
python -m tests.perf_bench                                  # input/repaint benchmark vs tests/perf_baseline.json (offscreen)
python -m ui_lab                                            # UI Lab: live gallery of the real widgets (dev only, not shipped)
python -m ui_lab.docs_graphics                              # re-render the usage guide's toolbar diagram and key map (needs Edge or Chrome)
packaging\build.bat                                         # locked build + verification + zip + SHA256SUMS
```

- `build.bat` launches on-screen self-tests that move across every monitor. Use `--no-run` when there is no desktop session.
- A local `build.bat` is the only check that tours real multi-monitor and mixed-DPI hardware. CI runners have one monitor at 100%.
- Bound manual runs of the app (hang tests, `--selftest` by hand) with a Job object set to kill on close, and check afterwards that no `CritOverlay`/`python` process is left. Don't use Git Bash `timeout`: on 2026-11-24 it failed to end a hung run and then spun a CPU core for over a day.

## CI

- `.github/workflows/ci.yml` runs on pull requests, pushes to `main` and by hand. The required check is `ci`. What runs depends on the changed files:
  - docs only (`docs/`, top-level `*.md`, `LICENSE`): the docs link check;
  - `ui_lab/` (development only, never packaged) also: lint;
  - `tests/` also: lint, the `native` libmypaint build (cached, shared as an artifact) and the unit tests (windows-2025/2022, Python 3.13.17 and 3.12 with the locked PySide6, Python 3.9 with PySide6 6.7.3);
  - anything else also: `packaging\build.bat` with self-tests on both runners, plus an informational reproducibility comparison.
  - A push to `main` reruns nothing when its pull request fully validated the identical tree (recorded as a `ci-validated-<tree>` artifact).
- `.github/workflows/release.yml` runs on `v*` tags and creates a **draft** release. It reuses a CI build of the same commit if one exists, builds once if the tree was fully validated, and otherwise runs all of CI. Changes to it are dry-run on their PR.
- Workflows call `build.bat`/`build.py` rather than copying build steps into YAML. Actions are pinned to commit SHAs; tool versions are hash-pinned in `packaging/requirements-*.txt`.

## Design decisions to preserve

Don't change these without an issue that discusses the trade-off:

- **One monitor at a time.** The overlay covers exactly one monitor. Qt can't place one window accurately across monitors with different scaling (see `docs/COMPATIBILITY.md#why-one-monitor-at-a-time`). F7, the More menu's Next monitor and the tray switch monitors.
- **Pens through Windows Ink only.** Qt 6.8 removed Wintab. `--input mouse` is the fallback.
- **Pen focus.** The overlay takes the foreground at show, capture and monitor switch, opts out of press-and-hold, and uses tool windows or child widgets (the Canvas HUD) rather than Qt popups, because Qt turns pen input into mouse input while a popup is open. Losing any of these loses pen pressure.
- **libmypaint draws every freehand stroke**, erasers included. `third_party/libmypaint/build_libmypaint.py` builds one self-contained `mypaint.dll` (static CRT, no glib) from hash-pinned sources; it is a build product, never committed. The build refuses to run without it, and the self-test checks every brush.
- **One transform chain.** Document coordinates are anchored to the captured image. `Capture.transform()` (offset, zoom, mirror) maps them to the view, and each annotation's `local_transform()` maps its own coordinates to the document. Rendering, hit testing, handles, text editing and export all go through these.
- **Analysis and guides are non-destructive** and Qt-only (no numpy). They never change the capture, and reach the export only when the user includes them.
- **Portable and self-contained.** Standard user, no installer, no registry writes, no network access, no runtimes to install. Onedir, not onefile, and no UPX. Every dependency ships inside the build (see the dependency policy under Project rules).
- **Startup fails loudly.** `launcher.py` stays stdlib-only, so errors before Qt loads still show a message, write a crash report and return a distinct exit code.
- **Lives in the tray.** Esc backs out one step (text edit, manipulation, selection) and otherwise hides, keeping the capture and history; it never discards a capture or switches to full-monitor drawing. Only the tray's Exit quits (Esc exits only when there's no tray). A saved F9 screenshot also hides, and the next show resumes that session. One copy per session. Start with Windows is a Startup-folder shortcut, not a registry value (#14).
- **Captures are pixel-aligned.** A capture is cropped from a full-monitor grab at its device-pixel edges (`QScreen.grabWindow` with a sub-rect rounds the size up at fractional scales), the margin is snapped to whole image pixels, and image and margin are painted into integer device rects from one edge-rounding rule in `capture.py`. Strokes are stored in the image's own coordinates, so fit scaling never lowers export resolution.
- **Settings carry over.** Bump `SETTINGS_VERSION` and add a migration in `config.py` rather than resetting user settings.
- **The interaction model (#37, approved 2026-12-04).**
  - **One tool rule:** in every drawing tool a drag draws something new, even over other annotations; a click on an annotation of the tool's own kind selects it without changing tools (handles adjust it, the row edits it alone); Ctrl held is Select until it is let go.
  - **One editing rule** for every setting, color and opacity included: the next annotation, the one just made with the active tool, or a selection alone. A painted brush stroke is never recolored.
  - **Regions and treatments:** rectangles, ellipses and lassos are regions whose treatments (outline, fill, hatch, dim the rest) change without redrawing them. A spotlight is a region that dims; there is no separate spotlight stroke.
  - **Crit Library drawers:** Instruments (one per instrument; its variant in the properties row), Crit notes, Presets (built-in starting points, then the user's). Variant-only built-ins stay resolvable but unlisted.
  - **Shared settings live in one place:** line style and width in the properties row; what goes into the saved image in the Canvas HUD's Export panel.

## Project rules

- **Dependencies:** prefer a mature, well-maintained open-source library to reinventing established functionality when it meaningfully improves quality, performance or maintainability. Judge each one on licensing, portability (it must ship inside the portable build), security, maintenance, integration complexity and practical benefit, not on keeping the dependency count low. Consequential dependency decisions still need the owner's approval.
- **UI Lab:** production widgets and code paths only, checked in light and dark. Painted studies are retired once a direction ships; the last set is on the `archive/ui-lab-studies-2026-12` branch.
- Docs to keep in sync: `README.md`, `docs/*.md`, `CHANGELOG.md`, `CLAUDE.md`, and `packaging/dist_extras/` (shipped to users; CRLF).
- In `docs/COMPATIBILITY.md`, a row moves from **Assumed** to **Tested** only after someone actually runs it, and the row records the configuration.
- Issue labels: `bug`, `enhancement`, `compatibility` (Windows/hardware/managed workstations), `documentation`, `tech-debt`, `release-blocker`, `awaiting-acceptance`.
- An issue stays open until its fix is verified where it was reported. Outstanding hardware or lab-machine checks go into the acceptance issue (#33 for v2.0.0 and v2.1.0). Fixes waiting on a check there have the `awaiting-acceptance` label.

## Versioning and releases

- The version lives only in `APP_VERSION` in `crit_overlay/constants.py`. `CHANGELOG.md` groups entries under **Changed / Added / Fixed / Settings / Build**; the release commit renames `## Unreleased` to `## vX.Y.Z` or `## vX.Y.Z-rc.N`, and the release workflow takes the draft notes from that section.
- Assets are the CI-built `CritOverlay-vX.Y.Z-win64.zip` and `SHA256SUMS.txt`. Never upload locally built zips: they differ from CI builds in the host-copied UCRT DLLs.
- Use a release candidate whenever hardware or environment validation is outstanding, unless the owner explicitly decides to ship stable with it tracked (v2.0.0 did, #33) or to publish a plain `vX.Y.Z` tag as a GitHub pre-release (v2.1.0 did: the workflow drafts it as a normal release; publish it with `--prerelease` and without making it latest). The checklist is `docs/COMPATIBILITY.md#manual-validation-outstanding`. Before any release, run a local `packaging\build.bat` on multi-monitor hardware and read its log.
- Never re-tag, re-upload or delete published releases (v2.1.0, v2.0.0, v1.4.2, the v1.5.0 release candidates).
- The toolchain is hash-locked in `packaging/requirements-build.txt`; change it only via `packaging/update_lock.py`. Builds use Python 3.12–3.13 (`SUPPORTED_BUILD_PYTHONS`; CI pins `BUILD_PYTHON`).
- Procedure: `docs/BUILDING.md#releasing`.

## Current state

- **Repository settings:** `main` is protected: PR required (0 approvals), the `ci` check required, conversations resolved, no force-push or deletion. Merged branches are deleted automatically. Private vulnerability reporting is on (`SECURITY.md`). Renaming the `ci` job means updating the required check.
- **Releases:** v2.1.0 (the Technical Instrument interface) is published as a pre-release for public testing and is the development baseline; v2.0.0 stays the latest stable release. Both were published with their hardware checks outstanding (#33, mixed-DPI included); known limitations are in `docs/COMPATIBILITY.md#known-limitations`. v1.4.2 is the previous stable release, kept for rollback. The v1.5.0 release candidates (rc.1 to rc.5) never became stable; v2.0.0 supersedes them, and the v1.5.0 feature freeze is retired.
- **Open work:** hardware acceptance and refinements in #33, technical debt in #19 (including the unreachable live-region code, #26), the Qt/Python upgrade plan in #8.
