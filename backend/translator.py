"""CAD text translation core."""
import ezdxf
import re
import time
import os
import sys
from datetime import datetime
from pathlib import Path

import deepl
import yaml
from functools import lru_cache

def _print_safe(text: str) -> None:
    try:
        print(text)
        return
    except UnicodeEncodeError:
        pass
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    payload = (str(text) + "\n").encode(encoding, errors="replace")
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(payload)
        buffer.flush()
        return
    sys.stdout.write(payload.decode(encoding, errors="replace"))


from backend.language_assets import LanguageAssets
from backend.storage import atomic_output_path
from backend.text_cleaning import TextCleaner

try:
    import winreg
except ImportError:
    winreg = None


from backend.languages import mode_key, split_mode, language_name
from backend.mtext_runs import map_translatable
from backend.providers.azure import AzureFreeQuotaExceededError, AzureTranslator
from backend.providers.deepl_provider import DeepLProvider
from backend.providers.ollama import OllamaProvider
from backend.providers.openai_compat import OpenAICompatProvider
from backend.styles import rewrite_shx_styles



# ODA can export legacy SHX/GBK text as ``\M+5C6BD`` rather than Unicode.
# The leading nibble identifies the legacy codepage; the following four hex
# digits are the two-byte GBK value (C6BD = "平", C3E6 = "面").
ODA_MBCS_ESCAPE_RE = re.compile(r"\\M\+[0-9A-Fa-f]([0-9A-Fa-f]{4})")


def decode_oda_mbcs_escapes(value: str) -> str:
    """Decode ODA's legacy M+ codepage escapes without touching other CAD codes."""
    def decode_match(match):
        try:
            return bytes.fromhex(match.group(1)).decode("gbk")
        except UnicodeDecodeError:
            return match.group(0)
    return ODA_MBCS_ESCAPE_RE.sub(decode_match, str(value or ""))

@lru_cache(maxsize=32)
def _yaml_file(path, modified):
    return yaml.safe_load(path.read_text("utf-8-sig")) or {}


def load_yaml_data(filename):
    from backend.config import resolve_glossary_dirs
    for directory in resolve_glossary_dirs():
        path = directory / Path(filename).name
        if path.is_file():
            return _yaml_file(path, path.stat().st_mtime_ns)
    return {}


BUILTIN_GLOSSARIES = {
    "zh_to_fr": ("glossaries/translation_context.yaml", "context_zh_to_fr"),
    "fr_to_zh": ("glossaries/translation_context_fr_to_zh.yaml", "context_fr_to_zh"),
    "zh_to_en": ("glossaries/translation_context_zh_to_en.yaml", "context_zh_to_en"),
    "en_to_zh": ("glossaries/translation_context_en_to_zh.yaml", "context_en_to_zh"),
}


def builtin_terms() -> list[dict]:
    """Expose the shipped YAML glossary as a read-only asset list."""
    entries = []
    for mode, (filename, key) in BUILTIN_GLOSSARIES.items():
        if mode == "zh_to_en":
            pairs = merged_zh_to_en_context().items()
        else:
            pairs = (load_yaml_data(filename).get(key) or {}).items()
        for index, (source, target) in enumerate(pairs):
            entries.append({"id": f"{mode}:{index}", "scope": "builtin", "mode": mode, "source": source, "target": target, "layer_contains": ""})
    return entries

CJK_GAP_RE = re.compile(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])")


def collapse_cjk_gaps(text: str) -> str:
    """Drop spaces between two CJK characters (title-block letter spacing)."""
    return CJK_GAP_RE.sub("", str(text or ""))


# Standard drawing-frame cells. Plain, unambiguous wording; checked against the
# Huaming locks (no conflicting entry there).
TITLE_BLOCK_ZH_TO_EN = {
    "开关编号": "Tap-changer S/N",
    "开关型号": "Tap-changer type",
    "开关合同号": "Contract No.",
    "变压器编号": "Transformer No.",
    "项目号": "Project No.",
    "版本号": "Revision",
    "图样名称": "Drawing title",
    "图样类别": "Drawing category",
    "图样代号": "Drawing No.",
    "产品类别": "Product category",
    "产品名称或材料标记": "Product name or material mark",
    "旧底图总号": "Old base drawing No.",
    "底图总号": "Base drawing No.",
    "借通用件登记": "Borrowed/common parts register",
    "借用件登记": "Borrowed parts register",
    "所属装配图号": "Assembly drawing No.",
    "图纸张数": "Number of sheets",
    "页码": "Page No.",
    "型号": "Type",
    "代号": "Code",
    "序号": "No.",
    "名称": "Name",
    "数量": "Qty.",
    "材料": "Material",
    "重量": "Weight",
    "重量(kg)": "Weight (kg)",
    "单重": "Unit weight",
    "单件": "Unit",
    "总计": "Total",
    "备注": "Remarks",
    "日期": "Date",
    "签字": "Signature",
    "描图": "Traced",
    "校图": "Checked",
    "校描": "Tracing checked",
    "工艺": "Process",
    "比例": "Scale",
    "外形图": "Outline drawing",
    "接线端子尺寸：": "Terminal dimensions:",
    "分接位置指示": "Tap position indication",
    "分接选择器触头": "Tap selector contacts",
    "上层触头": "Upper contacts",
    "下层触头": "Lower contacts",
    "电流引出环": "Current take-off ring",
    "华明负责连接": "Connected by Huaming",
    "用户负责连接": "Connected by the customer",
    "请勿重压": "Do not apply heavy load",
    "采购方": "Purchaser",
    "第几页": "Page",
    "共几页": "Total pages",
    "借（通）用件登记": "Borrowed/common parts register",
    "表面积": "Surface area",
    "触头数": "Number of contacts",
    "对地": "To earth",
    "相间": "Phase to phase",
    "触头间": "Between contacts",
    "最大最小间": "Max. to min. tap",
    "工频耐压（50Hz,1min）": "Power-frequency withstand voltage (50 Hz, 1 min)",
    "雷电冲击(1.2/50μS)": "Lightning impulse (1.2/50 μs)",
    "档位显示": "Position indication",
    "中性点引出环": "Current take-off ring",
    "钟罩式安装法兰": "Bell-type mounting flange",
    "型无载分接开关": "OCTC",
    "型无励磁分接开关": "OCTC",
}


