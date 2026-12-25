"""Extract, translate, write-back, and PDF export for the 常规处理 grid."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import ezdxf

from backend.app_meta import default_output_dir, resolve_output_dir
from backend.cad import (
    CadConversionSession,
    analyze_source,
    dwg_to_work_dxf,
    dwg_unavailable_short,
    odafc_available,
    output_path_for,
)
from backend.languages import split_mode
from backend.mtext_runs import map_translatable
from backend.sheet_pdf import frame_document, paperspace_has_entities, plot_extents, register_cad_fonts, sheet_frames
from backend.protection import DEFAULT
from backend.styles import ensure_cjk_style, register_cjk_font, rewrite_shx_styles
from backend.table_csv import apply_table_rows, export_table_csv, parse_table_csv
from backend.table_xlsx import export_table_xlsx, parse_table_payload
from backend.translator import CADChineseTranslator, decode_oda_mbcs_escapes, output_prefix
from backend.storage import atomic_output_path


V01_TYPES = {"TEXT", "MTEXT", "ATTDEF", "ATTRIB", "MULTILEADER"}
V02_TYPES = {"DIMENSION", "ACAD_TABLE"}
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_UNSAFE_FILENAME = re.compile(r'[/\\:*?"<>|]+')
ENGINE_KEYS = (
    "deepl_key",
    "azure_key",
    "azure_region",
    "openai_key",
    "openai_base",
    "openai_model",
    "ollama_host",
    "ollama_model",
)
# Default CLI scan, retaining duplicate entities for write-back.
REGULAR_EXTRACT = {
    "include_blocks": True,
    "include_model": True,
    "include_paper": True,
    "include_attribs": True,
    "include_frozen": False,
    "include_locked": False,
    "include_off": False,
    "enable_v02": True,
    "skip_numbers": True,
    "skip_dupes": False,
    "skip_nonsource": True,
}


def sanitize_filename_stem(name: str) -> str:
    cleaned = _UNSAFE_FILENAME.sub("", name or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or "drawing"


def _translate_cjk_chunk(chunk: str, mode: str, translator: CADChineseTranslator) -> str:
    hit = translator.glossary_hit(chunk, mode)
    if hit and str(hit).strip():
        return str(hit).strip()
    n = len(chunk)
    i = 0
    parts: list[str] = []
    unmatched: list[str] = []

    def flush_unmatched() -> None:
        if not unmatched:
            return
        rest = "".join(unmatched)
        unmatched.clear()
        if translator.has_mt():
            try:
                text = str(translator.translate_text(rest, mode, "")).strip()
            except Exception:
                text = rest
            parts.append(text or rest)
        else:
            parts.append(rest)

    while i < n:
        found = None
        end = None
        for j in range(n, i, -1):
            piece = chunk[i:j]
            hit = translator.glossary_hit(piece, mode)
            if hit and str(hit).strip():
                found = str(hit).strip()
                end = j
                break
        if found:
            flush_unmatched()
            parts.append(found)
            i = end
        else:
            unmatched.append(chunk[i])
            i += 1
    flush_unmatched()
    return "".join(parts) or chunk


def translate_cjk_filename_stem(stem: str, *, mode: str, translator: CADChineseTranslator) -> str:
    stem = Path(str(stem or "")).name
    if "." in stem and stem.rsplit(".", 1)[-1].lower() in {"dwg", "dxf"}:
        stem = stem.rsplit(".", 1)[0]
    if not stem:
        return "drawing"

    def replace(match: re.Match[str]) -> str:
        chunk = match.group(0)
        return _translate_cjk_chunk(chunk, mode, translator) or chunk

    return sanitize_filename_stem(_CJK_RUN.sub(replace, stem))


def strip_cad_suffix(name: str) -> str:
    text = str(name or "").strip()
    lower = text.lower()
    if lower.endswith(".dxf") or lower.endswith(".dwg"):
        return text[: text.rfind(".")]
    return text


def build_output_name(
    mode: str,
    base: str = "",
    *,
    translate_filename: bool = False,
    translator: CADChineseTranslator | None = None,
) -> str:
    prefix = output_prefix(mode)
    ts = datetime.now().strftime("%Hh%M_%d-%m-%y")
    stem = strip_cad_suffix(base)
    if translate_filename and stem:
        if translator is None:
            translator = CADChineseTranslator()
        stem = translate_cjk_filename_stem(stem, mode=mode, translator=translator)
    return f"{prefix}_{stem}_{ts}" if stem else f"translated_cad_{ts}"


def _as_text(value, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text or default


@contextmanager
def open_work_dxf(path: str):
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("图纸不存在")
    suffix = Path(path).suffix.lower()
    if suffix not in {".dxf", ".dwg"}:
        raise ValueError("只支持 DWG / DXF")
    tmp = None
    work = path
    if suffix == ".dwg":
        if not odafc_available():
            raise RuntimeError(dwg_unavailable_short())
        handle, tmp = tempfile.mkstemp(suffix=".dxf")
        os.close(handle)
        dwg_to_work_dxf(path, tmp)
        work = tmp
    try:
        yield work
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


def _read_dxf(path: str):
    try:
        return ezdxf.readfile(path)
    except Exception as exc:
        raise ValueError("无法读取DXF文件") from exc


def ensure_output_dir(path: str) -> None:
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as exc:
        raise ValueError("输出目录无法创建") from exc


def _flag(layer, name: str) -> bool:
    value = getattr(layer, name, False)
    try:
        value = value() if callable(value) else value
    except Exception:
        return False
    return bool(value)


def _layer_allowed(doc, layer_name: str, *, include_frozen: bool, include_locked: bool, include_off: bool) -> bool:
    try:
        layer = doc.layers.get(layer_name)
    except Exception:
        return True
    if not include_frozen and _flag(layer, "is_frozen"):
        return False
    if not include_locked and _flag(layer, "is_locked"):
        return False
    if not include_off and _flag(layer, "is_off"):
        return False
    return True


def _is_model(location: str) -> bool:
    name = (location or "").split("|", 1)[0].strip().lower()
    return name in {"model", "modelspace", "*model_space"}


def keep_extracted_item(
    doc,
    item: dict,
    *,
    include_model: bool = True,
    include_paper: bool = True,
    include_frozen: bool = False,
    include_locked: bool = False,
    include_off: bool = False,
) -> bool:
    location = item.get("location") or ""
    model = _is_model(location)
    if model and not include_model:
        return False
    if not model and not include_paper:
        return False
    layer = _as_text(item.get("layer"), "0")
    return _layer_allowed(
        doc,
        layer,
        include_frozen=include_frozen,
        include_locked=include_locked,
        include_off=include_off,
    )


# Common Chinese surnames. Used only to spot signatures in title blocks
# (设计 沈  旭, 校对 杨建琴): people's names are kept as written.
_SURNAMES = set(
    "王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤常温康施文牛樊葛邢安齐易乔伍庞颜倪庄聂章鲁岳翟殷詹申欧耿关兰焦俞左柳甘祝包宁尚符舒阮柯纪梅童凌毕单季裴霍涂成苗谷盛曲翁冉骆蓝路游辛靳管柴蒙鲍华喻祁蒲房滕屈饶解牟艾尤阳时穆农司卓古吉缪简车项连芦麦褚娄窦戚岑景党宫费卜冷晏席卫米柏宗瞿桂全佟应臧闵苟邬边卞姬师和仇栾隋商刁沙荣巫寇桑郎甄丛仲虞敖巩明佘池查麻苑迟邝"
)
_COMPOUND_SURNAMES = ("欧阳", "司马", "诸葛", "上官", "东方", "皇甫", "尉迟", "公孙", "慕容", "长孙", "宇文", "司徒", "夏侯")
# Words for things and quantities end like this; given names practically never do.
_THING_ENDINGS = set("柜箱板管阀器机图表线端子盒座环轴件号数位型式量门口孔槽面头杆架块片圈罩盖壳灯泵池房室层点向侧边角距长宽高厚径度压流温油水气电力值率钮钉销簧带链锁窗墙梁柱顶底体网框条")
_NAME_GLOSSARY_KEYS: list[str] | None = None


def _name_glossary_keys() -> list[str]:
    global _NAME_GLOSSARY_KEYS
    if _NAME_GLOSSARY_KEYS is None:
        from backend.translator import collapse_cjk_gaps, merged_zh_to_en_context

        _NAME_GLOSSARY_KEYS = [collapse_cjk_gaps(k) for k in merged_zh_to_en_context() if len(k) >= 2]
    return _NAME_GLOSSARY_KEYS


def looks_like_person_name(text: str) -> bool:
    """A signature in a title block: never translated.

    Conservative on purpose (高压, 方向 also start with surname characters):
    a surname letter-spaced across the cell ("沈  旭"), or a three-character
    name ("杨建琴"); and no glossary term inside it.
    """
    raw = _as_text(text).strip()
    if not raw or not re.fullmatch(r"[\u4e00-\u9fff](?:\s*[\u4e00-\u9fff]){1,3}", raw):
        return False
    compact = re.sub(r"\s+", "", raw)
    spaced = compact != raw
    surname_ok = compact[0] in _SURNAMES or compact[:2] in _COMPOUND_SURNAMES
    if not surname_ok:
        return False
    if not (spaced and len(compact) in (2, 3)) and len(compact) != 3:
        return False
    if compact[-1] in _THING_ENDINGS:
        return False
    return not any(key in compact for key in _name_glossary_keys())


def item_passes_text_filters(
    item: dict,
    *,
    skip_numbers: bool = True,
    skip_dupes: bool = True,
    skip_nonsource: bool = True,
    raw_preview=False, protection=DEFAULT, translation_mode: str = "zh_to_en",
) -> bool:
    source = _as_text(item.get("source") or item.get("original_text"))
    if raw_preview:
        return not (protection.enabled and looks_like_person_name(source))
    if protection.whole(source) and (skip_numbers or not source.isdecimal()):
        return False
    if skip_dupes and item.get("duplicate"):
        return False
    if skip_numbers and source and re.fullmatch(r"[\d.\-\s]+", source):
        return False
    if skip_nonsource and source:
        try:
            source_lang, _unused = split_mode(translation_mode)
        except ValueError:
            source_lang = "zh-Hans"
        has_cjk = bool(re.search(r"[\u4e00-\u9fff]", source))
        if str(source_lang).startswith("zh") and not has_cjk:
            return False
        if source_lang in {"en", "de", "fr"} and has_cjk:
            return False
    return True


SPLIT_CJK_RE = re.compile(r"[㐀-鿿]")


def _single_cjk_geometry(doc, row: dict):
    """Placement of a one-character CJK TEXT/MTEXT row, or None."""
    if row.get("field", "text") != "text" or row.get("type") not in {"TEXT", "MTEXT"}:
        return None
    char = _as_text(row.get("source")).strip()
    if len(char) != 1 or not SPLIT_CJK_RE.match(char):
        return None
    entity = _entity_from_handle(doc, row.get("handle") or "")
    if entity is None:
        return None
    dxf = entity.dxf
    height = float(dxf.get("char_height" if entity.dxftype() == "MTEXT" else "height", 0) or 0)
    if height <= 0:
        return None
    insert = dxf.get("insert")
    if insert is None:
        return None
    return {
        "owner": dxf.get("owner", ""),
        "layer": dxf.get("layer", ""),
        "style": dxf.get("style", ""),
        "kind": entity.dxftype(),
        "rotation": round(float(dxf.get("rotation", 0) or 0), 3),
        "height": height,
        "x": float(insert.x),
        "y": float(insert.y),
        "char": char,
    }


def merge_split_cjk_runs(doc, rows: list[dict]) -> list[dict]:
    """Join labels a CAD program wrote one character per entity.

    CAXA stores a detail label such as 「输出端子尺寸」 as six MTEXTs on one
    baseline. Translated one by one they become six unrelated words (or stay
    Chinese, since a single character rarely has a glossary entry), so a run of
    single CJK characters in the same block, layer, style, height and rotation,
    on one baseline and evenly spaced, becomes one row. The first entity takes
    the translation; ``run_handles`` lists the others, which write-back clears.
    """
    geometry = {}
    for index, row in enumerate(rows):
        geo = _single_cjk_geometry(doc, row)
        if geo is not None and not geo["rotation"]:
            geometry[index] = geo
    if len(geometry) < 2:
        return rows
    buckets: dict[tuple, list[int]] = {}
    for index, geo in geometry.items():
        key = (geo["owner"], geo["layer"], geo["style"], geo["kind"], round(geo["height"], 2))
        buckets.setdefault(key, []).append(index)
    absorbed: dict[int, list[int]] = {}
    skip = set()
    for indexes in buckets.values():
        indexes.sort(key=lambda i: (round(geometry[i]["y"], 1), geometry[i]["x"]))
        run = [indexes[0]]
        for index in indexes[1:] + [None]:
            if index is not None:
                prev, cur = geometry[run[-1]], geometry[index]
                gap = cur["x"] - prev["x"]
                if abs(cur["y"] - prev["y"]) <= 0.1 * cur["height"] and 0.5 * cur["height"] <= gap <= 1.6 * cur["height"]:
                    run.append(index)
                    continue
            if len(run) > 1:
                absorbed[run[0]] = run[1:]
                skip.update(run[1:])
            if index is not None:
                run = [index]
    if not absorbed:
        return rows
    merged = []
    for index, row in enumerate(rows):
        if index in skip:
            continue
        if index in absorbed:
            members = [index] + absorbed[index]
            text = "".join(geometry[i]["char"] for i in members)
            row = {
                **row,
                "source": text,
                "raw": text,
                "run_handles": [rows[i].get("handle") or "" for i in members[1:]],
            }
        merged.append(row)
    seen = set()
    for index, row in enumerate(merged):
        row["id"] = index
        row["duplicate"] = row["source"] in seen
        row["selected"] = not row["duplicate"]
        seen.add(row["source"])
    return merged


def clear_run_members(doc, items: list[dict]) -> int:
    """Blank the trailing characters of a merged run; the lead holds the translation."""
    cleared = 0
    for item in items:
        for handle in item.get("run_handles") or []:
            entity = _entity_from_handle(doc, handle)
            if entity is None:
                continue
            if entity.dxftype() == "MTEXT":
                entity.text = ""
            else:
                entity.dxf.text = ""
            cleared += 1
    return cleared


def extract_preview(
    path: str,
    *,
    include_blocks: bool = False,
    mode: str = "zh_to_en",
    include_model: bool = True,
    include_paper: bool = True,
    include_attribs: bool = True,
    include_frozen: bool = False,
    include_locked: bool = False,
    include_off: bool = False,
    enable_v02: bool = False,
    protection=DEFAULT, inspect="", strict_blocks=False, layers=(), exclude_layers=(), include_dims=True, include_tables=True,
    skip_numbers: bool = False,
    skip_dupes: bool = False,
    skip_nonsource: bool = False,
    doc=None,
) -> dict:
    import contextlib

    translator = CADChineseTranslator()
    translator.enable_v02_entities = bool(enable_v02)
    with (contextlib.nullcontext(None) if doc is not None else open_work_dxf(path)) as work_dxf:
        if doc is None:
            doc = _read_dxf(work_dxf)
        raw = translator.extract_text_entities(
            doc,
            mode,
            include_blocks=include_blocks,
            include_attribs=include_attribs,
            include_model=include_model,
            include_paper=include_paper,
            include_frozen=include_frozen,
            include_locked=include_locked,
            include_off=include_off,
            skip_numbers=False,
            skip_dupes=False,
            skip_nonsource=False,
        )
        rows = []
        seen = {}
        for index, item in enumerate(raw):
            source = _as_text(item.get("original_text"))
            kind = _as_text(item.get("type")).upper()
            allowed = V01_TYPES | V02_TYPES if enable_v02 else V01_TYPES
            if kind not in allowed:
                continue
            if not include_attribs and kind in {"ATTRIB", "ATTDEF"}:
                continue
            if not keep_extracted_item(
                doc,
                item,
                include_model=include_model,
                include_paper=include_paper,
                include_frozen=include_frozen,
                include_locked=include_locked,
                include_off=include_off,
            ):
                continue
            location = item.get("location") or ""
            if strict_blocks and not include_blocks and ("|块:" in location or location.startswith(("*D", "*T"))):
                continue
            layer = _as_text(item.get("layer"), "0")
            if (layers and layer not in layers) or layer in exclude_layers:
                continue
            if not include_tables and (kind == "ACAD_TABLE" or location.upper().startswith("*T")):
                continue
            if not include_dims and (kind == "DIMENSION" or location.upper().startswith("*D")):
                continue
            duplicate = source in seen
            if not duplicate:
                seen[source] = index
            rows.append(
                {
                    "id": len(rows),
                    "source": source,
                    "target": "",
                    "target_raw": "",
                    "layer": layer,
                    "type": kind,
                    "location": location,
                    "handle": item.get("handle") or "",
                    "field": item.get("field") or "text",
                    "raw": item.get("raw_source") or "",
                    "duplicate": duplicate,
                    "selected": not duplicate,
                    "via": "",
                }
            )
        rows = merge_split_cjk_runs(doc, rows)
        rows = [
            row
            for row in rows
            if item_passes_text_filters(
                row,
                raw_preview=not (skip_numbers or skip_nonsource or skip_dupes or inspect),
                skip_numbers=skip_numbers,
                skip_dupes=skip_dupes,
                skip_nonsource=skip_nonsource,
                translation_mode=mode, protection=protection,
            )
        ]
        for index, row in enumerate(rows):
            row["id"] = index
            row["protected_tokens"] = protection.tokens(row["source"])
        seen = {row["source"]: index for index, row in enumerate(rows) if not row.get("duplicate")}
        extra = {}
        if inspect:
            from backend.verify import warnings_for, label_geometry
            proxies, refs = warnings_for(doc, path, split_mode(mode)[0])
            if inspect == "verify":
                from backend.verify import visible_rows
                rows = visible_rows(doc, rows)
            collisions = [] if inspect == "extract_fast" else label_geometry(doc, rows, inspect == "verify")
            extra = dict(proxy_warnings=proxies, xrefs=refs, layout_collisions=collisions)
    return {**extra, "path": path, "count": len(rows), "unique": len(seen), "items": rows}


def _plain_mtext(value: str) -> str:
    try:
        doc = ezdxf.new()
        entity = doc.modelspace().add_mtext(value or "")
        return entity.plain_text(fast=False) or value
    except Exception:
        return value or ""


def translate_rows(
    items: list[dict],
    *,
    mode: str = "zh_to_en",
    provider: str = "deepl",
    project_package_path: str = "",
    engine: dict | None = None,
    skip_numbers: bool = False,
    skip_dupes: bool = False,
    skip_nonsource: bool = False,
    use_glossary: bool = True,
    builtin_glossary: str = "all", protection=DEFAULT,
) -> dict:
    split_mode(mode)
    items = [
        item
        for item in items
        if item_passes_text_filters(
            item,
            skip_numbers=skip_numbers,
            skip_dupes=skip_dupes,
            skip_nonsource=skip_nonsource,
            translation_mode=mode, protection=protection,
        )
    ]
    from backend.translator import apply_builtin_glossary

    translator = CADChineseTranslator()
    translator.configure_language_assets(project_package_path)
    apply_builtin_glossary(translator, builtin_glossary)
    translator.use_glossary = use_glossary
    engine = engine or {}
    translator.configure_engine(provider, **{k: engine.get(k, "") for k in ENGINE_KEYS})
    has_mt = translator.has_mt()
    out = []
    glossary = 0
    mt = 0
    skipped = 0
    for item in items:
        row = dict(item)
        source = _as_text(row.get("source"))
        layer = _as_text(row.get("layer"))
        kind = _as_text(row.get("type")).upper()
        raw = row.get("raw") or row.get("raw_source") or ""
        if row.get("via") == "edit" and (row.get("target") or "").strip():
            out.append(row)
            continue

        used = {"glossary": False, "mt": False, "needs": False}

        def translate_run(text: str) -> str:
            if protection.whole(text):
                return text
            if protection.tokens(text):
                hit = translator.glossary_hit(text, mode, layer)
                if hit:
                    protection.check(text, hit)
                    used["glossary"] = True
                    return hit
            space = not split_mode(mode)[1].startswith(("zh", "ja", "ko"))
            return protection.translate(text, translate_part, space=space)

        def translate_part(text: str) -> str:
            hit = translator.glossary_hit(text, mode, layer)
            if hit:
                used["glossary"] = True
                return hit
            memory = translator.language_assets.lookup_memory(text, mode, layer) if translator.use_glossary else None
            if memory:
                used["glossary"] = True
                return memory
            if not has_mt:
                used["needs"] = True
                return text
            used["mt"] = True
            return translator.translate_text(text, mode, layer)

        if kind in {"MTEXT", "MULTILEADER"} and raw:
            translated_raw = map_translatable(raw, translate_run)
            row["target_raw"] = translated_raw
            row["target"] = translator.cleaner.full_clean(_plain_mtext(translated_raw))
        else:
            translated = translate_run(source)
            row["target"] = translated
            row["target_raw"] = translated
        if row["target"] and not used["needs"]:
            protection.check(source, row["target"])
        if used["needs"] and not used["glossary"] and not used["mt"]:
            row["target"] = ""
            row["target_raw"] = ""
            row["via"] = "needs_engine"
            skipped += 1
        elif used["mt"]:
            row["via"] = translator.translation_provider or "mt"
            mt += 1
        else:
            row["via"] = "glossary"
            glossary += 1
        out.append(row)
    return {
        "items": out,
        "glossary": glossary,
        "mt": mt,
        "skipped": skipped,
        "has_engine": has_mt,
    }


def _entity_from_handle(doc, handle: str):
    if not handle:
        return None
    try:
        return doc.entitydb.get(str(handle))
    except Exception:
        return None


def fill_duplicate_targets(items: list[dict]) -> list[dict]:
    """重复的句子只译一次: give every later copy the first copy's 译文.

    The grid translates one copy of a repeated label; the same label in a second
    title block must still be written, so empty duplicates inherit the target.
    """
    lead: dict[str, dict] = {}
    for item in items:
        source = _as_text(item.get("source"))
        if item.get("duplicate") or source in lead:
            continue
        lead[source] = item
    out = []
    for item in items:
        source = _as_text(item.get("source"))
        master = lead.get(source)
        usable = (
            master is not None
            and (master.get("target") or "").strip()
            and master.get("selected", True) is not False
            and not master.get("excluded")
        )
        if item.get("duplicate") and usable and not item.get("excluded") and not (item.get("target") or "").strip():
            item = {
                **item,
                "target": master.get("target") or "",
                "target_raw": master.get("target_raw") or master.get("target") or "",
                "via": master.get("via") or "",
            }
        out.append(item)
    return out


def writeback_rows(
    path: str,
    items: list[dict],
    *,
    output_dir: str = "",
    font_override="",
    output_name: str = "",
    mode: str = "zh_to_en",
    include_blocks: bool = False,
    enable_v02: bool = True,
    style: str = "纯译文",
    doc=None,
    session=None,
) -> dict:
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("图纸不存在")
    if not items:
        raise ValueError("没有可写回的译文")
    items = fill_duplicate_targets(items)

    def _should_write(item: dict) -> bool:
        if not (item.get("target") or "").strip():
            return False
        # Explicit exclusions take precedence over duplicate propagation.
        if item.get("excluded"):
            return False
        if item.get("selected", True):
            return True
        # Grid unchecks duplicates; they still live on the drawing.
        return bool(item.get("duplicate"))

    writable = [item for item in items if _should_write(item)]
    if not writable:
        raise ValueError("没有勾选且已填译文的条目")
    style = normalize_pdf_style(style)
    output_dir = resolve_output_dir(output_dir or "")
    ensure_output_dir(output_dir)
    meta = analyze_source(path)
    if not output_name.strip():
        output_name = f"{output_prefix(mode)}_{Path(path).stem}"
    output_file = output_path_for(meta, output_dir, output_name.strip(), mode=mode)
    translator = CADChineseTranslator()
    translator.enable_v02_entities = enable_v02

    def log(message, level="INFO"):
        _ = level
        translator.safe_log(message)

    import contextlib

    ctx = contextlib.nullcontext(session) if session is not None else CadConversionSession(path, log, "source", "")
    with ctx as active_session:
        work_input = active_session.work_input
        work_output = active_session.work_output_path() or output_file
        if doc is None:
            doc = _read_dxf(work_input)
        written = 0
        missing = 0
        if style != "纯译文":
            missing = sum(1 for item in writable if _entity_from_handle(doc, item.get("handle") or "") is None)
            written = apply_pdf_style(doc, writable, style)
        else:
            for item in writable:
                entity = _entity_from_handle(doc, item.get("handle") or "")
                if entity is None:
                    missing += 1
                    continue
                field = item.get("field") or "text"
                kind = entity.dxftype()
                target = item.get("target") or ""
                target_raw = item.get("target_raw") or ""
                formatted = (
                    bool(target_raw)
                    and ("\\" in target_raw or "{" in target_raw)
                    and item.get("via") != "edit"
                )
                if kind == "MTEXT" and formatted:
                    translator._write_mtext_entity(entity, target_raw)
                elif kind == "MULTILEADER" and formatted:
                    translator.write_back_translation(entity, target_raw, field)
                else:
                    translator.write_back_translation(entity, target, field)
                if field == "tag":
                    translator._sync_attrib_tags(doc, item.get("source") or "", target)
                written += 1
        clear_run_members(doc, writable)
        rewrite_shx_styles(doc, translator.safe_log, target_lang=split_mode(mode)[1], font_override=font_override)
        for entity in list(doc.entitydb.values()):
            if entity.dxftype() in {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}:
                ensure_cjk_style(doc, entity, _decode_unicode_escapes(entity.dxf.text or ""))
        from backend.text_layout import fit_translated_labels
        fit_translated_labels(doc, writable)
        try:
            with atomic_output_path(work_output) as temporary_output:
                doc.saveas(temporary_output)
            if active_session.meta.is_dwg or active_session.output_needs_oda:
                active_session.finalize(work_output, output_file)
        except Exception:
            raise ValueError("文件保存失败") from None
    return {
        "path": output_file,
        "written": written,
        "missing": missing,
        "skipped": len(items) - len(writable),
        "style": style,
    }


def table_csv_for_path(
    path: str,
    items: list[dict] | None = None,
    *,
    mode: str = "zh_to_en",
    fmt: str = "csv",
) -> dict:
    if items is None:
        items = extract_preview(path, mode=mode, **REGULAR_EXTRACT)["items"]
    name = Path(path).name if path else "drawing.dxf"
    stem = strip_cad_suffix(Path(name).name) or "drawing"
    if fmt == "xlsx":
        import base64

        payload = export_table_xlsx(items, name)
        return {
            "csv": "",
            "xlsx_b64": base64.b64encode(payload).decode("ascii"),
            "filename": f"{stem}.xlsx",
            "count": len(items),
            "items": items,
        }
    csv_text = export_table_csv(items, name)
    return {"csv": csv_text, "xlsx_b64": "", "filename": f"{stem}.csv", "count": len(items), "items": items}


def preview_table_csv(items: list[dict], csv_text: str, file_name: str = "", xlsx: bytes | None = None) -> dict:
    imported = parse_table_payload(csv=csv_text, xlsx=xlsx)
    if not imported:
        raise ValueError("表格是空的")
    filled, applied = apply_table_rows(items, imported, file_name=file_name)
    return {"items": filled, "applied": applied, "imported": len(imported)}


def import_table_writeback(
    files: list[str],
    csv_text: str,
    *,
    output_dir: str = "",
    mode: str = "zh_to_en",
    style: str = "纯译文",
    translate_filename: bool = False,
    xlsx: bytes | None = None,
) -> dict:
    imported = parse_table_payload(csv=csv_text, xlsx=xlsx)
    if not imported:
        raise ValueError("表格是空的")
    paths = [path for path in files if path]
    if not paths:
        raise ValueError("请选择 CAD 文件")
    results = []
    written_total = 0
    for path in paths:
        if not os.path.isfile(path):
            raise FileNotFoundError("图纸不存在")
        preview = extract_preview(path, mode=mode, **REGULAR_EXTRACT)
        filled, applied = apply_table_rows(preview["items"], imported, file_name=Path(path).name)
        if applied == 0:
            results.append({"file": Path(path).name, "written": 0, "applied": 0, "message": "表格对不上这张图"})
            continue
        named = build_output_name(mode, Path(path).stem, translate_filename=translate_filename)
        written = writeback_rows(
            path,
            filled,
            output_dir=output_dir,
            output_name=named,
            mode=mode,
            include_blocks=REGULAR_EXTRACT["include_blocks"],
            style=style,
        )
        written_total += int(written.get("written") or 0)
        results.append({**written, "file": Path(path).name, "applied": applied})
    if written_total == 0:
        raise ValueError("没有可写回的译文")
    return {"results": results, "written": written_total, "files": len(results)}


def translate_drawing(
    path: str,
    *,
    mode: str = "zh_to_en",
    output_dir: str = "",
    font_override="",
    output_name: str = "",
    translate_filename: bool = False,
    keep_name: bool = False,
    project_package_path: str = "",
    provider: str = "deepl",
    engine: dict | None = None,
    style: str = "纯译文",
    builtin_glossary: str = "all", protection=DEFAULT,
    **filters,
) -> dict:
    """Open → extract → glossary-first translate → write-back. Same as 常规 写回."""
    split_mode(mode)
    engine = engine or {}
    preview = extract_preview(path, mode=mode, protection=protection, **{**REGULAR_EXTRACT, **filters})
    translated = translate_rows(
        preview["items"],
        mode=mode,
        provider=provider,
        project_package_path=project_package_path,
        engine=engine,
        skip_numbers=REGULAR_EXTRACT["skip_numbers"],
        skip_dupes=REGULAR_EXTRACT["skip_dupes"],
        skip_nonsource=REGULAR_EXTRACT["skip_nonsource"],
        builtin_glossary=builtin_glossary, protection=protection,
    )
    named = strip_cad_suffix(output_name)
    if not named and keep_name:
        named = Path(path).stem
    if not named:
        from backend.translator import apply_builtin_glossary

        translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
        translator.configure_language_assets(project_package_path)
        apply_builtin_glossary(translator, builtin_glossary)
        translator.configure_engine(provider, **{k: engine.get(k, "") for k in ENGINE_KEYS})
        named = build_output_name(
            mode,
            Path(path).stem,
            translate_filename=translate_filename,
            translator=translator,
        )
    left = []
    for item in translated["items"]:
        source = _as_text(item.get("source")).strip()
        if source and not (item.get("target") or "").strip() and source not in left:
            left.append(source)
    if not translated["items"]:
        # Nothing in the source language (an English schematic, say): not an error.
        return {"path": "", "extracted": preview["count"], "translated": 0, "glossary": 0,
                "mt": 0, "skipped": 0, "untranslated": [], "nothing_to_translate": True}
    if not any((item.get("target") or "").strip() for item in translated["items"]):
        if translated.get("has_engine"):
            raise ValueError("没有可写回的译文")
        raise ValueError(f"没有可写回的译文。术语表没命中，也没有翻译引擎（{len(left)} 句：{'；'.join(left[:5])}）")
    written = writeback_rows(
        path,
        translated["items"],
        output_dir=output_dir,
        output_name=named, font_override=font_override,
        mode=mode,
        include_blocks=REGULAR_EXTRACT["include_blocks"],
        style=style,
    )
    return {
        "path": written["path"],
        "extracted": preview["count"],
        "translated": written["written"],
        "glossary": translated["glossary"],
        "mt": translated["mt"],
        "skipped": translated["skipped"],
        "untranslated": left,
    }


def _layout_has_entities(layout) -> bool:
    try:
        return next(iter(layout), None) is not None
    except Exception:
        return False


def _layout_pages(doc, layout_name: str = ""):
    if layout_name:
        try:
            return [doc.layouts.get(layout_name)]
        except Exception as exc:
            raise ValueError(f"没有这个布局: {layout_name}") from exc
    pages = [layout for layout in doc.layouts if _layout_has_entities(layout)]
    return pages or [doc.modelspace()]


PDF_STYLES = {"纯译文", "原译对照", "译原对照"}
PDF_APPEARANCES = {"Chrome", "彩色", "黑白"}
CHROME_BACKGROUND = "#212830"
COLOR_BACKGROUND = "#ffffff"

# Width x height in millimetres. "l" is landscape.
PAPER_MM = {
    "a4": (210.0, 297.0),
    "a4l": (297.0, 210.0),
    "a3": (297.0, 420.0),
    "a3l": (420.0, 297.0),
}
_LEGACY_FONT = re.compile(r"\\[fF][^;]*;")
_LEGACY_COLOR = re.compile(r"\\[Cc]\d+;")
# AutoCAD's \U+5E26 code for a character the file's codepage lacks. CAD shows
# the character; ezdxf draws TEXT codes as typed, so a proxy label such as
# 「带电外限」 printed as \U+5E26\U+7535\U+5916\U+9650.
_UNICODE_ESCAPE = re.compile(r"\\[Uu]\+([0-9A-Fa-f]{4})")


def _decode_unicode_escapes(value: str) -> str:
    return _UNICODE_ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), value)


def normalize_pdf_style(style: str) -> str:
    text = str(style or "").strip() or "纯译文"
    return text if text in PDF_STYLES else "纯译文"


def normalize_pdf_appearance(appearance: str) -> str:
    text = str(appearance or "").strip()
    return text if text in PDF_APPEARANCES else ""


def normalize_paper(paper: str) -> str:
    key = str(paper or "").strip().lower()
    return key if key in PAPER_MM else "a4"


def paper_inches(paper: str) -> tuple[float, float]:
    width_mm, height_mm = PAPER_MM[normalize_paper(paper)]
    return width_mm / 25.4, height_mm / 25.4


def _sheet_paper(paper: str, frames) -> str:
    """A landscape stack prints on the landscape sheet of the chosen size."""
    key = normalize_paper(paper)
    if not frames:
        return key
    width = frames[0][2] - frames[0][0]
    height = frames[0][3] - frames[0][1]
    if width <= height:
        return key
    return {"a4": "a4l", "a3": "a3l"}.get(key, key)


def _legacy_plot_text(value: str) -> str:
    """Turn ODA ``\\M+5xxxx`` into characters matplotlib can draw."""
    raw = str(value or "")
    decoded = decode_oda_mbcs_escapes(raw)
    if decoded == raw:
        return raw
    cleaned = _LEGACY_FONT.sub("", decoded)
    cleaned = _LEGACY_COLOR.sub("", cleaned)
    return cleaned.replace("{", "").replace("}", "").strip()


# The bundled Noto Sans SC subset has no Greek and no geometric shapes, so
# δ on hole notes, μ in "1.2/50μs" and a □ placeholder printed as gaps.
_SYMBOL_STYLE = "TUYI_SYMBOL"
_ARIAL_CANDIDATES = (
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf",
)
# Same glyph, different code point: the micro sign is in the bundled font.
_PLOT_SWAPS = {"\u03bc": "\u00b5"}
_CJK_CHAR = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_cmaps: dict[str, set[int]] = {}


def _arial_ttf() -> Path | None:
    return next((path for path in _ARIAL_CANDIDATES if path.is_file()), None)


def _font_chars(path: Path | None) -> set[int]:
    """Code points a font file covers (empty if it cannot be read)."""
    if path is None:
        return set()
    key = str(path)
    if key not in _cmaps:
        try:
            from fontTools.ttLib import TTFont

            with TTFont(key, lazy=True, fontNumber=0) as face:
                _cmaps[key] = set(face.getBestCmap())
        except Exception:
            _cmaps[key] = set()
    return _cmaps[key]


_ENGINEERING = frozenset("ØΦ±°µμΩ△∠≤≥≈≠℃㎡℉∞‰×²³□δΔ")


def _symbol_style(doc, text):
    """Choose a face covering the complete label, including mixed CJK."""
    from backend.styles import bundled_font_path
    required = {ord(c) for c in text if c.isprintable()}
    if not _ENGINEERING.intersection(text) and required <= _font_chars(bundled_font_path()):
        return ""
    win = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = (
        *_ARIAL_CANDIDATES,
        win / "msyh.ttc",
        win / "simsun.ttc",
        win / "seguisym.ttf",
        win / "malgun.ttf",
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    )
    for font in candidates:
        if required <= _font_chars(font):
            style = _SYMBOL_STYLE if font == _arial_ttf() else f"{_SYMBOL_STYLE}_{font.stem}"
            if style not in doc.styles:
                doc.styles.add(style, font=font.name)
            return style
    return ""


# One plain font code wrapping a whole label, as CAXA writes on titles:
# \fPingFang SC Light|b0|i0|c134|p0;Title
_LONE_PLAIN_FONT = re.compile(r"^(\{?)\\f[^|;\\]*\|b0\|i0\|[^;\\]*;(.*?)(\}?)$", re.S)


def _drop_lone_font_code(text: str) -> str:
    """Let ezdxf draw a one-font label as plain MTEXT.

    Any inline code sends MTEXT down ezdxf's complex renderer, which cannot find
    fonts such as PingFang SC Light, falls back to an italic face and lays words
    out with the other font's widths: spaces vanish or double and the last word
    wraps although the MTEXT has no column. A lone non-bold, non-italic font code
    adds nothing the text style does not, so the plot drops it.
    """
    match = _LONE_PLAIN_FONT.match(text)
    if not match or bool(match.group(1)) != bool(match.group(3)):
        return text
    body = match.group(2)
    if "\\" in body or "{" in body or "}" in body:
        return text
    return body


def _prepare_plot_text(doc) -> None:
    for entity in list(doc.entitydb.values()):
        if entity.dxftype() not in {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}:
            continue
        raw = str(getattr(entity.dxf, "text", "") or "")
        text = raw
        if "\\M+" in raw.upper():
            text = _legacy_plot_text(raw)
            entity.dxf.text = text
        if entity.dxftype() != "MTEXT" and _UNICODE_ESCAPE.search(text):
            # The MTEXT parser decodes these itself; TEXT draws them as typed.
            text = _decode_unicode_escapes(text)
            entity.dxf.text = text
        if entity.dxftype() == "MTEXT":
            plain = _drop_lone_font_code(text)
            if plain != text:
                text = plain
                entity.dxf.text = text
        swapped = text.translate(str.maketrans(_PLOT_SWAPS))
        if swapped != text:
            text = swapped
            entity.dxf.text = text
        decoded = _decode_unicode_escapes(text)
        has_cjk = bool(_CJK_CHAR.search(decoded))
        if has_cjk:
            from backend.styles import bundled_font_path
            required = {ord(c) for c in decoded if c.isprintable()}
            symbol = "" if required <= _font_chars(bundled_font_path()) else _symbol_style(doc, decoded)
            if symbol:
                entity.dxf.style = symbol
                if entity.dxftype() == "MTEXT":
                    entity.dxf.text = re.sub(r"\\[fF][^;\\]*;", "", text)
                continue
        if ensure_cjk_style(doc, entity, decoded, plotting=True):
            if entity.dxftype() == "MTEXT":
                entity.dxf.text = re.sub(r"\\[fF][^;\\]*;", "", text)
            continue
        if any(ord(c) > 127 for c in decoded):
            symbol = _symbol_style(doc, decoded)
            if symbol:
                entity.dxf.style = symbol


_PLOT_FRONTEND = None


def _plot_frontend():
    """ezdxf's Frontend, with proxy-text cleanup and white masks in 黑白 mode.

    Proxy labels (a CAD add-on's leaders) only exist while drawing, so
    _prepare_plot_text never sees them. Under ColorPolicy.BLACK, ezdxf's
    pipeline otherwise turns MTEXT/DIMENSION background masks and WIPEOUT
    fills solid black, obscuring the text.
    """
    global _PLOT_FRONTEND
    if _PLOT_FRONTEND is None:
        from ezdxf.addons.drawing import Frontend
        from ezdxf.addons.drawing.config import ColorPolicy
        from ezdxf.addons.drawing.pipeline import BkPoints2d

        class PlotFrontend(Frontend):
            def __init__(self, ctx, out, config=None, bbox_cache=None):
                super().__init__(ctx, out, config, bbox_cache)
                self._out = out
                if self.config.color_policy == ColorPolicy.BLACK:
                    orig_fill = self.pipeline.draw_filled_polygon

                    def draw_filled_polygon(points, properties):
                        if str(getattr(properties, "color", "") or "")[:7].lower() == "#ffffff":
                            self._out.draw_filled_polygon(BkPoints2d(points), properties)
                            return
                        orig_fill(points, properties)

                    self.pipeline.draw_filled_polygon = draw_filled_polygon

            def draw_mtext_entity(self, entity, properties):
                bg_fill = int(entity.dxf.get("bg_fill", 0) or 0)
                if self.config.color_policy == ColorPolicy.BLACK and (bg_fill & 3):
                    entity.dxf.bg_fill = (bg_fill & ~3) | 3
                    try:
                        super().draw_mtext_entity(entity, properties)
                    finally:
                        entity.dxf.bg_fill = bg_fill
                    return
                super().draw_mtext_entity(entity, properties)

            def draw_text_entity_2d(self, entity, properties):
                if entity.is_virtual and entity.dxftype() == "TEXT":
                    raw = str(entity.dxf.get("text", "") or "")
                    text = decode_oda_mbcs_escapes(raw) if "\\M+" in raw.upper() else raw
                    text = _decode_unicode_escapes(text).translate(str.maketrans(_PLOT_SWAPS))
                    if text != raw:
                        entity.dxf.text = text
                super().draw_text_entity_2d(entity, properties)

        _PLOT_FRONTEND = PlotFrontend
    return _PLOT_FRONTEND


def _pair_labels(source: str, target: str, style: str) -> tuple[str, str] | None:
    src = str(source or "").strip()
    tgt = str(target or "").strip()
    if not tgt or src == tgt:
        return None
    if style == "译原对照":
        return tgt, src or tgt
    if style == "原译对照":
        return src or tgt, tgt
    return None


def _label_payload(item: dict, side: str) -> str:
    if side == "source":
        coded = str(item.get("raw") or item.get("raw_source") or "").strip()
        plain = str(item.get("source") or "").strip()
    else:
        coded = str(item.get("target_raw") or "").strip()
        plain = str(item.get("target") or "").strip()
    if coded and ("\\" in coded or "{" in coded):
        return coded
    return plain or coded


def _stack_text_entity(entity, first: str, second: str) -> None:
    entity.dxf.text = first
    try:
        layout = entity.get_layout()
    except Exception:
        layout = None
    if layout is None:
        entity.dxf.text = f"{first} / {second}"
        return
    height = float(getattr(entity.dxf, "height", 2.5) or 2.5)
    insert = entity.dxf.insert
    attribs = {
        "insert": (insert.x, insert.y - height * 1.3, getattr(insert, "z", 0)),
        "height": height,
        "layer": entity.dxf.layer,
    }
    try:
        attribs["rotation"] = entity.dxf.rotation
    except Exception:
        pass
    try:
        attribs["style"] = entity.dxf.style
    except Exception:
        pass
    layout.add_text(second, dxfattribs=attribs)


def apply_pdf_style(doc, items: list[dict] | None, style: str) -> int:
    """Stamp 对照 labels onto an in-memory drawing (PDF or 写回)."""
    style = normalize_pdf_style(style)
    if style == "纯译文" or not items:
        return 0
    table_sources = {
        str(item.get("source") or "")
        for item in items
        if str(item.get("type") or "").upper() == "ACAD_TABLE"
    }
    applied = 0
    writer = None
    for item in items:
        pair = _pair_labels(item.get("source") or "", item.get("target") or "", style)
        if not pair:
            continue
        entity = _entity_from_handle(doc, item.get("handle") or "")
        if entity is None:
            continue
        first, second = pair
        kind = entity.dxftype()
        field = str(item.get("field") or "text")
        location = str(item.get("location") or "")
        source = str(item.get("source") or "")
        if (
            kind in {"TEXT", "MTEXT"}
            and source in table_sources
            and location.startswith("*")
        ):
            # *T preview of a table we already stamp via group-code 302.
            continue
        if kind in {"MTEXT", "MULTILEADER"}:
            if style == "译原对照":
                first, second = _label_payload(item, "target"), _label_payload(item, "source")
            else:
                first, second = _label_payload(item, "source"), _label_payload(item, "target")
        two = f"{first}\\P{second}"
        try:
            if kind == "TEXT" and field == "text":
                _stack_text_entity(entity, first, second)
            elif kind == "MTEXT" and field == "text":
                entity.dxf.text = two
            elif kind == "MULTILEADER" and field == "mtext":
                if hasattr(entity, "set_mtext_content"):
                    entity.set_mtext_content(two)
                else:
                    continue
            elif kind in {"ATTRIB", "ATTDEF"} and field == "text":
                # ATTRIB/ATTDEF are single-line AutoCAD attributes; \P is not valid here.
                entity.dxf.text = f"{first} / {second}"
            elif kind == "DIMENSION" and field == "text":
                entity.dxf.text = f"{first} / {second}"
            elif kind == "ACAD_TABLE" and field.startswith("table:"):
                if writer is None:
                    writer = CADChineseTranslator()
                writer._write_acad_table_text_slot(entity, field[6:], f"{first} / {second}")
            else:
                continue
        except Exception:
            continue
        applied += 1
    return applied


def _page_properties(layout, appearance: str):
    from ezdxf.addons.drawing.properties import LayoutProperties

    props = LayoutProperties.from_layout(layout)
    appearance = normalize_pdf_appearance(appearance)
    if appearance == "Chrome":
        props.set_colors(CHROME_BACKGROUND)
    else:
        props.set_colors(COLOR_BACKGROUND)
    return props


def _plot_config(appearance: str):
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration

    if appearance == "黑白":
        return Configuration(
            color_policy=ColorPolicy.BLACK,
            background_policy=BackgroundPolicy.WHITE,
            min_lineweight=0.15,
        )
    return Configuration()


def _png_path(dest, index):
    return dest.with_name(f"{dest.stem}-{index + 1}.png") if index else dest.with_suffix(".png")


def export_pdf(
    path: str,
    output_path: str = "",
    layout_name: str = "",
    *,
    style: str = "纯译文",
    items=None,
    png_dpi=0,
    appearance: str = "",
    paper: str = "a4",
) -> dict:
    """DWG → ODA → DXF → PDF. Stacked model-space sheets plot one page each."""
    dest = Path(output_path) if output_path else Path(default_output_dir()) / f"{Path(path).stem}.pdf"
    ensure_output_dir(str(dest.parent))
    style = normalize_pdf_style(style)
    appearance = normalize_pdf_appearance(appearance)
    paper = normalize_paper(paper)
    register_cjk_font()
    with open_work_dxf(path) as work_dxf:
        doc = _read_dxf(work_dxf)
        frames = []
        if not layout_name and not paperspace_has_entities(doc):
            frames = sheet_frames(doc)
        rewrite_shx_styles(doc, target_lang="en")
        if style != "纯译文":
            apply_pdf_style(doc, items or [], style)
        _prepare_plot_text(doc)
        if len(frames) >= 2:
            paper = _sheet_paper(paper, frames)
            page_count = _render_sheet_pdf(doc, frames, dest, appearance, paper, png_dpi)
        else:
            pages = _layout_pages(doc, layout_name)
            _render_pdf(pages, dest, appearance, paper, png_dpi)
            page_count = len(pages)
    if not dest.is_file() or dest.stat().st_size < 8:
        raise RuntimeError("PDF 导出失败")
    return {
        "path": str(dest),
        "pages": page_count,
        "png": [str(_png_path(dest, i)) for i in range(page_count)] if png_dpi else [],
        "bytes": dest.stat().st_size,
        "cad_path": str(path),
        "style": style,
        "appearance": appearance,
        "paper": paper,
    }


def _fit_sheet(ax, layout, page_w: float, page_h: float, facecolor: str) -> None:
    """Keep the sheet size fixed. finalize() would stretch the page to the drawing."""
    try:
        box = plot_extents(layout)
    except Exception:
        box = None
    if box is not None:
        xmin, ymin, xmax, ymax = box
        pad_x = ((xmax - xmin) or 1.0) * 0.02
        pad_y = ((ymax - ymin) or 1.0) * 0.02
        ax.set_xlim(xmin - pad_x, xmax + pad_x)
        ax.set_ylim(ymin - pad_y, ymax + pad_y)
    ax.set_aspect("equal", adjustable="box")
    figure = ax.get_figure()
    figure.set_size_inches(page_w, page_h, forward=True)
    figure.patch.set_facecolor(facecolor)
    ax.set_facecolor(facecolor)


def _fit_frame(ax, frame, page_w: float, page_h: float, facecolor: str) -> None:
    xmin, ymin, xmax, ymax = frame
    span_x = (xmax - xmin) or 1.0
    span_y = (ymax - ymin) or 1.0
    ax.set_aspect("auto")
    ax.autoscale(False)
    ax.set_xlim(xmin - span_x * 0.02, xmax + span_x * 0.02)
    ax.set_ylim(ymin - span_y * 0.02, ymax + span_y * 0.02)
    ax.set_aspect("equal", adjustable="box")
    figure = ax.get_figure()
    figure.set_size_inches(page_w, page_h, forward=True)
    figure.patch.set_facecolor(facecolor)
    ax.set_facecolor(facecolor)


def _render_sheet_pdf(doc, frames, dest: Path, appearance: str, paper: str, png_dpi=0) -> int:
    import matplotlib

    matplotlib.use("Agg")
    register_cad_fonts()
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.properties import RenderContext

    page_w, page_h = paper_inches(paper)
    facecolor = CHROME_BACKGROUND if appearance == "Chrome" else COLOR_BACKGROUND
    plot = _plot_config(appearance)
    try:
        with atomic_output_path(str(dest)) as temporary_output, PdfPages(temporary_output) as pdf:
            for index, frame in enumerate(frames):
                page_doc = frame_document(doc, frame)
                layout = page_doc.modelspace() if page_doc is not None else doc.modelspace()
                fig = plt.figure(figsize=(page_w, page_h), dpi=72, facecolor=facecolor)
                ax = fig.add_axes((0.04, 0.04, 0.92, 0.92))
                ax.set_facecolor(facecolor)
                ctx = RenderContext(layout.doc)
                props = _page_properties(layout, appearance)
                backend = MatplotlibBackend(ax, adjust_figure=False)
                _plot_frontend()(ctx, backend, plot).draw_layout(layout, finalize=True, layout_properties=props)
                _fit_frame(ax, frame, page_w, page_h, facecolor)
                pdf.savefig(fig, facecolor=facecolor)
                if png_dpi:
                    with atomic_output_path(_png_path(dest, index)) as image:
                        fig.savefig(image, dpi=png_dpi, facecolor=facecolor)
                plt.close(fig)
    except (ValueError, RuntimeError):
        raise
    except OSError:
        raise ValueError("文件保存失败") from None
    return len(frames)


def _render_pdf(layouts, dest: Path, appearance: str = "", paper: str = "a4", png_dpi=0) -> None:
    import matplotlib

    matplotlib.use("Agg")
    register_cjk_font()
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.properties import RenderContext

    dpi = 150
    page_w, page_h = paper_inches(paper)
    facecolor = CHROME_BACKGROUND if appearance == "Chrome" else COLOR_BACKGROUND
    plot = _plot_config(appearance)
    try:
        with atomic_output_path(str(dest)) as temporary_output, PdfPages(temporary_output) as pdf:
            for index, layout in enumerate(layouts):
                fig = plt.figure(figsize=(page_w, page_h), dpi=dpi, facecolor=facecolor)
                ax = fig.add_axes((0.04, 0.04, 0.92, 0.92))
                ax.set_facecolor(facecolor)
                ctx = RenderContext(layout.doc)
                props = _page_properties(layout, appearance)
                backend = MatplotlibBackend(ax, adjust_figure=False)
                _plot_frontend()(ctx, backend, plot).draw_layout(
                    layout,
                    finalize=True,
                    layout_properties=props,
                )
                _fit_sheet(ax, layout, page_w, page_h, facecolor)
                pdf.savefig(fig, dpi=dpi, facecolor=facecolor)
                if png_dpi:
                    with atomic_output_path(_png_path(dest, index)) as image:
                        fig.savefig(image, dpi=png_dpi, facecolor=facecolor)
                plt.close(fig)
    except (ValueError, RuntimeError):
        raise
    except OSError:
        raise ValueError("文件保存失败") from None


PRINT_TIMEOUT = 5.0
NO_PRINTER = "系统没有打印命令，已留下 PDF"


def _print_binaries() -> list[str]:
    names = ("lpr", "lp") if sys.platform == "darwin" else ("lp", "lpr")
    found = []
    for name in names:
        path = shutil.which(name)
        if path:
            found.append(path)
    return found


def _print_fail_message(stderr: str = "", stdout: str = "") -> str:
    text = (stderr or stdout or "").strip()
    line = next((part.strip() for part in text.splitlines() if part.strip()), "")
    if line and "Traceback" not in line and "Errno" not in line and any("\u4e00" <= char <= "\u9fff" for char in line):
        return f"打印失败: {line[:200]}"
    return "打印失败，PDF 已留下"


def print_pdf(pdf_path: str) -> dict:
    if not pdf_path or not os.path.isfile(pdf_path):
        raise FileNotFoundError("PDF 不存在")
    if sys.platform == "win32":
        try:
            os.startfile(pdf_path, "print")  # type: ignore[attr-defined]
            return {"ok": True, "path": pdf_path, "command": "print"}
        except OSError:
            return {"ok": False, "path": pdf_path, "message": NO_PRINTER}
    binaries = _print_binaries()
    if not binaries:
        return {"ok": False, "path": pdf_path, "message": NO_PRINTER}
    last = NO_PRINTER
    for binary in binaries:
        try:
            result = subprocess.run(
                [binary, pdf_path],
                check=False,
                capture_output=True,
                text=True,
                timeout=PRINT_TIMEOUT,
            )
        except FileNotFoundError:
            continue
        except subprocess.TimeoutExpired:
            return {"ok": False, "path": pdf_path, "message": "系统打印超时，PDF 已留下"}
        except OSError:
            continue
        if result.returncode == 0:
            return {"ok": True, "path": pdf_path, "command": f"{binary} {pdf_path}"}
        last = _print_fail_message(result.stderr, result.stdout)
    return {"ok": False, "path": pdf_path, "message": last}


def drawing_inputs(inputs):
    """Yield absolute paths and their parent relative to the input directory."""
    seen = set()
    if isinstance(inputs, (str, Path)):
        inputs = [inputs]
    for raw in inputs:
        root = Path(raw).expanduser().resolve()
        if root.is_dir():
            files = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in {".dwg", ".dxf"})
        else:
            files, root = [root], root.parent
        for path in files:
            if path not in seen:
                seen.add(path)
                yield str(path), path.parent.relative_to(root)
    if not seen:
        raise ValueError("没有找到 CAD 图纸")


def follow_references(inputs, warnings):
    from backend.verify import xref_records
    queue = list(drawing_inputs(inputs))
    seen = {Path(path) for path, _ in queue}
    for path, relative in queue:
        yield path, relative
        try:
            with open_work_dxf(path) as work:
                refs = list(xref_records(_read_dxf(work), path))
        except Exception as exc:
            warnings.setdefault(path, []).append(dict(file=path, error=str(exc)))
            continue
        for ref in refs:
            if not ref["resolved"]:
                warnings.setdefault(path, []).append(dict(file=path, **ref))
                continue
            target = Path(ref["target"])
            if target not in seen:
                seen.add(target)
                queue.append((str(target), relative / target.parent.relative_to(Path(path).parent)
                              if target.is_relative_to(Path(path).parent) else Path()))


def extract_bundle(inputs, *, follow_xrefs=False, mode="zh_to_en", glossary="all", project_package_path="", fast=False, **filters):
    """One editable target per source, with every occurrence retained."""
    entries = {}
    proxies, xrefs, files = [], [], []
    warnings = {}
    inspect_mode = "extract_fast" if fast else "extract"
    for path, _ in (follow_references(inputs, warnings) if follow_xrefs else drawing_inputs(inputs)):
        preview = extract_preview(path, mode=mode, inspect=inspect_mode, **{**REGULAR_EXTRACT, **filters})
        files.append(path)
        proxies.extend(dict(w, file=path) for w in preview["proxy_warnings"])
        xrefs.extend(dict(w, file=path) for w in preview["xrefs"])
        for row in preview["items"]:
            text = row["source"]
            item = entries.setdefault(text, dict(source=text, target="", layer=row["layer"], protected_tokens=row["protected_tokens"], occurrences=[]))
            item["occurrences"].append(dict(file=path, **{k: row[k] for k in
                ("handle", "field", "layer", "type", "location", "cell_width", "char_budget") if k in row}))
            for key in ("cell_width", "char_budget"):
                if key in row:
                    item[key] = min(item.get(key, row[key]), row[key])
    items = translate_rows(list(entries.values()), mode=mode, provider="off",
                           project_package_path=project_package_path, builtin_glossary=glossary, protection=filters.get("protection", DEFAULT))["items"]
    return dict(format="tuyi/v1", xref_warnings=[w for group in warnings.values() for w in group], mode=mode, files=files, items=items, unique=len(items),
                count=sum(len(i["occurrences"]) for i in items), proxy_warnings=proxies, xrefs=xrefs)


def read_translation_map(path, mode="zh_to_en"):
    import json
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        rows = parse_table_payload(xlsx=path.read_bytes())
    elif path.suffix.lower() == ".csv":
        rows = parse_table_csv(path.read_text("utf-8-sig"))
    else:
        rows = json.loads(path.read_text("utf-8-sig"))
        if isinstance(rows, dict):
            rows = rows.get("items", rows.get("terms", rows))
        if isinstance(rows, dict):
            rows = [dict(source=k, target=v) for k, v in rows.items()]
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not isinstance(r.get("source"), str)
                                         or not isinstance(r.get("target"), str) for r in rows):
        raise ValueError("Invalid translation map")
    return [r for r in rows if r["source"].strip() and r["target"].strip() and r.get("mode", mode) == mode]


def apply_translation_map(path, map_file, *, mode="zh_to_en", output_dir="", output_name="",
                          style="纯译文", translate_filename=False, keep_name=False, preserve_tree=False, protection=DEFAULT, font_override=""):
    if isinstance(path, (list, tuple)) or Path(path).is_dir():
        return [apply_translation_map(p, map_file, mode=mode, style=style,
                    output_dir=str(Path(resolve_output_dir(output_dir)) / rel) if preserve_tree else output_dir,
                    translate_filename=translate_filename, keep_name=keep_name, protection=protection, font_override=font_override) for p, rel in drawing_inputs(path)]
    path = str(path)
    imported = read_translation_map(map_file, mode)
    translations = {}
    scoped = set()
    for row in imported:
        translations[row["source"]] = row["target"]
        for occurrence in row.get("occurrences", []):
            scoped.add((occurrence["file"], occurrence["handle"], occurrence["field"]))
    filters = dict(REGULAR_EXTRACT, protection=protection)
    original = str(Path(path).resolve())
    restrict = any(f == original for f, _, _ in scoped)
    if restrict:
        filters.update(include_locked=True, include_off=True, include_frozen=True)
    with CadConversionSession(path, lambda *_a, **_kw: None, "source", "") as session:
        doc = _read_dxf(session.work_input)
        items = extract_preview(path, mode=mode, doc=doc, **filters)["items"]
        for row in items:
            if restrict and (original, row["handle"], row["field"]) not in scoped:
                row["excluded"] = True
                continue
            if translations.get(row["source"]):
                protection.check(row["source"], translations[row["source"]])
            row.update(target=translations.get(row["source"], ""), via="edit", selected=True)
        if not output_name:
            stem = Path(path).stem
            if keep_name:
                output_name = stem
            else:
                if translate_filename:
                    stem = sanitize_filename_stem(_CJK_RUN.sub(lambda m: translations.get(m[0], m[0]), stem))
                output_name = build_output_name(mode, stem, translate_filename=translate_filename)
        return writeback_rows(path, items, output_dir=output_dir, output_name=output_name,
                              style=style, mode=mode, include_blocks=True, font_override=font_override,
                              doc=doc, session=session)
