"""Keep translated single-line labels inside their original drawing footprint."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
import math
import re

from backend.styles import CJK_RE, register_cjk_font

# Long title-block names that read better as two lines than squeezed into one.
# The cell beside the HM logo is about 2.5x the CJK text height, so two lines
# at 62% of that height fit without touching the rules above or below.
TWO_LINE_LABELS = {
    "Shanghai Huaming Power Equipment Co., Ltd.": ("Shanghai Huaming Power", "Equipment Co., Ltd."),
}
TWO_LINE_HEIGHT = 0.62
TWO_LINE_PITCH = 1.6
LEAD_FONT_RE = re.compile(r"^\{?\\f[^;\\]*;")
# A free-standing MTEXT may grow to this multiple of the Chinese width before
# it has to shrink, as long as that space is empty.
ROOM_CAP = 2.5
# Two lines only when they let the label be this much larger than one line.
WRAP_GAIN = 1.3
# A label is in a table cell only when the rules above and below it are at
# most this many text heights apart.
CELL_ROOM = 4.0


def _keep_mtext_baseline(entity, shrink: float) -> None:
    """Move a shrunk top/middle-attached MTEXT down so it stays on its baseline.

    MTEXT hangs from its insert point when attached at the top, so smaller text
    would float above the underline it was drawn on (CAXA detail labels).
    """
    if shrink <= 0 or entity.dxf.get("rotation", 0):
        return
    attach = int(entity.dxf.get("attachment_point", 1) or 1)
    drop = shrink if attach in {1, 2, 3} else shrink / 2 if attach in {4, 5, 6} else 0
    if drop:
        insert = entity.dxf.insert
        entity.dxf.insert = (insert.x, insert.y - drop, insert.z)


def _obstacles(layout) -> list[tuple[str, float, float, float, float]]:
    """(handle, xmin, ymin, xmax, ymax) of everything drawn in a layout.

    Blocks are exploded and lines/polylines are split into segments, so a sheet
    frame counts as four thin rules instead of one box around the whole drawing.
    An entity that cannot be measured is skipped on its own.
    """
    from ezdxf import bbox, disassemble

    found = []
    try:
        primitives = list(disassemble.recursive_decompose(layout))
    except Exception:
        primitives = list(layout)
    for entity in primitives:
        try:
            kind = entity.dxftype()
            handle = entity.dxf.get("handle", "") or ""
            if kind == "LINE":
                segments = [(entity.dxf.start, entity.dxf.end)]
            elif kind == "LWPOLYLINE":
                points = [(float(x), float(y)) for x, y in entity.get_points("xy")]
                if entity.closed and points:
                    points.append(points[0])
                segments = list(zip(points, points[1:]))
            else:
                ext = bbox.extents([entity])
                if ext.has_data:
                    found.append((handle, ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y))
                continue
            for start, end in segments:
                found.append((handle, min(start[0], end[0]), min(start[1], end[1]),
                              max(start[0], end[0]), max(start[1], end[1])))
        except Exception:
            continue
    return found


def _free_width(entity, height: float, used: float, cache: dict) -> float | None:
    """Width a left-attached MTEXT can take before it meets anything on its line.

    ``used`` is the width the Chinese occupied; the label may only grow into
    space that is empty along its whole height (no text, rule or frame).
    """
    if entity.dxf.get("rotation", 0):
        return None
    attach = int(entity.dxf.get("attachment_point", 1) or 1)
    if attach not in {1, 4, 7}:
        return None
    layout = entity.get_layout()
    if layout is None or not getattr(layout, "is_any_layout", False):
        return None
    key = layout.layout_key
    if key not in cache:
        cache[key] = _obstacles(layout)
    own = entity.dxf.get("handle", "")
    x, y = float(entity.dxf.insert.x), float(entity.dxf.insert.y)
    top = {1: y, 4: y + height / 2, 7: y + height}[attach]
    low = top - height
    edge = x + used
    walls = [max(xmin, edge) for handle, xmin, ymin, xmax, ymax in cache[key]
             if handle != own and ymax > low and ymin < top and xmax > edge]
    return min(walls) - x if walls else None


def _layout_of(entity):
    """The layout or block an entity is drawn in (an ATTRIB lives on its INSERT)."""
    try:
        if entity.dxftype() == "ATTRIB":
            owner = entity.doc.entitydb.get(entity.dxf.get("owner", "")) if entity.doc else None
            return owner.get_layout() if owner is not None else None
        return entity.get_layout()
    except Exception:
        return None


def _rules(layout) -> list[tuple[float, float, float, float]]:
    """Straight segments (x0, y0, x1, y1) of every line and polyline in a layout.

    Nested blocks are exploded, so table and title-block borders count wherever
    they are drawn. Text is left out: a neighbour's unfitted translation must
    not look like a cell wall.
    """
    from ezdxf import disassemble

    found = []
    try:
        primitives = list(disassemble.recursive_decompose(layout))
    except Exception:
        primitives = list(layout)
    for entity in primitives:
        try:
            kind = entity.dxftype()
            if kind == "LINE":
                points = [(entity.dxf.start.x, entity.dxf.start.y), (entity.dxf.end.x, entity.dxf.end.y)]
            elif kind == "LWPOLYLINE":
                points = [(float(x), float(y)) for x, y in entity.get_points("xy")]
                if entity.closed and points:
                    points.append(points[0])
            elif kind == "POLYLINE" and not entity.is_3d_polyline and not entity.is_poly_face_mesh:
                points = [(v.dxf.location.x, v.dxf.location.y) for v in entity.vertices]
                if entity.is_closed and points:
                    points.append(points[0])
            else:
                continue
            found.extend((a[0], a[1], b[0], b[1]) for a, b in zip(points, points[1:]))
        except Exception:
            continue
    return found


def _anchor(entity, height: float):
    """(x, band centre y, horizontal side) of a label: side is left/center/right."""
    dxf = entity.dxf
    if dxf.get("rotation", 0):
        return None
    if entity.dxftype() == "MTEXT":
        attach = int(dxf.get("attachment_point", 1) or 1)
        x, y = float(dxf.insert.x), float(dxf.insert.y)
        side = ("left", "center", "right")[(attach - 1) % 3]
        row = (attach - 1) // 3
        centre = y - height / 2 if row == 0 else y if row == 1 else y + height / 2
        return x, centre, side
    halign, valign = int(dxf.get("halign", 0) or 0), int(dxf.get("valign", 0) or 0)
    if halign in {3, 5}:
        return None
    if halign == 0 and valign == 0:
        x, y = float(dxf.insert.x), float(dxf.insert.y)
    else:
        x, y = float(dxf.align_point.x), float(dxf.align_point.y)
    if halign == 4:
        return x, y, "center"
    side = {0: "left", 1: "center", 2: "right"}[halign]
    centre = {0: y + height / 2, 1: y + height / 2, 2: y, 3: y - height / 2}[valign]
    return x, centre, side


def _cell_index(cache: dict, key):
    idx_key = ("_cell_idx", key)
    if idx_key in cache:
        return cache[idx_key]
    horiz = []
    verts = []
    for x0, y0, x1, y1 in cache[key]:
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        if dy <= 0.1 * max(dx, 1e-9):
            horiz.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1), dy))
        elif dx <= 0.1 * max(dy, 1e-9):
            verts.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1), dx))
    horiz.sort(key=lambda item: item[0])
    h_keys = [item[0] for item in horiz]
    verts.sort(key=lambda item: item[0])
    result = (horiz, h_keys, verts)
    cache[idx_key] = result
    return result


def _cell(entity, height: float, cache: dict):
    """Free width and height of the table cell a label sits in, or None.

    The walls are the nearest vertical rules that run past the label on each
    side; the floor and ceiling are the nearest horizontal rules that run over
    it. A label with no rule on a side it grows towards is not in a cell.
    """
    anchor = _anchor(entity, height)
    layout = _layout_of(entity)
    if anchor is None or layout is None:
        return None
    key = id(layout.block_record) if hasattr(layout, "block_record") else id(layout)
    if key not in cache:
        cache[key] = _rules(layout)
    horiz, h_keys, verts = _cell_index(cache, key)
    x, cy, side = anchor
    tol = height * 0.2
    low, top = cy - height * 0.25, cy + height * 0.25
    band = height * CELL_ROOM
    lo_idx = bisect_left(h_keys, cy - band)
    hi_idx = bisect_right(h_keys, cy + band)
    below, above = [], []
    for rule, xmin, xmax, dy in horiz[lo_idx:hi_idx]:
        if dy <= tol and xmin < x and xmax > x:
            if rule < low:
                below.append(rule)
            elif rule > top:
                above.append(rule)
    # A cell has a floor and a ceiling close to the label; a free label whose
    # nearest walls are the sheet frame is not in one.
    if not above or not below:
        return None
    room = min(above) - max(below)
    if room > band:
        return None
    left, right = [], []
    for wall, ymin, ymax, dx in verts:
        if dx <= tol and ymin < low and ymax > top:
            if wall < x - tol:
                left.append(wall)
            elif wall > x + tol:
                right.append(wall)
    near_left = max(left) if left else None
    near_right = min(right) if right else None
    if side == "center":
        if near_left is None or near_right is None:
            return None
        width = 2 * min(x - near_left, near_right - x)
    elif side == "left":
        if near_right is None:
            return None
        width = near_right - x
    else:
        if near_left is None:
            return None
        width = x - near_left
    return max(0.0, width - height * 0.6), room


def _line_room(entity, height: float, cache: dict) -> float | None:
    """Width a label can take on its own line before it meets a drawn line.

    Unlike ``_free_width`` this clips each segment to the text band, so a
    slanted leader only blocks where it really passes the line of text (均压环
    on a leader shelf). Text is not counted. None when nothing is in the way.
    """
    anchor = _anchor(entity, height)
    layout = _layout_of(entity)
    if anchor is None or layout is None:
        return None
    key = id(layout.block_record) if hasattr(layout, "block_record") else id(layout)
    if key not in cache:
        cache[key] = _rules(layout)
    x, cy, side = anchor
    low, top = cy - height * 0.4, cy + height * 0.4
    tol = height * 0.2
    left, right = [], []
    for x0, y0, x1, y1 in cache[key]:
        if max(y0, y1) < low or min(y0, y1) > top:
            continue
        if abs(y1 - y0) < 1e-9:
            xs = (x0, x1)
        else:
            def at(y):
                return x0 + (x1 - x0) * (y - y0) / (y1 - y0)
            ya, yb = max(min(y0, y1), low), min(max(y0, y1), top)
            xs = (at(ya), at(yb))
        lo, hi = min(xs), max(xs)
        if lo > x + tol:
            right.append(lo)
        elif hi < x - tol:
            left.append(hi)
    near_left = max(left) if left else None
    near_right = min(right) if right else None
    if side == "left":
        room = None if near_right is None else near_right - x
    elif side == "right":
        room = None if near_left is None else x - near_left
    elif near_left is None and near_right is None:
        room = None
    else:
        room = 2 * min(x - near_left if near_left is not None else math.inf,
                       near_right - x if near_right is not None else math.inf)
    return None if room is None else max(0.0, room - height * 0.3)


def _grow_left_on_shelf(entity, height: float, budget: float, needed: float,
                        rules: dict, obstacles: dict) -> float | None:
    """New width budget for a leader label that starts further left, or None.

    A label on a leader shelf (均压环 on a 97-wide shelf, leader at the right
    end) cannot grow right without crossing the leader, and shrinking it to
    fit made it unreadable. When the space to its left is empty, the label
    keeps ending at the knee and starts further left instead. Labels that
    are not on a shelf (a list of notes) never move.
    """
    if entity.dxf.get("rotation", 0) or int(entity.dxf.get("attachment_point", 1) or 1) != 1:
        return None
    layout = _layout_of(entity)
    if layout is None or not getattr(layout, "is_any_layout", False):
        return None
    key = id(layout.block_record) if hasattr(layout, "block_record") else id(layout)
    if key not in rules:
        rules[key] = _rules(layout)
    x, top = float(entity.dxf.insert.x), float(entity.dxf.insert.y)
    bottom = top - height
    knees = []
    for x0, y0, x1, y1 in rules[key]:
        if abs(y1 - y0) > height * 0.05:
            continue
        y = (y0 + y1) / 2
        start, end = min(x0, x1), max(x0, x1)
        if bottom - height * 0.8 <= y <= bottom + height * 0.1 and abs(start - x) <= height * 0.5 and end > x + height:
            knees.append((end, y))
    shelf = None
    for end, y in knees:
        for x0, y0, x1, y1 in rules[key]:
            if abs(y1 - y0) <= height * 0.05:
                continue
            if any(abs(px - end) <= height * 0.2 and abs(py - y) <= height * 0.2 for px, py in ((x0, y0), (x1, y1))):
                shelf = (end, y)
                break
        if shelf:
            break
    if shelf is None:
        return None
    # It ends where the leader passes its line (the Chinese may already have
    # touched it: its width is measured in our font, not the drawing's).
    room = _line_room(entity, height, rules)
    right_end = x + (min(budget, room) if room is not None else budget)
    okey = layout.layout_key
    if okey not in obstacles:
        obstacles[okey] = _obstacles(layout)
    own = entity.dxf.get("handle", "")
    walls = [xmax for handle, xmin, ymin, xmax, ymax in obstacles[okey]
             if handle != own and xmax < x - height * 0.1 and ymax > bottom and ymin < top]
    start = right_end - needed
    if walls:
        start = max(start, max(walls) + height * 0.5)
    if start >= x:
        return None
    insert = entity.dxf.insert
    entity.dxf.insert = (start, insert.y, insert.z)
    return right_end - start


def _best_split(font, text: str) -> tuple[str, str] | None:
    """Break a label at the word gap that makes its longer line shortest."""
    gaps = [i for i, char in enumerate(text) if char == " "]
    best = None
    for i in gaps:
        first, second = text[:i].rstrip(), text[i + 1:].lstrip()
        if not first or not second:
            continue
        longest = max(font.text_width(first), font.text_width(second))
        if best is None or longest < best[0]:
            best = (longest, first, second)
    return (best[1], best[2]) if best else None


def _wrap_cell_label(entity, font, target, budget, height, room) -> float | None:
    """Put a long MTEXT cell label on two lines when that keeps it larger.

    Returns the new character height, or None when one line is as good. The
    break is an explicit \\P so AutoCAD and the PDF wrap at the same word.
    """
    if not room or int(entity.dxf.get("attachment_point", 1) or 1) not in {4, 5, 6}:
        return None
    split = _best_split(font, target)
    if split is None:
        return None
    one_line = budget / (font.text_width(target) * height)
    two_lines = budget / (max(font.text_width(part) for part in split) * height)
    spacing = float(entity.dxf.get("line_spacing_factor", 1) or 1) * 5 / 3
    two_lines = min(two_lines * 0.95, 1.0, room * 0.85 / (height * (1 + spacing)))
    if two_lines <= one_line * WRAP_GAIN:
        return None
    entity.text = "\\P".join(split)
    return height * two_lines


def _wrap_heading_upwards(entity, font, target, budget, height, cache) -> bool:
    """Put a long top-attached MTEXT heading on two lines that grow upwards.

    A heading such as 「按此条件生产的开关，电气参数如下：」 sits right on top of
    its table and already fills its width, so the English would shrink to a
    third. When the space above it is empty, the first line goes up there and
    the second keeps the original line.
    """
    if entity.dxf.get("rotation", 0) or int(entity.dxf.get("attachment_point", 1) or 1) not in {1, 2, 3}:
        return False
    layout = entity.get_layout()
    if layout is None or not getattr(layout, "is_any_layout", False):
        return False
    split = _best_split(font, target)
    if split is None:
        return False
    one_line = budget / (font.text_width(target) * height) * 0.9
    longest = max(font.text_width(part) for part in split)
    scale = min(1.0, budget / (longest * height) * 0.95)
    if scale <= one_line * WRAP_GAIN:
        return False
    spacing = float(entity.dxf.get("line_spacing_factor", 1) or 1) * 5 / 3
    key = layout.layout_key
    if key not in cache:
        cache[key] = _obstacles(layout)
    own = entity.dxf.get("handle", "")
    x, top = float(entity.dxf.insert.x), float(entity.dxf.insert.y)
    attach = int(entity.dxf.get("attachment_point", 1) or 1)

    def fits(scale):
        """(rise, wall): wall is where a left-attached top line must end,
        None when nothing is in the way, or rise None when it is blocked."""
        rise = scale * height * spacing - height * (1 - scale)
        reach = longest * height * scale
        x0 = {1: x, 2: x - reach / 2, 3: x - reach}[attach]
        ceiling = top + rise + height * 0.3
        wall = None
        for handle, xmin, ymin, xmax, ymax in cache[key]:
            # Anything reaching into the space the new top line takes: a note
            # right above (whose box may hang down past this label's top when
            # its font cannot be measured), a part outline, a leader.
            if (handle == own or ymax <= top + height * 0.05 or ymin >= ceiling
                    or xmax <= x0 or xmin >= x0 + reach):
                continue
            if attach == 1 and xmin > x + height * 0.3:
                wall = xmin if wall is None else min(wall, xmin)
            else:
                return None, None
        return rise, wall

    rise, wall = fits(scale)
    if rise is not None and wall is not None:
        # Something stands at the far end of the top line (the outline of a
        # part beside a leader label): make the lines short enough to stop
        # before it.
        scale = min(scale, (wall - x - height * 0.3) / (longest * height))
        if scale <= one_line * WRAP_GAIN:
            return False
        rise, wall = fits(scale)
        if wall is not None and x + longest * height * scale > wall - height * 0.3 + 1e-9:
            return False
    if rise is None:
        return False
    entity.text = "\\P".join(split)
    entity.dxf.char_height = height * scale
    insert = entity.dxf.insert
    entity.dxf.insert = (insert.x, insert.y + rise, insert.z)
    return True


def _match_table_labels(labels, height_of) -> int:
    """Give labels stacked in one table column, or side by side in one header
    row, the size of the smallest of them.

    A Chinese column such as 对地 / 相间 / 触头间 has labels of nearly one width,
    so each fits on its own; in English "To earth" stays large while "Between
    contacts" shrinks, and the column looks broken.
    """
    groups: dict[tuple, list] = {}
    for entity, layout_key, anchor, height in labels:
        x, cy, side = anchor
        step = max(height, 1e-6)
        common = (layout_key, entity.dxftype(), side, entity.dxf.get("layer", ""),
                  entity.dxf.get("style", ""))
        groups.setdefault(("col", round(x / step)) + common, []).append(entity)
        if entity.dxftype() == "MTEXT" and float(entity.dxf.get("width", 0) or 0):
            groups.setdefault(("row", round(cy / step), round(height, 3),
                               round(float(entity.dxf.width), 1)) + common, []).append(entity)
    changed = 0
    for members in groups.values():
        if len(members) < 2:
            continue
        smallest = min(height_of(entity) for entity in members)
        for entity in members:
            current = height_of(entity)
            if current > smallest + 1e-9:
                key = "char_height" if entity.dxftype() == "MTEXT" else "height"
                entity.dxf.set(key, smallest)
                changed += 1
    return changed


def _split_two_lines(entity, font, lines, budget, height, width_factor) -> bool:
    """Stack a TEXT label as two lines centred on its original band."""
    from ezdxf.enums import TextEntityAlignment

    dxf = entity.dxf
    halign = dxf.get("halign", 0)
    if dxf.get("valign", 0) or dxf.get("rotation", 0) or halign == 4:
        return False
    if halign in {1, 2}:
        x, base = dxf.align_point.x, dxf.align_point.y
        align = TextEntityAlignment.CENTER if halign == 1 else TextEntityAlignment.RIGHT
    else:
        # Left, ALIGNED and FIT all start at the insert point.
        x, base = dxf.insert.x, dxf.insert.y
        align = TextEntityAlignment.LEFT
    line_height = height * TWO_LINE_HEIGHT
    if align == TextEntityAlignment.LEFT:
        # The taller first line would otherwise touch the logo's ® mark.
        indent = line_height * 0.3
        x += indent
        budget -= indent
    pitch = line_height * TWO_LINE_PITCH
    widest = max(font.text_width(line) for line in lines) * line_height * width_factor
    if widest > budget:
        width_factor *= budget / widest
    top = base + height / 2 + pitch / 2 - line_height / 2
    layout = entity.get_layout()
    if layout is None:
        return False
    second = entity.copy()
    layout.add_entity(second)
    for text, line, baseline in ((entity, lines[0], top), (second, lines[1], top - pitch)):
        text.dxf.text = line
        text.dxf.height = line_height
        text.dxf.width = width_factor
        text.set_placement((x, baseline), align=align)
    return True


def _rendered_width(entity, text: str) -> float:
    """Width ezdxf gives ``text`` in this MTEXT's own style and font code."""
    from ezdxf.tools.text_size import mtext_size

    lead = LEAD_FONT_RE.match(entity.text or "")
    try:
        probe = entity.copy()
        probe.text = (lead.group(0).lstrip("{") if lead else "") + text
        return float(mtext_size(probe).total_width)
    except Exception:
        return 0.0


