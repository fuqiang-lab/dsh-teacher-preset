#!/usr/bin/env python3
"""Render an .excalidraw file to PNG using the real Excalidraw engine, offline.

Pipeline
--------
1. Load and validate the ``.excalidraw`` JSON.
2. Expand authoring shorthand (``from`` / ``to`` / ``absolutePoints``) into
   native Excalidraw arrow geometry - see ``excalidraw_shorthand.py``.
3. Render through headless Chromium with a locally bundled copy of Excalidraw
   (no network access required) and screenshot the resulting SVG.

Usage
-----
    python render.py diagram.excalidraw                 # -> diagram.png
    python render.py diagram.excalidraw -o out.png
    python render.py diagram.excalidraw -s 3 -p 64      # 3x scale, 64px padding
    python render.py diagram.excalidraw --json-out expanded.excalidraw
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from excalidraw_shorthand import expand_shorthand  # noqa: E402

DEFAULT_SCALE = 2
DEFAULT_MAX_WIDTH = 6000
DEFAULT_PADDING = 40
MIN_WIDTH = 800
MIN_HEIGHT = 600


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def load_diagram(path: Path) -> dict[str, Any]:
    if not path.exists():
        fail(f"file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"invalid JSON in {path}: {exc}")
    if not isinstance(data, dict):
        fail(f"{path} must contain a JSON object with 'elements'")
    return data


def validate_diagram(data: dict[str, Any]) -> None:
    if data.get("type") != "excalidraw":
        fail("top-level field 'type' must be 'excalidraw'")
    elements = data.get("elements")
    if not isinstance(elements, list):
        fail("top-level field 'elements' must be an array")
    if not elements:
        fail("diagram contains no elements")
    seen: set[str] = set()
    for element in elements:
        element_id = element.get("id")
        if not element_id:
            fail("every element needs a unique 'id'")
        if element_id in seen:
            fail(f"duplicate element id: {element_id!r}")
        seen.add(element_id)


def element_bounds(element: dict[str, Any]) -> tuple[float, float, float, float]:
    x = float(element.get("x", 0) or 0)
    y = float(element.get("y", 0) or 0)
    points = element.get("points")
    if element.get("type") in {"arrow", "line"} and isinstance(points, list) and points:
        xs = [x + float(point[0]) for point in points]
        ys = [y + float(point[1]) for point in points]
        return min(xs), min(ys), max(xs), max(ys)
    width = abs(float(element.get("width", 0) or 0))
    height = abs(float(element.get("height", 0) or 0))
    return x, y, x + width, y + height


def compute_viewport(elements: list[dict[str, Any]], max_width: int) -> tuple[int, int]:
    """Rough viewport estimate. The real size is measured after rendering."""
    active = [el for el in elements if not el.get("isDeleted")]
    if not active:
        return 1200, 800

    min_x = min(element_bounds(el)[0] for el in active)
    min_y = min(element_bounds(el)[1] for el in active)
    max_x = max(element_bounds(el)[2] for el in active)
    max_y = max(element_bounds(el)[3] for el in active)

    slack = 160
    width = int(max_x - min_x + slack * 2)
    height = int(max_y - min_y + slack * 2)
    width = max(MIN_WIDTH, min(width, max_width))
    height = max(MIN_HEIGHT, height)
    return width, height


def render(
    diagram: dict[str, Any],
    output: Path,
    scale: int,
    max_width: int,
    padding: int,
) -> Path:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        fail(
            "playwright is not installed. Run:\n"
            "  uv sync --project {baseDir}/scripts\n"
            "  uv run --project {baseDir}/scripts playwright install chromium"
        )

    template = Path(__file__).with_name("render_template.html")
    if not template.exists():
        fail(f"render template not found: {template}")
    for asset in ("react_umd.js", "react_dom_umd.js", "excalidraw_umd.js"):
        if not (template.parent / asset).exists():
            fail(
                f"offline Excalidraw bundle missing: {asset}\n"
                f"Expected next to {template}"
            )

    elements = diagram.get("elements", [])
    viewport_width, viewport_height = compute_viewport(elements, max_width)

    payload = {
        "elements": elements,
        "appState": diagram.get("appState") or {},
        "files": diagram.get("files") or {},
        "exportPadding": padding,
    }

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(
                viewport={"width": viewport_width, "height": viewport_height},
                device_scale_factor=scale,
            )
            page.goto(template.as_uri())
            page.wait_for_function("window.__moduleReady === true", timeout=60000)

            result = page.evaluate("payload => window.renderExcalidraw(payload)", payload)
            if not result or not result.get("ok"):
                fail(
                    "Excalidraw renderer reported a failure: "
                    + (result or {}).get("error", "unknown error")
                )

            page.wait_for_function("window.__renderDone === true", timeout=60000)

            svg = page.query_selector("#root svg")
            if svg is None:
                fail("renderer produced no SVG element")

            # A screenshot of the element is clipped if it is larger than the
            # viewport, so grow the viewport to fit the measured SVG.
            box = svg.bounding_box()
            if box:
                needed_width = int(box["width"]) + 16
                needed_height = int(box["height"]) + 16
                if needed_width > viewport_width or needed_height > viewport_height:
                    viewport_width = min(max(viewport_width, needed_width), max_width)
                    viewport_height = max(viewport_height, needed_height)
                    page.set_viewport_size(
                        {"width": viewport_width, "height": viewport_height}
                    )
                    svg = page.query_selector("#root svg")
                    if svg is None:
                        fail("SVG element disappeared after viewport resize")

            output.parent.mkdir(parents=True, exist_ok=True)
            svg.screenshot(path=str(output))
        finally:
            browser.close()

    if not output.exists() or output.stat().st_size == 0:
        fail(f"render produced an empty file: {output}")

    return output


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render an .excalidraw file to PNG (real Excalidraw engine, offline)."
    )
    parser.add_argument("input", type=Path, help="path to the .excalidraw file")
    parser.add_argument(
        "-o", "--output", type=Path, default=None, help="output PNG path (default: alongside input)"
    )
    parser.add_argument(
        "-s", "--scale", type=int, default=DEFAULT_SCALE, help="device scale factor (default: 2)"
    )
    parser.add_argument(
        "-w", "--width", type=int, default=DEFAULT_MAX_WIDTH, help="max viewport width (default: 6000)"
    )
    parser.add_argument(
        "-p",
        "--padding",
        type=int,
        default=DEFAULT_PADDING,
        help="padding around the diagram in px (default: 40)",
    )
    parser.add_argument(
        "--no-expand",
        action="store_true",
        help="skip shorthand expansion and feed elements to Excalidraw as-is",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="also write the expanded (post-shorthand) JSON here, for debugging",
    )
    parser.add_argument("-q", "--quiet", action="store_true", help="suppress progress output")
    args = parser.parse_args()

    data = load_diagram(args.input)
    validate_diagram(data)

    def log(message: str) -> None:
        if not args.quiet:
            print(message, file=sys.stderr)

    if args.no_expand:
        data["elements"], warnings = data["elements"], []
    else:
        data["elements"], warnings = expand_shorthand(data["elements"])
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        log(f"expanded JSON -> {args.json_out}")

    output = args.output or args.input.with_suffix(".png")
    result = render(data, output, args.scale, args.width, args.padding)
    log(f"rendered {args.input} -> {result} (scale {args.scale}x, padding {args.padding}px)")
    print(result)


if __name__ == "__main__":
    main()
