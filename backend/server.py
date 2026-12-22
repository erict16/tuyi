"""Intranet HTTP adapter. All CAD operations use the same engine as the CLI."""
import hmac
import io
import json
import os
import re
import tempfile
import threading
import zipfile
from email.parser import BytesHeaderParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

from backend import cad, config
from backend.app_meta import APP_VERSION
from backend.languages import split_mode
from backend.portal import HTML

PDF_LOCK = threading.Lock()  # Matplotlib has process-global state.
TYPES = {".zip": "application/zip", ".pdf": "application/pdf", ".csv": "text/csv; charset=utf-8",
         ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


class TooLarge(ValueError):
    pass


def multipart(headers, body):
    boundary = headers.get_boundary()
    if headers.get_content_type() != "multipart/form-data" or not boundary or len(boundary) > 70:
        raise ValueError("Expected multipart/form-data")
    # Parse only headers as MIME. Never decode or normalize binary CAD payloads.
    marker = b"--" + boundary.encode("ascii")
    parts = (b"\r\n" + body).split(b"\r\n" + marker, 259)
    if len(parts) > 258 or not parts[-1].startswith(b"--"):
        raise ValueError("Malformed multipart or too many parts")
    for part in parts[1:-1]:
        head, sep, data = part.partition(b"\r\n\r\n")
        if not sep or len(head) > 8192:
            raise ValueError("Invalid part headers")
        meta = BytesHeaderParser(policy=default).parsebytes(head.strip())
        yield meta.get_param("name", header="content-disposition"), meta.get_filename(), data


def archive(data, remaining):
    z = zipfile.ZipFile(io.BytesIO(data))
    if len(z.filelist) > 2048 or sum(i.file_size for i in z.filelist) > remaining:
        z.close()
        raise TooLarge("Archive exceeds expansion limit")
    return z


def uploads(root, parts, limit):
    options, files, mapping = {}, [], None
    names = set()

    def save(name, data):
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name.replace("\\", "/").split("/")[-1])
        if Path(name).suffix.lower() not in {".dwg", ".dxf"} or len(files) >= 256:
            raise ValueError("Expected up to 256 DWG/DXF files")
        if Path(name).is_reserved() or len(name) > 128 or name.casefold() in names:
            raise ValueError("Reserved, long or duplicate filename")
        names.add(name.casefold())
        path = root / name
        path.write_bytes(data)
        files.append(str(path))

    for key, name, data in parts:
        if name is None:
            if len(data) > 4096:
                raise ValueError("Option too long")
            options[key] = data.decode().strip()
        elif name:
            suffix = Path(name).suffix.lower()
            if key == "map":
                if suffix not in {".json", ".csv", ".xlsx"} or mapping:
                    raise ValueError("Expected one JSON/CSV/XLSX map")
                if suffix == ".xlsx":
                    with archive(data, limit) as book:
                        limit -= sum(i.file_size for i in book.filelist)
                mapping = root / ("map" + suffix)
                mapping.write_bytes(data)
            elif suffix == ".zip":
                with archive(data, limit) as z:
                    for entry in z.filelist:
                        if Path(entry.filename).suffix.lower() in {".dwg", ".dxf"}:
                            limit -= entry.file_size
                            save(entry.filename, z.read(entry))
            else:
                limit -= len(data)
                if limit < 0:
                    raise TooLarge("Expanded upload exceeds limit")
                save(name, data)
    if not files:
        raise ValueError("Upload DWG, DXF or ZIP")
    return options, files, mapping


def packs():
    from backend.translator import NAMED_GLOSSARIES, _custom_pairs, _pack_context
    result = {key: (key, len(_pack_context(key))) for key in NAMED_GLOSSARIES if key != "off"}
    for folder in config.resolve_glossary_dirs()[:-1]:
        for path in sorted(folder.glob("*")):
            if path.is_file() and path.suffix.lower() in {".json", ".yaml", ".yml"}:
                result[path.name] = (str(path.resolve()), len(_custom_pairs(path)))
    return result


def enabled(value):
    return value.lower() in {"1", "true", "on", "yes"}


