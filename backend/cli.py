"""Agent CLI for the 常规 写回 pipeline. No TUI, no prompts."""

from __future__ import annotations

import argparse
import json
from backend import config as settings
import contextlib
import io
import os
import sys
from pathlib import Path


def _chinese_error(exc: BaseException, fallback: str = "翻译失败") -> str:
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
    if text and "Traceback" not in text and any("\u4e00" <= char <= "\u9fff" for char in text):
        return text
    return fallback


def _split_output(output: str, output_dir: str) -> tuple[str, str]:
    from backend.drawings import strip_cad_suffix

    path = Path(output)
    name = strip_cad_suffix(path.name)
    if path.is_absolute() or len(path.parts) > 1:
        return str(path.parent), name
    return output_dir, name


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _emit_result(result: dict, source: str = "") -> None:
    if result.get("nothing_to_translate"):
        print(f"skipped: 没有要翻译的原文，未生成新文件 ({Path(source).name})")
        return
    print(result["path"])
    print(f"extracted: {result['extracted']}")
    print(f"translated: {result['translated']}")
    left = result.get("untranslated") or []
    if left:
        # Still in the source language: needs an engine, or add it to the glossary.
        print(f"untranslated: {len(left)}")
        for text in left:
            print(f"  - {text}")


def _glossary_args(glossary: str, saved_project: str) -> tuple[str, str]:
    """Named pack (switch/all/off) or a project JSON path."""
    from backend.translator import normalize_builtin_glossary

    text = str(glossary or "").strip()
    if not text:
        return "all", saved_project or ""
    if "," not in text and text.endswith(".hcterms.json") and Path(text).is_file():
        return "all", text
    try:
        return normalize_builtin_glossary(text), ""
    except ValueError:
        from backend.language_assets import LanguageAssets

        LanguageAssets().project_info(text)
        return "all", text


def translate_one(
    path: str,
    *,
    mode: str,
    output_dir: str,
    output_name: str,
    translate_filename: bool,
    glossary: str,
    provider: str = "",
    style: str = "纯译文",
    offline=False, **filters,
) -> dict:
    from backend.app_meta import resolve_output_dir
    from backend.drawings import translate_drawing

    config = settings.load_config()
    provider = (provider or "").strip() or config.get("provider") or "deepl"
    engine = settings.build_engine(config, provider=provider, offline=offline)
    builtin, project = _glossary_args(glossary, config.get("project_package_path", ""))
    directory = resolve_output_dir(output_dir or config.get("output_dir") or "")
    name = output_name
    if name:
        directory, name = _split_output(name, directory)
    captured_out = io.StringIO()
    captured_err = io.StringIO()
    with contextlib.ExitStack() as stack:
        if not settings.SERVER_REQUEST.get():
            stack.enter_context(contextlib.redirect_stdout(captured_out))
            stack.enter_context(contextlib.redirect_stderr(captured_err))
        return translate_drawing(
            path,
            mode=mode,
            output_dir=directory,
            output_name=name,
            translate_filename=translate_filename and not name,
            project_package_path=project or "",
            provider=provider,
            engine=engine,
            style=style,
            builtin_glossary=builtin, **filters,
        )


def export_one(
    path: str,
    *,
    output_dir: str,
    output_name: str,
    appearance: str,
    style: str,
    paper: str = "a4", png_dpi=0,
) -> dict:
    from backend.app_meta import resolve_output_dir
    from backend.drawings import export_pdf

    appearance = str(appearance or "").strip() or "Chrome"
    if appearance not in {"Chrome", "彩色", "黑白"}:
        raise ValueError("打印色彩只能是 Chrome、彩色或 黑白")
    directory = resolve_output_dir(output_dir or settings.load_config()["output_dir"])
    name = output_name
    if name:
        directory, name = _split_output(name, directory)
        if not name.lower().endswith(".pdf"):
            dest = str(Path(directory) / f"{name}.pdf")
        else:
            dest = str(Path(directory) / Path(name).name)
    else:
        dest = str(Path(directory) / f"{Path(path).stem}.pdf")
    if png_dpi and dest.lower().endswith(".png.pdf"):
        dest = dest[:-8] + ".pdf"
    return export_pdf(path, dest, style=style, appearance=appearance, paper=paper, png_dpi=png_dpi)


