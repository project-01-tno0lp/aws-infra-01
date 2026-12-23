"""ID の形式の検査(CON-008。AC-CON-008-01。基本設計書 0.1.3・8.8)。

docs/ の Markdown、テスト項目書(test-results/ の直下の Markdown)、tests/ の pytest のマーカーに現れる ID が、
決められた正規表現に合うことを確かめる。テスト項目書とマーカーでは、受け入れ基準の ID を番号付きに限る。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIREMENT = r"(?:FR|NFR)-[A-Z]+-\d{3}|CON-\d{3}"
STRICT = {
    "FR": r"FR-[A-Z]+-\d{3}",
    "NFR": r"NFR-[A-Z]+-\d{3}",
    "CON": r"CON-\d{3}",
    "TC": rf"TC-(?:{REQUIREMENT})-\d{{2}}",
    "EV": rf"EV-(?:{REQUIREMENT})-\d{{2}}",
    # AC-<要件ID> だけの形は、その要件の受け入れ基準をまとめて指す書き方として認める(docs/ だけ。cicd.md 9.4)。
    "AC": rf"AC-(?:{REQUIREMENT})(?:-\d{{2}})?",
    "ADR": r"ADR-\d{4}",
    "OPEN": r"OPEN-\d{3}",
    "RISK": r"RISK-\d{3}",
    "KF": r"KF-\d{3}",
    "BD-KF": r"BD-KF-\d{3}",
    "OD": r"OD-\d+",
    "F": r"F-\d{2}",
    "U": r"U-\d{2}",
    # 1桁は必須検証(V-1〜V-9)、2桁は必須検証(V-10〜)と照合の項目(V-01〜)、4桁は検証記録台帳の項目。
    "V": r"V-(?:[1-9]|\d{2}|\d{4})",
    "G": r"G-\d+",
    "P": r"P-\d+",
    "AB": r"AB-\d{2}",
}
# 経路 R<1桁以上>(基本設計書 8.8)と、独立レビューの指摘の番号。「R」の後に数字が続くものを対象とし、どちらにも合わなければ誤りとする。
# 指摘の番号は、R<版>-<2桁>、R<版>-CL-<2桁>(Claude)、R<版>-CX-<2桁>(Codex)の3つに限る。
ROUTE = re.compile(r"(?<![A-Za-z0-9_./-])R(\d[A-Za-z0-9-]*)")
REVIEW_FINDING = r"[1-9]\d?-(?:C[LX]-)?\d{2}"
CANDIDATE = re.compile(
    r"(?<![A-Za-z0-9_./-])(BD-KF|KF|NFR|FR|CON|TC|EV|ADR|AC|OPEN|RISK|OD|AB|F|U|V|G|P)-([A-Za-z0-9-]*)"
)
MARKER = re.compile(r"@pytest\.mark\.(requirement|acceptance|testcase)\(([^)]*)\)")
# テスト項目書は、テストケースと受け入れ基準の対応を示すため、まとめて指す形を認めない(運用者の決定。2026-12-10)。
STRICT_NUMBERED = {**STRICT, "AC": rf"AC-(?:{REQUIREMENT})-\d{{2}}"}
# マーカーには、まとめて指す形ではなく、個別の ID を書く。
MARKER_PATTERN = {
    "requirement": REQUIREMENT,
    "acceptance": rf"AC-(?:{REQUIREMENT})-\d{{2}}",
    "testcase": STRICT["TC"],
}


def check_text(text: str, label: str, numbered_ac: bool = False) -> list[str]:
    patterns = STRICT_NUMBERED if numbered_ac else STRICT
    errors = []
    for number, line in enumerate(text.splitlines(), 1):
        for match in CANDIDATE.finditer(line):
            prefix, rest = match.group(1), match.group(2).rstrip("-")
            # 拡張子が続くもの(ADR-0001-public-repository.md 等)はファイル名であり、ID ではない。
            if re.match(r"\.[a-z]+\b", line[match.end():]):
                continue
            # 数字を含まないもの(FR-INFRA・NFR-AVL 等の区分の名前、ADR-xxxx 等の置き換え用の文字列)は ID ではない。
            if not re.search(r"\d", rest):
                continue
            token = f"{prefix}-{rest}"
            if not re.fullmatch(patterns[prefix], token):
                errors.append(f"{label}:{number}: ID の形式に合わない {token}")
        for match in ROUTE.finditer(line):
            if not re.fullmatch(rf"\d+|{REVIEW_FINDING}", match.group(1)):
                errors.append(f"{label}:{number}: 経路または指摘の ID の形式に合わない R{match.group(1)}")
    return errors


def check_markers(text: str, label: str) -> list[str]:
    errors = []
    for number, line in enumerate(text.splitlines(), 1):
        for match in MARKER.finditer(line):
            kind = match.group(1)
            values = re.findall(r"[\"']([^\"']*)[\"']", match.group(2))
            if not values:
                errors.append(f"{label}:{number}: マーカー {kind} に ID がない")
            for value in values:
                if not re.fullmatch(MARKER_PATTERN[kind], value):
                    errors.append(f"{label}:{number}: マーカー {kind} の ID の形式に合わない {value}")
    return errors


def run(root: Path) -> list[str]:
    errors = []
    for path in sorted((root / "docs").rglob("*.md")):
        errors += check_text(path.read_text(encoding="utf-8"), str(path.relative_to(root)))
    for path in sorted((root / "test-results").glob("*.md")):
        errors += check_text(path.read_text(encoding="utf-8"), str(path.relative_to(root)), numbered_ac=True)
    for path in sorted((root / "tests").rglob("*.py")):
        errors += check_markers(path.read_text(encoding="utf-8"), str(path.relative_to(root)))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    errors = run(args.root)
    for error in errors:
        print(f"::error::{error}")
    print(f"{len(errors)} 件の形式の誤り")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
