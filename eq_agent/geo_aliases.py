"""地理别名与区域词表（数据驱动，可按国家/地区扩展）。

新增国家/地区无需改代码：在 data/geo_aliases.json（或用环境变量
EQ_GEO_ALIASES_JSON 指定路径）中追加条目即可：

{
  "regions": [
    {
      "key": "mexico",
      "country": "Mexico",
      "names": ["mexico", "墨西哥"],
      "search_tokens": ["mexico", "michoacan", "jalisco", "墨西哥"],
      "wiki_titles": ["List of earthquakes in Mexico"]
    }
  ]
}

约定：
- names：识别「当前事件所属区域」的触发词（中英文均可）。
- search_tokens：新闻检索/相关度打分时用于扩展的别名，需足够有区分度
  （避免 "ica"、"java" 这类会误伤其他英文单词的短词）。
- wiki_titles：可选，显式指定维基条目；留空时按 country 自动生成。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 中文省份/地区关键词 → 英文维基条目里常见写法（可多词匹配）
PROVINCE_ALIASES: dict[str, list[str]] = {
    "云南": ["Yunnan", "云南", "Kunming", "Qujing", "Zhaotong", "Ludian", "Yangbi", "漾濞"],
    "四川": ["Sichuan", "四川", "Chengdu", "Wenchuan", "Ya'an", "Yaan", "汶川", "芦山"],
    "青海": [
        "Qinghai",
        "青海",
        "Haixi",
        "海西",
        "Delingha",
        "德令哈",
        "Golmud",
        "格尔木",
        "Menyuan",
        "门源",
        "Madoi",
        "玛多",
        "Qaidam",
        "柴达木",
        "大柴旦",
        "茫崖",
    ],
    "新疆": ["Xinjiang", "新疆", "Aksu", "Urumqi", "乌鲁木齐"],
    "西藏": ["Tibet", "西藏", "Lhasa", "Tingri", "拉萨"],
    "甘肃": ["Gansu", "甘肃", "Jishishan", "积石山", "敦煌"],
    "宁夏": ["Ningxia", "宁夏"],
    "陕西": ["Shaanxi", "陕西", "Xi'an", "西安"],
    "河北": ["Hebei", "河北"],
    "山西": ["Shanxi", "山西"],
    "山东": ["Shandong", "山东"],
    "河南": ["Henan", "河南"],
    "广东": ["Guangdong", "广东", "Shantou", "汕头", "Chaozhou", "潮州", "Nan'ao", "南澳"],
    "台湾": ["Taiwan", "台湾", "Hualien", "花莲"],
    "湖北": ["Hubei", "湖北", "Wuhan", "武汉"],
    "湖南": ["Hunan", "湖南"],
    "江苏": ["Jiangsu", "江苏", "Nanjing", "南京"],
    "浙江": ["Zhejiang", "浙江"],
    "安徽": ["Anhui", "安徽"],
    "福建": ["Fujian", "福建"],
    "江西": ["Jiangxi", "江西"],
    "辽宁": ["Liaoning", "辽宁"],
    "吉林": ["Jilin", "吉林"],
    "黑龙江": ["Heilongjiang", "黑龙江"],
    "内蒙古": ["Inner Mongolia", "内蒙古", "Nei Mongol"],
    "贵州": ["Guizhou", "贵州"],
    "广西": ["Guangxi", "广西"],
    "海南": ["Hainan", "海南"],
    "重庆": ["Chongqing", "重庆"],
    "北京": ["Beijing", "北京"],
    "上海": ["Shanghai", "上海"],
    "天津": ["Tianjin", "天津"],
}

# 国内事件判定用的地名标记（省份 + 常见别名/城市）
CHINA_LOCATION_MARKERS: tuple[str, ...] = (
    "中国",
    "中华",
    "台湾",
    "新疆",
    "西藏",
    "青海",
    "四川",
    "云南",
    "甘肃",
    "宁夏",
    "陕西",
    "内蒙古",
    "黑龙江",
    "吉林",
    "辽宁",
    "河北",
    "北京",
    "天津",
    "山东",
    "山西",
    "河南",
    "江苏",
    "安徽",
    "浙江",
    "福建",
    "江西",
    "湖北",
    "湖南",
    "广东",
    "广西",
    "海南",
    "贵州",
    "重庆",
    "上海",
    "香港",
    "澳门",
    "海西",
    "门源",
    "德令哈",
    "格尔木",
    "汕头",
    "南澳",
)

# 国内新闻检索的官方信源线索词
CHINA_OFFICIAL_NEWS_TOKENS: tuple[str, ...] = ("中国地震台网", "cenc")


@dataclass(frozen=True)
class CountryRegion:
    """一个国家/地区及其新闻检索别名。"""

    key: str
    country: str
    names: tuple[str, ...]
    search_tokens: tuple[str, ...] = ()
    wiki_titles: tuple[str, ...] = ()


_BUILTIN_COUNTRIES: tuple[CountryRegion, ...] = (
    CountryRegion(
        key="chile",
        country="Chile",
        names=("chile", "智利"),
        search_tokens=("chile", "calama", "antofagasta", "atacama", "智利", "卡拉马", "安托法加斯塔"),
    ),
    CountryRegion(
        key="philippines",
        country="Philippines",
        names=("philippines", "菲律宾"),
        search_tokens=("philippines", "mindanao", "davao", "sarangani", "phivolcs", "菲律宾", "棉兰老", "达沃"),
    ),
    CountryRegion(
        key="japan",
        country="Japan",
        names=("japan", "日本"),
        search_tokens=("japan", "honshu", "tohoku", "sanriku", "日本", "本州", "三陆"),
    ),
    CountryRegion(
        key="indonesia",
        country="Indonesia",
        names=("indonesia", "印尼", "印度尼西亚"),
        search_tokens=("indonesia", "sulawesi", "sumatra", "雅加达", "印尼", "苏拉威西"),
    ),
    CountryRegion(
        key="turkey",
        country="Turkey",
        names=("turkey", "türkiye", "turkiye", "土耳其"),
        search_tokens=(
            "turkey",
            "türkiye",
            "turkiye",
            "malatya",
            "kahramanmaras",
            "gaziantep",
            "hatay",
            "antakya",
            "syria",
            "土耳其",
            "叙利亚",
        ),
    ),
    CountryRegion(
        key="usa",
        country="United States",
        names=("usa", "united states", "california", "ridgecrest", "美国", "加州", "加利福尼亚"),
        search_tokens=("california", "ridgecrest", "usa", "united states", "美国", "加州"),
        wiki_titles=("List of earthquakes in the United States", "List of earthquakes in California"),
    ),
    CountryRegion(
        key="peru",
        country="Peru",
        names=("peru", "秘鲁"),
        search_tokens=("peru", "ica, peru", "秘鲁"),
    ),
)

_WITH_THE = {"philippines", "netherlands", "bahamas", "maldives", "uk", "uae"}


def _norm_token(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", str(s).lower())


def _extra_aliases_path() -> Path | None:
    env = (os.getenv("EQ_GEO_ALIASES_JSON") or "").strip()
    if env:
        return Path(env)
    default = _PROJECT_ROOT / "data" / "geo_aliases.json"
    return default if default.is_file() else None


def _read_extra_regions() -> list[CountryRegion]:
    path = _extra_aliases_path()
    if path is None or not path.is_file():
        return []
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return []
    items = data.get("regions") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    out: list[CountryRegion] = []
    for item in items:
        if not isinstance(item, dict) or not item.get("key"):
            continue
        out.append(
            CountryRegion(
                key=str(item["key"]).strip().lower(),
                country=str(item.get("country") or item["key"]).strip(),
                names=tuple(str(x).strip().lower() for x in (item.get("names") or []) if str(x).strip()),
                search_tokens=tuple(
                    str(x).strip().lower() for x in (item.get("search_tokens") or []) if str(x).strip()
                ),
                wiki_titles=tuple(str(x).strip() for x in (item.get("wiki_titles") or []) if str(x).strip()),
            )
        )
    return out


def get_country_regions() -> tuple[CountryRegion, ...]:
    """内置地区 + data/geo_aliases.json 扩展（同 key 覆盖内置项）。"""
    extra = _read_extra_regions()
    if not extra:
        return _BUILTIN_COUNTRIES
    merged = {r.key: r for r in _BUILTIN_COUNTRIES}
    for r in extra:
        merged[r.key] = r
    return tuple(merged.values())


def _region_in_text(region: CountryRegion, text_lower: str) -> bool:
    return any(n and n.lower() in text_lower for n in region.names)


def match_country(text: str) -> CountryRegion | None:
    """返回文本所属的国家/地区（无匹配返回 None）。"""
    t = (text or "").lower()
    if not t:
        return None
    for region in get_country_regions():
        if _region_in_text(region, t):
            return region
    return None


OVERSEAS_MARKERS: tuple[str, ...] = tuple(
    dict.fromkeys(
        name.lower()
        for r in _BUILTIN_COUNTRIES
        for name in (*r.names, *r.search_tokens)
        if name
    )
)


def is_china_location(text: str) -> bool:
    s = text or ""
    return any(m in s for m in CHINA_LOCATION_MARKERS)


def is_overseas_location(text: str) -> bool:
    s = (text or "").lower()
    return match_country(s) is not None or any(m in s for m in OVERSEAS_MARKERS)


def matched_provinces(text: str) -> list[str]:
    """返回文本命中的中国省份（中文/英文/城市别名均可）。"""
    hint = (text or "").strip()
    if not hint:
        return []
    hint_l = hint.lower()
    hint_norm = _norm_token(hint)
    matched_list: list[str] = []
    for prov, syns in PROVINCE_ALIASES.items():
        matched = prov in hint or hint in prov
        if not matched:
            for syn in syns:
                syn_l = syn.lower()
                if syn_l in hint_l or _norm_token(syn) in hint_norm:
                    matched = True
                    break
        if matched:
            matched_list.append(prov)
    return matched_list


def province_keywords(location_hint: str) -> list[str]:
    """把省份/城市关键词扩展为该省的历史别名（中英文维基写法）。"""
    hint = (location_hint or "").strip()
    keys: list[str] = []
    if hint:
        keys.append(hint)
        for part in re.split(r"[\s,，/、]+", hint):
            p = part.strip()
            if len(p) >= 2:
                keys.append(p)

    for prov in matched_provinces(hint):
        keys.extend([prov, *PROVINCE_ALIASES[prov]])

    out: list[str] = []
    seen: set[str] = set()
    for k in keys:
        kn = k.strip()
        if not kn:
            continue
        key = kn.lower()
        if key not in seen:
            seen.add(key)
            out.append(kn)
    return out


def expand_location_tokens(location: str, extra_terms: str = "") -> list[str]:
    """新闻检索/打分用地点 token：原文切分 + 命中地区的别名扩展。"""
    tokens: list[str] = []
    for src in (location or "", extra_terms or ""):
        for part in re.split(r"[\s,，/]+", src):
            p = part.strip()
            if len(p) >= 2:
                tokens.append(p.lower())

    blob = " ".join(tokens)
    for region in get_country_regions():
        if _region_in_text(region, blob):
            tokens.extend(t.lower() for t in region.search_tokens)

    for prov in dict.fromkeys(
        [*matched_provinces(location), *matched_provinces(extra_terms)]
    ):
        tokens.extend(k.lower() for k in [prov, *PROVINCE_ALIASES[prov]])

    return list(dict.fromkeys(t for t in tokens if t))


def noise_terms_for(location: str, extra_terms: str = "", country_hint: str = "") -> tuple[str, ...]:
    """与当前事件无关的其他地区词（用于新闻降权）。

    当前事件所属地区（如土耳其事件的 turkey/malatya/土耳其）会被排除，
    避免把真实报道当噪声压掉。
    """
    text = f"{location} {extra_terms} {country_hint}".lower()
    own = {r.key for r in get_country_regions() if _region_in_text(r, text)}
    out: list[str] = []
    for region in get_country_regions():
        if region.key in own:
            continue
        for t in (*region.names, *region.search_tokens):
            tl = t.lower()
            if tl and tl not in out:
                out.append(tl)
    return tuple(out)


def wiki_titles_for_country(country_hint: str) -> list[str]:
    """国家维基地震列表候选标题（优先严格匹配）。"""
    c = (country_hint or "").strip()
    if not c:
        return []
    region = match_country(c)
    country = region.country if region else c
    titles: list[str] = []
    if region and region.wiki_titles:
        titles.extend(region.wiki_titles)
    titles.extend([f"List of earthquakes in {country}", f"Earthquakes in {country}"])
    if country.lower() in _WITH_THE:
        titles.insert(0, f"List of earthquakes in the {country}")
    return list(dict.fromkeys(titles))


def title_matches_country(title: str, country_hint: str) -> bool:
    hint = (country_hint or "").strip().lower()
    if not hint:
        return True
    t = (title or "").lower()
    region = match_country(hint)
    if region is None:
        return hint in t or f"in {hint}" in t
    if any(n.lower() in t for n in region.names):
        return True
    if region.country.lower() in t:
        return True
    return f"in {hint}" in t
