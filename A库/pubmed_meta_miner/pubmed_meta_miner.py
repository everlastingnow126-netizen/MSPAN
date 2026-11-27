# -*- coding: utf-8 -*-
"""
PubMed 文献挖掘工具（疾病 × 组织/部位 × 物质 与健康对照差异检索）
================================================================

功能：
  输入 ①疾病 ②组织/部位 ③物质种类，
  程序会在 PubMed 中逐一检索该类物质在“该疾病 vs 健康对照”中
  是否有差异的相关文献，统计文献数量，并输出 Excel 表格。

用法：
  图形界面（推荐）：  py -3 pubmed_meta_miner.py
  命令行示例：
      py -3 pubmed_meta_miner.py --disease "Alzheimer disease" --tissue plasma --category 氨基酸类
      py -3 pubmed_meta_miner.py --disease 抑郁症 --tissue 血清 --category 自定义 --substances "glutamate, GABA"

依赖：pip install requests openpyxl
建议：到 https://www.ncbi.nlm.nih.gov/account/ 申请免费 API Key（无 Key 限 3 次/秒，有 Key 10 次/秒）。
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import sys
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime

try:
    import requests
except ImportError:
    print("缺少 requests 库，请先运行: py -3 -m pip install requests openpyxl")
    raise SystemExit(1)

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
except ImportError:
    print("缺少 openpyxl 库，请先运行: py -3 -m pip install requests openpyxl")
    raise SystemExit(1)

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
TOOL_NAME = "pubmed_meta_miner"
DEFAULT_EMAIL = "user@example.com"

# --------------------------------------------------------------------------
# 检索式构件
# --------------------------------------------------------------------------

# 对照组限定：出现对照（健康对照/正常对照/对照组）的文章
CONTROL_BLOCK = ('(control*[tiab] OR "healthy volunteers"[tiab] OR "healthy subjects"[tiab] '
                 'OR "reference group"[tiab] OR "normal volunteers"[tiab])')

# 差异词限定：文章中提到升高/降低/不同等
DIFF_POS_BLOCK = ('(differ*[tiab] OR increased[tiab] OR decreased[tiab] OR elevated[tiab] '
                  'OR reduced[tiab] OR higher[tiab] OR lower[tiab] OR altered[tiab] '
                  'OR abnormal*[tiab] OR imbalance*[tiab] OR disturbed[tiab] '
                  'OR dysregulat*[tiab] OR "significantly different"[tiab])')

# 明确“无差异”的表述（用于剔除假阳性）
DIFF_NEG_BLOCK = ('("no significant difference"[tiab] OR "no significant differences"[tiab] '
                  'OR "not significantly different"[tiab] OR "did not differ"[tiab] '
                  'OR "were not different"[tiab] OR "was not different"[tiab] '
                  'OR "no significant change"[tiab] OR "no significant changes"[tiab] '
                  'OR "no significant alteration"[tiab] OR "remained unchanged"[tiab] '
                  'OR "remained unaltered"[tiab] OR unaltered[tiab] OR "not altered"[tiab] '
                  'OR "no differences were observed"[tiab] OR "no differences were found"[tiab] '
                  'OR "similar between"[tiab] OR "comparable between"[tiab])')

HUMANS_BLOCK = "humans[MeSH Terms]"
EXCLUDE_REVIEWS_BLOCK = 'NOT (review[pt] OR "systematic review"[pt] OR meta-analysis[pt])'

# 方向判定用的文本模式（投票法，启发式）：动词/分词 + 名词形式
UP_PATTERN = re.compile(r"\b(increas\w+|elevat\w+|higher|up-?regulat\w+|raised|greater|"
                        r"accumulat\w+|augment\w+|risen|rises?|rose)\b", re.I)
DOWN_PATTERN = re.compile(r"\b(decreas\w+|reduc\w+|lower|lowered|lowering|down-?regulat\w+|"
                          r"diminish\w+|deplet\w+|declin\w+|fell|drops?|dropped)\b", re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
CJK = re.compile(r"[\u4e00-\u9fff]")

# --------------------------------------------------------------------------
# 常用中文 → 英文 对照（可在下方自行扩充）
# --------------------------------------------------------------------------

DISEASE_ZH = {
    "阿尔茨海默病": "Alzheimer disease", "阿尔茨海默": "Alzheimer disease", "老年痴呆": "Alzheimer disease",
    "帕金森病": "Parkinson disease", "帕金森": "Parkinson disease",
    "抑郁症": "major depressive disorder", "抑郁": "depressive disorder",
    "焦虑症": "anxiety disorders", "焦虑": "anxiety disorders",
    "精神分裂症": "schizophrenia",
    "2型糖尿病": "type 2 diabetes", "糖尿病": "diabetes mellitus",
    "肥胖": "obesity",
    "脂肪肝": "non-alcoholic fatty liver disease",
    "非酒精性脂肪肝": "non-alcoholic fatty liver disease",
    "高血压": "hypertension",
    "动脉粥样硬化": "atherosclerosis",
    "冠心病": "coronary heart disease",
    "心力衰竭": "heart failure",
    "慢性肾病": "chronic kidney disease",
    "结直肠癌": "colorectal cancer",
    "乳腺癌": "breast cancer",
    "肺癌": "lung cancer",
    "胃癌": "gastric cancer",
    "溃疡性结肠炎": "ulcerative colitis",
    "克罗恩病": "crohn disease",
    "肠易激综合征": "irritable bowel syndrome",
    "痛风": "gout",
    "骨质疏松": "osteoporosis",
    "多囊卵巢综合征": "polycystic ovary syndrome",
    "哮喘": "asthma",
    "类风湿关节炎": "rheumatoid arthritis",
    "系统性红斑狼疮": "systemic lupus erythematosus",
    "自闭症": "autism spectrum disorder",
    "孤独症": "autism spectrum disorder",
    "癫痫": "epilepsy",
    "脑卒中": "stroke",
    "中风": "stroke",
    "多发性硬化": "multiple sclerosis",
    "肝硬化": "liver cirrhosis",
    "酒精性肝病": "alcoholic liver disease",
}

TISSUE_ZH = {
    "血浆": "plasma", "血清": "serum", "全血": "whole blood", "血液": "blood",
    "脑": "brain", "脑组织": "brain", "大脑": "brain",
    "海马": "hippocampus", "前额叶": "prefrontal cortex",
    "脑脊液": "cerebrospinal fluid",
    "肝": "liver", "肝脏": "liver",
    "肠": "intestine", "肠道": "intestine", "结肠": "colon",
    "粪便": "feces", "大便": "feces",
    "尿": "urine", "尿液": "urine",
    "肌肉": "skeletal muscle", "骨骼肌": "skeletal muscle",
    "脂肪组织": "adipose tissue",
    "心": "heart", "心脏": "heart",
    "肾": "kidney", "肾脏": "kidney",
    "脾": "spleen", "脾脏": "spleen",
    "肺": "lung",
    "皮肤": "skin",
    "唾液": "saliva",
    "乳汁": "breast milk",
    "胎盘": "placenta",
}

# --------------------------------------------------------------------------
# 内置物质词典：物质种类 → 具体物质列表
# 每条：S(英文名, 中文名, 同义词...)  可自行增删
# --------------------------------------------------------------------------


def S(en, cn, *syn):
    return {"en": en, "cn": cn, "syn": list(syn)}


SUBSTANCE_CATEGORIES = {
    "氨基酸类": [
        S("glutamate", "谷氨酸", "glutamic acid", "L-glutamate"),
        S("glutamine", "谷氨酰胺"),
        S("GABA", "γ-氨基丁酸", "gamma-aminobutyric acid", "4-aminobutyric acid"),
        S("glycine", "甘氨酸"),
        S("serine", "丝氨酸"),
        S("threonine", "苏氨酸"),
        S("alanine", "丙氨酸"),
        S("aspartate", "天冬氨酸", "aspartic acid"),
        S("asparagine", "天冬酰胺"),
        S("taurine", "牛磺酸"),
        S("tryptophan", "色氨酸"),
        S("kynurenine", "犬尿氨酸"),
        S("kynurenic acid", "犬尿喹啉酸"),
        S("quinolinic acid", "喹啉酸"),
        S("leucine", "亮氨酸"),
        S("isoleucine", "异亮氨酸"),
        S("valine", "缬氨酸"),
        S("methionine", "蛋氨酸", "甲硫氨酸"),
        S("homocysteine", "同型半胱氨酸"),
        S("cysteine", "半胱氨酸"),
        S("arginine", "精氨酸"),
        S("citrulline", "瓜氨酸"),
        S("ornithine", "鸟氨酸"),
        S("lysine", "赖氨酸"),
        S("phenylalanine", "苯丙氨酸"),
        S("tyrosine", "酪氨酸"),
        S("histidine", "组氨酸"),
        S("proline", "脯氨酸"),
    ],
    "神经递质与神经活性物质类": [
        S("dopamine", "多巴胺"),
        S("serotonin", "5-羟色胺", "5-hydroxytryptamine", "5-HT"),
        S("norepinephrine", "去甲肾上腺素", "noradrenaline"),
        S("epinephrine", "肾上腺素", "adrenaline"),
        S("acetylcholine", "乙酰胆碱"),
        S("histamine", "组胺"),
        S("melatonin", "褪黑素"),
        S("substance P", "P物质"),
        S("neuropeptide Y", "神经肽Y", "NPY"),
        S("homovanillic acid", "高香草酸", "HVA"),
    ],
    "脂质类": [
        S("total cholesterol", "总胆固醇", "cholesterol"),
        S("triglycerides", "甘油三酯", "triglyceride", "triacylglycerol"),
        S("LDL cholesterol", "低密度脂蛋白胆固醇", "low-density lipoprotein cholesterol", "LDL-C"),
        S("HDL cholesterol", "高密度脂蛋白胆固醇", "high-density lipoprotein cholesterol", "HDL-C"),
        S("phospholipids", "磷脂", "phospholipid"),
        S("phosphatidylcholine", "磷脂酰胆碱"),
        S("lysophosphatidylcholine", "溶血磷脂酰胆碱"),
        S("sphingomyelin", "鞘磷脂"),
        S("ceramide", "神经酰胺"),
        S("free fatty acids", "游离脂肪酸", "nonesterified fatty acids", "NEFA"),
        S("arachidonic acid", "花生四烯酸"),
        S("docosahexaenoic acid", "DHA"),
        S("eicosapentaenoic acid", "EPA"),
        S("oxidized LDL", "氧化型低密度脂蛋白", "ox-LDL", "oxidized low-density lipoprotein"),
    ],
    "胆汁酸类": [
        S("total bile acids", "总胆汁酸", "bile acids"),
        S("cholic acid", "胆酸"),
        S("chenodeoxycholic acid", "鹅脱氧胆酸"),
        S("deoxycholic acid", "脱氧胆酸"),
        S("lithocholic acid", "石胆酸"),
        S("ursodeoxycholic acid", "熊脱氧胆酸"),
        S("taurocholic acid", "牛磺胆酸"),
        S("glycocholic acid", "甘氨胆酸"),
        S("glycochenodeoxycholic acid", "甘氨鹅脱氧胆酸"),
        S("taurochenodeoxycholic acid", "牛磺鹅脱氧胆酸"),
    ],
    "短链脂肪酸类": [
        S("acetic acid", "乙酸", "acetate"),
        S("propionic acid", "丙酸", "propionate"),
        S("butyric acid", "丁酸", "butyrate"),
        S("isobutyric acid", "异丁酸"),
        S("valeric acid", "戊酸", "valerate"),
        S("isovaleric acid", "异戊酸"),
        S("caproic acid", "己酸", "hexanoic acid"),
    ],
    "能量代谢与小分子代谢物类": [
        S("glucose", "葡萄糖"),
        S("lactate", "乳酸", "lactic acid"),
        S("pyruvate", "丙酮酸", "pyruvic acid"),
        S("succinate", "琥珀酸", "succinic acid"),
        S("citrate", "柠檬酸", "citric acid"),
        S("fumarate", "富马酸", "fumaric acid"),
        S("malate", "苹果酸", "malic acid"),
        S("alpha-ketoglutarate", "α-酮戊二酸", "2-oxoglutarate", "alpha-ketoglutaric acid"),
        S("beta-hydroxybutyrate", "β-羟基丁酸", "3-hydroxybutyric acid"),
        S("acetoacetate", "乙酰乙酸"),
        S("uric acid", "尿酸"),
        S("creatinine", "肌酐"),
        S("urea", "尿素"),
        S("trimethylamine N-oxide", "氧化三甲胺", "TMAO"),
        S("hippuric acid", "马尿酸", "hippurate"),
    ],
    "维生素类": [
        S("retinol", "维生素A", "vitamin A"),
        S("thiamine", "维生素B1", "vitamin B1"),
        S("pyridoxal phosphate", "维生素B6", "vitamin B6", "pyridoxine"),
        S("folate", "叶酸", "folic acid"),
        S("cobalamin", "维生素B12", "vitamin B12"),
        S("ascorbic acid", "维生素C", "vitamin C", "ascorbate"),
        S("25-hydroxyvitamin D", "25-羟维生素D", "25(OH)D", "calcidiol", "vitamin D"),
        S("tocopherol", "维生素E", "vitamin E", "alpha-tocopherol"),
        S("phylloquinone", "维生素K", "vitamin K"),
    ],
    "微量元素与金属类": [
        S("iron", "铁"),
        S("ferritin", "铁蛋白"),
        S("copper", "铜"),
        S("zinc", "锌"),
        S("selenium", "硒"),
        S("manganese", "锰"),
        S("magnesium", "镁"),
        S("calcium", "钙"),
        S("lead", "铅"),
        S("cadmium", "镉"),
        S("mercury", "汞"),
        S("aluminum", "铝"),
    ],
    "激素类": [
        S("cortisol", "皮质醇"),
        S("insulin", "胰岛素"),
        S("testosterone", "睾酮"),
        S("estradiol", "雌二醇"),
        S("progesterone", "孕酮"),
        S("aldosterone", "醛固酮"),
        S("triiodothyronine", "三碘甲状腺原氨酸", "T3"),
        S("thyroxine", "甲状腺素", "T4"),
        S("thyroid stimulating hormone", "促甲状腺激素", "TSH"),
        S("leptin", "瘦素"),
        S("ghrelin", "胃饥饿素"),
        S("glucagon-like peptide 1", "胰高血糖素样肽1", "GLP-1"),
    ],
    "细胞因子与炎症标志物类": [
        S("interleukin-1 beta", "白介素-1β", "IL-1β", "IL-1 beta", "interleukin-1β"),
        S("interleukin-6", "白介素-6", "IL-6"),
        S("interleukin-8", "白介素-8", "IL-8"),
        S("interleukin-10", "白介素-10", "IL-10"),
        S("interleukin-17", "白介素-17", "IL-17"),
        S("interleukin-18", "白介素-18", "IL-18"),
        S("tumor necrosis factor-alpha", "TNF-α", "TNF-alpha", "TNFα", "tumour necrosis factor"),
        S("interferon-gamma", "干扰素-γ", "IFN-γ", "IFN-gamma"),
        S("C-reactive protein", "C反应蛋白", "CRP"),
        S("monocyte chemoattractant protein-1", "MCP-1", "CCL2"),
        S("lipopolysaccharide", "脂多糖", "LPS", "endotoxin"),
        S("cluster of differentiation 14", "CD14"),
    ],
}

# 中文名 → 英文名（用于自定义物质输入）
SUBSTANCE_ZH = {}
for _cat in SUBSTANCE_CATEGORIES.values():
    for _s in _cat:
        SUBSTANCE_ZH.setdefault(_s["cn"], _s["en"])
EN2CN = {}
for _cat in SUBSTANCE_CATEGORIES.values():
    for _s in _cat:
        EN2CN.setdefault(_s["en"].lower(), _s["cn"])


def translate_if_chinese(text, mapping, label):
    """中文输入 → 英文；无法翻译且含中文时抛错。"""
    text = (text or "").strip()
    if not CJK.search(text):
        return text
    if text in mapping:
        return mapping[text]
    # 长键优先（如“非酒精性脂肪肝”先于“脂肪肝”）
    for key in sorted(mapping, key=len, reverse=True):
        if key in text:
            return mapping[key]
    raise SearchInputError(f"{label}“{text}”是中文且不在内置对照表中，请改用英文（如 Alzheimer disease / plasma）。")


def looks_chinese(text):
    return bool(CJK.search(text or ""))


# --------------------------------------------------------------------------
# 异常与数据结构
# --------------------------------------------------------------------------


class SearchInputError(Exception):
    """用户输入不合法。"""


class SearchCancelled(Exception):
    """用户取消。"""


@dataclass
class RunConfig:
    disease: str = ""
    tissue: str = ""
    substances: list = field(default_factory=list)  # [(英文名, 中文名)]
    category_label: str = ""
    humans_only: bool = True
    exclude_reviews: bool = True
    filter_negation: bool = True
    year_from: str = ""
    year_to: str = ""
    api_key: str = ""
    email: str = DEFAULT_EMAIL


@dataclass
class SubstanceResult:
    en: str = ""
    cn: str = ""
    total: int = 0          # 对照研究文献总数
    diff: int = 0           # 提示差异的文献数
    ratio: float = 0.0
    trend: str = ""
    example_pmids: list = field(default_factory=list)
    papers: list = field(default_factory=list)  # 差异文献明细
    status: str = "OK"
    total_query: str = ""
    diff_query: str = ""


# --------------------------------------------------------------------------
# PubMed 客户端（E-utilities）
# --------------------------------------------------------------------------


class PubMedClient:
    def __init__(self, api_key="", email=DEFAULT_EMAIL):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": f"{TOOL_NAME}/1.0 (python-requests)"})
        self.base_params = {"tool": TOOL_NAME, "email": (email or DEFAULT_EMAIL).strip()}
        key = (api_key or os.environ.get("NCBI_API_KEY", "")).strip()
        if key:
            self.base_params["api_key"] = key
        self._min_interval = 0.12 if key else 0.36
        self._last_call = 0.0
        self._mesh_cache = {}

    def _throttle(self):
        wait = self._last_call + self._min_interval - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.time()

    def _request(self, endpoint, params, retries=3):
        params = {**self.base_params, **params}
        last_err = None
        for attempt in range(retries):
            self._throttle()
            try:
                resp = self.session.post(EUTILS_BASE + endpoint, data=params, timeout=45)
                if resp.status_code == 429 or resp.status_code == 503:
                    raise requests.HTTPError(f"HTTP {resp.status_code}")
                resp.raise_for_status()
                return resp
            except requests.RequestException as exc:
                last_err = exc
                time.sleep(1.2 * (attempt + 1))
        raise RuntimeError(f"PubMed 请求失败（已重试 {retries} 次）: {last_err}")

    def esearch(self, term, retmax=0, sort="relevance"):
        params = {"db": "pubmed", "term": term, "retmode": "json",
                  "retmax": retmax, "sort": sort}
        resp = self._request("esearch.fcgi", params)
        data = resp.json().get("esearchresult", {})
        if "error" in data:
            raise RuntimeError(f"PubMed 检索式错误: {data.get('error')}")
        count = int(data.get("count", 0) or 0)
        ids = list(data.get("idlist") or [])
        return count, ids

    def mesh_valid(self, term):
        """检查 "<term>"[MeSH Terms] 是否为 PubMed 可识别的 MeSH 主题词（带缓存）。"""
        key = _clean(term).lower()
        if not key:
            return False
        if key in self._mesh_cache:
            return self._mesh_cache[key]
        ok = False
        try:
            resp = self._request("esearch.fcgi", {"db": "pubmed",
                                                  "term": f'"{_clean(term)}"[MeSH Terms]',
                                                  "retmode": "json", "retmax": 0})
            data = resp.json().get("esearchresult", {})
            notfound = (data.get("warninglist") or {}).get("quotedphrasesnotfound") or []
            ok = int(data.get("count", 0) or 0) > 0 and not notfound
        except Exception:
            ok = False
        self._mesh_cache[key] = ok
        return ok

    def efetch_papers(self, pmids):
        papers = []
        for i in range(0, len(pmids), 100):
            chunk = pmids[i:i + 100]
            resp = self._request("efetch.fcgi", {"db": "pubmed", "id": ",".join(chunk),
                                                 "retmode": "xml", "rettype": "abstract"})
            papers.extend(parse_pubmed_xml(resp.content))
        return papers


def parse_pubmed_xml(content):
    out = []
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return out
    for art in root.iter("PubmedArticle"):
        try:
            pmid = (art.findtext(".//MedlineCitation/PMID") or "").strip()
            article = art.find(".//MedlineCitation/Article")
            if article is None:
                continue
            title_el = article.find("ArticleTitle")
            title = "".join(title_el.itertext()).strip() if title_el is not None else ""
            journal = (article.findtext(".//Journal/ISOAbbreviation")
                       or article.findtext(".//Journal/Title") or "").strip()
            year = (article.findtext(".//Journal/JournalIssue/PubDate/Year") or "").strip()
            if not year:
                medline_date = article.findtext(".//Journal/JournalIssue/PubDate/MedlineDate") or ""
                m = re.search(r"\d{4}", medline_date)
                year = m.group(0) if m else ""
            abstract_parts = article.findall(".//Abstract/AbstractText")
            abstract = " ".join("".join(p.itertext()) for p in abstract_parts).strip()
            out.append({"pmid": pmid, "year": year, "journal": journal,
                        "title": title, "abstract": abstract,
                        "direction": "—", "evidence": ""})
        except Exception:
            continue
    return out


# --------------------------------------------------------------------------
# 检索式构建
# --------------------------------------------------------------------------


def _clean(term):
    return (term or "").strip().replace('"', "")


def build_entity_block(client, term, n_mesh=2):
    """疾病/组织 → ("词"[tiab] OR 变体[tiab] OR 验证通过的"[MeSH Terms]")"""
    term = _clean(term)
    if not term:
        raise SearchInputError("检索词不能为空")
    parts = []
    if "*" in term:
        parts.append(f"{term}[tiab]")
    else:
        parts.append(f'"{term}"[tiab]')
    alt = re.sub("['\u2018\u2019]s?\\b", "", term).strip()  # Alzheimer's → Alzheimer
    if alt and alt.lower() != term.lower():
        parts.append(f'"{alt}"[tiab]')
    # MeSH 主题词：PubMed 会自动把常见同义词映射到规范主题词（如 major depressive
    # disorder → Major Depressive Disorder），逐个候选验证后取第一个有效者
    for cand in dict.fromkeys([term, alt]):
        if cand and client.mesh_valid(cand):
            parts.append(f'"{cand}"[MeSH Terms]')
            break
    return "(" + " OR ".join(parts) + ")"


def build_substance_block(client, en, synonyms):
    en = _clean(en)
    terms = [en] + [t.strip() for t in (synonyms or [])
                    if t.strip() and t.strip().lower() != en.lower()]
    parts = [f'"{_clean(t)}"[tiab]' for t in terms]
    for t in terms:  # 依次验证同义词，取第一个有效的 MeSH 主题词
        if client.mesh_valid(t):
            parts.append(f'"{_clean(t)}"[MeSH Terms]')
            break
    return "(" + " OR ".join(parts) + ")"


def build_queries(disease_block, tissue_block, substance_block, cfg):
    total_q = f"{disease_block} AND {tissue_block} AND {substance_block} AND {CONTROL_BLOCK}"
    if cfg.humans_only:
        total_q += f" AND {HUMANS_BLOCK}"
    if cfg.exclude_reviews:
        total_q += f" {EXCLUDE_REVIEWS_BLOCK}"
    if cfg.year_from or cfg.year_to:
        y1 = _digits(cfg.year_from) or "1800"
        y2 = _digits(cfg.year_to) or "3000"
        total_q += f' AND ("{y1}/01/01"[Date - Publication] : "{y2}/12/31"[Date - Publication])'
    diff_q = f"{total_q} AND {DIFF_POS_BLOCK}"
    if cfg.filter_negation:
        diff_q += f" NOT {DIFF_NEG_BLOCK}"
    return total_q, diff_q


def _digits(s):
    digits = re.sub(r"\D", "", s or "")
    return digits[:4] if digits else ""


# --------------------------------------------------------------------------
# 方向分析（摘要文本投票，启发式）
# --------------------------------------------------------------------------


def _nearest_distance(pattern, text, pos):
    """返回 text 中离 pos 最近的方向词距离，找不到返回 None。"""
    best = None
    for m in pattern.finditer(text):
        d = m.start() - pos
        if best is None or abs(d) < abs(best):
            best = d
    return best


GOVERN_WINDOW = 90  # 方向词管辖窗口：“increased glutamate / depletion of ... butyrate”


def analyze_direction(papers, synonyms):
    """逐句判定方向并投票，返回 (升高篇数, 降低篇数)。

    优先采用“管辖”关系（方向词后 90 字符内出现物质名），否则退回
    “同一句中离物质名最近的方向词”。"""
    terms = sorted({t.strip() for t in synonyms if t and t.strip()},
                   key=len, reverse=True)
    syn_re = None
    if terms:
        pattern = "|".join(re.escape(t) for t in terms)
        syn_re = re.compile(pattern, re.I)
    n_up = n_down = 0
    for p in papers:
        text = (p.get("abstract") or "") + " " + (p.get("title") or "")
        votes_up = votes_down = 0
        evidence = ""
        if syn_re:
            for sent in SENT_SPLIT.split(text):
                if not syn_re.search(sent):
                    continue
                syn_matches = list(syn_re.finditer(sent))
                up_gov = down_gov = 0
                for m in UP_PATTERN.finditer(sent):
                    if any(s.start() >= m.start() and s.start() - m.end() <= GOVERN_WINDOW
                           for s in syn_matches):
                        up_gov += 1
                for m in DOWN_PATTERN.finditer(sent):
                    if any(s.start() >= m.start() and s.start() - m.end() <= GOVERN_WINDOW
                           for s in syn_matches):
                        down_gov += 1
                if up_gov or down_gov:
                    if up_gov > down_gov:
                        votes_up += 1
                        evidence = evidence or sent.strip()
                    elif down_gov > up_gov:
                        votes_down += 1
                        evidence = evidence or sent.strip()
                    continue
                for s in syn_matches:
                    du = _nearest_distance(UP_PATTERN, sent, s.start())
                    dd = _nearest_distance(DOWN_PATTERN, sent, s.start())
                    if du is None and dd is None:
                        continue
                    if dd is None or (du is not None and abs(du) < abs(dd)):
                        votes_up += 1
                        evidence = evidence or sent.strip()
                    elif du is None or abs(dd) < abs(du):
                        votes_down += 1
                        evidence = evidence or sent.strip()
        if votes_up > votes_down:
            p["direction"] = "↑"
            n_up += 1
        elif votes_down > votes_up:
            p["direction"] = "↓"
            n_down += 1
        elif votes_up and votes_down:
            p["direction"] = "↕"
        else:
            p["direction"] = "—"
        p["evidence"] = evidence[:300]
    return n_up, n_down


def trend_label(n_up, n_down, n_diff):
    if n_diff == 0:
        return ""
    if n_up + n_down == 0:
        return f"有差异（{n_diff}篇，摘要未见明确方向）"
    if n_up >= 2 and n_up > n_down * 1.5:
        return f"升高为主 (↑{n_up}/↓{n_down})"
    if n_down >= 2 and n_down > n_up * 1.5:
        return f"降低为主 (↓{n_down}/↑{n_up})"
    if n_up and n_down:
        return f"方向不一致 (↑{n_up}/↓{n_down})"
    if n_up:
        return f"偏升高 (↑{n_up})"
    return f"偏降低 (↓{n_down})"


# --------------------------------------------------------------------------
# 主检索流程
# --------------------------------------------------------------------------

MAX_DIRECTION_PAPERS = 60  # 每个物质最多取多少篇摘要做方向分析


def resolve_substances(category, custom_text):
    category = (category or "").strip()
    if category in SUBSTANCE_CATEGORIES:
        return [(s["en"], s["cn"]) for s in SUBSTANCE_CATEGORIES[category]], category
    tokens = [t.strip() for t in re.split(r"[,，;；\n]+", custom_text or "") if t.strip()]
    if not tokens:
        raise SearchInputError("请选择内置物质种类，或在自定义框中输入至少一个物质。")
    out, seen = [], set()
    for tok in tokens:
        if looks_chinese(tok):
            en = SUBSTANCE_ZH.get(tok)
            if not en:
                raise SearchInputError(f"自定义物质“{tok}”不在内置中英文对照里，请直接输入英文名。")
            cn = tok
        else:
            en = tok
            cn = EN2CN.get(tok.lower(), "")
        if en.lower() not in seen:
            seen.add(en.lower())
            out.append((en, cn))
    return out, "自定义"


def run_search(cfg, log=print, progress=None, cancel_event=None):
    """执行完整检索。返回 (结果列表, 元信息 dict)。"""

    def _cancelled():
        return cancel_event is not None and cancel_event.is_set()

    client = PubMedClient(cfg.api_key, cfg.email)

    disease_en = translate_if_chinese(cfg.disease, DISEASE_ZH, "疾病")
    tissue_en = translate_if_chinese(cfg.tissue, TISSUE_ZH, "组织/部位")

    log(f"疾病：{cfg.disease}" + (f"  →  {disease_en}" if disease_en != cfg.disease else ""))
    log(f"组织/部位：{cfg.tissue}" + (f"  →  {tissue_en}" if tissue_en != cfg.tissue else ""))
    log("正在查询 MeSH 主题词（提高检索准确性）……")
    disease_block = build_entity_block(client, disease_en)
    tissue_block = build_entity_block(client, tissue_en)
    log(f"疾病检索块：{disease_block}")
    log(f"组织检索块：{tissue_block}")

    results = []
    n = len(cfg.substances)
    for i, (en, cn) in enumerate(cfg.substances, 1):
        if _cancelled():
            raise SearchCancelled()
        if progress:
            progress(i - 1, n, f"{i}/{n}  {en}")
        syns = []
        for cat in SUBSTANCE_CATEGORIES.values():
            for s in cat:
                if s["en"].lower() == en.lower():
                    syns = s["syn"]
                    cn = cn or s["cn"]
                    break
        try:
            sub_block = build_substance_block(client, en, syns)
            total_q, diff_q = build_queries(disease_block, tissue_block, sub_block, cfg)
            total, _ = client.esearch(total_q, retmax=0)
            diff, ids = client.esearch(diff_q, retmax=200)
            r = SubstanceResult(en=en, cn=cn, total=total, diff=diff,
                                ratio=(diff / total if total else 0.0),
                                example_pmids=ids[:5],
                                total_query=total_q, diff_query=diff_q)
            if diff > 0:
                papers = client.efetch_papers(ids[:MAX_DIRECTION_PAPERS])
                n_up, n_down = analyze_direction(papers, [en] + syns)
                r.papers = papers
                r.trend = trend_label(n_up, n_down, diff)
            r.status = "OK"
            if diff > 0:
                log(f"【{i}/{n}】{en}（{cn or '—'}）：对照研究 {total} 篇，提示差异 {diff} 篇  {r.trend}")
            else:
                log(f"【{i}/{n}】{en}（{cn or '—'}）：对照研究 {total} 篇，提示差异 0 篇")
        except SearchCancelled:
            raise
        except Exception as exc:
            r = SubstanceResult(en=en, cn=cn, total_query="", diff_query="",
                                status=f"检索失败：{exc}")
            log(f"【{i}/{n}】{en}：检索失败 - {exc}")
        results.append(r)

    if progress:
        progress(n, n, "完成")
    meta = {
        "disease_input": cfg.disease, "disease_en": disease_en,
        "disease_block": disease_block,
        "tissue_input": cfg.tissue, "tissue_en": tissue_en,
        "tissue_block": tissue_block,
        "category": cfg.category_label,
        "humans_only": cfg.humans_only, "exclude_reviews": cfg.exclude_reviews,
        "filter_negation": cfg.filter_negation,
        "year_from": cfg.year_from, "year_to": cfg.year_to,
        "run_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return results, meta


# --------------------------------------------------------------------------
# Excel 输出
# --------------------------------------------------------------------------

HEADER_FILL = PatternFill("solid", fgColor="4472C4")
GREEN_FILL = PatternFill("solid", fgColor="C6EFCE")
RED_FILL = PatternFill("solid", fgColor="FFC7CE")
THIN_TITLE_FONT = Font(bold=True, size=12)


def _style_header(ws, ncols):
    for col in range(1, ncols + 1):
        cell = ws.cell(row=1, column=col)
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"


def _set_widths(ws, widths):
    for idx, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = w


def write_excel(results, meta, path):
    wb = Workbook()
    sorted_results = sorted(results, key=lambda r: (-r.diff if r.status == "OK" else -1,
                                                    -(r.total if r.status == "OK" else 0)))

    # ---- Sheet1 汇总 ----
    ws = wb.active
    ws.title = "汇总"
    headers = ["序号", "物质(英文)", "物质(中文)", "对照研究文献总数",
               "提示差异文献数", "差异占比", "趋势(文献投票)", "差异文献示例PMID", "状态"]
    ws.append(headers)
    for i, r in enumerate(sorted_results, 1):
        ws.append([i, r.en, r.cn, r.total if r.status == "OK" else "",
                   r.diff if r.status == "OK" else "", r.ratio, r.trend,
                   ", ".join(r.example_pmids), r.status])
        row = ws.max_row
        ratio_cell = ws.cell(row=row, column=6)
        ratio_cell.number_format = "0.0%"
        if r.status != "OK":
            for col in range(1, len(headers) + 1):
                ws.cell(row=row, column=col).fill = RED_FILL
        elif r.diff > 0:
            for col in range(1, len(headers) + 1):
                ws.cell(row=row, column=col).fill = GREEN_FILL
    _style_header(ws, len(headers))
    _set_widths(ws, [6, 30, 20, 16, 14, 10, 26, 30, 16])
    ws.auto_filter.ref = ws.dimensions

    n_positive = sum(1 for r in sorted_results if r.status == "OK" and r.diff > 0)
    if n_positive > 0:
        topn = min(15, n_positive)
        chart = BarChart()
        chart.type = "bar"
        chart.title = "提示差异文献数 Top15"
        chart.y_axis.title = "文献数"
        data = Reference(ws, min_col=5, min_row=1, max_row=1 + topn)
        cats = Reference(ws, min_col=2, min_row=2, max_row=1 + topn)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        chart.height = 12
        chart.width = 20
        ws.add_chart(chart, "K2")

    # ---- Sheet2 有差异物质 ----
    ws2 = wb.create_sheet("有差异物质")
    ws2.append(headers)
    idx = 0
    for r in sorted_results:
        if r.status == "OK" and r.diff > 0:
            idx += 1
            ws2.append([idx, r.en, r.cn, r.total, r.diff, r.ratio, r.trend,
                        ", ".join(r.example_pmids), r.status])
            ws2.cell(row=ws2.max_row, column=6).number_format = "0.0%"
    if idx == 0:
        ws2.append(["（本次检索未发现提示与健康对照有差异的物质）"])
    _style_header(ws2, len(headers))
    _set_widths(ws2, [6, 30, 20, 16, 14, 10, 26, 30, 16])
    ws2.auto_filter.ref = ws2.dimensions

    # ---- Sheet3 文献明细 ----
    ws3 = wb.create_sheet("文献明细")
    detail_headers = ["物质(英文)", "物质(中文)", "PMID", "年份", "期刊", "标题", "方向", "摘要支持句(节选)"]
    ws3.append(detail_headers)
    for r in sorted_results:
        for p in r.papers:
            ws3.append([r.en, r.cn, p["pmid"], p["year"], p["journal"], p["title"],
                        p["direction"], p["evidence"]])
    _style_header(ws3, len(detail_headers))
    _set_widths(ws3, [24, 16, 13, 8, 18, 60, 6, 70])
    for row in ws3.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws3.auto_filter.ref = ws3.dimensions

    # ---- Sheet4 检索设置 ----
    ws4 = wb.create_sheet("检索设置")
    ws4.append(["项目", "内容"])
    yes_no = lambda b: "是" if b else "否"
    rows = [
        ("运行时间", meta["run_time"]),
        ("疾病（输入）", meta["disease_input"]),
        ("疾病（检索用英文）", meta["disease_en"]),
        ("疾病检索块", meta["disease_block"]),
        ("组织/部位（输入）", meta["tissue_input"]),
        ("组织/部位（检索用英文）", meta["tissue_en"]),
        ("组织检索块", meta["tissue_block"]),
        ("物质种类", meta["category"]),
        ("仅人类研究", yes_no(meta["humans_only"])),
        ("排除综述/Meta分析", yes_no(meta["exclude_reviews"])),
        ("剔除“明确无差异”表述的文献", yes_no(meta["filter_negation"])),
        ("年份范围", f'{meta["year_from"] or "不限"} ~ {meta["year_to"] or "不限"}'),
        ("对照组限定块", CONTROL_BLOCK),
        ("差异词块", DIFF_POS_BLOCK),
        ("无差异剔除块", DIFF_NEG_BLOCK),
        ("说明", "“对照研究文献总数”= 疾病 ∧ 组织 ∧ 物质 ∧ 对照组限定 的文献数；"
                "“提示差异文献数”= 再叠加差异词并剔除明确无差异表述后的文献数。"
                "“趋势”为对摘要的文本挖掘投票结果（↑升高/↓降低），仅供快速筛查；"
                "正式 meta 分析仍需人工阅读文献、提取效应量后合并。"),
    ]
    for k, v in rows:
        ws4.append([k, v])
    ws4.append([])
    ws4.append(["各物质完整检索式", ""])
    for r in results:
        if r.total_query:
            ws4.append([f"{r.en} - 总数", r.total_query])
            ws4.append([f"{r.en} - 差异", r.diff_query])
    _style_header(ws4, 2)
    _set_widths(ws4, [30, 120])
    for row in ws4.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    wb.save(path)
    return path


# --------------------------------------------------------------------------
# 多结果对比分析：导入多个检索结果 Excel，比较差异/共有物质
# --------------------------------------------------------------------------

SINGLE_FILL = PatternFill("solid", fgColor="FFF2CC")  # 仅单个结果有差异


@dataclass
class ImportedResult:
    path: str = ""
    label: str = ""
    base_label: str = ""
    disease: str = ""
    tissue: str = ""
    substances: dict = field(default_factory=dict)  # en小写 -> 信息dict
    error: str = ""


def parse_direction(trend_text):
    """从趋势文本提取方向：↑ / ↓ / ↕ / ?（有差异未标注）/ ''（无差异）"""
    text = (trend_text or "").strip()
    if not text:
        return ""
    m_up = re.search(r"↑\s*(\d+)", text)
    m_dn = re.search(r"↓\s*(\d+)", text)
    up = int(m_up.group(1)) if m_up else 0
    down = int(m_dn.group(1)) if m_dn else 0
    if up or down:
        if up > down:
            return "↑"
        if down > up:
            return "↓"
        return "↕"
    return "?"


def consensus_direction(dirs):
    """多个结果的方向列表 → 一致性结论"""
    valid = [d for d in dirs if d in ("↑", "↓", "↕", "?")]
    if not valid:
        return ""
    ups, downs = valid.count("↑"), valid.count("↓")
    others = len(valid) - ups - downs
    if ups and not downs:
        return "一致升高 (↑)" if others == 0 else f"升高为主 ({ups}↑，{others}个未明)"
    if downs and not ups:
        return "一致降低 (↓)" if others == 0 else f"降低为主 ({downs}↓，{others}个未明)"
    if ups and downs:
        if ups > downs:
            return f"多数升高 ({ups}↑/{downs}↓)"
        if downs > ups:
            return f"多数降低 ({downs}↓/{ups}↑)"
        return "方向互不一致"
    return "有差异但方向未标注"


def read_result_excel(path):
    """读取本工具输出的检索结果 Excel（"汇总"表 + "检索设置"表）。"""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet_name = "汇总" if "汇总" in wb.sheetnames else wb.worksheets[0].title
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if len(rows) < 2:
            raise ValueError("汇总表为空")
        headers = [str(h).strip() if h is not None else "" for h in rows[0]]

        def col(name):
            return headers.index(name) if name in headers else None

        i_en, i_diff = col("物质(英文)"), col("提示差异文献数")
        if i_en is None or i_diff is None:
            raise ValueError('缺少"物质(英文)"或"提示差异文献数"列，不是本工具输出的结果文件')
        i_cn, i_total = col("物质(中文)"), col("对照研究文献总数")
        i_trend, i_status = col("趋势(文献投票)"), col("状态")

        def g(row, idx):
            if idx is None or idx >= len(row) or row[idx] is None:
                return ""
            return str(row[idx]).strip()

        substances = {}
        for row in rows[1:]:
            en = g(row, i_en)
            if not en:
                continue
            try:
                diff = int(float(g(row, i_diff) or 0))
            except ValueError:
                diff = 0
            try:
                total = int(float(g(row, i_total) or 0))
            except ValueError:
                total = 0
            substances[en.lower()] = {
                "en": en, "cn": g(row, i_cn), "total": total, "diff": diff,
                "trend": g(row, i_trend), "status": g(row, i_status) or "OK",
            }

        disease = tissue = ""
        if "检索设置" in wb.sheetnames:
            for row in wb["检索设置"].iter_rows(min_row=2, values_only=True):
                if not row or len(row) < 2:
                    continue
                k = str(row[0]).strip() if row[0] is not None else ""
                v = str(row[1]).strip() if row[1] is not None else ""
                if k == "疾病（检索用英文）":
                    disease = v
                elif k == "组织/部位（检索用英文）":
                    tissue = v
        base = f"{disease} × {tissue}" if disease and tissue else \
            os.path.splitext(os.path.basename(path))[0]
        return ImportedResult(path=path, label=base, base_label=base,
                              disease=disease, tissue=tissue, substances=substances)
    finally:
        wb.close()


def ensure_unique_labels(results):
    seen = {}
    for r in results:
        r.label = r.base_label
    for r in results:
        n = seen.get(r.label, 0)
        seen[r.label] = n + 1
        if n:
            r.label = f"{r.label} ({n + 1})"


def analyze_results(results):
    """把多个结果按物质合并，统计每个物质在几个结果中有差异、方向是否一致。"""
    all_subs = {}
    for res in results:
        for key, s in res.substances.items():
            entry = all_subs.setdefault(key, {"en": s["en"], "cn": "", "per": {}})
            if s["cn"] and not entry["cn"]:
                entry["cn"] = s["cn"]
            entry["per"][res.label] = s
    for entry in all_subs.values():
        ok_values = [v for v in entry["per"].values() if v["status"] == "OK"]
        entry["n_ok_datasets"] = len(ok_values)
        entry["n_diff_datasets"] = sum(1 for v in ok_values if v["diff"] > 0)
        entry["total_diff"] = sum(v["diff"] for v in ok_values)
        entry["consensus"] = consensus_direction(
            [parse_direction(v["trend"]) for v in ok_values]) if entry["n_diff_datasets"] else ""
    return all_subs


def _per_dataset_text(entry, labels_order):
    parts = []
    for lab in labels_order:
        v = entry["per"].get(lab)
        if not v or v["status"] != "OK":
            continue
        if v["diff"]:
            d = parse_direction(v["trend"])
            dshow = d if d in ("↑", "↓", "↕") else ("?" if v["trend"] else "")
            parts.append(f"{lab}: {v['diff']}篇 {dshow}".strip())
        else:
            parts.append(f"{lab}: 无差异")
    return "；".join(parts)


def build_summary_lines(results, analysis, min_datasets):
    labels_order = [r.label for r in results]
    entries = sorted(analysis.values(),
                     key=lambda e: (-e["n_diff_datasets"], -e["total_diff"], e["en"]))
    shared = [e for e in entries if e["n_diff_datasets"] >= min_datasets]
    single = [e for e in entries if e["n_diff_datasets"] == 1]
    none_ds = [e for e in entries if e["n_diff_datasets"] == 0]
    lines = [f"结果对比分析总结（生成于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}）", ""]
    lines.append(f"一、导入 {len(results)} 个检索结果，合计涉及 {len(analysis)} 种物质：")
    for r in results:
        n_pos = sum(1 for s in r.substances.values() if s["status"] == "OK" and s["diff"] > 0)
        lines.append(f"    · {r.label}（物质 {len(r.substances)} 种，其中提示差异 {n_pos} 种）"
                     f"  [{os.path.basename(r.path)}]")
    lines.append("")
    lines.append(f"二、共有差异物质（在 ≥{min_datasets} 个结果中均提示与健康对照有差异）：{len(shared)} 种")
    for e in shared:
        lines.append(f"    · {e['en']}（{e['cn'] or '—'}）— {e['n_diff_datasets']}/{e['n_ok_datasets']}"
                     f" 个结果有差异；方向：{e['consensus']}；{_per_dataset_text(e, labels_order)}")
    if not shared:
        lines.append("    （无）")
    lines.append("")
    lines.append(f"三、仅单个结果提示差异（结果间不共有）：{len(single)} 种")
    for e in single:
        lab = [l for l, v in e["per"].items() if v["status"] == "OK" and v["diff"] > 0][0]
        v = e["per"][lab]
        d = parse_direction(v["trend"])
        dshow = d if d in ("↑", "↓", "↕") else ("?" if v["trend"] else "")
        lines.append(f"    · {e['en']}（{e['cn'] or '—'}）— 仅在 {lab}：{v['diff']} 篇 {dshow}")
    if not single:
        lines.append("    （无）")
    lines.append("")
    head = "、".join(e["en"] for e in none_ds[:20])
    more = f" 等" if len(none_ds) > 20 else ""
    lines.append(f"四、所有结果中均未提示差异：{len(none_ds)} 种{('：' + head + more) if none_ds else ''}")
    return lines


def write_compare_excel(results, analysis, min_datasets, path):
    labels_order = [r.label for r in results]
    entries = sorted(analysis.values(),
                     key=lambda e: (-e["n_diff_datasets"], -e["total_diff"], e["en"]))
    wb = Workbook()

    # ---- Sheet1 总结 ----
    ws = wb.active
    ws.title = "总结"
    ws.append(["结果对比分析总结"])
    ws.cell(row=1, column=1).font = THIN_TITLE_FONT
    for line in build_summary_lines(results, analysis, min_datasets)[1:]:
        ws.append([line])
    ws.column_dimensions["A"].width = 120
    for row in ws.iter_rows(min_row=2):
        row[0].alignment = Alignment(vertical="top", wrap_text=True)

    # ---- Sheet2 比较矩阵 ----
    ws2 = wb.create_sheet("比较矩阵")
    headers = (["物质(英文)", "物质(中文)"]
               + [f"{lab}·差异文献数" for lab in labels_order]
               + ["有差异数据集数", "方向一致性", "合计差异文献数"])
    ws2.append(headers)
    for e in entries:
        row = [e["en"], e["cn"] or ""]
        row += [e["per"].get(lab, {}).get("diff", "") if
                (e["per"].get(lab, {}) or {}).get("status") == "OK" else "" for lab in labels_order]
        row += [e["n_diff_datasets"], e["consensus"], e["total_diff"]]
        ws2.append(row)
        fill = GREEN_FILL if e["n_diff_datasets"] >= min_datasets else \
            (SINGLE_FILL if e["n_diff_datasets"] == 1 else None)
        if fill:
            for c in range(1, len(headers) + 1):
                ws2.cell(row=ws2.max_row, column=c).fill = fill
    _style_header(ws2, len(headers))
    _set_widths(ws2, [26, 18] + [16] * len(labels_order) + [14, 22, 14])
    ws2.freeze_panes = "C2"
    ws2.auto_filter.ref = ws2.dimensions

    n_with_diff = sum(1 for e in entries if e["n_diff_datasets"] >= 1)
    if n_with_diff and len(results) >= 2:
        topn = min(12, n_with_diff)
        chart = BarChart()
        chart.type = "bar"
        chart.grouping = "stacked"
        chart.overlap = 100
        chart.title = "提示差异文献数（按结果堆叠，Top12）"
        data = Reference(ws2, min_col=3, max_col=2 + len(results), min_row=1, max_row=1 + topn)
        cats = Reference(ws2, min_col=1, min_row=2, max_row=1 + topn)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        chart.height = 12
        chart.width = 20
        ws2.add_chart(chart, f"{get_column_letter(len(headers) + 2)}2")

    # ---- Sheet3 共有差异物质 ----
    ws3 = wb.create_sheet("共有差异物质")
    ws3.append(["物质(英文)", "物质(中文)", "出现有差异的结果数", "参与结果总数",
                "方向一致性", "各结果明细"])
    for e in entries:
        if e["n_diff_datasets"] >= min_datasets:
            ws3.append([e["en"], e["cn"] or "", e["n_diff_datasets"], e["n_ok_datasets"],
                        e["consensus"], _per_dataset_text(e, labels_order)])
    if ws3.max_row == 1:
        ws3.append([f"（没有物质在 ≥{min_datasets} 个结果中同时提示差异，可将阈值调低后重试）"])
    _style_header(ws3, 6)
    _set_widths(ws3, [26, 18, 18, 14, 24, 80])
    ws3.auto_filter.ref = ws3.dimensions

    # ---- Sheet4 单结果差异物质 ----
    ws4 = wb.create_sheet("单结果差异物质")
    ws4.append(["物质(英文)", "物质(中文)", "所在结果", "差异文献数", "方向"])
    for e in entries:
        if e["n_diff_datasets"] == 1:
            lab = [l for l, v in e["per"].items()
                   if v["status"] == "OK" and v["diff"] > 0][0]
            v = e["per"][lab]
            d = parse_direction(v["trend"])
            ws4.append([e["en"], e["cn"] or "", lab, v["diff"],
                        d if d in ("↑", "↓", "↕") else ("?" if v["trend"] else "")])
    if ws4.max_row == 1:
        ws4.append(["（无）"])
    _style_header(ws4, 5)
    _set_widths(ws4, [26, 18, 40, 12, 8])
    ws4.auto_filter.ref = ws4.dimensions

    # ---- Sheet5 数据来源 ----
    ws5 = wb.create_sheet("数据来源")
    ws5.append(["序号", "文件", "疾病", "组织", "结果标签", "物质数", "提示差异物质数"])
    for i, r in enumerate(results, 1):
        n_pos = sum(1 for s in r.substances.values() if s["status"] == "OK" and s["diff"] > 0)
        ws5.append([i, r.path, r.disease, r.tissue, r.label,
                    len(r.substances), n_pos])
    _style_header(ws5, 7)
    _set_widths(ws5, [6, 50, 28, 20, 34, 10, 16])
    ws5.auto_filter.ref = ws5.dimensions

    wb.save(path)
    return path


def print_compare_summary(results, analysis, min_datasets):
    for line in build_summary_lines(results, analysis, min_datasets):
        print(line)


# --------------------------------------------------------------------------
# 设置保存（不保存 API Key / 邮箱）
# --------------------------------------------------------------------------


def settings_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")


def load_settings():
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(d):
    keep = {k: v for k, v in d.items() if k not in ("api_key", "email")}
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# --------------------------------------------------------------------------
# 图形界面（tkinter）
# --------------------------------------------------------------------------


TISSUE_PRESETS = ["血浆 (plasma)", "血清 (serum)", "全血 (blood)", "脑组织 (brain)",
                  "海马 (hippocampus)", "前额叶皮层 (prefrontal cortex)",
                  "脑脊液 (cerebrospinal fluid)", "肝脏 (liver)", "肠道/肠组织 (intestine)",
                  "结肠 (colon)", "粪便 (feces)", "尿液 (urine)", "骨骼肌 (skeletal muscle)",
                  "脂肪组织 (adipose tissue)", "心脏 (heart)", "肾脏 (kidney)",
                  "脾脏 (spleen)", "肺 (lung)", "皮肤 (skin)", "唾液 (saliva)"]


def _extract_preset_english(display):
    m = re.search(r"\(([^()]+)\)\s*$", display or "")
    return m.group(1).strip() if m else (display or "").strip()


def open_compare_dialog(parent):
    """结果对比分析对话框：导入多个检索结果 Excel，比较差异/共有物质。"""
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    win = tk.Toplevel(parent)
    win.title("结果对比分析：比较多个检索结果中有差异与共有的物质")
    win.geometry("860x560")

    ttk.Label(win, text="导入两个及以上本工具输出的检索结果 Excel，"
                        "程序将自动总结各结果中有差异、共有（表现相似）的物质。")\
        .pack(anchor="w", padx=10, pady=(10, 4))

    top = ttk.Frame(win)
    top.pack(fill="x", padx=10)
    results = []

    lb_frame = ttk.Frame(win)
    lb_frame.pack(fill="both", expand=True, padx=10, pady=6)
    scrollbar = ttk.Scrollbar(lb_frame)
    listbox = tk.Listbox(lb_frame, height=13, yscrollcommand=scrollbar.set)
    scrollbar.configure(command=listbox.yview)
    listbox.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    opt = ttk.Frame(win)
    opt.pack(fill="x", padx=10, pady=(0, 8))

    def refresh():
        listbox.delete(0, "end")
        for r in results:
            n_pos = sum(1 for s in r.substances.values() if s["status"] == "OK" and s["diff"] > 0)
            listbox.insert("end", f"{r.label}   [物质 {len(r.substances)} 种 / 提示差异 {n_pos} 种]"
                                  f"   {os.path.basename(r.path)}")
        start_btn.configure(state="normal" if len(results) >= 2 else "disabled")
        info.configure(text=f"已导入 {len(results)} 个结果"
                            + ("" if len(results) >= 2 else "（至少需要 2 个）"))

    def add_files():
        paths = filedialog.askopenfilenames(
            parent=win, title="选择检索结果Excel（可多选）",
            filetypes=[("Excel 文件", "*.xlsx")])
        if not paths:
            return
        errors = []
        for p in paths:
            try:
                results.append(read_result_excel(p))
            except Exception as exc:
                errors.append(f"{os.path.basename(p)}：{exc}")
        ensure_unique_labels(results)
        if errors:
            messagebox.showwarning("部分文件无法读取", "\n".join(errors), parent=win)
        refresh()

    def remove_sel():
        for i in reversed(list(listbox.curselection())):
            if 0 <= i < len(results):
                results.pop(i)
        ensure_unique_labels(results)
        refresh()

    def start():
        if len(results) < 2:
            messagebox.showwarning("提示", "请先导入至少 2 个检索结果文件。", parent=win)
            return
        try:
            min_ds = max(2, int(min_var.get()))
        except (ValueError, tk.TclError):
            min_ds = 2
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        init_dir = desktop if os.path.isdir(desktop) else os.path.expanduser("~")
        path = filedialog.asksaveasfilename(
            parent=win, title="保存对比分析结果", defaultextension=".xlsx",
            initialfile=f"对比分析_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
            initialdir=init_dir, filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        try:
            win.configure(cursor="watch")
            win.update_idletasks()
            analysis = analyze_results(results)
            write_compare_excel(results, analysis, min_ds, path)
        except Exception as exc:
            win.configure(cursor="")
            messagebox.showerror("错误", f"对比分析失败：{exc}", parent=win)
            return
        win.configure(cursor="")
        if messagebox.askyesno("完成", f"对比分析完成：\n{path}\n\n是否立即打开？", parent=win):
            try:
                os.startfile(path)
            except Exception:
                pass

    ttk.Button(top, text="添加结果文件…", command=add_files).pack(side="left")
    ttk.Button(top, text="移除选中", command=remove_sel).pack(side="left", padx=6)

    ttk.Label(opt, text="共有差异判定：出现在 ≥").pack(side="left")
    min_var = tk.IntVar(value=2)
    ttk.Spinbox(opt, from_=2, to=10, textvariable=min_var, width=4).pack(side="left", padx=4)
    ttk.Label(opt, text="个结果中提示有差异").pack(side="left")
    start_btn = ttk.Button(opt, text="开始对比分析", command=start, state="disabled")
    start_btn.pack(side="left", padx=14)
    info = ttk.Label(opt, text="已导入 0 个结果（至少需要 2 个）")
    info.pack(side="left")


def launch_gui(quit_after_ms=None):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    class App:
        def __init__(self, root):
            self.root = root
            root.title("PubMed 文献挖掘工具：疾病 × 组织 × 物质 与健康对照差异检索")
            root.geometry("900x720")
            self.q = queue.Queue()
            self.worker = None
            self.cancel_event = threading.Event()
            self.out_path = None

            pad = {"padx": 8, "pady": 4}
            frm = ttk.Frame(root)
            frm.pack(fill="x", **pad)

            ttk.Label(frm, text="① 疾病：").grid(row=0, column=0, sticky="e")
            self.disease_var = tk.StringVar()
            ttk.Entry(frm, textvariable=self.disease_var, width=42).grid(row=0, column=1, sticky="w")
            ttk.Label(frm, text="（英文或常见中文病名，如 Alzheimer's disease / 抑郁症）")\
                .grid(row=0, column=2, sticky="w")

            ttk.Label(frm, text="② 组织/部位：").grid(row=1, column=0, sticky="e")
            self.tissue_var = tk.StringVar()
            self.tissue_box = ttk.Combobox(frm, textvariable=self.tissue_var,
                                           values=TISSUE_PRESETS, width=39)
            self.tissue_box.grid(row=1, column=1, sticky="w")
            ttk.Label(frm, text="（可下拉选择，也可直接输入英文）").grid(row=1, column=2, sticky="w")

            ttk.Label(frm, text="③ 物质种类：").grid(row=2, column=0, sticky="e")
            self.category_var = tk.StringVar()
            cats = list(SUBSTANCE_CATEGORIES.keys()) + ["自定义…"]
            self.cat_box = ttk.Combobox(frm, textvariable=self.category_var,
                                        values=cats, state="readonly", width=39)
            self.cat_box.current(0)
            self.cat_box.grid(row=2, column=1, sticky="w")
            self.cat_box.bind("<<ComboboxSelected>>", lambda e: self._toggle_custom())

            self.custom_var = tk.StringVar()
            self.custom_entry = ttk.Entry(frm, textvariable=self.custom_var, width=42)
            self.custom_entry.grid(row=3, column=1, sticky="w")
            self.custom_entry.state(["disabled"])
            ttk.Label(frm, text="自定义物质（英文/常用中文名，逗号分隔，如 glutamate, GABA, 谷氨酰胺）")\
                .grid(row=3, column=2, sticky="w")

            opt = ttk.Frame(root)
            opt.pack(fill="x", **pad)
            self.humans_var = tk.BooleanVar(value=True)
            self.reviews_var = tk.BooleanVar(value=True)
            self.neg_var = tk.BooleanVar(value=True)
            ttk.Checkbutton(opt, text="仅人类研究", variable=self.humans_var)\
                .grid(row=0, column=0, sticky="w")
            ttk.Checkbutton(opt, text="排除综述/Meta分析", variable=self.reviews_var)\
                .grid(row=0, column=1, sticky="w")
            ttk.Checkbutton(opt, text="剔除“明确无差异”表述", variable=self.neg_var)\
                .grid(row=0, column=2, sticky="w")
            ttk.Label(opt, text="年份 从").grid(row=0, column=3, sticky="e")
            self.year_from_var = tk.StringVar()
            ttk.Entry(opt, textvariable=self.year_from_var, width=7).grid(row=0, column=4)
            ttk.Label(opt, text="到").grid(row=0, column=5)
            self.year_to_var = tk.StringVar()
            ttk.Entry(opt, textvariable=self.year_to_var, width=7).grid(row=0, column=6)
            ttk.Label(opt, text="（可留空）").grid(row=0, column=7, sticky="w")

            adv = ttk.Frame(root)
            adv.pack(fill="x", **pad)
            ttk.Label(adv, text="NCBI API Key（可选，提高速度）：").grid(row=0, column=0, sticky="e")
            self.key_var = tk.StringVar()
            ttk.Entry(adv, textvariable=self.key_var, width=24, show="*").grid(row=0, column=1, sticky="w")
            ttk.Label(adv, text="Email（可选）：").grid(row=0, column=2, sticky="e")
            self.email_var = tk.StringVar()
            ttk.Entry(adv, textvariable=self.email_var, width=24).grid(row=0, column=3, sticky="w")

            btns = ttk.Frame(root)
            btns.pack(fill="x", **pad)
            self.start_btn = ttk.Button(btns, text="开始检索", command=self.on_start)
            self.start_btn.grid(row=0, column=0, padx=4)
            self.cancel_btn = ttk.Button(btns, text="取消", command=self.on_cancel, state="disabled")
            self.cancel_btn.grid(row=0, column=1, padx=4)
            self.open_btn = ttk.Button(btns, text="打开Excel文件", command=self.on_open, state="disabled")
            self.open_btn.grid(row=0, column=2, padx=4)
            self.progress = ttk.Progressbar(btns, mode="determinate", length=300)
            self.progress.grid(row=0, column=3, padx=8)
            self.progress_label = ttk.Label(btns, text="")
            self.progress_label.grid(row=0, column=4)

            btns2 = ttk.Frame(root)
            btns2.pack(fill="x", padx=8, pady=(0, 2))
            ttk.Button(btns2, text="结果对比分析（导入多个检索结果 Excel，比较差异/共有物质）…",
                       command=lambda: open_compare_dialog(root)).pack(side="left")

            ttk.Label(root, text="运行日志：").pack(anchor="w", padx=8)
            self.log_text = tk.Text(root, height=22, state="disabled", wrap="word",
                                    font=("Consolas", 9))
            self.log_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))

            s = load_settings()
            if s.get("disease"):
                self.disease_var.set(s["disease"])
            if s.get("tissue"):
                self.tissue_var.set(s["tissue"])
            if s.get("category") in cats:
                self.category_var.set(s["category"])
            if s.get("custom"):
                self.custom_var.set(s["custom"])
            if s.get("year_from"):
                self.year_from_var.set(s["year_from"])
            if s.get("year_to"):
                self.year_to_var.set(s["year_to"])
            self._toggle_custom()
            self.root.after(100, self._poll)
            if quit_after_ms:
                self.root.after(quit_after_ms, root.destroy)

        def _toggle_custom(self):
            if self.category_var.get().startswith("自定义"):
                self.custom_entry.state(["!disabled"])
            else:
                self.custom_entry.state(["disabled"])

        def log(self, msg, highlight=False):
            self.log_text.configure(state="normal")
            self.log_text.insert("end", msg + "\n")
            if highlight:
                self.log_text.tag_add("hl", "end-2l", "end-1l")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

        def on_start(self):
            disease = self.disease_var.get().strip()
            tissue_disp = self.tissue_var.get().strip()
            tissue = _extract_preset_english(tissue_disp)
            category = self.category_var.get()
            custom = self.custom_var.get().strip()
            if not disease:
                messagebox.showwarning("提示", "请输入疾病名称。")
                return
            if not tissue:
                messagebox.showwarning("提示", "请输入组织/部位。")
                return
            try:
                substances, cat_label = resolve_substances(category, custom)
            except SearchInputError as exc:
                messagebox.showwarning("提示", str(exc))
                return
            if looks_chinese(tissue) and tissue not in TISSUE_ZH:
                messagebox.showwarning("提示",
                                       f"组织“{tissue}”不在内置中英文对照表里，请改用英文（如 plasma）。\n"
                                       f"常用：{', '.join(list(TISSUE_ZH)[:8])} …")
                return
            cfg = RunConfig(
                disease=disease, tissue=tissue, substances=substances,
                category_label=cat_label,
                humans_only=self.humans_var.get(),
                exclude_reviews=self.reviews_var.get(),
                filter_negation=self.neg_var.get(),
                year_from=self.year_from_var.get().strip(),
                year_to=self.year_to_var.get().strip(),
                api_key=self.key_var.get().strip(),
                email=self.email_var.get().strip(),
            )
            default_name = "PubMed检索_{d}_{t}_{ts}.xlsx".format(
                d=re.sub(r"[^\w]+", "_", disease)[:30].strip("_"),
                t=re.sub(r"[^\w]+", "_", tissue)[:20].strip("_"),
                ts=datetime.now().strftime("%Y%m%d_%H%M%S"))
            desktop = os.path.join(os.path.expanduser("~"), "Desktop")
            init_dir = desktop if os.path.isdir(desktop) else os.path.expanduser("~")
            path = filedialog.asksaveasfilename(
                title="选择Excel保存位置", defaultextension=".xlsx",
                initialfile=default_name, initialdir=init_dir,
                filetypes=[("Excel 文件", "*.xlsx")])
            if not path:
                return
            self.out_path = path
            save_settings({"disease": disease, "tissue": tissue_disp, "category": category,
                           "custom": custom, "year_from": cfg.year_from, "year_to": cfg.year_to})

            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.configure(state="disabled")
            self.start_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal")
            self.open_btn.configure(state="disabled")
            self.progress.configure(maximum=len(substances), value=0)
            self.cancel_event.clear()
            self.worker = threading.Thread(target=self._work, args=(cfg,), daemon=True)
            self.worker.start()

        def _work(self, cfg):
            try:
                results, meta = run_search(
                    cfg,
                    log=lambda m: self.q.put(("log", m)),
                    progress=lambda i, n, label: self.q.put(("progress", i, n, label)),
                    cancel_event=self.cancel_event)
                write_excel(results, meta, self.out_path)
                n_pos = sum(1 for r in results if r.status == "OK" and r.diff > 0)
                self.q.put(("done", self.out_path, len(results), n_pos))
            except SearchCancelled:
                self.q.put(("cancelled",))
            except Exception as exc:
                self.q.put(("error", str(exc)))

        def on_cancel(self):
            self.cancel_event.set()
            self.log("已请求取消，等待当前检索完成……")

        def on_open(self):
            if self.out_path and os.path.exists(self.out_path):
                try:
                    os.startfile(self.out_path)  # Windows
                except AttributeError:
                    import subprocess
                    subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open",
                                      self.out_path])

        def _poll(self):
            try:
                while True:
                    msg = self.q.get_nowait()
                    kind = msg[0]
                    if kind == "log":
                        self.log(msg[1])
                    elif kind == "progress":
                        _, i, n, label = msg
                        self.progress.configure(maximum=n, value=i)
                        self.progress_label.configure(text=label)
                    elif kind == "done":
                        _, path, total, n_pos = msg
                        self.start_btn.configure(state="normal")
                        self.cancel_btn.configure(state="disabled")
                        self.open_btn.configure(state="normal")
                        self.log(f"完成！共 {total} 个物质，其中 {n_pos} 个提示与健康对照存在差异。", True)
                        self.log(f"结果已保存：{path}", True)
                    elif kind == "cancelled":
                        self.start_btn.configure(state="normal")
                        self.cancel_btn.configure(state="disabled")
                        self.log("已取消。")
                    elif kind == "error":
                        self.start_btn.configure(state="normal")
                        self.cancel_btn.configure(state="disabled")
                        self.log(f"出错：{msg[1]}")
                        messagebox.showerror("错误", msg[1])
            except queue.Empty:
                pass
            self.root.after(100, self._poll)

    root = tk.Tk()
    App(root)
    root.mainloop()


# --------------------------------------------------------------------------
# 命令行入口
# --------------------------------------------------------------------------


def print_summary(results):
    ok_rows = [r for r in results if r.status == "OK"]
    ok_rows.sort(key=lambda r: (-r.diff, -r.total))
    print("\n===== 汇总（按提示差异文献数排序，前 20）=====")
    print(f"{'物质':<32}{'对照研究总数':>10}{'提示差异':>8}   趋势")
    for r in ok_rows[:20]:
        print(f"{r.en:<32}{r.total:>10}{r.diff:>8}   {r.trend}")
    n_pos = sum(1 for r in ok_rows if r.diff > 0)
    print(f"\n共 {len(results)} 个物质，{n_pos} 个提示与健康对照存在差异。")


def main(argv=None):
    if os.name == "nt":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(
        description="PubMed 文献挖掘：疾病×组织×物质 与健康对照差异检索，输出 Excel")
    parser.add_argument("--disease", help="疾病（英文或常见中文，如 Alzheimer disease / 抑郁症）")
    parser.add_argument("--tissue", help="组织/部位（英文或常见中文，如 plasma / 血清）")
    parser.add_argument("--category", help="物质种类（内置类别名，或 '自定义'）")
    parser.add_argument("--substances", default="",
                        help="自定义物质列表（逗号分隔，如 'glutamate, GABA'）")
    parser.add_argument("--out", default="", help="输出 Excel 路径")
    parser.add_argument("--api-key", default=os.environ.get("NCBI_API_KEY", ""),
                        help="NCBI API Key（也可用环境变量 NCBI_API_KEY）")
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument("--include-animals", action="store_true", help="不限定人类研究")
    parser.add_argument("--keep-reviews", action="store_true", help="保留综述/Meta分析")
    parser.add_argument("--no-negation-filter", action="store_true", help="不剔除“无差异”表述")
    parser.add_argument("--year-from", default="", help="起始年份，如 2010")
    parser.add_argument("--year-to", default="", help="结束年份，如 2026")
    parser.add_argument("--compare", nargs="+", metavar="XLSX",
                        help="对比分析模式：导入多个本工具输出的检索结果 Excel")
    parser.add_argument("--min-datasets", type=int, default=2,
                        help="共有差异判定阈值：出现在 ≥N 个结果中（默认 2）")
    parser.add_argument("--compare-out", default="", help="对比分析输出 Excel 路径")
    parser.add_argument("--selftest-gui", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.compare:
        paths = [p for p in args.compare if str(p).strip()]
        results = []
        for p in paths:
            try:
                results.append(read_result_excel(p))
                print(f"[导入] {p} → {results[-1].label}（物质 {len(results[-1].substances)} 种）")
            except Exception as exc:
                print(f"[跳过] 无法读取 {p}: {exc}")
        if len(results) < 2:
            print("有效结果不足 2 个，无法对比分析。")
            return
        ensure_unique_labels(results)
        min_ds = max(2, args.min_datasets)
        analysis = analyze_results(results)
        out = args.compare_out or os.path.join(
            os.getcwd(), f"对比分析_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
        write_compare_excel(results, analysis, min_ds, out)
        print_compare_summary(results, analysis, min_ds)
        print(f"\n对比分析已保存：{out}")
        return

    if args.selftest_gui:
        launch_gui(quit_after_ms=900)
        print("GUI 组件构建正常。")
        return

    if not args.disease or not args.tissue or not args.category:
        print("未提供完整命令行参数，启动图形界面……\n")
        launch_gui()
        return

    substances, cat_label = resolve_substances(args.category, args.substances)
    cfg = RunConfig(
        disease=args.disease, tissue=args.tissue, substances=substances,
        category_label=cat_label,
        humans_only=not args.include_animals,
        exclude_reviews=not args.keep_reviews,
        filter_negation=not args.no_negation_filter,
        year_from=args.year_from, year_to=args.year_to,
        api_key=args.api_key, email=args.email)
    results, meta = run_search(cfg)
    out = args.out or os.path.join(
        os.getcwd(), "PubMed检索_{d}_{t}_{ts}.xlsx".format(
            d=re.sub(r"[^\w]+", "_", cfg.disease)[:30].strip("_"),
            t=re.sub(r"[^\w]+", "_", cfg.tissue)[:20].strip("_"),
            ts=datetime.now().strftime("%Y%m%d_%H%M%S")))
    write_excel(results, meta, out)
    print_summary(results)
    print(f"结果已保存：{out}")


if __name__ == "__main__":
    main()