def build_parser() -> argparse.ArgumentParser:
    from backend.app_meta import APP_VERSION

    parser = argparse.ArgumentParser(
        prog="tuyi",
        add_help=True,
        epilog="DWG needs ODA File Converter on PATH or CAD_ODA_EXEC. DXF does not.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {APP_VERSION}")
    sub = parser.add_subparsers(dest="command")
    translate = sub.add_parser("translate", help="open → extract → glossary-first translate → write-back")
    translate.add_argument("inputs", nargs="+", help="DWG / DXF path")
    translate.add_argument("-o", "--output", default="", help="output file (single input only)")
    translate.add_argument("--mode", default="zh_to_en")
    translate.add_argument("--provider", default="", help="off, deepl, azure, ollama, or openai (default: saved config)")
    translate.add_argument("--translate-filename", action="store_true", default=False)
    translate.add_argument("--output-dir", default="")
    translate.add_argument(
        "--glossary",
        default="",
        help="Comma-separated switch, transformer, electrical, mechanical, architecture, all, off or YAML/JSON paths",
    )
    translate.add_argument("--style", default="纯译文", help="纯译文 / 原译对照 / 译原对照")
    pdf = sub.add_parser("pdf", help="export a PDF; default look is Chrome")
    pdf.add_argument("inputs", nargs="+", help="DWG / DXF path")
    pdf.add_argument("-o", "--output", default="", help="output PDF (single input only)")
    pdf.add_argument("--output-dir", default="")
    pdf.add_argument("--appearance", default="Chrome", help="Chrome（默认，深色）、彩色（白纸）或 黑白")
    pdf.add_argument("--paper", default="a4", help="a4、a4l、a3、a3l，默认 A4 竖向")
    pdf.add_argument("--style", default="纯译文", help="纯译文 / 原译对照 / 译原对照")
    pdf.add_argument("--png", action="store_true")
    pdf.add_argument("--dpi", type=int, default=180)
    doctor = sub.add_parser("doctor")
    verify = sub.add_parser("verify")
    verify.add_argument("--source-lang", default="zh-Hans")
    extract = sub.add_parser("extract")
    extract.add_argument("--bundle", action="store_true", help="emit a single deduplicated bundle (default)")
    extract.add_argument("--glossary", default="all")
    extract.add_argument("--format", choices=["json", "csv", "xlsx"])
    extract.add_argument("--fast", action="store_true", help="skip layout cell geometry scan on large drawings")
    extract.add_argument("-o", "--output", default="")
    apply = sub.add_parser("apply")
    apply.add_argument("--map", required=True)
    dest = apply.add_mutually_exclusive_group()
    dest.add_argument("-o", "--output", default="")
    dest.add_argument("--output-dir", default="")
    apply.add_argument("--translate-filename", action="store_true")
    apply.add_argument("--style", default="纯译文")
    translate.add_argument("--offline", action="store_true")
    for cmd in (translate, apply):
        cmd.add_argument("--font", default="auto")
        cmd.add_argument("--preserve-tree", action="store_true")
        cmd.add_argument("--keep-name", action="store_true", help="keep original filename (preserves XREF relative paths)")
    for cmd in (extract, apply, verify):
        cmd.add_argument("inputs", nargs="+")
    for cmd in (extract, translate, apply):
        cmd.add_argument("--follow-xrefs", action="store_true")
    for cmd in (extract, translate, apply, verify):
        cmd.add_argument("--protect-regex", action="append", default=[])
        cmd.add_argument("--protect-file", action="append", default=[])
        cmd.add_argument("--no-protect-codes", action="store_true")
    for cmd in (extract, translate):
        for flag in ("blocks", "attribs", "tables", "dims"):
            cmd.add_argument("--no-" + flag, dest="include_" + flag, action="store_false")
        for flag in ("frozen", "locked", "off"):
            cmd.add_argument("--include-" + flag, action="store_true")
        for flag in ("layers", "exclude-layers"):
            cmd.add_argument("--" + flag, nargs="+", default=[])
    config = sub.add_parser("config")
    config.add_argument("action", choices=["show", "set", "unset"])
    config.add_argument("key", nargs="?")
    config.add_argument("value", nargs="?")
    config.add_argument("--reveal", action="store_true")
    glossary = sub.add_parser("glossary")
    glossary.add_argument("action", choices=["list", "lookup", "validate"])
    glossary.add_argument("term", nargs="?")
    glossary.add_argument("--glossary", default="all")
    for cmd in (glossary, apply, extract):
        cmd.add_argument("--mode", default="zh_to_en")
    mcp = sub.add_parser("mcp", help="MCP server over stdio")
    mcp.add_argument("--offline", action="store_true")
    mcp.add_argument("--glossary-dir")
    mcp.add_argument("--print-config", action="store_true")
    serve = sub.add_parser("serve", help="intranet portal and REST API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--offline", action="store_true")
    serve.add_argument("--api-token")
    serve.add_argument("--glossary-dir")
    serve.add_argument("--provider", choices=sorted(settings.PROVIDERS))
    serve.add_argument("--max-upload-mb", type=int, default=100)
    skill = sub.add_parser("skill")
    skill.add_argument("action", choices=["show", "install"])
    skill.add_argument("--dir", "--target", dest="dir", default="~/.agents/skills")
    for cmd in sub.choices.values():
        cmd.add_argument("--json", action="store_true")
    return parser


