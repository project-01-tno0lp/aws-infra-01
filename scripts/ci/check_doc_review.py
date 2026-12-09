"""文書一次レビューの欄の検査(CON-019。AC-CON-019-01。基本設計書 7.5.2)。

docs/ を変える PR で、PR の説明の「文書一次レビュー」の欄が空なら警告を出す。警告だけで、失敗させない。
PR の説明は信用しない入力なので、環境変数で受け取り、中身を実行・展開しない。
"""

from __future__ import annotations

import os
import re
import sys

HEADING = "## 文書一次レビュー"
FIELDS = ("記録の置き場所", "指摘の件数", "対応の要約")


def missing_fields(body: str) -> list[str]:
    body = re.sub(r"<!--.*?-->", "", body.replace("\r\n", "\n"), flags=re.S)
    lines = body.split("\n")
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == HEADING)
    except StopIteration:
        return list(FIELDS)
    section = []
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        section.append(line)
    missing = []
    for field in FIELDS:
        if not _field_value(section, field):
            missing.append(field)
    return missing


def _field_value(section: list[str], field: str) -> str:
    # 値は同じ行に書くか、字下げした続きの行(箇条書き等)に書く。
    pattern = re.compile(rf"^(\s*)[-*]?\s*{field}\s*[::]\s*(.*)$")
    for index, line in enumerate(section):
        match = pattern.match(line)
        if not match:
            continue
        indent = len(match.group(1))
        parts = [match.group(2).strip()]
        for following in section[index + 1 :]:
            if not following.strip():
                continue
            if len(following) - len(following.lstrip()) <= indent:
                break
            parts.append(following.strip())
        return " ".join(part for part in parts if part)
    return ""


def evaluate(body: str, changed_files: list[str]) -> list[str]:
    if not any(path.startswith("docs/") for path in changed_files):
        return []
    missing = missing_fields(body)
    if not missing:
        return []
    return [f"docs/ を変える PR で、「文書一次レビュー」の欄({'・'.join(missing)})が空です(CON-019)"]


def main() -> int:
    body = os.environ.get("PR_BODY", "")
    changed = [line for line in os.environ.get("CHANGED_FILES", "").splitlines() if line]
    warnings = evaluate(body, changed)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    for warning in warnings:
        print(f"::warning::{warning}")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("## 文書一次レビューの欄\n\n")
            handle.write("\n".join(f"- ⚠ {w}" for w in warnings) if warnings else "- 問題なし")
            handle.write("\n")
    print(f"{len(warnings)} 件の警告")
    return 0


if __name__ == "__main__":
    sys.exit(main())
