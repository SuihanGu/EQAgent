"""USGS 事件与 PAGER 摘要：用于与官方快速评估做对齐。"""

from __future__ import annotations

import datetime as dt
import os
import time
from typing import Any

import requests
from requests import exceptions as req_exc


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _requests_get_with_retries(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int,
) -> requests.Response:
    """对偶发 TLS/连接中断做有限次重试（常见于移动网络/代理环境）。"""
    retries = max(1, _env_int("EQ_USGS_HTTP_RETRIES", 4))
    backoff = max(0.1, _env_float("EQ_USGS_HTTP_BACKOFF_S", 1.5))
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers=headers or {})
            # 5xx 也允许重试（USGS 偶发网关问题）
            if 500 <= r.status_code < 600 and attempt < retries - 1:
                time.sleep(backoff * (2**attempt))
                continue
            r.raise_for_status()
            return r
        except (
            req_exc.SSLError,
            req_exc.ConnectionError,
            req_exc.Timeout,
            req_exc.ChunkedEncodingError,
            req_exc.ContentDecodingError,
        ) as e:
            last_err = e
            if attempt >= retries - 1:
                raise
            time.sleep(backoff * (2**attempt))
        except req_exc.HTTPError as e:
            resp = e.response
            if resp is not None and 500 <= int(resp.status_code) < 600 and attempt < retries - 1:
                last_err = e
                time.sleep(backoff * (2**attempt))
                continue
            raise
    assert last_err is not None
    raise last_err


def _iso_utc(ts: dt.datetime) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=dt.timezone.utc)
    return ts.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def _safe_get(d: dict[str, Any], path: list[str]) -> Any:
    cur: Any = d
    for k in path:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def _ms_to_utc_iso(ms: int | float | None) -> str | None:
    if ms is None:
        return None
    try:
        sec = float(ms) / 1000.0
        ts = dt.datetime.fromtimestamp(sec, tz=dt.timezone.utc)
        return ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OSError, ValueError, TypeError):
        return None


