"""ADR の書式の検査(NFR-OPS-002。AC-NFR-OPS-002-01。基本設計書 7.7.1)。

- docs/adr/ の ADR のファイル名が ADR-<4桁>-<内容>.md の形で、番号が重ならない
- 1行目の題名の番号がファイル名の番号と一致する
- 見出し(状態・背景・選択肢・決定・理由・影響・関係する要件ID)が、この順にそろっている
- 状態が、提案・採用・不採用・保留・置き換えのどれか(直後は行末か括弧)である
- docs/adr/README.md の番号の一覧(表の行)に、各 ADR が載り、リンク先のファイルがある
- README.md・template.md 以外の docs/adr/ の Markdown は、すべて ADR として名前を確かめる
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEADINGS = ("状態", "背景", "選択肢", "決定", "理由", "影響", "関係する要件ID")
STATES = ("提案", "採用", "不採用", "保留", "置き換え")
FILE_NAME = re.compile(r"ADR-(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*\.md")
TITLE = re.compile(r"# ADR-(\d{4}):\s*\S")
README_LINK = re.compile(r"\]\((ADR-\d{4}-[^)]+\.md)\)")
NOT_ADR = {"README.md", "template.md"}


def check_adr(text: str, name: str) -> list[str]:
    errors = []
    match = FILE_NAME.fullmatch(name)
    if not match:
        return [f"docs/adr/{name}: ファイル名が ADR-<4桁>-<内容>.md(内容は英小文字・数字・ハイフン)の形でない"]
    lines = text.splitlines()
    title = TITLE.match(lines[0]) if lines else None
    if not title:
        errors.append(f"docs/adr/{name}: 1行目が「# ADR-<4桁>: <題名>」の形でない")
    elif title.group(1) != match.group(1):
        errors.append(f"docs/adr/{name}: 題名の番号 ADR-{title.group(1)} がファイル名の番号と違う")
    # 見出しの名前と行番号(行末の空白は無視する)
    headings = [(line[3:].strip(), index) for index, line in enumerate(lines) if line.startswith("## ")]
    found = [name for name, _ in headings]
    positions = []
    for heading in HEADINGS:
        if heading not in found:
            errors.append(f"docs/adr/{name}: 見出し「## {heading}」がない")
        else:
            positions.append(found.index(heading))
    if len(positions) == len(HEADINGS) and positions != sorted(positions):
        errors.append(f"docs/adr/{name}: 見出しの順が {'・'.join(HEADINGS)} でない")
    if "状態" in found:
        start = dict(headings)["状態"] + 1
        body = next((line.strip() for line in lines[start:] if line.strip()), "")
        # 「採用予定」等を通さないよう、状態の値の直後は行末か括弧(全角・半角)に限る
        if not re.fullmatch(rf"(?:{'|'.join(STATES)})(?:[(\uff08].*)?", body):
            errors.append(f"docs/adr/{name}: 状態が {'・'.join(STATES)} のどれかで始まっていない")
    return errors


def check_readme(text: str, names: list[str], adr_dir: Path) -> list[str]:
    errors = []
    # 番号の一覧の表の行だけを数える(本文の中のリンクは数えない)
    linked = [target for line in text.splitlines() if line.startswith("| [ADR-") for target in README_LINK.findall(line)]
    for name in names:
        if name not in linked:
            errors.append(f"docs/adr/README.md: {name} が番号の一覧に載っていない")
    for target in linked:
        if not (adr_dir / target).is_file():
            errors.append(f"docs/adr/README.md: リンク先 {target} がない")
    return errors


def run(root: Path) -> list[str]:
    adr_dir = root / "docs" / "adr"
    if not adr_dir.is_dir():
        return ["docs/adr/ がない"]
    errors = []
    names = sorted(path.name for path in adr_dir.glob("*.md") if path.name not in NOT_ADR)
    numbers: dict[str, str] = {}
    for name in names:
        errors += check_adr((adr_dir / name).read_text(encoding="utf-8"), name)
        if not FILE_NAME.fullmatch(name):
            continue
        number = name[4:8]
        if number in numbers:
            errors.append(f"docs/adr/{name}: 番号 ADR-{number} が {numbers[number]} と重なる")
        numbers.setdefault(number, name)
    readme = adr_dir / "README.md"
    if not readme.is_file():
        errors.append("docs/adr/README.md がない")
    else:
        errors += check_readme(readme.read_text(encoding="utf-8"), names, adr_dir)
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    errors = run(args.root)
    for error in errors:
        print(f"::error::{error}")
    print(f"{len(errors)} 件の書式の誤り")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