def filters(args):
    result = {k: v for k, v in vars(args).items() if k.startswith("include_")}
    for key in ("layers", "exclude_layers"):
        result[key] = [s.strip() for group in getattr(args, key) for s in group.split(",")]
    result["strict_blocks"] = True
    return result


def auxiliary(args):
    from backend.app_meta import APP_VERSION, resource_base
    from backend.storage import atomic_write_bytes

    skill = resource_base() / "skills/tuyi/SKILL.md"
    if args.command == "doctor":
        from backend.cad import odafc_status
        return dict(version=APP_VERSION, python=sys.version.split()[0], oda=odafc_status(),
                    offline=settings.is_offline_mode(), provider=settings.load_config()["provider"],
                    glossary_dirs=list(map(str, settings.resolve_glossary_dirs())), skill=str(skill))
    if args.command == "skill":
        if args.action == "show":
            return dict(content=skill.read_text("utf8"))
        roots = {"claude": "~/.claude/skills", "codex": "~/.codex/skills",
                 "cursor": "~/.cursor/skills", "antigravity": "~/.gemini/antigravity/skills"}
        dest = Path(roots.get(args.dir, args.dir)).expanduser() / "tuyi/SKILL.md"
        atomic_write_bytes(dest, skill.read_bytes())
        return dict(path=str(dest))
    if args.command == "config":
        if args.action == "set":
            if args.value is None:
                raise ValueError("config set KEY VALUE")
            settings.set_config_value(args.key, args.value)
        if args.action == "unset":
            settings.unset_config_value(args.key)
        return settings.load_config() if args.reveal and args.action == "show" else settings.masked_config()
    from backend.translator import CADChineseTranslator, apply_builtin_glossary, builtin_terms
    from backend.drawings import read_translation_map
    if args.action == "validate" and args.term:
        entries = read_translation_map(args.term, args.mode)
        if not entries:
            raise ValueError("Empty glossary")
        return dict(ok=True, count=len(entries))
    if args.action == "lookup":
        if not args.term:
            raise ValueError("glossary lookup TEXT")
        engine = CADChineseTranslator()
        pack, project = _glossary_args(args.glossary, "")
        apply_builtin_glossary(engine, pack)
        engine.configure_language_assets(project)
        return dict(source=args.term, target=engine.glossary_hit(args.term, args.mode))
    terms = builtin_terms()
    if args.action == "validate":
        return dict(ok=bool(terms) and all(t["source"] and t["target"] for t in terms), count=len(terms))
    return dict(terms=[t for t in terms if t["mode"] == args.mode])


def extract_command(args):
    from backend.drawings import extract_bundle, export_table_csv, export_table_xlsx
    from backend.storage import atomic_write_bytes, atomic_write_json
    pack, project = _glossary_args(args.glossary, "")
    bundle = extract_bundle(args.inputs, protection=args.protection, follow_xrefs=args.follow_xrefs, mode=args.mode, glossary=pack, project_package_path=project,
                            fast=getattr(args, "fast", False), **filters(args))
    fmt = args.format or Path(args.output).suffix.lower().lstrip(".") or "json"
    if args.output or fmt != "json":
        path = Path(args.output or f"translations.{fmt}")
        if fmt == "json":
            atomic_write_json(path, bundle)
        elif fmt in {"csv", "xlsx"}:
            rows = bundle["items"]
            data = export_table_xlsx(rows) if fmt == "xlsx" else export_table_csv(rows).encode("utf8")
            atomic_write_bytes(path, data)
        else:
            raise ValueError("Expected json, csv or xlsx")
        bundle["path"] = str(path)
    return bundle


