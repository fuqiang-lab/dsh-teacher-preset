"""Excalidraw arrow shorthand expansion.

Ported from the Node renderer's ``resolveBindings()`` in the original
``excalidraw`` skill (``scripts/render.js``).

Why this exists
---------------
Native Excalidraw arrows need ``x``/``y`` plus relative ``points`` that already
match the arrow's ``startBinding`` / ``endBinding`` targets. Hand-writing those
coordinates is tedious and easy to get wrong: if ``points`` disagree with the
bindings, the exported SVG renders an arrowhead in the wrong place.

This module lets a diagram be authored with two conveniences:

``from`` / ``to``
    Element ids. The edge intersection point of each shape is computed
    automatically, so arrows always land exactly on the shape border with a
    small gap. Works for rectangles, ellipses and diamonds.

``absolutePoints``
    When ``points`` has more than two entries (a routed / multi-segment arrow),
    set ``absolutePoints: true`` to write waypoints in absolute canvas
    coordinates instead of arrow-relative ones. The first and last points are
    snapped to the real shape edges.

After expansion the element is a fully native Excalidraw arrow: the shorthand
keys are removed and ``startBinding`` / ``endBinding`` / ``points`` /
``width`` / ``height`` are all consistent.

Unresolvable shorthand never produces a guess: if only one of ``from`` /
``to`` resolves and the element carries no explicit ``points``, the arrow is
dropped with a warning rather than drawn from an invented position.
"""

from __future__ import annotations

import copy
import math
from typing import Any

# Gap in px between the arrow tip and the element edge.
ARROW_GAP = 8.0

# Keys consumed by the shorthand layer; stripped before handing elements to the
# real Excalidraw renderer.
SHORTHAND_KEYS = ("from", "to", "absolutePoints")


def _bbox(element: dict[str, Any]) -> dict[str, float]:
    x = float(element.get("x", 0) or 0)
    y = float(element.get("y", 0) or 0)
    w = float(element.get("width", 0) or 0)
    h = float(element.get("height", 0) or 0)
    return {"x": x, "y": y, "w": w, "h": h, "cx": x + w / 2, "cy": y + h / 2}


def edge_point(element: dict[str, Any], target_x: float, target_y: float) -> tuple[float, float]:
    """Intersection of the segment (center -> target) with the shape border."""
    box = _bbox(element)
    dx = target_x - box["cx"]
    dy = target_y - box["cy"]

    if dx == 0 and dy == 0:
        return box["cx"], box["cy"]

    kind = element.get("type") or "rectangle"
    a = box["w"] / 2
    b = box["h"] / 2

    if kind == "ellipse":
        if a <= 0 or b <= 0:
            return box["cx"], box["cy"]
        angle = math.atan2(dy, dx)
        return box["cx"] + a * math.cos(angle), box["cy"] + b * math.sin(angle)

    if kind == "diamond":
        adx, ady = abs(dx), abs(dy)
        if a <= 0 or b <= 0 or (adx / a + ady / b) == 0:
            return box["cx"], box["cy"]
        t = 1 / (adx / a + ady / b)
        return box["cx"] + dx * t, box["cy"] + dy * t

    # Rectangle
    adx, ady = abs(dx), abs(dy)
    if adx == 0 and ady == 0:
        return box["cx"], box["cy"]
    if adx * b > ady * a:
        if adx == 0:
            return box["cx"], box["cy"]
        scale = a / adx
    else:
        if ady == 0:
            return box["cx"], box["cy"]
        scale = b / ady
    return box["cx"] + dx * scale, box["cy"] + dy * scale


def _has_shorthand(element: dict[str, Any]) -> bool:
    return any(key in element for key in SHORTHAND_KEYS)


