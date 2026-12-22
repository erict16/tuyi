"""Read-only checks in drawing units, using the same anchors as the fitter."""
import re
from pathlib import Path, PureWindowsPath

from backend import text_layout as layout
from backend.drawings import REGULAR_EXTRACT, extract_preview, _decode_unicode_escapes
from backend.protection import DEFAULT
from backend.languages import mode_key
from backend.translator import decode_oda_mbcs_escapes


def source_text(text, lang, protection=DEFAULT):
    if protection.whole(text):
        return False
    patterns = {"zh": r"[\u3400-\u9fff]", "ja": r"[\u3040-\u9fff]", "ko": r"[가-힣]",
                "ru": r"[А-я]", "ar": r"[\u0600-\u06ff]"}
    pattern = patterns.get(lang.lower().split("-")[0], r"[a-zA-ZÀ-ž]{2,}")
    for token in protection.tokens(text):
        text = text.replace(token, " ")
    return bool(re.search(pattern, text))


def xref_records(doc, path):
    parent = Path(path).parent
    for block in doc.blocks:
        dxf = block.block.dxf
        ref = dxf.get("xref_path", "") or ""
        if not (ref or dxf.flags & 12):
            continue
        local = Path(ref.replace("\\", "/"))
        target = None
        # Avoid probing remote drive shares embedded in received drawings.
        candidates = [parent / local.name]
        if not local.is_absolute() and not PureWindowsPath(ref).anchor:
            candidates.insert(0, parent / local)
        for candidate in candidates:
            try:
                if candidate.suffix.lower() in {".dxf", ".dwg"} and candidate.is_file():
                    target = str(candidate.resolve())
                    break
            except (OSError, RuntimeError, ValueError):
                continue
        yield dict(name=block.name, path=ref, resolved=bool(target), target=target)


def proxy_texts(entity):
    tags = getattr(entity, "acdb_proxy_entity", None) or ()
    chunks = []
    for tag in tags:
        if isinstance(tag.value, str):
            yield tag.value
        elif isinstance(tag.value, bytes) and tag.code == 310:
            chunks.append(tag.value)
    try:
        for child in entity.virtual_entities():
            if hasattr(child, "plain_text"):
                yield child.plain_text()
            elif child.dxf.hasattr("text"):
                yield child.dxf.text
    except Exception:
        pass  # Unsupported graphics can still have readable binary text.
    data = getattr(entity, "proxy_graphic", None) or b"".join(chunks)
    for part in data.split(b"\0"):
        for encoding in ("utf8", "gbk"):
            try:
                value = part.decode(encoding)
            except UnicodeError:
                continue
            if value.isprintable() and re.search(r"[\u3400-\u9fff]", value):
                yield value
            break
    # Binary graphic records may start at either byte alignment.
    for offset in (0, 1):
        decoded = data[offset:].decode("utf-16-le", errors="replace")
        for part in decoded.split("\0"):
            match = re.search(r"[\u3400-\u9fff][\u3400-\u9fff A-Za-z0-9.-]{0,511}$", part)
            if match:
                yield match[0]


def warnings_for(doc, path, lang):
    refs = list(xref_records(doc, path))
    proxies = []
    for entity in doc.entitydb.values():
        if entity.dxftype() != "ACAD_PROXY_ENTITY":
            continue
        for value in sorted(set(proxy_texts(entity))):
            text = _decode_unicode_escapes(decode_oda_mbcs_escapes(value))
            if re.search(r"[\u3400-\u9fff]", text) or source_text(text, lang):
                proxies.append(dict(handle=entity.dxf.handle, layer=entity.dxf.layer, text=text))
    return proxies, refs