def one(args, path, relative):
    from backend.app_meta import resolve_output_dir
    from backend.drawings import apply_translation_map
    from backend.verify import verify_drawing
    if args.command == "verify":
        return verify_drawing(path, source_lang=args.source_lang, protection=args.protection)
    directory = resolve_output_dir(args.output_dir or settings.load_config()["output_dir"])
    if getattr(args, "preserve_tree", False):
        directory = str(Path(directory) / relative)
    if args.command == "pdf":
        if args.dpi <= 0:
            raise ValueError("DPI must be positive")
        return export_one(path, output_dir=directory, output_name=args.output,
                          appearance=args.appearance, style=args.style, paper=args.paper,
                          png_dpi=args.dpi if args.png else 0)
    options = dict(protection=args.protection, font_override=args.font, mode=args.mode, style=args.style,
                   translate_filename=args.translate_filename, keep_name=getattr(args, "keep_name", False))
    if args.command == "apply":
        name = ""
        if args.output:
            directory, name = _split_output(args.output, directory)
        return apply_translation_map(path, args.map, output_dir=directory, output_name=name, **options)
    token = settings.CLI_OFFLINE.set(settings.is_offline_mode(args.offline))
    try:
        return translate_one(path, output_dir=directory, output_name=args.output, provider=args.provider,
                             glossary=args.glossary, offline=args.offline, **options, **filters(args))
    finally:
        settings.CLI_OFFLINE.reset(token)


def dump(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main(argv=None):
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help(sys.stderr)
        return 2
    if args.command == "mcp":
        if args.print_config:
            dump({"mcpServers": {"tuyi": {"command": "tuyi", "args": ["mcp"]}}})
            return 0
        from backend.mcp_server import stdio
        return stdio(args)
    try:
        from backend.cad import configure_odafc
        from backend.drawings import drawing_inputs
        configure_odafc()
        if args.command == "serve":
            from backend.server import TuyiHTTPServer
            with TuyiHTTPServer((args.host, args.port), offline=args.offline, api_token=args.api_token,
                                glossary_dir=args.glossary_dir, provider=args.provider,
                                max_upload_mb=args.max_upload_mb) as server:
                print(f"Tuyi listening on {args.host}:{server.server_port}", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
            return 0
        if hasattr(args, "protect_regex"):
            from backend.protection import Protection
            args.protection = Protection(not args.no_protect_codes, args.protect_regex, args.protect_file)
        if args.command == "extract" or not hasattr(args, "inputs"):
            with contextlib.redirect_stdout(io.StringIO()):
                result = extract_command(args) if args.command == "extract" else auxiliary(args)
            if not args.json:
                for warning in result.get("xref_warnings", []):
                    print(f"XREF: {warning}", file=sys.stderr)
            if not args.json and "content" in result:
                print(result["content"], end="")
            elif not args.json and "path" in result:
                print(result["path"])
            else:
                dump(result)
            return int(result.get("ok") is False)
        warnings = {}
        if getattr(args, "follow_xrefs", False):
            from backend.drawings import follow_references
            with contextlib.redirect_stdout(io.StringIO()):
                files = list(follow_references(args.inputs, warnings))
        else:
            files = list(drawing_inputs(args.inputs))
        if getattr(args, "output", "") and max(len(files), len(args.inputs)) > 1:
            message = "多个输入时请用 --output-dir，不要用 -o"
            if args.json:
                dump(dict(error=message))
            else:
                print(message, file=sys.stderr)
            return 2
        results = []
        for path, relative in files:
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    result = one(args, path, relative)
            except Exception as exc:
                message = _chinese_error(exc, "图纸不存在" if isinstance(exc, FileNotFoundError) else str(exc))
                result = dict(ok=False, path=path, error=message)
            if path in warnings:
                result["xref_warnings"] = warnings[path]
            results.append(result)
            if not args.json:
                for warning in warnings.get(path, []):
                    print(f"XREF: {warning}", file=sys.stderr)
                if "error" in result:
                    print(f"{result['error']} ({Path(path).name})", file=sys.stderr)
                elif args.command == "translate":
                    _emit_result(result, path)
                elif args.command == "verify":
                    dump(result)
                else:
                    print(result["path"])
                    for key in ("appearance", "paper", "pages"):
                        if key in result:
                            print(f"{key}: {result[key]}")
                    for image in result.get("png", []):
                        print(image)
        failed = any(r.get("ok") is False for r in results)
        if args.json:
            dump(results[0] if len(results) == 1 else dict(ok=not failed, results=results))
        return int(failed)
    except Exception as exc:
        if args.json:
            dump(dict(ok=False, error=str(exc)))
        else:
            print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