def _select_best_feature(features: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not features:
        return None

    def score(f: dict[str, Any]) -> tuple[float, float]:
        p = f.get("properties") or {}
        mag = float(p.get("mag") or 0.0)
        # 优先较大震级；其次更近时间（新一点）
        t = float(p.get("time") or 0.0)
        return (mag, t)

    return sorted(features, key=score, reverse=True)[0]


def _summarize_pager(detail_json: dict[str, Any]) -> dict[str, Any]:
    props = detail_json.get("properties") or {}
    products = _safe_get(props, ["products"]) or {}
    # USGS 产品字段存在历史差异：常见为 losspager（新版）或 pager（旧名）
    pager_list = (
        (products.get("losspager") or products.get("pager")) if isinstance(products, dict) else None
    )
    pager_item = pager_list[0] if isinstance(pager_list, list) and pager_list else None

    base = {
        "event_id": props.get("code") or props.get("ids") or "",
        "event_title": props.get("title") or "",
        "event_place": props.get("place") or "",
        "event_time_utc": _ms_to_utc_iso(props.get("time")),
        "event_magnitude": props.get("mag"),
        "event_url": props.get("url") or "",
        "detail_url": props.get("detail") or "",
        "has_pager": bool(pager_item),
        "pager": {},
        "text": "",
    }

    if not pager_item:
        base["text"] = (
            "USGS 事件详情中未发现 PAGER 产品（可能尚未发布、或该事件不提供，或产品键名差异）。"
            "若需要官方快速暴露面/损失基准，可改用 USGS PAGER 页面或后续更新再试。"
        )
        return base

    pager_props = pager_item.get("properties") or {}
    alert = pager_props.get("alertlevel") or pager_props.get("alert") or ""
    # PAGER 字段在不同事件/时期可能不完全一致，这里做宽松提取
    fatalities = pager_props.get("estimated_fatalities") or pager_props.get("fatalities") or None
    losses = pager_props.get("estimated_economic_losses") or pager_props.get("economic_losses") or None

    exposure = pager_props.get("exposures") or pager_props.get("exposure") or None
    if not isinstance(exposure, dict):
        exposure = None

    pager = {
        "alertlevel": alert,
        "estimated_fatalities": fatalities,
        "estimated_economic_losses": losses,
        "exposures": exposure,
        "source": "usgs_pager_product",
    }
    base["pager"] = pager

    lines: list[str] = []
    title = base["event_title"] or base["event_place"] or "USGS 事件"
    mag = base["event_magnitude"]
    t = base["event_time_utc"] or ""
    lines.append(f"USGS/PAGER（官方快速评估）摘录：{title}（M{mag}，{t}）")
    if alert:
        lines.append(f"- PAGER 警报等级（alertlevel）：{alert}")
    if fatalities is not None:
        lines.append(f"- 预估死亡（字段为 estimated_fatalities/fatalities）：{fatalities}")
    if losses is not None:
        lines.append(f"- 预估经济损失（字段为 estimated_economic_losses/economic_losses）：{losses}")
    if exposure:
        # exposure 的结构在不同事件会变化，这里只提示“存在”
        lines.append("- 人口/烈度暴露（exposures）：已提供（结构化明细见 JSON 字段）")
    lines.append(
        "说明：PAGER 为快速估计，可能随模型与数据更新而变化；适合作为新闻叙事与背景约束的官方基准之一。"
    )
    base["text"] = "\n".join(lines)
    return base


def get_usgs_pager_summary(
    *,
    epicenter_lat: float,
    epicenter_lon: float,
    start_time_utc: str | None = None,
    end_time_utc: str | None = None,
    min_magnitude: float | None = None,
    max_radius_km: float = 150.0,
    timeout: int = 30,
) -> dict[str, Any]:
    """
    用震中与时间窗从 USGS Event API 选取最合适事件，并抓取详情中的 PAGER 产品摘要。

    - start_time_utc/end_time_utc：ISO8601（UTC），如 2023-02-06T00:00:00 或 2023-02-06T00:00:00Z
    - 若时间窗缺失：默认取「过去 30 天」窗口（便于实时事件）；回溯实验建议显式传入时间窗
    """
    lat = float(epicenter_lat)
    lon = float(epicenter_lon)

    now = dt.datetime.now(tz=dt.timezone.utc)
    if not end_time_utc:
        end = now
        end_time_utc = _iso_utc(end)
    if not start_time_utc:
        start = now - dt.timedelta(days=30)
        start_time_utc = _iso_utc(start)

    params = {
        "format": "geojson",
        "latitude": lat,
        "longitude": lon,
        "maxradiuskm": float(max_radius_km),
        "starttime": start_time_utc,
        "endtime": end_time_utc,
        "orderby": "magnitude",
        "limit": 25,
    }
    if min_magnitude is not None:
        params["minmagnitude"] = float(min_magnitude)

    try:
        r = _requests_get_with_retries(
            "https://earthquake.usgs.gov/fdsnws/event/1/query",
            params=params,
            timeout=timeout,
            headers={"Accept": "application/json"},
        )
        feed = r.json()
    except requests.RequestException as e:
        msg = f"USGS/PAGER 获取失败：USGS Event API 请求失败：{e}"
        return {"ok": False, "error": msg, "text": msg, "event": {}, "pager": {}, "query": params}
    except ValueError as e:
        msg = f"USGS/PAGER 获取失败：USGS Event API 响应非 JSON：{e}"
        return {"ok": False, "error": msg, "text": msg, "event": {}, "pager": {}, "query": params}

    features = feed.get("features") or []
    if not isinstance(features, list) or not features:
        msg = "USGS/PAGER 获取失败：USGS Event API 未返回候选事件（可能时间窗/半径不合适）。"
        return {
            "ok": False,
            "error": msg,
            "text": msg,
            "event": {},
            "pager": {},
            "query": params,
        }

    best = _select_best_feature(features)
    if not best:
        msg = "USGS/PAGER 获取失败：USGS Event API 候选事件为空或无法选择。"
        return {
            "ok": False,
            "error": msg,
            "text": msg,
            "event": {},
            "pager": {},
            "query": params,
        }

    props = best.get("properties") or {}
    detail_url = props.get("detail")
    if not detail_url:
        msg = "USGS/PAGER 获取失败：USGS 候选事件缺少 detail 链接，无法抓取 PAGER。"
        return {
            "ok": False,
            "error": msg,
            "text": msg,
            "event": {"properties": props},
            "pager": {},
            "query": params,
        }

    try:
        d = _requests_get_with_retries(detail_url, timeout=timeout, headers={"Accept": "application/json"})
        detail_json = d.json()
    except requests.RequestException as e:
        msg = f"USGS/PAGER 获取失败：USGS detail 请求失败：{e}"
        return {
            "ok": False,
            "error": msg,
            "text": msg,
            "event": {"properties": props, "detail": detail_url},
            "pager": {},
            "query": params,
        }
    except ValueError as e:
        msg = f"USGS/PAGER 获取失败：USGS detail 响应非 JSON：{e}"
        return {
            "ok": False,
            "error": msg,
            "text": msg,
            "event": {"properties": props, "detail": detail_url},
            "pager": {},
            "query": params,
        }

    summ = _summarize_pager(detail_json)
    return {
        "ok": True,
        "text": summ.get("text") or "",
        "event": {
            "title": summ.get("event_title"),
            "place": summ.get("event_place"),
            "time_utc": summ.get("event_time_utc"),
            "magnitude": summ.get("event_magnitude"),
            "url": summ.get("event_url"),
            # detail_url 以 feed 中的链接为准（detail_json.properties.detail 有时为空）
            "detail_url": props.get("detail") or summ.get("detail_url"),
        },
        "pager": summ.get("pager") or {},
        "has_pager": bool(summ.get("has_pager")),
        "query": params,
        "source": "usgs_event_api",
    }

