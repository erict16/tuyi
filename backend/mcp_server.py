"""Stateless JSON-RPC dispatcher shared by stdio and Streamable HTTP."""
import contextlib
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from backend import cad, cli, config
from backend.app_meta import APP_VERSION, resource_base
from backend.protection import DEFAULT

VERSION = "2025-03-26"
RESOURCES = [
    dict(uri="tuyi://skill", name="Drawing translation workflow", mimeType="text/markdown"),
    dict(uri="tuyi://glossaries", name="Glossary packs", mimeType="application/json"),
]
STRING = dict(type="string", minLength=1)
STRINGS = dict(type="array", items=STRING)
BOOL = dict(type="boolean")
FIELDS = dict(
    inputs=dict(STRINGS, minItems=1, description="DWG/DXF files or directories on the server"),
    output=STRING, output_dir=STRING, mode=dict(STRING, default="zh_to_en"),
    glossary=dict(STRING, description="Comma-separated packs or glossary paths"),
    format=dict(type="string", enum=["json", "csv", "xlsx"]),
    follow_xrefs=BOOL, layers=STRINGS, exclude_layers=STRINGS,
    include_frozen=BOOL, include_locked=BOOL, include_off=BOOL,
    map_path=dict(STRING, description="JSON, CSV or XLSX review file"),
    translations=dict(type="object", anyOf=[
        dict(additionalProperties=dict(type="string")),
        dict(required=["items"], properties=dict(items=dict(type="array", items=dict(
            type="object", required=["source", "target"],
            properties=dict(source=STRING, target=dict(type="string"))))))]),
    style=dict(type="string", enum=["纯译文", "原译对照", "译原对照"]),
    font=STRING, translate_filename=BOOL, preserve_tree=BOOL,
    provider=dict(type="string", enum=sorted(config.PROVIDERS)), offline=BOOL,
    source_lang=dict(STRING, default="zh-Hans"),
    appearance=dict(type="string", enum=["Chrome", "彩色", "黑白"]),
    paper=dict(type="string", enum=["a4", "a4l", "a3", "a3l"]),
    png=BOOL, dpi=dict(type="integer", minimum=1, maximum=1200),
)


def tool(command, description, fields=""):
    schema = dict(type="object", properties={k: FIELDS[k] for k in fields.split()},
                  additionalProperties=False, required=["inputs"] if fields else [])
    if command == "apply":
        schema["oneOf"] = [dict(required=[k]) for k in ("map_path", "translations")]
    return dict(name="tuyi_" + command, description=description, inputSchema=schema)


WRITE = "inputs output output_dir mode style font translate_filename preserve_tree follow_xrefs "
TOOLS = [
    tool("doctor", "Check environment, offline policy and ODA availability."),
    tool("extract", "Extract a deduplicated review bundle across drawings.",
         "inputs mode glossary output format follow_xrefs layers exclude_layers include_frozen include_locked include_off"),
    tool("apply", "Write reviewed translations without a provider. Supply exactly one map.",
         WRITE + "map_path translations"),
    tool("translate", "Translate glossary first, optionally using a provider.", WRITE + "glossary provider offline"),
    tool("verify", "Check residual text, proxies, XREFs and layout collisions.", "inputs source_lang"),
    tool("pdf", "Export PDF proofs and optional per-page PNGs.", "inputs output output_dir appearance paper style png dpi"),
]


def validate(schema, values):
    if not isinstance(values, dict) or set(values) - schema["properties"].keys():
        raise ValueError("Unexpected arguments")
    if not all(k in values for k in schema["required"]):
        raise ValueError("Missing inputs")
    for key, value in values.items():
        field = schema["properties"][key]
        kind = field["type"]
        if type(value) is not dict(string=str, boolean=bool, integer=int, array=list, object=dict)[kind]:
            raise ValueError("Invalid type for " + key)
        if ("enum" in field and value not in field["enum"]
                or kind == "integer" and not field["minimum"] <= value <= field["maximum"]
                or kind == "array" and (len(value) < field.get("minItems", 0)
                                        or any(not isinstance(s, str) or not s.strip() for s in value))
                or kind == "string" and not value.strip()):
            raise ValueError("Invalid " + key)
    if "oneOf" in schema and ("map_path" in values) == ("translations" in values):
        raise ValueError("Pass either map_path or translations")
    if "output" in values and "output_dir" in values:
        raise ValueError("Choose output or output_dir")