def visible_rows(doc, rows):
    """Only follow inserts on visible layers. Ignore tags and unused definitions."""
    live = set()
    pending = list(doc.layouts)
    while pending:
        space = pending.pop()
        if space.name in live:
            continue
        live.add(space.name)
        for insert in space.query("INSERT"):
            layer = doc.layers.get(insert.dxf.layer) if insert.dxf.layer in doc.layers else None
            if insert.dxf.invisible or (layer and (layer.is_off() or layer.is_frozen())):
                continue
            block = insert.block()
            if block is not None:
                pending.append(block)
    visible = []
    for row in rows:
        entity = doc.entitydb.get(row["handle"])
        if entity is None or row["field"] == "tag" or getattr(entity.dxf, "invisible", 0):
            continue
        if getattr(entity, "is_invisible", False):
            continue
        location = row["location"].split("|")[0]
        if location in live or location.startswith(("*T", "*D")):
            visible.append(row)
    return visible


def label_geometry(doc, rows, check):
    from ezdxf.tools.text_size import text_size, mtext_size

    rules, boxes, issues = {}, {}, []
    for row in rows:
        entity = doc.entitydb.get(row["handle"])
        if entity is None or row["type"] not in {"TEXT", "MTEXT", "ATTDEF", "ATTRIB"}:
            continue
        mtext = row["type"] == "MTEXT"
        h = entity.dxf.char_height if mtext else entity.dxf.height
        anchor = layout._anchor(entity, h)
        space = layout._layout_of(entity)
        if not anchor or not space or h <= 0:
            continue
        cell = layout._cell(entity, h, rules)
        if cell:
            row.update(cell_width=cell[0], char_budget=max(1, int(cell[0] / (0.75 * h))))
        if not check:
            continue
        x, y, side = anchor
        w = mtext_size(entity).total_width if mtext else text_size(entity).width
        if w <= 0:
            continue
        left = x - w * {"left": 0, "center": .5, "right": 1}[side]
        right = left + w
        bottom, top = y - .48*h, y + .48*h
        key = id(space.block_record)
        obstacles = boxes.setdefault(key, [])
        limits = {}
        for x0, y0, x1, y1 in rules.get(key, ()):
            if max(y0, y1) <= bottom or min(y0, y1) >= top:
                continue
            if y0 != y1:
                a, b = sorted(((bottom-y0)/(y1-y0), (top-y0)/(y1-y0)))
                x0, x1 = x0 + max(0, a)*(x1-x0), x0 + min(1, b)*(x1-x0)
            if max(x0, x1) > left and min(x0, x1) < right:
                wall = max(left, min(x0, x1))
                room = {"left": wall-left, "right": right-wall, "center": 2*abs(x-wall)}[side]
                limits["line"] = min(limits.get("line", w), room)
        for l, b, r, t, handle in obstacles:
            if handle != row["handle"] and b < top and bottom < t and l < right and left < r:
                limits["overlap"] = min(limits.get("overlap", w), w - (min(r, right)-max(l, left)))
        obstacles.append((left, bottom, right, top, row["handle"]))
        for kind, room in limits.items():
            issues.append(dict(handle=row["handle"], text=row["source"], kind=kind,
                               available_width=room, rendered_width=w, ratio=w/max(room, .001)))
    return issues


def verify_drawing(path, *, source_lang="zh-Hans", include_blocks=True, **filters):
    options = dict(REGULAR_EXTRACT, include_blocks=include_blocks, strict_blocks=True, include_locked=True,
                   skip_numbers=False, skip_nonsource=False)
    preview = extract_preview(str(path), mode=mode_key(source_lang, "en"), inspect="verify",
                              **{**options, **filters})
    left = [dict(handle=r["handle"], type=r["type"], layer=r["layer"], text=r["source"],
                 location=r["location"]) for r in preview["items"] if source_text(r["source"], source_lang, filters.get("protection", DEFAULT))]
    issues = preview["layout_collisions"]
    return dict(path=str(path), ok=not left and not issues, leftover_source=left,
                proxy_warnings=preview["proxy_warnings"], xref_warnings=preview["xrefs"],
                layout_collisions=issues)