# Workbook rows, then these. OS locks and the six drawing spellings win.
SWITCH_OVERRIDES_ZH_TO_EN = {
    "均压罩": "terminal screen caps",
    "气体继电器": "Buchholz relay",
    "有载开关保护": "OLTC protective relay",
    "有载开关顶盖": "OLTC head cover",
    "冷压管": "crimp sleeve",
    "组合式": "combined",
    "复合式": "compound",
    "笼式": "cage type",
    "鼓式": "drum type",
    "极性选择器": "change-over selector",
    "有载分接开关": "OLTC",
    "分接选择器": "tap selector",
    "电位电阻": "tie-in resistor",
    "审核": "Reviewed",
    "校对": "Checked",
    "审 核": "Reviewed",
    "校 对": "Checked",
    "设 计": "Design",
    "日 期": "Date",
    "比 例": "Scale",
    "标准化": "Std.",
    "图样标记": "Revision mark",
    "标记": "Mark",
    "处数": "Places",
    "审定": "Approved",
    "分接开关位置数": "Number of tap positions",
    "不同电压数": "Number of voltages",
    "调压级数": "Number of regulating steps",
    "整定位置": "Nominal position",
    "指示位置": "Indicated position",
    "弯油管": "bent oil pipe",
    "注：弯油管加高100mm": "Note: bent oil pipe raised by 100 mm",
    "注：弯油管加高100mm，加放气塞。": "Note: bent oil pipe raised by 100 mm, with vent plug.",
    "注：所有弯油管和齿轮盒均可360°旋转。": "Note: all bent oil pipes and the gearbox can be rotated by 360°.",
    "放气塞": "vent plug",
    "输出端子": "output terminal",
    "极性选择器位置": "change-over selector position",
    "选择开关触头位置": "selector switch contact position",
    "型有载分接开关": "OLTC",
    "开关重量（kg）": "OLTC weight (kg)",
    "电动机构": "MDU",
    "分接开关驱动装置": "MDU",
    "真空泡": "VI",
    "真空灭弧室": "VI",
    "无载分接开关": "OCTC",
    "无励磁分接开关": "DETC",
    "局部放电": "PD",
    "色谱分析": "DGA",
    "油中溶解气体分析法": "DGA",
    "全波雷电冲击试验": "LI",
    "截波冲击试验": "LIC",
    "切换脉冲试验": "SI",
    "全波雷电冲击试验": "full-wave lightning impulse test (LI)",
    "截波冲击试验": "chopped-wave lightning impulse (LIC)",
    "板式电位电阻": "board-type tie-in resistor",
    "对周围介质的温升": "temperature rise above the surrounding liquid",
    "循环电流": "circulating current",
    "除杂滤芯": "impurity filter core",
    "色谱分析": "DGA (dissolved gas analysis)",
    "屏蔽帽": "screen cap",
    "带电外限": "Max. size of live part",
    "开断电流": "switched current",
    "软连接": "flexible lead",
    "均压环": "grading ring",
    "分接选择器底部与A等电位": "Tap selector bottom and A are equal potential",
    "夹片式触头": "clamping contact",
    "滚动式触头": "rolling contact",
    # Huaming locked terms (huaming-oltc-translate locks.md) the workbook lacked.
    "上海华明电力设备制造有限公司": "Shanghai Huaming Power Equipment Co., Ltd.",
    "有载分接开关保护继电器": "OLTC protective relay",
    "布赫霍尔茨继电器": "Buchholz relay",
    "选择触头双数层": "even-numbered contact layer of the tap selector",
    "选择触头单数层": "odd-numbered contact layer of the tap selector",
    "剪切销": "shear pin",
    "切换开关芯子": "diverter switch insert",
    "过渡电阻": "transition resistor",
    "垂直传动轴": "vertical driving shaft",
    "水平传动轴": "horizontal driving shaft",
    "正反调": "reversing (W)",
    "粗细调": "coarse-fine (G)",
    "星点": "star-point",
    "线端": "line-end",
}


def _clean_pairs(*groups) -> dict:
    merged = {}
    for group in groups:
        for source, target in (group or {}).items():
            key = str(source or "").strip()
            value = str(target or "").strip()
            if key and value:
                merged[key] = value
    return merged


def switch_zh_to_en_context() -> dict:
    """Switch workbook plus the drawing overrides. No architectural terms."""
    switch = load_yaml_data("glossaries/switch_zh_to_en.yaml").get("context_zh_to_en") or {}
    return _clean_pairs(TITLE_BLOCK_ZH_TO_EN, switch, SWITCH_OVERRIDES_ZH_TO_EN)


def transformer_zh_to_en_context() -> dict:
    """Transformer-user drawing terms. No architectural and no switch workbook."""
    data = load_yaml_data("glossaries/transformer_zh_to_en.yaml").get("context_zh_to_en") or {}
    return _clean_pairs(data)


def merged_zh_to_en_context() -> dict:
    return _pack_context("all")


NAMED_GLOSSARIES = {
    "all": "全部内置", "switch": "开关", "transformer": "变压器",
    "electrical": "电气", "mechanical": "机械", "architecture": "建筑", "off": "不用内置",
}


def normalize_builtin_glossary(name: str) -> str:
    aliases = {v: k for k, v in NAMED_GLOSSARIES.items()}
    aliases.update({"arch": "architecture", "全部": "all", "none": "off", "关": "off"})
    result = []
    for part in (str(name or "").strip() or "all").split(","):
        text = part.strip()
        key = aliases.get(text.casefold(), text.casefold())
        if key in NAMED_GLOSSARIES:
            result.append(key)
        elif Path(text).suffix.lower() in {".json", ".yaml", ".yml"} and Path(text).expanduser().is_file():
            result.append(text)
        else:
            raise ValueError(f"没有这个词库：{text}")
    return ",".join(result)


def _custom_pairs(path):
    data = _yaml_file(path, path.stat().st_mtime_ns)
    if isinstance(data, dict):
        for key in ("context_zh_to_en", "terms", "items"):
            if key in data:
                data = data[key]
                break
    if isinstance(data, list):
        return {row["source"]: row["target"] for row in data if row.get("mode", "zh_to_en") == "zh_to_en"}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid glossary: {path}")
    return data


def _pack_context(chosen):
    groups = []
    packs = chosen.split(",")
    from backend.config import resolve_glossary_dirs
    shared = resolve_glossary_dirs()[:-1]
    for key in packs:
        if key == "all":
            groups.append(_pack_context("architecture,electrical,mechanical,transformer"))
            for directory in shared:
                for path in sorted(directory.glob("*")):
                    if path.is_file() and path.suffix.lower() in {".yaml", ".yml", ".json"}:
                        groups.append(_custom_pairs(path))
        elif key in {"architecture", "transformer", "electrical", "mechanical"}:
            stem = "translation_context" if key == "architecture" else key
            groups.append(load_yaml_data(f"glossaries/{stem}_zh_to_en.yaml").get("context_zh_to_en"))
        elif key not in {"switch", "off"}:
            groups.append(_custom_pairs(Path(key).expanduser()))
    if "switch" in packs or "all" in packs:
        groups.append(switch_zh_to_en_context())
    return _clean_pairs(*groups)


def apply_builtin_glossary(translator, name: str = "all") -> str:
    chosen = normalize_builtin_glossary(name)
    context = _pack_context(chosen)
    config = translator.language_configs["zh_to_en"]
    config["context"] = context
    config["glossary"] = {str(key).casefold(): value for key, value in context.items()}
    return chosen

def get_installed_fonts():
    fonts = set()
    if winreg is None:
        return fonts
    try:
        reg_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path) as key:
            for i in range(0, winreg.QueryInfoKey(key)[1]):
                name, _, _ = winreg.EnumValue(key, i)
                fonts.add(name.split(" (")[0].strip())
    except Exception as e:
        print(f"获取字体失败: {e}")
    return fonts
preferred_fonts = [
    "SimSun",        # 宋体，Win默认有
    "Microsoft YaHei",  # 微软雅黑，清晰
    "SimHei",        # 黑体
    "Arial Unicode MS", # 英文+中文兼容
    "Arial",
    "Tahoma",
]

def pick_available_font():
    installed_fonts = get_installed_fonts()
    for font in preferred_fonts:
        if font in installed_fonts:
            return font
    return "Arial"  # 默认 fallback


OUTPUT_PREFIXES = {
    "zh_to_fr": "fr",
    "fr_to_zh": "zh",
    "zh_to_en": "en",
    "en_to_zh": "zh",
}


def output_prefix(mode):
    if mode in OUTPUT_PREFIXES:
        return OUTPUT_PREFIXES[mode]
    from backend.languages import output_prefix as lang_prefix

    try:
        return lang_prefix(mode)
    except ValueError:
        return "out"


def wait_for_translation(resume_event=None, cancel_event=None):
    while resume_event and not resume_event.wait(0.1):
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("翻译已取消")
    if cancel_event and cancel_event.is_set():
        raise InterruptedError("翻译已取消")


