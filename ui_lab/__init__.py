"""CritOverlay UI Lab: a development-only gallery of the app's real widgets.

Run from the repository root:

    .venv-build\\Scripts\\python.exe -m ui_lab

Not part of the distributed application: nothing in crit_overlay imports
it, so PyInstaller never collects it. It builds the production widgets
against a sandboxed Overlay whose settings live in a temporary file, so
nothing it does reaches the real settings.
"""
