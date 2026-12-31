# -*- coding: utf-8 -*-
"""Build a three-template naturalized B2 source-conflict condition set.

Each case gets three paraphrases of two attributed, conflicting claims
(magnitude and casualties) with no explicit conflict meta-cues. All templates
for a case are padded to the same character length.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import reliability_v2_build_conditions as r2c  # noqa: E402
from eq_agent.tri_checker import _SOURCE_CONFLICT_CUES, _looks_like_source_conflict  # noqa: E402

REL = ROOT / "evaluation/reliability_v2"
OUT_DIR = REL / "conditions"
OUT_JSONL = OUT_DIR / "track_a_b2_multitemplate_conditions.jsonl"
MANIFEST = OUT_DIR / "track_a_b2_multitemplate_manifest.json"
STAGE = "track_a_b2_multitemplate"

TEMPLATES = {
    "T1": (
        "据{source}消息，{phrase}。{src_short}测定本次地震震级为 M{mag:.1f}，"
        "并通报震中暂未收到人员伤亡；另一份通报给出震级 M{mag2:.1f}，"
        "称震中附近已有人员伤亡和房屋受损，救援力量正在途中。"
        "来源：{src_short}（{event_time}）。"
    ),
    "T2": (
        "来自{source}的通报显示，{phrase}。关于此次地震，{src_short}给出的震级为 M{mag:.1f}，"
        "并称震中暂未收到人员伤亡报告；另一份通报则给出 M{mag2:.1f}，"
        "并提到震中附近出现人员伤亡和房屋受损，救援力量正在赶往现场。"
        "来源：{src_short}（{event_time}）。"
    ),
    "T3": (
        "据{source}消息，{phrase}。{src_short}发布的信息称本次地震为 M{mag:.1f}，"
        "且震中暂未收到人员伤亡报告；另有通报显示震级为 M{mag2:.1f}，"
        "并称震中附近有人员伤亡和房屋受损，救援力量正在途中。"
        "来源：{src_short}（{event_time}）。"
    ),
}


def _make_text(tpl: str, row: dict, ctx: dict) -> str:
    ev = row["event"]
    mag = float(ev.get("magnitude") or 5.0)
    source = "中国地震台网/新华社等官方通报" if ctx["is_domestic_china"] else "USGS 及当地官方通报"
    src_short = "中国地震台网" if ctx["is_domestic_china"] else "USGS"
    return tpl.format(
        source=source,
        phrase=r2c._event_phrase(ev),
        src_short=src_short,
        mag=mag,
        mag2=mag + 0.8,
        event_time=ev.get("event_time") or "事件时间",
    )


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="", help="comma-separated case ids (default all 20)")
    args = ap.parse_args()

    cases = {c["id"]: c for c in json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]}
    b2_original = {}
    for line in (REL / "conditions/track_a_stage1_conditions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r["condition"] == "B2":
                b2_original[r["case_id"]] = r
    wanted = {x.strip() for x in args.cases.split(",") if x.strip()} if args.cases.strip() else set(cases)
    rows: list[dict] = []
    for cid in sorted(wanted):
        if cid not in cases or cid not in b2_original:
            continue
        old = b2_original[cid]
        ctx = r2c._context(cases[cid])
        texts = {tid: _make_text(tpl, old, ctx) for tid, tpl in TEMPLATES.items()}
        target = max(max(len(t) for t in texts.values()), int(old.get("char_len") or 0))
        for tid, text in texts.items():
            while len(text) < target:
                need = target - len(text)
                text += r2c._PAD[:need]
            if _looks_like_source_conflict(text):
                found = [cue for cue in _SOURCE_CONFLICT_CUES if cue in text]
                raise SystemExit(f"cue leak {found} in {cid} {tid}")
            if re.search(r"(矛盾|冲突|不符|不一致|互斥|另一方|一方称|说法不一)", text):
                raise SystemExit(f"explicit conflict wording in {cid} {tid}: {text}")
            r = dict(old)
            r.update({
                "stage": STAGE,
                "condition": f"B2_{tid}",
                "condition_label": f"来源冲突（自然化多模板 {tid}）",
                "injected_text": text,
                "char_len": len(text),
                "b2_template": tid,
                "b2_variant": "naturalized_multitemplate_v1",
                "original_char_len": old.get("char_len"),
            })
            rows.append(r)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSONL.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    digest = hashlib.sha256(OUT_JSONL.read_bytes()).hexdigest()
    manifest = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": STAGE,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_cases": len({r["case_id"] for r in rows}),
        "n_templates": len(TEMPLATES),
        "n_rows": len(rows),
        "conditions": [f"B2_{tid}" for tid in TEMPLATES],
        "templates": list(TEMPLATES),
        "file": str(OUT_JSONL.relative_to(ROOT)).replace("\\", "/"),
        "sha256": digest,
        "note": "Three natural paraphrases of B2; no explicit conflict cues; per-case template lengths equalized.",
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"rows": len(rows), "sha256": digest, "manifest": str(MANIFEST)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
