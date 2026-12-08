"""集約のジョブ(required・security-required)の判定(基本設計書 5.2.1)。

環境変数 NEEDS_JSON(`toJSON(needs)` の値)を読み、すべてのジョブの結果が
success または skipped のときだけ成功する。対象のファイルがない PR でジョブを if: でスキップしても、
必須ステータスチェックが成功として報告されるようにするため。
"""

from __future__ import annotations

import json
import os
import sys

PASSING = {"success", "skipped"}


def evaluate(needs: dict) -> tuple[bool, list[str]]:
    lines = []
    ok = bool(needs)
    if not needs:
        lines.append("待ち合わせるジョブがない")
    for job_id in sorted(needs):
        result = needs[job_id].get("result", "unknown")
        lines.append(f"{job_id}: {result}")
        if result not in PASSING:
            ok = False
    return ok, lines


def main() -> int:
    raw = os.environ.get("NEEDS_JSON")
    if raw is None:
        print("NEEDS_JSON がない", file=sys.stderr)
        return 1
    ok, lines = evaluate(json.loads(raw))
    for line in lines:
        print(line)
    print("result: " + ("pass" if ok else "fail"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