def _room_budget(entity, height: float, used: float, source: str, target: str, font,
                 cache: dict) -> float | None:
    """Free width after a column-less MTEXT, in the same units as ``used``.

    ``used`` comes from the bundled CJK font, but the drawing renders with the
    entity's own style, whose widths differ per platform. Measure the Chinese
    and the translation with that same renderer, find the free space in drawing
    units, then convert it back to the bundled-font units the fit works in.
    """
    measured = font.text_width(target) * height
    if measured <= 0:
        return None
    rendered_target = _rendered_width(entity, target)
    rendered_source = _rendered_width(entity, source)
    if rendered_target <= 0 or rendered_source <= 0:
        # A style font ezdxf cannot load measures as nothing; use ours.
        rendered_target, rendered_source = measured, used
    room = _free_width(entity, height, rendered_source, cache)
    if room is None:
        return None
    return max(0.0, room - height) * measured / rendered_target


TWIN_DIGITS_RE = re.compile(r"\d+")


def _match_twin_labels(labels) -> int:
    """Give twin free labels one size: the smallest any of them needed.

    Side-by-side views carry labels that differ only in a number (「10个触头安装
    尺寸图」 and 「12个触头安装尺寸图」). Free space differs per view, so each
    would otherwise fit to its own size and the pair would look mismatched.
    """
    groups: dict[tuple, list] = {}
    for entity, source, height in labels:
        key = (TWIN_DIGITS_RE.sub("#", source), round(height, 4), entity.dxf.get("layer", ""))
        groups.setdefault(key, []).append(entity)
    changed = 0
    for members in groups.values():
        if len(members) < 2:
            continue
        smallest = min(float(entity.dxf.char_height) for entity in members)
        for entity in members:
            current = float(entity.dxf.char_height)
            if current > smallest + 1e-9:
                entity.dxf.char_height = smallest
                _keep_mtext_baseline(entity, current - smallest)
                changed += 1
    return changed