def process(action, root, options, files, mapping, provider):
    from backend import drawings
    from backend.verify import verify_drawing

    get = options.get
    mode = get("mode", "zh_to_en")
    if not re.fullmatch(r"[\w-]+_to_[\w-]+", mode):
        raise ValueError("Invalid mode")
    source, _ = split_mode(mode)
    style = get("style", "纯译文")
    font = get("font", "auto")
    if style not in {"纯译文", "原译对照", "译原对照"} or not re.fullmatch(r"[\w .-]{1,128}", font):
        raise ValueError("Invalid style or font")

    def pdf(path):
        appearance, paper = get("appearance", "Chrome"), get("paper", "a4")
        if appearance not in {"Chrome", "彩色", "黑白"} or paper not in {"a4", "a4l", "a3", "a3l"}:
            raise ValueError("Invalid appearance or paper")
        dest = Path(path).with_suffix(".pdf")
        with PDF_LOCK:
            drawings.export_pdf(str(path), str(dest), style=style, appearance=appearance, paper=paper)
        return dest

    if action in {"verify", "pdf"}:
        if len(files) != 1:
            raise ValueError("Expected one drawing")
        if action == "verify":
            report = verify_drawing(files[0], source_lang=get("source_lang", source))
            return dict(report, path=Path(files[0]).name)
        return pdf(files[0])

    if action in {"extract", "translate"}:
        choices = packs()
        choices["off"] = ("off", 0)
        keys = [s.strip() for s in get("glossary", "all").split(",")]
        if any(k not in choices for k in keys):
            raise ValueError("Unknown glossary")
        glossary = ",".join(choices[k][0] for k in keys)
    if action == "extract":
        bundle = drawings.extract_bundle(files, mode=mode, glossary=glossary, strict_blocks=True)
        # These directories disappear after the response. Return portable names.
        bundle["files"] = [Path(f).name for f in files]
        for item in bundle["items"]:
            for ref in item["occurrences"]:
                ref["file"] = Path(ref["file"]).name
        for ref in bundle["proxy_warnings"] + bundle["xrefs"]:
            ref["file"] = Path(ref["file"]).name
        fmt = get("format", "json")
        if fmt == "json":
            if enabled(get("bundle", "1")):
                return bundle
            return bundle["items"]
        if fmt not in {"csv", "xlsx"}:
            raise ValueError("Expected json, csv or xlsx")
        path = root / ("terms." + fmt)
        rows = bundle["items"]
        path.write_bytes(drawings.export_table_xlsx(rows) if fmt == "xlsx"
                         else drawings.export_table_csv(rows).encode("utf8"))
        return path

    if action == "apply" and not mapping:
        raise ValueError("Missing map")
    if action == "translate":
        provider = get("provider", provider)
        if provider not in config.PROVIDERS:
            raise ValueError("Unknown provider")
        engine = config.build_engine(provider=provider)
    out = root / "out"
    out.mkdir()
    outputs, reports = [], []
    include_pdf = action == "translate" and enabled(get("with_pdf", "0"))
    for index, path in enumerate(files, 1):
        args = dict(mode=mode, style=style, output_dir=str(out), font_override=font,
                    output_name=f"{index}_{Path(path).stem}")
        if action == "apply":
            result = drawings.apply_translation_map(path, mapping, **args)
        else:
            result = drawings.translate_drawing(path, builtin_glossary=glossary, provider=provider,
                                               engine=engine, strict_blocks=True, **args)
        dest = Path(result["path"] or path)
        outputs.append(dest)
        if include_pdf:
            outputs.append(pdf(dest))
        if action == "translate" and (include_pdf or len(files) > 1):
            report = verify_drawing(dest, source_lang=source)
            report["path"] = dest.name
            reports.append(report)
    if len(outputs) == 1:
        return outputs[0]
    path = root / "drawings.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for file in outputs:
            z.write(file, file.name)
        if reports:
            z.writestr("verify.json", json.dumps(reports, ensure_ascii=False, indent=2))
    return path