def execute(command, values, provider, root):
    from backend.drawings import drawing_inputs, follow_references
    from backend.server import PDF_LOCK

    args = SimpleNamespace(command=command, protection=DEFAULT, mode="zh_to_en", glossary="all",
                           output="", output_dir="", format=None, follow_xrefs=False,
                           layers=[], exclude_layers=[], include_frozen=False, include_locked=False,
                           include_off=False, include_tables=True, include_dims=True,
                           include_attribs=True, include_blocks=True, translate_filename=False,
                           preserve_tree=False, style="纯译文", font="auto", source_lang="zh-Hans",
                           appearance="Chrome", paper="a4", png=False, dpi=180,
                           provider=provider, offline=False)
    vars(args).update(values)
    if command == "doctor":
        return dict(cli.auxiliary(args), provider=provider)
    if command == "extract":
        if args.output and Path(args.output).suffix.lower() not in {".json", ".csv", ".xlsx"}:
            raise ValueError("Expected JSON, CSV or XLSX output")
        return cli.extract_command(args)
    if command == "apply":
        if "translations" in values:
            args.map = root / "inline.json"
            args.map.write_text(json.dumps(args.translations), encoding="utf8")
        else:
            args.map = args.map_path
    warnings = {}
    files = list(follow_references(args.inputs, warnings) if args.follow_xrefs else drawing_inputs(args.inputs))
    if args.output and max(len(files), len(args.inputs)) > 1:
        raise ValueError("Use output_dir for multiple drawings")
    results = []
    for path, relative in files:
        with PDF_LOCK if command == "pdf" else contextlib.nullcontext():
            result = cli.one(args, path, relative)
        if path in warnings:
            result["xref_warnings"] = warnings[path]
        results.append(result)
    return results[0] if len(results) == 1 else dict(results=results, ok=all(r.get("ok", True) for r in results))


def call(params, provider):
    item = next((t for t in TOOLS if t["name"] == params.get("name")), None)
    if not item:
        raise ValueError("Unknown tool")
    values = params.get("arguments", {})
    try:
        validate(item["inputSchema"], values)
        with tempfile.TemporaryDirectory(prefix="tuyi_mcp_") as tmp:
            token = cad.ODA_CACHE.set(Path(tmp) / "cache")
            try:
                result = execute(item["name"][5:], values, provider, Path(tmp))
            finally:
                cad.ODA_CACHE.reset(token)
    except Exception as exc:
        result = dict(ok=False, error=str(exc))
    return dict(content=[dict(type="text", text=json.dumps(result, ensure_ascii=False))],
                structuredContent=result, isError=result.get("ok") is False)


def resource(uri):
    from backend.server import packs
    for item in RESOURCES:
        if item["uri"] == uri:
            if uri == "tuyi://skill":
                text = (resource_base() / "skills/tuyi/SKILL.md").read_text("utf8")
            else:
                text = json.dumps([dict(name=k, count=n) for k, (_, n) in packs().items()], ensure_ascii=False)
            return dict(contents=[dict(uri=uri, mimeType=item["mimeType"], text=text)])
    raise ValueError("Unknown resource")


def error(code, message, request_id=None):
    return dict(jsonrpc="2.0", id=request_id, error=dict(code=code, message=message))


def dispatch(msg, provider="off"):
    if isinstance(msg, list) and msg:
        return [r for m in msg if (r := dispatch(m, provider)) is not None] or None
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return error(-32600, "Invalid request")
    method = msg.get("method")
    rid = msg.get("id")
    if method is None and "id" in msg and ("result" in msg or "error" in msg):
        return None
    if not isinstance(method, str) or type(rid) not in (int, str, type(None)):
        return error(-32600, "Invalid request")
    if "id" not in msg:
        return None
    params = msg.get("params", {})
    if not isinstance(params, dict):
        return error(-32602, "Invalid params", rid)
    try:
        if method == "initialize":
            version = params.get("protocolVersion")
            result = dict(protocolVersion=version if version in ("2024-11-05", VERSION) else VERSION,
                          capabilities=dict(tools={}, resources={}), serverInfo=dict(name="tuyi", version=APP_VERSION))
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = dict(tools=TOOLS)
        elif method == "tools/call":
            result = call(params, provider)
        elif method == "resources/list":
            result = dict(resources=RESOURCES)
        elif method == "resources/read":
            result = resource(params.get("uri"))
        else:
            return error(-32601, "Method not found", rid)
        return dict(jsonrpc="2.0", id=rid, result=result)
    except ValueError as exc:
        return error(-32602, str(exc), rid)
    except Exception:
        return error(-32603, "Internal error", rid)


def handle(data, provider="off"):
    try:
        msg = json.loads(data)
    except (ValueError, RecursionError):
        return error(-32700, "Parse error")
    return dispatch(msg, provider)


def stdio(args):
    output = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        cad.configure_odafc()
        config.CLI_OFFLINE.set(config.is_offline_mode(args.offline))
        config.SERVER_GLOSSARY.set(args.glossary_dir or "")
        for line in sys.stdin.buffer:
            response = handle(line)
            if response is not None:
                print(json.dumps(response, ensure_ascii=False), file=output, flush=True)
    return 0
