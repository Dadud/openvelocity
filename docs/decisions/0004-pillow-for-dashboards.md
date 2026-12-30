# Decision 0004 — Pillow for dashboard drawing

Date: 2026-12-30 · Status: proposed

(0002 and 0003 are used by open pull requests.)

## Context

`tools/dashboard/build_demo.py` draws a background, encodes it as JPEG and renders a
preview. It already imported Pillow, but no extra declared it. The standard library can't
encode JPEG.

## Decision

Declare Pillow in a `dashboard` extra, and in `dev` so CI runs the build test. The core
package keeps no dependencies. `skin_preview.py` (the `dash preview` command) loads Pillow
only when it draws, and says what to install if it is missing. The
range is `>=10.1,<14` rather than one version because the supported Python versions don't all
have the same newest Pillow.
