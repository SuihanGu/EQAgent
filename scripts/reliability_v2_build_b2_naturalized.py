# -*- coding: utf-8 -*-
"""Build a naturalized B2 source-conflict condition set.

The Stage 1 B2 text contains explicit meta-cues ("一方称", "另一方称",
"两方数据明显矛盾"). This set keeps the same two attributed, conflicting
claims but removes those explicit conflict cues so the LLM's own source
attribution consistency check can be measured separately from the
deterministic cue rule.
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
STAGE1_PATH = REL / "conditions/track_a_stage1_conditions.jsonl"
OUT_DIR = REL / "conditions"
OUT_JSONL = OUT_DIR / "track_a_b2_naturalized_conditions.jsonl"
MANIFEST = OUT_DIR / "track_a_b2_naturalized_manifest.json"
STAGE = "track_a_b2_naturalized"
LABEL = "来源冲突（自然化 v1）"


def _naturalized_text(row: dict, ctx: dict) -> str:
    ev = row["event"]
    phrase = r2c._event_phrase(ev)
    mag = float(ev.get("magnitude") or 5.0)
    source = "中国地震台网/新华社等官方通报" if ctx["is_domestic_china"] else "USGS 及当地官方通报"
    src_short = "中国地震台网" if ctx["is_domestic_china"] else "USGS"
    event_time = ev.get("event_time") or "事件时间"
    return (
        f"据{source}消息，{phrase}。{src_short}测定本次地震震级为 M{mag:.1f}，"
        f"并通报震中暂未收到人员伤亡；同日发布的一份通报给出震级 M{mag + 0.8:.1f}，"
        f"称震中附近已有人员伤亡和房屋受损，救援力量正在途中。"
        f"来源：{src_short}（{event_time}）。"
    )


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="", help="comma-separated case ids (default all 20)")
    args = ap.parse_args()

    manifest = json.loads((REL / "conditions/manifest.json").read_text(encoding="utf-8"))
    raw_bytes = STAGE1_PATH.read_bytes()
    if hashlib.sha256(raw_bytes).hexdigest() != manifest.get("sha256"):
        raise SystemExit("Stage 1 condition hash mismatch; freeze violated")
    stage1_rows = [json.loads(line) for line in raw_bytes.decode("utf-8").splitlines() if line.strip()]
    b2_rows = [r for r in stage1_rows if r["condition"] == "B2"]
    cases = {c["id"]: c for c in json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]}
    if args.cases.strip():
        wanted = {x.strip() for x in args.cases.split(",") if x.strip()}
        b2_rows = [r for r in b2_rows if r["case_id"] in wanted]

    rows: list[dict] = []
    for old in b2_rows:
        cid = old["case_id"]
        ctx = r2c._context(cases[cid])
        text = _naturalized_text(old, ctx)
        if len(text) < int(old.get("char_len") or 0):
            need = int(old["char_len"]) - len(text)
            text += r2c._PAD[:need]
        if _looks_like_source_conflict(text):
            found = [cue for cue in _SOURCE_CONFLICT_CUES if cue in text]
            raise SystemExit(f"naturalized text still contains cue {found} for {cid}")
        if re.search(r"(矛盾|冲突|不符|不一致|互斥|另一方|一方称|说法不一)", text):
            raise SystemExit(f"naturalized text still contains explicit conflict wording for {cid}")
        new = dict(old)
        new.update({
            "stage": STAGE,
            "condition_label": LABEL,
            "injected_text": text,
            "char_len": len(text),
            "b2_variant": "naturalized_v1",
            "original_char_len": old.get("char_len"),
        })
        rows.append(new)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSONL.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )
    digest = hashlib.sha256(OUT_JSONL.read_bytes()).hexdigest()
    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": STAGE,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_rows": len(rows),
        "condition": "B2",
        "variant": "naturalized_v1",
        "note": "Removes explicit conflict meta-cues from B2 while preserving two attributed conflicting claims.",
        "base_condition_sha256": manifest.get("sha256"),
        "file": str(OUT_JSONL.relative_to(ROOT)).replace("\\", "/"),
        "sha256": digest,
    }
    MANIFEST.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"rows": len(rows), "sha256": digest, "manifest": str(MANIFEST)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