def expand_shorthand(
    elements: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Expand arrow shorthand into native Excalidraw geometry.

    Returns ``(elements, warnings)``. The input list is not mutated.

    Elements that cannot be resolved safely are removed from the returned list
    and reported in ``warnings``:

    * an arrow whose ``from`` / ``to`` target does not exist at all is kept but
      has its shorthand keys stripped (it falls back to its native geometry)
    * an arrow where only one end resolves and no explicit ``points`` were given
      is dropped, because rendering it would require inventing a position
    """
    elements = copy.deepcopy(elements)
    warnings: list[str] = []
    drop_ids: set[str] = set()

    by_id: dict[str, dict[str, Any]] = {}
    for element in elements:
        element_id = element.get("id")
        if element_id:
            by_id[element_id] = element

    for element in elements:
        if element.get("type") not in {"arrow", "line"}:
            continue
        if not _has_shorthand(element):
            continue

        start_id = element.get("from") or (element.get("startBinding") or {}).get("elementId")
        end_id = element.get("to") or (element.get("endBinding") or {}).get("elementId")

        if not start_id and not end_id:
            for key in SHORTHAND_KEYS:
                element.pop(key, None)
            continue

        start_el = by_id.get(start_id) if start_id else None
        end_el = by_id.get(end_id) if end_id else None

        if start_id and start_el is None:
            warnings.append(f"arrow {element.get('id')!r}: 'from' target {start_id!r} not found")
        if end_id and end_el is None:
            warnings.append(f"arrow {element.get('id')!r}: 'to' target {end_id!r} not found")

        if start_el is None and end_el is None:
            for key in SHORTHAND_KEYS:
                element.pop(key, None)
            continue

        explicit_points = element.get("points")
        points = explicit_points or [[0, 0], [100, 0]]
        ex_x = float(element.get("x", 0) or 0)
        ex_y = float(element.get("y", 0) or 0)

        start_box = _bbox(start_el) if start_el else None
        end_box = _bbox(end_el) if end_el else None

        if start_el is not None and end_el is not None:
            s_edge = edge_point(start_el, end_box["cx"], end_box["cy"])
            e_edge = edge_point(end_el, start_box["cx"], start_box["cy"])
            angle = math.atan2(end_box["cy"] - start_box["cy"], end_box["cx"] - start_box["cx"])
            sx = s_edge[0] + ARROW_GAP * math.cos(angle)
            sy = s_edge[1] + ARROW_GAP * math.sin(angle)
            ex = e_edge[0] - ARROW_GAP * math.cos(angle)
            ey = e_edge[1] - ARROW_GAP * math.sin(angle)
        elif not isinstance(explicit_points, list) or len(explicit_points) < 2:
            # Only one end resolved and the author gave no explicit geometry to
            # anchor the free end. Guessing a position would draw a stray arrow,
            # so drop the element instead of inventing coordinates.
            warnings.append(
                f"arrow {element.get('id')!r}: only one of 'from'/'to' resolved and no "
                f"explicit 'points' were given - arrow dropped"
            )
            drop_ids.add(element.get("id"))
            continue
        elif start_el is not None:
            last = points[-1]
            ex, ey = ex_x + float(last[0]), ex_y + float(last[1])
            s_edge = edge_point(start_el, ex, ey)
            angle = math.atan2(ey - start_box["cy"], ex - start_box["cx"])
            sx = s_edge[0] + ARROW_GAP * math.cos(angle)
            sy = s_edge[1] + ARROW_GAP * math.sin(angle)
        else:
            sx, sy = ex_x, ex_y
            e_edge = edge_point(end_el, sx, sy)
            angle = math.atan2(end_box["cy"] - sy, end_box["cx"] - sx)
            ex = e_edge[0] - ARROW_GAP * math.cos(angle)
            ey = e_edge[1] - ARROW_GAP * math.sin(angle)

        if len(points) > 2:
            # Multi-segment arrow: keep the waypoints, re-snap only the ends.
            if element.get("absolutePoints"):
                abs_points = [[float(px), float(py)] for px, py in points]
            else:
                abs_points = [[ex_x + float(px), ex_y + float(py)] for px, py in points]

            if start_el is not None and len(abs_points) >= 2:
                nxt = abs_points[1]
                s_edge2 = edge_point(start_el, nxt[0], nxt[1])
                angle2 = math.atan2(nxt[1] - start_box["cy"], nxt[0] - start_box["cx"])
                abs_points[0] = [
                    s_edge2[0] + ARROW_GAP * math.cos(angle2),
                    s_edge2[1] + ARROW_GAP * math.sin(angle2),
                ]
            if end_el is not None and len(abs_points) >= 2:
                prev = abs_points[-2]
                e_edge2 = edge_point(end_el, prev[0], prev[1])
                angle2 = math.atan2(end_box["cy"] - prev[1], end_box["cx"] - prev[0])
                abs_points[-1] = [
                    e_edge2[0] - ARROW_GAP * math.cos(angle2),
                    e_edge2[1] - ARROW_GAP * math.sin(angle2),
                ]

            origin_x, origin_y = abs_points[0]
            new_points = [[px - origin_x, py - origin_y] for px, py in abs_points]
        else:
            origin_x, origin_y = sx, sy
            new_points = [[0.0, 0.0], [ex - sx, ey - sy]]

        element["x"] = origin_x
        element["y"] = origin_y
        element["points"] = new_points

        xs = [p[0] for p in new_points]
        ys = [p[1] for p in new_points]
        element["width"] = max(xs) - min(xs)
        element["height"] = max(ys) - min(ys)

        element["startBinding"] = (
            {"elementId": start_id, "focus": 0, "gap": int(ARROW_GAP)} if start_el else None
        )
        element["endBinding"] = (
            {"elementId": end_id, "focus": 0, "gap": int(ARROW_GAP)} if end_el else None
        )
        element.setdefault("startArrowhead", None)
        if element.get("type") == "arrow":
            element.setdefault("endArrowhead", "arrow")
        element.setdefault("elbowed", False)

        for key in SHORTHAND_KEYS:
            element.pop(key, None)

        # Keep the containers' boundElements in sync so the file stays valid if
        # the user opens it in Excalidraw later.
        for container in (start_el, end_el):
            if container is None:
                continue
            bound = container.get("boundElements")
            if not isinstance(bound, list):
                bound = []
                container["boundElements"] = bound
            arrow_id = element.get("id")
            if arrow_id and not any(
                isinstance(entry, dict) and entry.get("id") == arrow_id for entry in bound
            ):
                bound.append({"type": "arrow", "id": arrow_id})

    if drop_ids:
        elements = [el for el in elements if el.get("id") not in drop_ids]

    return elements, warnings