def _is_layout_space_block(name: str) -> bool:
    """True for *Model_Space / *Paper_Space* — already extracted as layouts."""
    upper = (name or "").upper()
    return upper == "*MODEL_SPACE" or upper.startswith("*PAPER_SPACE")


class CADChineseTranslator:

    @staticmethod
    def contains_surrogates(text):
        """检测是否包含 Unicode surrogate（代理）字符"""
        return any(0xD800 <= ord(c) <= 0xDFFF for c in text)
    def fully_clean_for_write(self, text):
        try:
            cleaned = self.cleaner.full_clean(text)
            return cleaned.encode("utf-8", "ignore").decode("utf-8")
        except Exception as e:
            return f"[完全清洗失败: {e}]"

    def __init__(self, log_callback=None):
        self.translated_cache = {}
        self._spaced_glossary_index = {}
        self.language_assets = LanguageAssets()
        self.project_package_path = ""
        self.use_glossary = True
        self.default_font = pick_available_font()
        self.log_callback = log_callback
        self._deepl_api_key = ""
        self.deepl_translator = None
        self.translation_provider = "deepl"
        self.azure_translator = None
        self.mt_provider = None
        self.enable_v02_entities = False
        self.cleaner = TextCleaner()
        abbrev_data = load_yaml_data("glossaries/translation_abbreviations.yaml")
        self.abbrev_map_fr_to_zh = abbrev_data.get("abbrev_map", {})

        context_zh_to_fr = load_yaml_data("glossaries/translation_context.yaml").get("context_zh_to_fr", {})
        context_fr_to_zh = load_yaml_data("glossaries/translation_context_fr_to_zh.yaml").get("context_fr_to_zh", {})
        context_zh_to_en = merged_zh_to_en_context()
        context_en_to_zh = load_yaml_data("glossaries/translation_context_en_to_zh.yaml").get("context_en_to_zh", {})
        corrections_fr_to_zh = load_yaml_data("glossaries/translation_corrections.yaml").get("corrections_fr_to_zh", {})

        self.context_zh_to_fr = context_zh_to_fr
        self.context_fr_to_zh = context_fr_to_zh
        self.context_zh_to_en = context_zh_to_en
        self.context_en_to_zh = context_en_to_zh
        self.corrections_fr_to_zh = corrections_fr_to_zh

        self.language_configs = {
            'zh_to_fr': {
                'source': 'zh-cn',
                'target': 'fr',
                'name': '中文→法语',
                'context': self.context_zh_to_fr
            },
            'fr_to_zh': {
                'source': 'fr',
                'target': 'zh-cn',
                'name': '法语→中文',
                'context': self.context_fr_to_zh
            },
            'zh_to_en': {
                'source': 'zh-cn',
                'target': 'en-us',
                'name': '中文→英语',
                'context': self.context_zh_to_en
            },
            'en_to_zh': {
                'source': 'en',
                'target': 'zh-cn',
                'name': '英语→中文',
                'context': self.context_en_to_zh
            }
        }
        for config in self.language_configs.values():
            config['glossary'] = {
                term.casefold(): translation for term, translation in config['context'].items()
            }
    @property
    def deepl_api_key(self):
        return self._deepl_api_key

    @deepl_api_key.setter
    def deepl_api_key(self, value):
        self._deepl_api_key = value
        if value:
            try:
                self.deepl_translator = deepl.Translator(value)
            except Exception:
                self.safe_log(" DeepL 初始化失败")
    def safe_log(self, message, level="INFO"):
        from backend.config import SERVER_REQUEST
        if SERVER_REQUEST.get() and not self.log_callback:
            return
        line = f"[{level}][无日志回调]: {message}"
        if not self.log_callback:
            _print_safe(line)
            return
        try:
            cleaned = self.cleaner.clean_for_log(message)
            self.log_callback(cleaned, level=level)
        except Exception as e:
            _print_safe(f"[日志记录失败] {e}")
            _print_safe(f"原始日志内容: {message!r}")

    def configure_azure(self, key, region=""):
        self.translation_provider = "azure"
        self.azure_translator = AzureTranslator(key, region) if key else None
        self.mt_provider = self.azure_translator

    def configure_deepl(self, key):
        self.translation_provider = "deepl"
        self._deepl_api_key = (key or "").strip()
        self.mt_provider = DeepLProvider(self.deepl_api_key) if self.deepl_api_key else None

    def configure_openai(self, key, base_url="", model=""):
        self.translation_provider = "openai"
        self.mt_provider = OpenAICompatProvider(key, base_url, model)

    def configure_ollama(self, host="", model=""):
        self.translation_provider = "ollama"
        self.mt_provider = OllamaProvider(host, model)

    def configure_engine(
        self,
        provider="deepl",
        *,
        deepl_key="",
        azure_key="",
        azure_region="",
        openai_key="",
        openai_base="",
        openai_model="",
        ollama_host="",
        ollama_model="",
    ):
        from backend.config import environment, validate_provider_offline

        env = environment()
        provider = (provider or "deepl").strip().lower()
        host = ollama_host or env.get("ollama_host", "")
        base = openai_base or env.get("openai_base", "")
        validate_provider_offline(provider, openai_base=base, ollama_host=host)
        self.translation_provider = provider
        self.mt_provider = self.azure_translator = self.deepl_translator = None
        if provider == "azure":
            self.configure_azure(azure_key.strip() or env.get("azure_key", ""),
                                 azure_region or env.get("azure_region", ""))
        elif provider == "openai" and base:
            self.configure_openai(openai_key.strip() or env.get("openai_key", ""), base,
                                  openai_model or env.get("openai_model", ""))
        elif provider == "ollama":
            from backend.providers.ollama import ollama_reachable
            if ollama_reachable(host):
                self.configure_ollama(host, ollama_model or env.get("ollama_model", ""))
        elif provider == "deepl":
            self.configure_deepl(deepl_key.strip() or env.get("deepl_key", ""))

    def configure_language_assets(self, project_package_path=""):
        self.project_package_path = project_package_path or ""

    def glossary_hit(self, text, lang_config_key, layer=""):
        if not self.use_glossary:
            return None
        cleaned = self.cleaner.full_clean(decode_oda_mbcs_escapes(str(text or "")))
        if not cleaned.strip():
            return None
        if not self.ensure_lang_config(lang_config_key):
            return None
        hit = self.language_assets.lookup_term(cleaned, lang_config_key, layer, self.project_package_path)
        hit = hit or self.get_layer_glossary_translation(cleaned, lang_config_key, layer)
        hit = hit or self.get_glossary_translation(cleaned, lang_config_key)
        return hit

    def has_mt(self) -> bool:
        if self.mt_provider is not None:
            return True
        if self.translation_provider == "azure":
            return self.azure_translator is not None
        return self.deepl_translator is not None

    def ensure_lang_config(self, lang_config_key):
        if lang_config_key in self.language_configs:
            return self.language_configs[lang_config_key]
        try:
            source, target = split_mode(lang_config_key)
        except ValueError:
            return None
        canonical = mode_key(source, target)
        if canonical in self.language_configs:
            self.language_configs[lang_config_key] = self.language_configs[canonical]
            return self.language_configs[canonical]
        config = {
            "source": source,
            "target": target,
            "name": f"{language_name(source)}→{language_name(target)}",
            "context": {},
            "glossary": {},
        }
        self.language_configs[lang_config_key] = config
        self.language_configs[canonical] = config
        return config

    def preprocess_abbreviations(self, text, lang_config_key):
        """在翻译前处理常见缩写，例如 W:800mm → 宽度:800mm，W400*H650 → 宽度400×高度650"""
        if not text or not isinstance(text, str):
            return text

        if lang_config_key == 'fr_to_zh':
            # 缩写映射
            abbrev_map = self.abbrev_map_fr_to_zh

            # 处理纯楼层标识 B2 → 负二楼
            if text.strip().upper() in abbrev_map:
                return abbrev_map[text.strip().upper()]

            # 处理类似 W:800mm 格式
            pattern = re.compile(r'\b([WHDL])\s*[:：]\s*(\d+\.?\d*\s*(?:mm|cm|m)?)', re.IGNORECASE)
            text = pattern.sub(lambda m: f"{abbrev_map.get(m.group(1).upper(), m.group(1))}:{m.group(2)}", text)

            # 处理类似 W400*H650 或 H650*W400 格式
            pattern_pair = re.compile(r'\b([WHDL])\s*(\d+)\s*[*×x]\s*([WHDL])\s*(\d+)', re.IGNORECASE)
            def replace_pair(match):
                key1 = match.group(1).upper()
                val1 = match.group(2)
                key2 = match.group(3).upper()
                val2 = match.group(4)
                name1 = abbrev_map.get(key1, key1)
                name2 = abbrev_map.get(key2, key2)
                return f"{name1}{val1}×{name2}{val2}"
            text = pattern_pair.sub(replace_pair, text)
        return text

    def log(self, message):
        """发送日志消息到GUI"""
        if self.log_callback:
            timestamp = datetime.now().strftime("%H:%M:%S")
            self.log_callback(f"[{timestamp}] {message}")

    def get_contextual_translation(self, text, lang_config_key):
        """根据语言配置获取上下文翻译提示"""
        if lang_config_key not in self.language_configs:
            return text
            
        context_dict = self.language_configs[lang_config_key]['context']
        hints = [f"{term}={trans}" for term, trans in context_dict.items() if term in text]
        if hints:
            return f"建筑术语: {'; '.join(hints[:3])}."
        return text

    def get_glossary_translation(self, text, lang_config_key):
        glossary = self.language_configs[lang_config_key]['glossary']
        key = text.strip().casefold()
        hit = glossary.get(key)
        if hit or not CJK_GAP_RE.search(key):
            return hit
        # Title blocks spread characters out ("设     计", "日   期"); the gaps are
        # layout only, so "设 计" and "设计" are the same glossary term.
        index = self._spaced_glossary_index.get(id(glossary))
        if index is None or index[0] is not glossary:
            index = (glossary, {collapse_cjk_gaps(k): v for k, v in glossary.items()})
            self._spaced_glossary_index[id(glossary)] = index
        return index[1].get(collapse_cjk_gaps(key))

    def get_layer_glossary_translation(self, text, lang_config_key, layer):
        text = str(text or "")
        if lang_config_key != 'fr_to_zh' or text.strip().casefold() != 'alimentation':
            return None
        layer = str(layer if layer is not None else "").casefold()
        if any(term in layer for term in ('eau', 'plomb', 'sanit', 'hydrau', 'aep')):
            return '供水'
        if any(term in layer for term in ('elec', 'élec', 'cfo', 'cfa', 'power', 'courant')):
            return '供电'
        return None
    
    def post_process_translation(self, text, original, lang_config_key):
        if '建筑术语:' in text and '原文:' in text:
            text = text.split('原文:')[-1].strip()
        text = re.sub(r'.*术语[：:][^.]*\.\s*', '', text)

        corrections = {}

        if lang_config_key == 'zh_to_fr':
            corrections = {
                'variole': 'plafond',
                'virus du plafond': 'plafond',
                'maladie du plafond': 'plafond',
                'plan de variole': 'plan de plafond',
                'fleur de plafond': 'plafond',
                'toilettes salle de bain': 'salle de bain',
                'cuisine cuisine': 'cuisine',
                'écran de contrôle': 'écran de contrôle',
                'contrôle': 'contrôle',
            }

        elif lang_config_key == 'fr_to_zh':
            corrections = self.corrections_fr_to_zh  # <-- 来自 YAML 文件

        # 替换所有定义的错误词
        for wrong, right in corrections.items():
            text = re.sub(rf'\b{re.escape(wrong)}\b', right, text)

        return self.cleaner.normalize_whitespace(text)
   
    def translate_text(self, text, lang_config_key, layer=''):
        if not text or not lang_config_key:
            return text

        cache_key = (text, lang_config_key, str(layer if layer is not None else "").casefold())

        # Step 1: 预清洗
        cleaned = self.cleaner.full_clean(text)

        if cache_key in self.translated_cache:
            return self.translated_cache[cache_key]

        if not cleaned.strip():
            self.safe_log(f"跳过空文本或无效文本: \"{text}\"")
            return self.cleaner.safe_utf8(text)

        try:
            cleaned.encode('utf-8')
        except UnicodeEncodeError as e:
            self.safe_log(f"跳过包含编码问题的文本: \"{text}\" - 错误: {e}")
            return self.cleaner.safe_utf8(text)

        # Step 2: 判定是否跳过翻译
        non_translatable = re.fullmatch(r'[\d\s.,:;*×x\-_/\\%°(){}\[\]]+', cleaned.strip())
        ascii_only = all(ord(c) < 128 for c in cleaned.strip())
        non_word_ratio = sum(1 for c in cleaned if not c.isalnum()) / (len(cleaned) or 1)

        if non_translatable or (ascii_only and non_word_ratio > 0.6):
            self.safe_log(f"跳过非翻译文本（符号/ASCII）: \"{cleaned}\"")
            self.translated_cache[cache_key] = cleaned
            return self.cleaner.safe_utf8(cleaned)

        # Step 3: 缩写处理 & 中文校验
        cleaned = self.preprocess_abbreviations(cleaned, lang_config_key)
        cleaned = self.cleaner.safe_utf8(cleaned)

        lang_config = self.ensure_lang_config(lang_config_key)
        source_code = (lang_config or {}).get("source", "")
        if str(source_code).lower().startswith("zh") and not re.search(r'[\u4e00-\u9fff]', cleaned):
            self.safe_log(f"跳过非中文内容（疑似编号）: \"{cleaned}\"")
            return self.cleaner.safe_utf8(text)

        if not lang_config:
            self.safe_log(f"无效的翻译配置: {lang_config_key}")
            return self.cleaner.safe_utf8(text)
        glossary_translation = None
        if self.use_glossary:
            glossary_translation = self.language_assets.lookup_term(cleaned, lang_config_key, layer, self.project_package_path)
            glossary_translation = glossary_translation or self.get_layer_glossary_translation(cleaned, lang_config_key, layer)
            glossary_translation = glossary_translation or self.get_glossary_translation(cleaned, lang_config_key)
        if glossary_translation:
            final = self.cleaner.safe_utf8(self.cleaner.full_clean(glossary_translation)).strip()
            self.translated_cache[cache_key] = final
            self.safe_log(f"✔ 术语表命中 ({lang_config['name']}): \"{cleaned}\" → \"{final}\"")
            return final

        memory_translation = None
        if self.use_glossary:
            memory_translation = self.language_assets.lookup_memory(cleaned, lang_config_key, layer)
        if memory_translation:
            final = self.cleaner.safe_utf8(self.cleaner.full_clean(memory_translation)).strip()
            self.translated_cache[cache_key] = final
            self.safe_log(f"✔ 翻译记忆命中 ({lang_config['name']}): \"{cleaned}\" → \"{final}\"")
            return final

        # Step 4: 可读性检查
        printable_chars = sum(1 for char in cleaned if char.isprintable() or '\u4e00' <= char <= '\u9fff')
        if len(cleaned) > 0 and printable_chars / len(cleaned) < 0.5:
            self.safe_log(f"跳过损坏文本(可读字符比例过低): \"{cleaned}\"")
            return self.cleaner.safe_utf8(text)

        if not self.has_mt():
            self.safe_log(f"未译（无引擎）: \"{cleaned}\"")
            return self.cleaner.safe_utf8(text)

        try:
            context = self.get_contextual_translation(cleaned, lang_config_key)
            self.safe_log(f"翻译中 ({lang_config['name']}): {cleaned}")
            if context != cleaned:
                self.safe_log(f"提示术语: {context}")

            # Step 5: provider translation
            if self.mt_provider is not None:
                translated_result = self.mt_provider.translate_text(
                    cleaned, lang_config['source'], lang_config['target']
                )
            elif self.translation_provider == "azure":
                if not self.azure_translator:
                    raise RuntimeError("Azure Translator 未初始化，请配置 API Key")
                translated_result = self.azure_translator.translate_text(
                    cleaned, lang_config['source'], lang_config['target']
                )
            else:
                if not self.deepl_translator:
                    raise RuntimeError("DeepL 未初始化，请配置 API Key")
                deepl_result = self.deepl_translator.translate_text(
                    cleaned,
                    source_lang=lang_config['source'].split('-')[0].upper(),
                    target_lang=(
                        lang_config['target'].upper()
                        if lang_config['target'].startswith('en-')
                        else lang_config['target'].split('-')[0].upper()
                    ),
                )
                translated_result = deepl_result.text

            # Step 6: 翻译结果后处理
            if self.contains_surrogates(translated_result):
                self.safe_log(f"⚠ 翻译结果含代理字符，准备清理: {repr(translated_result)}")
                translated_result = self.cleaner.full_clean(translated_result)

            final = self.post_process_translation(translated_result, cleaned, lang_config_key)
            final = self.cleaner.safe_utf8(final)
            final = self.cleaner.full_clean(final)
            final = self.cleaner.safe_utf8(final).strip()  # ✨ 此处加入 strip

            if self.contains_surrogates(final):
                self.safe_log(f"⚠ 最终翻译仍包含代理字符，将用占位符替换: {repr(final)}")
                final = final.replace('\ufffd', '?')  # 防止乱码
                final = self.cleaner.safe_utf8(final)

            self.translated_cache[cache_key] = final
            self.language_assets.record_memory(cleaned, final, lang_config_key, layer, self.translation_provider)
            self.language_assets.record_usage(self.translation_provider, len(cleaned))
            self.safe_log(f"✔ 翻译完成 ({self.translation_provider}): \"{cleaned}\" → \"{final}\"")
            time.sleep(0.5)
            return final

        except AzureFreeQuotaExceededError as e:
            self.language_assets.record_usage("azure", 0, quota_exceeded=True)
            self.safe_log(str(e), level="error")
            raise
        except Exception as e:
            provider = self.translation_provider or "mt"
            label = "DeepL" if provider == "deepl" else provider
            self.safe_log(f"翻译失败 ({label}): 原文 \"{cleaned}\"")
            raise RuntimeError(f"{label} 翻译失败") from e

    def translate_mtext(self, raw, lang_config_key, layer=""):
        return map_translatable(raw, lambda run: self.translate_text(run, lang_config_key, layer))


    def extract_text_entities(
        self,
        doc,
        lang_config,
        include_blocks=False,
        include_attribs=True,
        include_model=True,
        include_paper=True,
        include_frozen=False,
        include_locked=False,
        include_off=False,
        skip_numbers=True,
        skip_dupes=True,
        skip_nonsource=True,
    ):
        """
        提取文本实体。
        支持从模型空间、布局以及块定义中提取文字。
        不再依赖“块已炸开”的假设。
        """
        items = []
        processed_layouts = set()

        # 1. 提取模型空间
        modelspace = doc.modelspace()
        items.extend(self._extract_from_layout(modelspace, include_blocks))
        processed_layouts.add(modelspace.name)

        # 2. 提取布局 (Paper Space)
        for layout in doc.layouts:
            if layout.name not in processed_layouts:
                items.extend(self._extract_from_layout(layout, include_blocks))
                processed_layouts.add(layout.name)

        # 3. 块定义扫描。ACAD_TABLE 和 DIMENSION 的可见图形分别存放在
        # *T / *D 匿名块中，它们没有普通 INSERT 引用；即使用户选择不扫描
        # 所有块，也必须扫描这两类可见内容，否则表格和标注会整片漏译。
        if include_blocks:
            self.safe_log("📦 正在扫描块定义 (Blocks)...")
            block_count = 0
            for block in doc.blocks:
                # 跳过空块
                if len(list(block)) == 0:
                    continue
                # 跳过已经处理过的特殊布局块
                if block.name in processed_layouts or _is_layout_space_block(block.name):
                    continue
                
                # ⚠️ 重要：不再跳过匿名块 (*Uxxx)，确保所有块都被扫描
                # 如果你确定某些匿名块不需要翻译，可以加回过滤，但默认建议全扫
                try:
                    block_items = self._extract_from_layout(block, include_blocks=True, in_block_def=True)
                    if block_items:
                        self.safe_log(f"  -> 块 '{block.name}' 中发现 {len(block_items)} 个文本对象")
                        items.extend(block_items)
                        block_count += 1
                except Exception as e:
                    self.safe_log(f"  ⚠️ 扫描块 '{block.name}' 失败: {e}", level="warning")
            
            self.safe_log(f"✅ 块扫描完成，共处理 {block_count} 个块。")
        else:
            special_block_count = 0
            for block in doc.blocks:
                block_name = block.name.upper()
                if not block_name.startswith(("*T", "*D")):
                    continue
                try:
                    block_items = self._extract_from_layout(block, include_blocks=False, in_block_def=True)
                    if block_items:
                        self.safe_log(f"  -> 可见匿名块 '{block.name}' 中发现 {len(block_items)} 个文本对象")
                        items.extend(block_items)
                        special_block_count += 1
                except Exception as e:
                    self.safe_log(f"  ⚠️ 扫描匿名块 '{block.name}' 失败: {e}", level="warning")
            if special_block_count:
                self.safe_log(f"✅ 已补扫 {special_block_count} 个表格/标注匿名块。")
            else:
                self.safe_log("ℹ️ 未勾选'包含块'，仅跳过普通块定义。")

        if not include_attribs:
            items = [
                item for item in items
                if str(item.get("type") or "").upper() not in {"ATTRIB", "ATTDEF"}
            ]
        from backend.drawings import item_passes_text_filters, keep_extracted_item

        items = [
            item
            for item in items
            if keep_extracted_item(
                doc,
                item,
                include_model=include_model,
                include_paper=include_paper,
                include_frozen=include_frozen,
                include_locked=include_locked,
                include_off=include_off,
            )
        ]
        seen = set()
        marked = []
        for item in items:
            source = item.get("original_text") or ""
            item["duplicate"] = source in seen
            if source not in seen:
                seen.add(source)
            marked.append(item)
        items = [
            item
            for item in marked
            if not (skip_numbers or skip_dupes or skip_nonsource) or item_passes_text_filters(
                item,
                skip_numbers=skip_numbers,
                skip_dupes=skip_dupes,
                skip_nonsource=skip_nonsource,
                translation_mode=lang_config,
            )
        ]
        self.safe_log(f"📝 总共提取到 {len(items)} 个文本对象。")
        return items

    SUPPORTED_TEXT_TYPES = ['TEXT', 'MTEXT', 'ATTDEF', 'ATTRIB', 'MULTILEADER', 'DIMENSION', 'ACAD_TABLE']

    def _clean_entity_text(self, text):
        """清洗实体中的原始文本"""
        if not text:
            return ""
        return self.cleaner.full_clean(decode_oda_mbcs_escapes(str(text)))

    def _get_multileader_mtext(self, entity):
        if hasattr(entity, 'get_mtext_content'):
            try:
                return entity.get_mtext_content() or ""
            except Exception:
                pass
        context = getattr(entity, 'context', None)
        mtext = getattr(context, 'mtext', None) if context else None
        if mtext is not None:
            return getattr(mtext, 'default_content', '') or ""
        return ""

    def _get_multileader_block_content(self, entity):
        if hasattr(entity, 'get_block_content'):
            try:
                return dict(entity.get_block_content() or {})
            except Exception:
                pass
        return {}

    def _get_acad_table_text_slots(self, entity):
        """Return writable raw-text slots from a modern ``ACAD_TABLE`` entity.

        ODA/DXF stores the rendered table in an anonymous ``*T`` block, but
        retains the authoritative cell values in the ``AcDbTable`` subclass as
        group-code 302 tags.  Changing only the rendered block is not durable:
        AutoCAD can rebuild it from these source values when opening the file.
        """
        try:
            tags = entity.xtags.get_subclass("AcDbTable")
        except (AttributeError, KeyError, TypeError):
            return []
        return [
            (index, tag.value)
            for index, tag in enumerate(tags)
            if getattr(tag, "code", None) == 302 and isinstance(getattr(tag, "value", None), str)
        ]

    def _write_acad_table_text_slot(self, entity, slot, text):
        try:
            tags = entity.xtags.get_subclass("AcDbTable")
            index = int(slot)
            tag = tags[index]
        except (AttributeError, KeyError, TypeError, ValueError, IndexError) as exc:
            raise ValueError(f"无效 ACAD_TABLE 文字槽: {slot}") from exc
        if getattr(tag, "code", None) != 302:
            raise ValueError(f"ACAD_TABLE 文字槽 {slot} 不再指向文本")
        from ezdxf.lldxf.types import DXFTag
        old_text = tag.value
        tags[index] = DXFTag(302, text)
        for neighbor_index, neighbor in enumerate(tags):
            code = getattr(neighbor, "code", None)
            if neighbor_index == index or code not in {1, 303}:
                continue
            if neighbor.value == old_text:
                tags[neighbor_index] = DXFTag(code, text)
        try:
            if hasattr(entity.dxf, "revision"):
                entity.dxf.revision = int(getattr(entity.dxf, "revision", 0) or 0) + 1
        except Exception:
            pass
        self._sync_acad_table_preview_block(entity, old_text, text)

    def _sync_acad_table_preview_block(self, entity, old_text, new_text):
        """Keep the anonymous ``*T`` render block in step with group-code 302.

        AutoCAD may rebuild the table from 302, or keep showing the ``*T``
        preview. Writing both is what survives a regen; ezdxf cannot prove
        AutoCAD's own rebuild.
        """
        if not old_text or old_text == new_text:
            return
        doc = getattr(entity, "doc", None)
        if doc is None:
            return
        block_name = ""
        try:
            getter = getattr(entity, "get_block_name", None)
            if callable(getter):
                block_name = getter() or ""
            if not block_name:
                block_name = entity.dxf.get("geometry", "") or ""
        except Exception:
            return
        if not block_name:
            return
        try:
            block = doc.blocks.get(block_name)
        except Exception:
            return
        if block is None:
            return
        old_clean = self._clean_entity_text(old_text)
        replaced = 0
        for preview in block:
            kind = preview.dxftype()
            if kind == "TEXT":
                current = getattr(preview.dxf, "text", "") or ""
                if current == old_text or self._clean_entity_text(current) == old_clean:
                    preview.dxf.text = new_text
                    replaced += 1
            elif kind == "MTEXT":
                current = getattr(preview.dxf, "text", "") or ""
                try:
                    visible = preview.plain_text(fast=False)
                except Exception:
                    visible = current
                if current == old_text or self._clean_entity_text(visible) == old_clean:
                    self._write_mtext_entity(preview, new_text)
                    replaced += 1
        if replaced:
            self.safe_log(f"  已同步表格预览块 '{block_name}' 中 {replaced} 处文字")

    def _append_text_item(self, items, entity, layout, field, raw_text, raw_source=None):
        if not raw_text or not str(raw_text).strip():
            return
        decoded_text = decode_oda_mbcs_escapes(str(raw_text))
        if not self.is_valid_text_for_translation(decoded_text):
            return
        cleaned = self._clean_entity_text(decoded_text)
        if not cleaned:
            return
        coded = decode_oda_mbcs_escapes(str(raw_source)) if raw_source is not None else decoded_text
        handle = ""
        try:
            handle = str(getattr(entity.dxf, "handle", "") or "")
        except Exception:
            handle = ""
        items.append({
            'entity': entity,
            'field': field,
            'original_text': cleaned,
            'raw_source': str(coded).strip(),
            'layer': str(getattr(entity.dxf, 'layer', 'DEFAULT') or "0"),
            'location': layout.name if hasattr(layout, 'name') else 'Unknown',
            'type': entity.dxftype(),
            'handle': handle,
        })

    def _should_translate_attdef_tag(self, tag, default_text):
        """
        判断是否翻译属性标记(Tag)。
        短编码如 MJ01、P2 不翻译；含中文或长说明性文字则翻译。
        """
        tag = (tag or '').strip()
        text = (default_text or '').strip()
        if not tag:
            return False
        if re.fullmatch(r'[A-Za-z0-9_\-]{1,15}', tag):
            return False
        tag_norm = self._clean_entity_text(tag)
        text_norm = self._clean_entity_text(text)
        if text_norm and tag_norm == text_norm:
            return False
        if re.search(r'[\u4e00-\u9fff]', tag):
            return True
        if not text and len(tag) > 3:
            return True
        return False

    def _sync_attrib_tags(self, doc, old_tag, new_tag):
        """ATTDEF 标记变更后，同步更新图上所有 ATTRIB 实例的标记"""
        if not old_tag or old_tag == new_tag:
            return
        count = 0
        layouts = [doc.modelspace()]
        layout_names = {doc.modelspace().name}
        for layout in doc.layouts:
            if layout.name not in layout_names:
                layouts.append(layout)
                layout_names.add(layout.name)
        for layout in layouts:
            for insert in layout.query('INSERT'):
                for attrib in getattr(insert, 'attribs', []) or []:
                    if getattr(attrib.dxf, 'tag', '') == old_tag:
                        attrib.dxf.tag = new_tag[:255]
                        count += 1
        if count:
            self.safe_log(f"  已同步 {count} 个 ATTRIB 标记: {old_tag!r} → {new_tag!r}")

    def collect_entity_text_items(self, entity, layout):
        """收集实体上所有可翻译字段（含 ATTDEF 提示、多重引线）"""
        items = []
        dxftype = entity.dxftype()

        if dxftype in ('TEXT', 'ATTRIB'):
            text_val = ""
            if hasattr(entity.dxf, 'text'):
                text_val = entity.dxf.text or ''
            elif hasattr(entity, 'text'):
                text_val = entity.text or ''
            self._append_text_item(items, entity, layout, 'text', text_val)
            if dxftype == 'ATTRIB':
                tag_val = getattr(entity.dxf, 'tag', '') or ''
                if self._should_translate_attdef_tag(tag_val, text_val):
                    self._append_text_item(items, entity, layout, 'tag', tag_val)

        elif dxftype == 'MTEXT':
            coded = getattr(entity.dxf, 'text', '') or ''
            try:
                visible = entity.plain_text(fast=False)
            except Exception:
                visible = coded
            self._append_text_item(items, entity, layout, 'text', visible, raw_source=coded)

        elif dxftype == 'ATTDEF':
            text_val = getattr(entity.dxf, 'text', '') or ''
            prompt_val = getattr(entity.dxf, 'prompt', '') or ''
            tag_val = getattr(entity.dxf, 'tag', '') or ''
            self._append_text_item(items, entity, layout, 'text', text_val)
            self._append_text_item(items, entity, layout, 'prompt', prompt_val)
            if self._should_translate_attdef_tag(tag_val, text_val):
                self._append_text_item(items, entity, layout, 'tag', tag_val)

        elif dxftype == 'MULTILEADER':
            mtext_content = self._get_multileader_mtext(entity)
            if mtext_content.strip():
                self._append_text_item(items, entity, layout, 'mtext', mtext_content)
            else:
                for tag, value in self._get_multileader_block_content(entity).items():
                    self._append_text_item(items, entity, layout, f'block:{tag}', value)

        elif dxftype == 'DIMENSION':
            # A literal dimension override (e.g. a Chinese explanatory note)
            # lives on the DIMENSION entity. ``<>`` is AutoCAD's measurement
            # placeholder and must remain untouched.
            text_val = getattr(entity.dxf, 'text', '') or ''
            if text_val.strip() not in {'', '<>'}:
                self._append_text_item(items, entity, layout, 'text', text_val)

        elif dxftype == 'ACAD_TABLE':
            for slot, text_val in self._get_acad_table_text_slots(entity):
                self._append_text_item(items, entity, layout, f'table:{slot}', text_val)

        return items

    def _entity_key(self, entity, field='text'):
        handle = getattr(entity.dxf, 'handle', None)
        if handle:
            return (handle, field)
        return (id(entity), field)

    def _extract_from_block_layout(self, block_layout, layout, block_name, items, seen, depth=0):
        """直接扫描块定义内的文字（含嵌套块），用于图框/标题栏等块参照"""
        if depth > 15:
            return 0
        found = 0
        for entity in block_layout:
            dxftype = entity.dxftype()
            if dxftype == 'INSERT':
                try:
                    nested_layout = entity.block()
                    nested_name = getattr(entity.dxf, 'name', '?')
                    if nested_layout is not None:
                        found += self._extract_from_block_layout(
                            nested_layout,
                            layout,
                            f"{block_name}>{nested_name}",
                            items,
                            seen,
                            depth + 1,
                        )
                except Exception:
                    pass
                continue
            if dxftype not in self.SUPPORTED_TEXT_TYPES:
                continue
            if not self.enable_v02_entities and dxftype in {"DIMENSION", "ACAD_TABLE"}:
                continue
            for it in self.collect_entity_text_items(entity, layout):
                key = self._entity_key(it['entity'], it['field'])
                if key in seen:
                    continue
                seen.add(key)
                it['location'] = f"{layout.name}|块:{block_name}"
                items.append(it)
                found += 1
        return found

    def _extract_from_insert(self, insert, layout, include_blocks, items, seen):
        """从块引用提取属性文字，以及图框/标题栏等块内可见文字"""
        block_name = getattr(insert.dxf, 'name', '?')

        for attrib in getattr(insert, 'attribs', []) or []:
            for it in self.collect_entity_text_items(attrib, layout):
                key = self._entity_key(it['entity'], it['field'])
                if key in seen:
                    continue
                seen.add(key)
                items.append(it)

        if include_blocks:
            return

        try:
            block_layout = insert.block()
        except Exception as e:
            self.safe_log(f"  ⚠️ 无法打开块 '{block_name}': {e}", level="warning")
            return
        if block_layout is None:
            return

        found = self._extract_from_block_layout(block_layout, layout, block_name, items, seen)
        if found:
            self.safe_log(f"  -> 块参照 '{block_name}' 中发现 {found} 个块内文字")

    def _extract_from_layout(self, layout, include_blocks=False, in_block_def=False):
        """
        从布局提取 TEXT/MTEXT/ATTRIB 等，并扫描 INSERT 块引用（图框/标题栏）。
        未勾选「翻译块内文字」时，仍会通过 INSERT 提取当前图纸可见的块内文字。
        """
        items = []
        seen = set()
        for entity in layout:
            dxftype = entity.dxftype()
            if dxftype == 'INSERT' and not in_block_def:
                self._extract_from_insert(entity, layout, include_blocks, items, seen)
            elif dxftype in self.SUPPORTED_TEXT_TYPES:
                if not self.enable_v02_entities and dxftype in {"DIMENSION", "ACAD_TABLE"}:
                    continue
                for it in self.collect_entity_text_items(entity, layout):
                    key = self._entity_key(it['entity'], it['field'])
                    if key in seen:
                        continue
                    seen.add(key)
                    items.append(it)
        return items

    def is_valid_text_for_translation(self, text):
        """检查文本是否适合翻译（增强编码检查）"""
        if not text or not text.strip():
            return False

        cleaned = self.cleaner.full_clean(decode_oda_mbcs_escapes(text))

        if not cleaned.strip():
            return False

        # 检查是否包含无效字符
        invalid_chars = sum(1 for char in cleaned if not self.cleaner.is_valid_char(char))
        if invalid_chars > 0:
            self.safe_log(f"发现 {invalid_chars} 个无效字符，跳过文本: \"{text[:20]}...\"")
            return False

        # 检查可读性
        printable_chars = sum(1 for char in cleaned if (
            char.isprintable() or 
            char.isspace() or 
            '\u4e00' <= char <= '\u9fff'
        ))
        if len(cleaned) > 0 and printable_chars / len(cleaned) < 0.8:
            return False

        return True

    def _write_mtext_entity(self, entity, cleaned_text):
        text = cleaned_text or ""
        if "\\" in text or "{" in text:
            formatted_text = text
        else:
            formatted_text = self.cleaner.escape_mtext_special_chars(text)
        self.safe_log(f"写入 MTEXT: {repr(formatted_text[:50])}...")
        entity.dxf.text = formatted_text
        if hasattr(entity, 'text'):
            entity.text = formatted_text

    def write_back_translation(self, entity, new_text, field='text'):
        try:
            cleaned_text = self.fully_clean_for_write(new_text)
            dxftype = entity.dxftype()
            field_label = {
                'text': '文本', 'prompt': '属性提示', 'tag': '属性标记', 'mtext': '多重引线',
            }.get(field, field.replace('block:', '块属性:').replace('table:', '表格单元:'))

            if len(cleaned_text) > 0:
                first_char = cleaned_text[0]
                self.safe_log(
                    f"准备写入 [{dxftype}/{field_label}] - 首字符: "
                    f"'{first_char}' (Unicode: U+{ord(first_char):04X})"
                )
            else:
                self.safe_log(f"准备写入 [{dxftype}/{field_label}] - 文本为空!")

            if field == 'text' and dxftype in ("TEXT", "ATTRIB", "ATTDEF", "DIMENSION"):
                entity.dxf.text = cleaned_text

            elif field == 'prompt' and dxftype == "ATTDEF":
                entity.dxf.prompt = cleaned_text

            elif field == 'tag' and dxftype in ("ATTDEF", "ATTRIB"):
                entity.dxf.tag = cleaned_text[:255]

            elif field == 'text' and dxftype == "MTEXT":
                self._write_mtext_entity(entity, cleaned_text)

            elif field == 'mtext' and dxftype == "MULTILEADER":
                payload = new_text if ("\\" in str(new_text or "") or "{" in str(new_text or "")) else cleaned_text
                if hasattr(entity, 'set_mtext_content'):
                    entity.set_mtext_content(payload)
                else:
                    context = getattr(entity, 'context', None)
                    mtext = getattr(context, 'mtext', None) if context else None
                    if mtext is not None:
                        mtext.default_content = payload
                    else:
                        raise Exception("无法写入 MULTILEADER 文字内容")

            elif field.startswith('block:') and dxftype == "MULTILEADER":
                tag = field[6:]
                content = self._get_multileader_block_content(entity)
                content[tag] = cleaned_text
                if hasattr(entity, 'set_block_content'):
                    entity.set_block_content(content)
                else:
                    raise Exception("无法写入 MULTILEADER 块属性")

            elif field.startswith('table:') and dxftype == "ACAD_TABLE":
                self._write_acad_table_text_slot(entity, field[6:], cleaned_text)

            else:
                raise ValueError(f"未知写入目标: {dxftype}/{field}")

        except Exception:
            self.safe_log("写回失败")
            raise

    def translate_cad_file(self, input_file, output_file, lang_config, include_blocks=False, output_format="source", output_version="", resume_event=None, cancel_event=None, style="纯译文", enable_v02=True, include_attribs=True, include_model=True, include_paper=True, include_frozen=False, include_locked=False, include_off=False, skip_numbers=True, skip_dupes=True, skip_nonsource=True):
        from backend.cad import CadConversionSession

        self.enable_v02_entities = bool(enable_v02)
        wait_for_translation(resume_event, cancel_event)
        with CadConversionSession(input_file, self.safe_log, output_format, output_version) as session:
            work_input = session.work_input
            work_output = session.work_output_path() or output_file
            wait_for_translation(resume_event, cancel_event)
            self._translate_cad_file_dxf(
                work_input, work_output, lang_config, include_blocks, input_file, "", resume_event, cancel_event, style=style, include_attribs=include_attribs, include_model=include_model, include_paper=include_paper, include_frozen=include_frozen, include_locked=include_locked, include_off=include_off, skip_numbers=skip_numbers, skip_dupes=skip_dupes, skip_nonsource=skip_nonsource
            )
            if session.meta.is_dwg or output_version or output_format == "dwg":
                wait_for_translation(resume_event, cancel_event)
                session.finalize(work_output, output_file)

    def _translate_cad_file_dxf(
        self, input_file, output_file, lang_config, include_blocks=False, source_label=None, output_version="", resume_event=None, cancel_event=None, style="纯译文", include_attribs=True, include_model=True, include_paper=True, include_frozen=False, include_locked=False, include_off=False, skip_numbers=True, skip_dupes=True, skip_nonsource=True
    ):
        display_name = source_label or input_file
        self.safe_log(f"正在读取: {display_name}")
        self.safe_log(f"当前写入字体: {self.default_font}")
        
        doc = None
        # 自动检测编码读取
        try:
            doc = ezdxf.readfile(input_file) 
            self.safe_log("✅ 成功读取文件 (自动检测编码)")
        except Exception as e:
            self.safe_log("❌ 无法读取DXF文件")
            raise ValueError("无法读取DXF文件") from e

        if doc is None:
            raise ValueError("无法读取DXF文件")

        # ============================================================
        # 🔥 核心逻辑：直接提取 (不再炸开块)
        # ============================================================
        # 注意：这里直接调用修改后的 extract_text_entities，它内部会处理块遍历
        items = self.extract_text_entities(
            doc,
            lang_config,
            include_blocks=include_blocks,
            include_attribs=include_attribs,
            include_model=include_model,
            include_paper=include_paper,
            include_frozen=include_frozen,
            include_locked=include_locked,
            include_off=include_off,
            skip_numbers=skip_numbers,
            skip_dupes=skip_dupes,
            skip_nonsource=skip_nonsource,
        )

        # ============================================================
        # 执行翻译循环
        # ============================================================
        total_items = len(items)
        if total_items == 0:
            self.safe_log("⚠️ 未找到任何可翻译的文本对象。")
        else:
            self.safe_log(f"🚀 开始翻译，共发现 {total_items} 个文本对象...")
            
            from backend.drawings import apply_pdf_style, normalize_pdf_style

            style = normalize_pdf_style(style)
            bilingual = []
            successful_translations = 0
            skipped_invalid = 0

            for i, item in enumerate(items, 1):
                wait_for_translation(resume_event, cancel_event)
                original_text = item['original_text']
                
                if not self.is_valid_text_for_translation(original_text):
                    skipped_invalid += 1
                    item['translated_text'] = original_text
                    continue

                entity = item['entity']
                field = item.get('field', 'text')
                layer = item.get('layer', '')
                raw = item.get('raw_source') or original_text
                kind = entity.dxftype() if hasattr(entity, 'dxftype') else str(item.get('type') or '')
                formatted = kind in {"MTEXT", "MULTILEADER"} and ("\\" in str(raw) or "{" in str(raw))
                if formatted:
                    translated_raw = map_translatable(
                        raw,
                        lambda run, layer=layer: self.translate_text(run, lang_config, layer),
                    )
                    translated = original_text if translated_raw == raw else self.translate_text(original_text, lang_config, layer)
                    item['translated_text'] = translated
                    payload = translated_raw
                    changed = translated_raw != raw
                else:
                    translated = self.translate_text(original_text, lang_config, layer)
                    item['translated_text'] = translated
                    payload = translated
                    changed = translated != original_text

                if changed:
                    bilingual.append({
                        "handle": item.get("handle") or "",
                        "source": original_text,
                        "target": translated,
                        "raw": raw,
                        "target_raw": payload if formatted else translated,
                        "field": field,
                        "type": kind,
                        "location": item.get("location") or "",
                    })
                    if style == "纯译文":
                        try:
                            if kind == "MTEXT" and formatted:
                                self._write_mtext_entity(entity, payload)
                            else:
                                self.write_back_translation(entity, payload, field)
                            if field == 'tag':
                                self._sync_attrib_tags(
                                    doc,
                                    item.get('raw_source', original_text),
                                    translated,
                                )
                            successful_translations += 1
                        except Exception as e:
                            self.safe_log("写回 CAD 实体失败", level="error")
                            raise RuntimeError("写回 CAD 实体失败") from e
                    else:
                        successful_translations += 1
                
                if i % 10 == 0 or i == total_items:
                    self.safe_log(f"   进度: {i}/{total_items} ({i/total_items*100:.1f}%)")

            unmatched = total_items - skipped_invalid - successful_translations
            if unmatched > 0:
                self.safe_log(f"未译 {unmatched} 条（术语表未命中，无引擎）。")
            if style != "纯译文" and bilingual:
                stamped = apply_pdf_style(doc, bilingual, style)
                self.safe_log(f"版式 {style}：已叠 {stamped} 条。")
            self.safe_log(f"翻译统计：成功 {successful_translations}, 跳过 {skipped_invalid}")
            if successful_translations == 0 and unmatched > 0:
                raise RuntimeError("术语表没有命中，请配置翻译引擎或手填译文")

        # ============================================================
        # 保存文件
        # ============================================================
        self.safe_log("💾 正在保存文件...")
        try:
            wait_for_translation(resume_event, cancel_event)
            rewrite_shx_styles(doc, self.safe_log)
            if style == "纯译文":
                from backend.text_layout import fit_translated_labels
                fit_translated_labels(doc, bilingual)
            if output_version and output_file.lower().endswith(".dxf"):
                doc.dxfversion = output_version
            with atomic_output_path(output_file) as temporary_output:
                doc.saveas(temporary_output)
            self.safe_log(f"✅ 文件成功保存: {output_file}")
        except InterruptedError:
            raise
        except Exception:
            self.safe_log("文件保存失败")
            raise ValueError("文件保存失败") from None

        self.safe_log("🎉 全部任务完成！")
