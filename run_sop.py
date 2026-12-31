"""EQ-Agent 标准作业程序（SOP）：确定性 pipeline 命令行入口。

与 Crew 默认路径共用 eq_agent.pipeline.run_eq_pipeline。

用法示例：
  .venv\\Scripts\\python.exe run_sop.py --location 汕头 --magnitude 6.0 --lat 23.4 --lon 116.65

  # 海外（菲律宾 M7.9）
  .venv\\Scripts\\python.exe run_sop.py --location 菲律宾群岛 --magnitude 7.9 \\
    --lat 5.55 --lon 125.10 --radius 100 --wiki-mode global --country-hint Philippines \\
    --building-source auto --gem-auto-fetch --gem-country Philippines \\
    --news-extra "2026 Philippines Mindanao earthquake 7.9 PHIVOLCS" \\
    --news-start 2026-06-07 --news-end 2026-06-09 \\
    --depth-km 40 --event-time "2026-06-08 07:37（北京时间）" \\
    -o results/对比/菲律宾/eq_agent_philippines.md
"""

from __future__ import annotations

import sys

from dotenv import load_dotenv

from eq_agent.console import configure_stdio
from eq_agent.sop_cli import build_arg_parser, run_sop_from_args


def main() -> None:
    configure_stdio()
    load_dotenv()
    args = build_arg_parser().parse_args()
    md, _ = run_sop_from_args(args)
    print(md)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(md, encoding="utf-8")
        print(f"\n[已写入] {args.output.resolve()}", file=sys.stderr)


if __name__ == "__main__":
    main()
