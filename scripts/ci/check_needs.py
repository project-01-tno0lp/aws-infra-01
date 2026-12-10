"""集約のジョブ(required・security-required)の判定(基本設計書 5.2.1、FR-OPS-003、NFR-SEC-013)。

環境変数 NEEDS_JSON(`toJSON(needs)` の値)を読み、すべてのジョブの結果が success のときだけ成功する。
skipped は、スキップしてよいジョブの一覧(skippable_jobs.py)にあるジョブだけを成功として扱う。
PR でジョブに if: false を足して、常に必須の検査を飛ばしても合格しないようにするため。
必ずあるべきジョブの一覧(同じファイル)にあるジョブが NEEDS_JSON にないときも失敗にする
(needs からうっかり外した場合に見つけるため)。

使い方: python3 scripts/ci/check_needs.py --workflow <ワークフローのファイル名>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from skippable_jobs import REQUIRED_WORKFLOWS, required_jobs, skippable_jobs  # noqa: E402


def evaluate(
    needs: dict,
    skippable: set[str] | frozenset[str] = frozenset(),
    required: set[str] | frozenset[str] = frozenset(),
) -> tuple[bool, list[str]]:
    lines = []
    ok = bool(needs)
    if not needs:
        lines.append("待ち合わせるジョブがない")
    for job_id in sorted(set(required) - set(needs)):
        lines.append(f"{job_id}: なし(必ずあるべきジョブが needs にない)")
        ok = False
    for job_id in sorted(needs):
        result = needs[job_id].get("result", "unknown")
        if result == "success":
            lines.append(f"{job_id}: {result}")
        elif result == "skipped" and job_id in skippable:
            lines.append(f"{job_id}: {result}(スキップしてよいジョブ)")
        elif result == "skipped":
            lines.append(f"{job_id}: {result}(スキップしてよいジョブの一覧にない)")
            ok = False
        else:
            lines.append(f"{job_id}: {result}")
            ok = False
    return ok, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workflow", required=True, help="集約のジョブがあるワークフローのファイル名(例: ci.yml)")
    args = parser.parse_args(argv)

    if args.workflow not in REQUIRED_WORKFLOWS:
        # 綴りの誤りで、一覧が空のまま判定することを防ぐ。
        print(f"必須のワークフローでない: {args.workflow}", file=sys.stderr)
        return 1
    raw = os.environ.get("NEEDS_JSON")
    if raw is None:
        print("NEEDS_JSON がない", file=sys.stderr)
        return 1
    ok, lines = evaluate(json.loads(raw), skippable_jobs(args.workflow), required_jobs(args.workflow))
    print(f"workflow: {args.workflow}")
    for line in lines:
        print(line)
    print("result: " + ("pass" if ok else "fail"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
