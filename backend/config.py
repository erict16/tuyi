"""Persistent CLI settings and provider policy."""
import ipaddress
import json
import os
import re
import urllib.request
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlsplit

from backend.app_meta import CONFIG_PATH, LEGACY_CONFIG_PATH, migrate_legacy_file, resource_base
from backend.storage import atomic_write_json, quarantine_corrupt_file

SERVER_REQUEST = ContextVar("server_request", default=False)
SERVER_GLOSSARY = ContextVar("server_glossary", default="")
CLI_OFFLINE = ContextVar("cli_offline", default=False)

ENV = {
    "deepl_key": ("DEEPL_API_KEY",),
    "azure_key": ("AZURE_TRANSLATOR_KEY",),
    "azure_region": ("AZURE_TRANSLATOR_REGION",),
    "openai_key": ("TUYI_OPENAI_KEY", "OPENAI_API_KEY"),
    "openai_base": ("TUYI_OPENAI_BASE", "OPENAI_BASE_URL"),
    "openai_model": ("TUYI_OPENAI_MODEL", "OPENAI_MODEL"),
    "ollama_host": ("TUYI_OLLAMA_HOST", "OLLAMA_HOST"),
    "ollama_model": ("TUYI_OLLAMA_MODEL",),
    "provider": ("TUYI_PROVIDER",),
    "offline": ("TUYI_OFFLINE",),
    "glossary_dir": ("TUYI_GLOSSARY_DIR",),
    "oda_exec": ("CAD_ODA_EXEC",),
}
DEFAULTS = dict.fromkeys(ENV, "")
DEFAULTS.update(provider="deepl", output_dir="", project_package_path="")
PROVIDERS = {"off", "azure", "deepl", "ollama", "openai"}


def environment():
    return {key: next(os.environ[n].strip() for n in names if n in os.environ)
            for key, names in ENV.items() if any(n in os.environ for n in names)}


def _saved():
    path = Path(CONFIG_PATH)
    migrate_legacy_file(LEGACY_CONFIG_PATH, path)
    if path.exists():
        try:
            data = json.loads(path.read_text("utf-8-sig"))
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
        quarantine_corrupt_file(path)
    return {}


def load_config():
    saved = _saved()
    config = {k: str(saved.get(k) or v).strip() for k, v in DEFAULTS.items()}
    if config["provider"] not in PROVIDERS:
        config["provider"] = "deepl"
    return {**config, **environment()}


def save_config(config):
    atomic_write_json(CONFIG_PATH, config)


def set_config_value(key, value):
    if key not in DEFAULTS or (key == "provider" and value not in PROVIDERS):
        raise ValueError(f"Invalid setting: {key}")
    save_config({**_saved(), key: value})


def unset_config_value(key):
    if key not in DEFAULTS:
        raise ValueError(f"Unknown setting: {key}")
    data = _saved()
    data.pop(key, None)
    save_config(data)


def masked_config(config=None):
    config = load_config() if config is None else config
    return {k: "********" if k.endswith("_key") and v else v for k, v in config.items()}


def resolve_glossary_dirs():
    custom = SERVER_GLOSSARY.get() or load_config()["glossary_dir"]
    return [Path(p).expanduser() for p in custom.split(os.pathsep) if p] + [resource_base() / "glossaries"]


def is_offline_mode(offline=False):
    return bool(offline) or CLI_OFFLINE.get() or load_config()["offline"].lower() in {"1", "true", "yes", "on"}


def intranet_url(url):
    parsed = urlsplit(url)
    host = (parsed.hostname or "").rstrip(".")
    if parsed.scheme not in {"http", "https"} or not host or parsed.username is not None:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host.endswith((".local", ".internal")) or bool(
            re.fullmatch(r"(?!0x[0-9a-f]+)[a-z0-9-]*[a-z][a-z0-9-]*", host))
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_link_local or any(
        ip in ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_endpoint(request, *, timeout):
    if not is_offline_mode():
        return urllib.request.urlopen(request, timeout=timeout)
    url = request if isinstance(request, str) else request.full_url
    if not intranet_url(url):
        raise ValueError("Offline mode requires an intranet endpoint")
    # Never relay drawing text through a system proxy or follow redirects off-site.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    return opener.open(request, timeout=timeout)


def validate_provider_offline(provider, *, openai_base="", ollama_host="", offline=False):
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider: {provider}")
    if provider == "off" or not is_offline_mode(offline):
        return
    if provider == "ollama" and intranet_url(ollama_host or "http://localhost"):
        return
    if provider == "openai" and intranet_url(openai_base):
        return
    raise ValueError(f"Offline mode blocks {provider}. 离线模式仅允许 --provider off 或内网接口")


def build_engine(config=None, *, provider="", offline=False):
    settings = {**DEFAULTS, **(load_config() if config is None else config), **environment()}
    validate_provider_offline(provider or settings["provider"], offline=offline,
                              openai_base=settings["openai_base"], ollama_host=settings["ollama_host"])
    return {k: v for k, v in settings.items() if k.startswith(("azure_", "deepl_", "ollama_", "openai_"))}

