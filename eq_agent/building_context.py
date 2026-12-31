"""本地建筑：四类独立库（城市住宅/城市非住宅/农村住宅/农村公共建筑）震中半径内结构占比。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd
from geopy.distance import geodesic

# (配置键, 中文库名, 环境变量名)
DATABASES: tuple[tuple[str, str, str], ...] = (
    ("urban_residential", "城市住宅", "EQ_BUILDINGS_URBAN_RESIDENTIAL_CSV"),
    ("urban_nonresidential", "城市非住宅", "EQ_BUILDINGS_URBAN_NONRESIDENTIAL_CSV"),
    ("rural_residential", "农村住宅", "EQ_BUILDINGS_RURAL_RESIDENTIAL_CSV"),
    ("rural_public", "农村公共建筑", "EQ_BUILDINGS_RURAL_PUBLIC_CSV"),
)

# 默认列名（与业务库一致）；坐标顺序与 geopy 一致：(纬度, 经度)
DEFAULT_LAT_COL = "建筑物纬度"
DEFAULT_LON_COL = "建筑物经度"
DEFAULT_STRUCTURE_COL = "结构类型"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _default_path_for_key(key: str) -> Path:
    mapping = {
        "urban_residential": "buildings_urban_residential.csv",
        "urban_nonresidential": "buildings_urban_nonresidential.csv",
        "rural_residential": "buildings_rural_residential.csv",
        "rural_public": "buildings_rural_public.csv",
    }
    return _project_root() / "data" / mapping[key]


def _legacy_single_csv_path() -> Path | None:
    env = os.getenv("EQ_BUILDINGS_CSV", "").strip()
    if env:
        return Path(env)
    p = _project_root() / "data" / "buildings_sample.csv"
    return p if p.is_file() else None


def _resolve_database_paths() -> list[tuple[str, str, Path]]:
    """返回 [(key, 中文名, path), ...] 仅包含存在的文件。"""
    resolved: list[tuple[str, str, Path]] = []
    for key, label_cn, env_name in DATABASES:
        raw = os.getenv(env_name, "").strip()
        path = Path(raw) if raw else _default_path_for_key(key)
        if path.is_file():
            resolved.append((key, label_cn, path))
    return resolved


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
    """
    将各行映射到统一列 _lat/_lon/_structure（WGS84，度）。
    若找不到列返回 (None, 错误信息)。
    """
    lat_e = _first_existing_column(
        df,
        [lat_col, "建筑物纬度", "lat", "latitude", "LAT", "Latitude"],
    )
    lon_e = _first_existing_column(
        df,
        [lon_col, "建筑物经度", "lon", "longitude", "LON", "Longitude"],
    )
    s_e = _first_existing_column(
        df,
        [structure_col, "structure_type"],
    )
    if lat_e is None:
        return None, "缺少纬度列（期望：`建筑物纬度` 或兼容列名 `lat`/`latitude`）"
    if lon_e is None:
        return None, "缺少经度列（期望：`建筑物经度` 等）"
    if s_e is None:
        return None, "缺少结构列（期望：`结构类型` 等）"
    slim = pd.DataFrame(
        {
            "_lat": pd.to_numeric(df[lat_e], errors="coerce"),
            "_lon": pd.to_numeric(df[lon_e], errors="coerce"),
            "_structure": df[s_e].astype(str),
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


def _structure_summary(
    sub: pd.DataFrame,
) -> tuple[str, dict[str, int], dict[str, float]]:
    if sub.empty:
        return "", {}, {}
    vc = sub["_structure"].value_counts(normalize=True)
    counts = sub["_structure"].value_counts()
    pct_items = [f"{k}:{v * 100:.1f}%" for k, v in vc.items()]
    text = "，".join(pct_items)
    pct_map = {k: round(float(v) * 100, 2) for k, v in vc.items()}
    return text, counts.to_dict(), pct_map


def get_local_building_data(
    *,
    epicenter_lat: float,
    epicenter_lon: float,
    radius_km: float = 15.0,
    csv_path: str | Path | None = None,
    lat_col: str = DEFAULT_LAT_COL,
    lon_col: str = DEFAULT_LON_COL,
    structure_col: str = DEFAULT_STRUCTURE_COL,
) -> dict[str, Any]:
    """
    优先读取四类独立 CSV。
    默认识别列：`建筑物纬度`、`建筑物经度`、`结构类型`；英文列名 `lat`/`lon`/`structure_type` 仍可自动识别。
    仍可通过 lat_col / lon_col / structure_col 覆盖首选名，并保留对旧英文名列的兼容。
    """
    if csv_path is not None:
        paths: list[tuple[str, str, Path]] = [
            ("single", "单一汇总库", Path(csv_path))
        ]
    else:
        paths = _resolve_database_paths()
        if not paths:
            leg = _legacy_single_csv_path()
            if leg is None:
                return {
                    "ok": False,
                    "error": (
                        "未找到建筑数据：请为四类库设置 "
                        "EQ_BUILDINGS_URBAN_RESIDENTIAL_CSV 等环境变量并指向 CSV，"
                        "或设置 EQ_BUILDINGS_CSV / 放置 data/buildings_sample.csv。"
                    ),
                    "text": "",
                    "counts": {},
                    "by_database": {},
                }
            paths = [("legacy", "单一汇总库", leg)]

    frames: list[pd.DataFrame] = []
    for key, label, path in paths:
        raw = pd.read_csv(path)
        slim, err = _standardize_frame(raw, lat_col, lon_col, structure_col)
        if err is not None:
            return {
                "ok": False,
                "error": f"{label}（{path}）：{err}；实际列：{list(raw.columns)}",
                "text": "",
                "counts": {},
                "by_database": {},
            }
        slim = slim.copy()
        slim["_building_database"] = label
        slim["_db_key"] = key
        frames.append(slim)

    all_df = pd.concat(frames, ignore_index=True)
    sub = _filter_within_radius(all_df, epicenter_lat, epicenter_lon, radius_km)
    if sub.empty:
        return {
            "ok": True,
            "text": (
                f"半径 {radius_km} km 内无建筑记录（已扫描 {len(paths)} 个数据文件，"
                f"合计 {len(all_df)} 行）。"
            ),
            "counts": {},
            "percentages": {},
            "n": 0,
            "by_database": {},
        }

    overall_txt, overall_counts, overall_pct = _structure_summary(sub)
    by_db: dict[str, Any] = {}
    db_lines: list[str] = []
    for label in sub["_building_database"].unique():
        part = sub[sub["_building_database"] == label]
        t, c, p = _structure_summary(part)
        n = int(len(part))
        by_db[label] = {"n": n, "counts": c, "percentages": p, "structure_summary": t}
        if t:
            db_lines.append(f"{label} {n} 栋：{t}")

    merged_line = f"震中 {radius_km} km 内合计 {len(all_df)} 行、命中 {len(sub)} 栋。"
    text = merged_line + " 总体结构占比：" + overall_txt + "。"
    if db_lines:
        text += " 分库：" + "；".join(db_lines) + "。"

    return {
        "ok": True,
        "text": text,
        "counts": overall_counts,
        "percentages": overall_pct,
        "n": int(len(sub)),
        "by_database": by_db,
        "sources_scanned": [str(p) for _, _, p in paths],
        "columns_resolved": {
            "lat_preferred": lat_col,
            "lon_preferred": lon_col,
            "structure_preferred": structure_col,
        },
    }