class Handler(BaseHTTPRequestHandler):
    timeout = 60

    def reply(self, data, status=200, mime="application/json; charset=utf-8", filename=""):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename))
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        server = self.server
        path = urlsplit(self.path).path
        if path == "/" and self.command == "GET":
            return self.reply(HTML.encode(), mime="text/html; charset=utf-8")
        if path != "/mcp" and not path.startswith("/api/v1/"):
            return self.reply({"error": "Not found"}, 404)
        action = path[8:]
        if self.command == "GET" and action == "health":
            oda = cad.odafc_status()
            return self.reply(dict(ok=True, version=APP_VERSION, offline=server.offline,
                                   oda_available=oda["installed"], oda_path=oda["path"],
                                   glossaries=list(packs()), provider=server.provider,
                                   auth_required=bool(server.token)))
        if server.token and not any(hmac.compare_digest(self.headers.get(k, "").encode(), v.encode())
                                    for k, v in [("Authorization", "Bearer " + server.token),
                                                 ("X-API-Key", server.token)]):
            return self.reply({"error": "Invalid API token"}, 401)
        if self.command == "GET" and action == "glossaries":
            return self.reply([dict(name=k, count=n) for k, (_, n) in packs().items()])
        if path == "/mcp":
            if self.headers.get("Origin"):
                return self.reply({"error": "Browser origins are not allowed"}, 403)
            if self.command != "POST":
                return self.reply({"error": "Use POST"}, 405)
            if not server.token and self.client_address[0] != "127.0.0.1":
                return self.reply({"error": "Remote MCP requires an API token"}, 401)
        elif self.command != "POST" or action not in {"extract", "translate", "apply", "verify", "pdf"}:
            return self.reply({"error": "Not found"}, 404)
        size = int(self.headers.get("Content-Length", "0"))
        if size <= 0 or self.headers.get("Transfer-Encoding"):
            raise ValueError("Expected Content-Length")
        if size > server.limit:
            raise TooLarge("Upload exceeds limit")
        if path == "/mcp":
            from backend.mcp_server import handle
            response = handle(self.rfile.read(size), server.provider)
            return self.reply(response) if response is not None else self.reply(b"", 202)
        with tempfile.TemporaryDirectory(prefix="tuyi_") as tmp:
            root = Path(tmp)
            cad.ODA_CACHE.set(root / "cache")
            args = uploads(root, multipart(self.headers, self.rfile.read(size)), server.limit)
            result = process(action, root, *args, server.provider)
            if isinstance(result, Path):
                return self.reply(result.read_bytes(), mime=TYPES.get(result.suffix, "application/octet-stream"),
                                  filename=result.name)
            self.reply(result)

    def do_GET(self):
        # ThreadingHTTPServer creates a fresh thread per connection.
        config.SERVER_REQUEST.set(True)
        config.CLI_OFFLINE.set(self.server.offline)
        config.SERVER_GLOSSARY.set(self.server.glossary_dir)
        try:
            self.dispatch()
        except TooLarge as exc:
            self.reply({"error": str(exc)}, 413)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except (ValueError, zipfile.BadZipFile, KeyError, TypeError, FileNotFoundError) as exc:
            self.reply({"error": str(exc)}, 400)
        except Exception:
            self.reply({"error": "Drawing processing failed. Check CAD format and ODA installation."}, 500)

    do_POST = do_GET


class TuyiHTTPServer(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, server_address, RequestHandlerClass=Handler, *, offline=False, api_token=None,
                 glossary_dir=None, provider=None, max_upload_mb=100):
        self.offline = config.is_offline_mode(offline)
        self.token = api_token or os.getenv("TUYI_API_TOKEN", "")
        self.provider = provider or os.getenv("TUYI_PROVIDER") or "off"
        config.build_engine(provider=self.provider, offline=self.offline)
        self.glossary_dir = str(glossary_dir or "")
        self.limit = int(max_upload_mb * 1024 * 1024)
        if self.limit <= 0:
            raise ValueError("Upload limit must be positive")
        super().__init__(server_address, RequestHandlerClass)
