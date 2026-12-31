"""GEM 建筑数据（CSV）震中半径内结构占比。

用途：
- 海外地区优先使用 GEM（Global Earthquake Model 等来源的暴露/建筑数据）作为结构背景
- 若 GEM 不可用，再退化使用 OSM（Overpass）做“众包标签”参考

输入约定（CSV 任一满足即可）：
- 坐标列：`建筑物纬度`/`建筑物经度` 或 `lat`/`lon` 或 `latitude`/`longitude`
- 结构列：`结构类型` / `structure_type` / `TAXONOMY`（GEM 原始字段）
- 权重列（可选）：`BUILDINGS`（GEM 原始字段，代表该 asset 的建筑数量；用于加权占比）

环境变量：
- `EQ_BUILDINGS_GEM_CSV`：GEM 建筑 CSV 路径（建议）
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd
from geopy.distance import geodesic

DEFAULT_LAT_COL = "建筑物纬度"
DEFAULT_LON_COL = "建筑物经度"
DEFAULT_STRUCTURE_COL = "结构类型"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _default_gem_path() -> Path | None:
    env = os.getenv("EQ_BUILDINGS_GEM_CSV", "").strip()
    if env:
        return Path(env)
    # 约定一个默认文件名（存在才用）
    p = _project_root() / "data" / "buildings_gem.csv"
    return p if p.is_file() else None


def _first_existing_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for name in candidates:
        if name and name in df.columns:
            return name
    return None


def _standardize_frame(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    structure_col: str,
) -> tuple[pd.DataFrame | None, str | None]:
    s_e = _first_existing_column(df, [structure_col, "structure_type", "TAXONOMY", "taxonomy"])
    w_e = _first_existing_column(df, ["BUILDINGS", "buildings", "N_BUILDINGS", "n_buildings"])
    if s_e is None:
        return None, "缺少结构列（期望：`结构类型` 等）"
    # 坐标列可选：若缺失，则退化为“全国/区域汇总”模式（无法按震中半径筛选）
    lat_e = _first_existing_column(
        df,
        [lat_col, "建筑物纬度", "lat", "latitude", "LAT", "Latitude", "LATITUDE"],
    )
    lon_e = _first_existing_column(
        df,
        [lon_col, "建筑物经度", "lon", "longitude", "LON", "Longitude", "LONGITUDE"],
    )
    slim = pd.DataFrame(
        {
            "_lat": pd.to_numeric(df[lat_e], errors="coerce") if lat_e is not None else pd.NA,
            "_lon": pd.to_numeric(df[lon_e], errors="coerce") if lon_e is not None else pd.NA,
            "_structure": df[s_e].astype(str),
            "_weight": pd.to_numeric(df[w_e], errors="coerce") if w_e is not None else 1.0,
        }
    )
    return slim, None


def _filter_within_radius(
    df: pd.DataFrame,
    epicenter_lat: float,
    epicenter_lon: float,
    radius_km: float,
) -> pd.DataFrame:
    ep = (epicenter_lat, epicenter_lon)
    keep_pos: list[int] = []
    for pos, (_, row) in enumerate(df.iterrows()):
        try:
            la = float(row["_lat"])
            lo = float(row["_lon"])
        except (TypeError, ValueError):
            continue
        if pd.isna(row["_lat"]) or pd.isna(row["_lon"]):
            continue
        if geodesic(ep, (la, lo)).km <= radius_km:
            keep_pos.append(pos)
    return df.iloc[keep_pos] if keep_pos else df.iloc[[]]


def _structure_summary(sub: pd.DataFrame) -> tuple[str, dict[str, float], dict[str, float]]:
    if sub.empty:
        return "", {}, {}
    # 用 _weight 做加权（GEM 的 BUILDINGS 表示该 asset 内建筑数量）
    w = sub["_weight"].fillna(0.0).astype(float)
    wsum = float(w.sum())
    if wsum <= 0:
        # fallback：退化到非加权
        vc = sub["_structure"].value_counts(normalize=True)
        counts = sub["_structure"].value_counts().astype(float)
        pct_items = [f"{k}:{v * 100:.1f}%" for k, v in vc.items()]
        pct_map = {k: round(float(v) * 100, 2) for k, v in vc.items()}
        return "，".join(pct_items), counts.to_dict(), pct_map

    by = sub.groupby("_structure")["_weight"].sum().sort_values(ascending=False)
    pct = (by / wsum) * 100.0
    pct_items = [f"{k}:{v:.1f}%" for k, v in pct.items()]
    text = "，".join(pct_items)
    counts_map = {k: round(float(v), 4) for k, v in by.items()}
    pct_map = {k: round(float(v), 2) for k, v in pct.items()}
    return text, counts_map, pct_map


def get_gem_building_data(
    *,
    epicenter_lat: float,
    epicenter_lon: float,
    radius_km: float = 15.0,
    csv_path: str | Path | None = None,
    lat_col: str = DEFAULT_LAT_COL,
    lon_col: str = DEFAULT_LON_COL,
    structure_col: str = DEFAULT_STRUCTURE_COL,
) -> dict[str, Any]:
    """读取 GEM 建筑 CSV，并统计震中半径内结构类型占比（支持 TAXONOMY，支持 BUILDINGS 加权）。"""
    path = Path(csv_path) if csv_path is not None else _default_gem_path()
    if path is None or not path.is_file():
        return {
            "ok": False,
            "error": (
                "未找到 GEM 建筑数据：请设置环境变量 EQ_BUILDINGS_GEM_CSV 指向 CSV，"
                "或放置 data/buildings_gem.csv。"
            ),
            "text": "",
            "counts": {},
            "percentages": {},
            "n": 0,
        }

    raw = pd.read_csv(path)
    slim, err = _standardize_frame(raw, lat_col, lon_col, structure_col)
    if err is not None:
        return {
            "ok": False,
            "error": f"GEM（{path}）：{err}；实际列：{list(raw.columns)}",
            "text": "",
            "counts": {},
            "percentages": {},
            "n": 0,
        }

    # 若无坐标列：退化为“汇总模式”，直接用全表计算结构占比（加权）
    has_coord = ("_lat" in slim.columns) and ("_lon" in slim.columns) and (
        slim["_lat"].notna().any() and slim["_lon"].notna().any()
    )
    if has_coord:
        sub = _filter_within_radius(slim, epicenter_lat, epicenter_lon, radius_km)
    else:
        sub = slim.copy()
    if sub.empty:
        return {
            "ok": True,
            "text": (
                f"GEM 建筑：半径 {radius_km} km 内无记录（源文件 {path}，共 {len(slim)} 行）。"
                if has_coord
                else f"GEM 建筑：源文件 {path} 无坐标列，无法按半径筛选；且表内无有效记录。"
            ),
            "counts": {},
            "percentages": {},
            "n": 0,
            "source": str(path),
        }

    overall_txt, overall_counts, overall_pct = _structure_summary(sub)
    if has_coord:
        head = f"GEM 建筑：震中 {radius_km} km 内命中 {len(sub)} 条记录（源文件 {path}）。"
    else:
        head = (
            f"GEM 建筑：源文件 {path} 为汇总表（无 LAT/LON），未做半径筛选，"
            f"以 BUILDINGS 加权汇总 {len(sub)} 行。"
        )
    text = head + f" 总体结构占比：{overall_txt}。"
    return {
        "ok": True,
        "text": text,
        "counts": overall_counts,
        "percentages": overall_pct,
        "n": int(len(sub)),
        "source": str(path),
        "has_coordinates": bool(has_coord),
    }