def fit_translated_labels(doc, rows) -> int:
    """Shrink only expanded CJK-to-Latin labels; never enlarge text or move geometry.

    A shrunk column-less MTEXT attached at the top or middle drops by the height
    it lost so it keeps its baseline. A column-less MTEXT (a sheet title) may
    first use the empty space after it on its line, up to the next text, rule
    or frame; twin labels that differ only in a number then share one size.

    The original text width is the safe budget for TEXT. MTEXT also respects its
    explicit column width, so a longer translation cannot create extra lines on
    top of the next annotation. Rich height/width/font runs and multiline notes
    are left intact because their runs need a separate layout decision.
    FIT/ALIGNED text that got shorter is left-aligned instead of stretched, and
    the names in TWO_LINE_LABELS are stacked as two lines instead of squeezed.
    """
    from ezdxf.enums import TextEntityAlignment
    from ezdxf.fonts import fonts

    font_path = register_cjk_font()
    if font_path is None:
        return 0
    font = fonts.make_font(str(font_path), cap_height=1.0)
    changed = 0
    seen = set()
    obstacles: dict = {}
    rules: dict = {}
    free_labels = []
    cell_labels = []
    for row in rows:
        handle = row.get("handle") or ""
        source = row.get("source") or ""
        target = row.get("target") or ""
        if (handle in seen or row.get("field", "text") != "text"
                or not CJK_RE.search(source) or CJK_RE.search(target) or not target):
            continue
        entity = doc.entitydb.get(handle)
        if entity is None or entity.dxftype() not in {"TEXT", "ATTRIB", "ATTDEF", "MTEXT"}:
            continue
        seen.add(handle)
        kind = entity.dxftype()
        is_mtext = kind == "MTEXT"
        if is_mtext:
            # One font code at the start (CAXA writes \fPingFang SC Light|...; on
            # every title) styles the whole label, so it is still a single run.
            raw = LEAD_FONT_RE.sub("", entity.text, count=1)
            if re.search(r"\\[PHhWwFf]", raw) or "\n" in source or "\n" in target:
                continue
        height_key = "char_height" if is_mtext else "height"
        height = float(entity.dxf.get(height_key, 0) or 0)
        if height <= 0:
            continue
        width_factor = 1.0 if is_mtext else float(entity.dxf.get("width", 1) or 1)
        measured_room = False
        budget = font.text_width(source) * height * width_factor
        column = float(entity.dxf.get("width", 0) or 0) if is_mtext else 0.0
        cell = None
        if not is_mtext and entity.dxf.get("halign", 0) not in {3, 5}:
            # A title-block or table label may use its whole cell, not just
            # the width the Chinese took (设 计 sits in a cell four times wider).
            cell = _cell(entity, height, rules)
            if cell is not None:
                budget = max(budget, cell[0])
        if is_mtext:
            if column > 0:
                cell = _cell(entity, height, rules)
                if cell is not None:
                    # The real cell between its rules: a table header's MTEXT
                    # box often spans several cells, so the column alone lets
                    # the label run into its neighbour.
                    budget = min(column * 0.96, cell[0])
                else:
                    # The column is the cell. Short CJK labels leave most of it
                    # empty, so use it (as a hand-finished drawing does), but
                    # never more than twice the original label so oversized
                    # MTEXT boxes stay safe, and never across a drawn line
                    # (a label on a leader shelf stops before the leader).
                    grown = min(column * 0.96, budget * 2)
                    room = _line_room(entity, height, rules)
                    if room is not None and room > 0:
                        grown = min(grown, room)
                    budget = grown
            else:
                # No column: a drawing title, say. It may run on into empty
                # space up to whatever comes next on its line (often the sheet
                # frame), so it never crosses the border as an unfitted title did.
                room = _room_budget(entity, height, budget, source, target, font, obstacles)
                if room is not None:
                    budget = max(budget, min(room, budget * ROOM_CAP))
                    measured_room = True
        elif entity.dxf.get("halign", 0) in {3, 5}:
            span = (entity.dxf.align_point - entity.dxf.insert).magnitude
            if span > 0:
                budget = span
        needed = font.text_width(target) * height * width_factor
        if not needed or not budget:
            continue
        if is_mtext and column and cell is None and min(needed, column * 0.96) > budget:
            # The MTEXT column still caps it: AutoCAD wraps text wider than that.
            grown = _grow_left_on_shelf(entity, height, budget, min(needed, column * 0.96), rules, obstacles)
            if grown is not None:
                budget = grown
        if is_mtext and not column:
            free_labels.append((entity, source, height))
        if cell is not None:
            anchor = _anchor(entity, height)
            layout = _layout_of(entity)
            if anchor is not None and layout is not None:
                cell_labels.append((entity, id(layout), anchor, height))
        stretched = not is_mtext and entity.dxf.get("halign", 0) in {3, 5}
        if is_mtext and column and cell is not None and needed > budget:
            wrapped = _wrap_cell_label(entity, font, target, budget, height, cell[1])
            if wrapped is not None:
                entity.dxf.char_height = wrapped
                changed += 1
                continue
        if (is_mtext and column and needed > budget
                and _wrap_heading_upwards(entity, font, target, budget, height, obstacles)):
            changed += 1
            continue
        if needed <= budget:
            if stretched and needed < budget:
                # FIT/ALIGNED would stretch a short code such as "OLTC" across
                # the whole width the Chinese took; keep it at its own width.
                entity.set_placement(entity.dxf.insert, align=TextEntityAlignment.LEFT)
                changed += 1
            continue
        lines = TWO_LINE_LABELS.get(target)
        if (lines and kind == "TEXT"
                and _split_two_lines(entity, font, lines, budget, height, width_factor)):
            changed += 1
            continue
        ratio = budget / needed
        if is_mtext:
            # A measured free line already keeps one text height clear.
            height_scale = ratio * (0.97 if measured_room else 0.9)
        else:
            height_scale = max(0.65, math.sqrt(ratio))
        entity.dxf.set(height_key, height * height_scale)
        if is_mtext and not float(entity.dxf.get("width", 0) or 0):
            # A column note keeps its top anchor; a free label keeps its line.
            _keep_mtext_baseline(entity, height - height * height_scale)
        if not is_mtext and entity.dxf.get("halign", 0) not in {3, 5}:
            entity.dxf.width = width_factor * ratio / height_scale
        changed += 1
    def height_of(entity):
        return float(entity.dxf.get("char_height" if entity.dxftype() == "MTEXT" else "height", 0) or 0)

    return (changed + _match_twin_labels(free_labels)
            + _match_table_labels(cell_labels, height_of))
