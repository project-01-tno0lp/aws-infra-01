"""運用者が決めた数値の照合(CON-021。AC-CON-021-01。基本設計書 7.7.5)。

config/operator-values.yaml の各行について、次の2つを確かめる。
- 比べ方1:docs/requirements/REQ-008_制約事項_開発規約.md の付録Aの表に、`appendix.item` の項目があり、その値の欄に
  `appendix.text` がそのまま含まれ、`text` の中に `value` の数(並びなら各数を順に)が現れる。
- 比べ方2:`used_in` の各ファイルの値(tfvars の変数、または YAML のキー)が `value` と一致する。

ジョブのログとサマリーには、キーと不一致の種類だけを書き、値を書かない(7.7.5)。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from mini_yaml import UnsupportedYaml, loads

LIST_FILE = Path("config/operator-values.yaml")
REQUIREMENTS = Path("docs/requirements/REQ-008_制約事項_開発規約.md")
APPENDIX_HEADING = "## 付録A."
KEY = re.compile(r"[a-z][a-z0-9_]*")
REQUIREMENT_ID = re.compile(r"[A-Z]+(?:-[A-Z]+)*-\d{3}")
TFVARS_LINE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(.*?)\s*(?:#.*)?$")


def parse_appendix(text: str) -> dict[str, tuple[str, str]]:
    """付録Aの表の「項目 → (値の欄, 記載した要件の欄)」を返す。"""
    rows: dict[str, tuple[str, str]] = {}
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.startswith(APPENDIX_HEADING)
            continue
        if not inside or not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0] in ("項目", "") or set(cells[0]) <= {"-", ":"}:
            continue
        rows[cells[0]] = (cells[1], cells[2])
    return rows


def as_numbers(value: object) -> list[Decimal] | None:
    """数、または数の並びを Decimal の並びにする。数でなければ None を返す。"""
    items = value if isinstance(value, list) else [value]
    if not items:
        return None
    numbers = []
    for item in items:
        if not isinstance(item, str):
            return None
        try:
            numbers.append(Decimal(item.strip().strip('"')))
        except InvalidOperation:
            return None
    return numbers


def numbers_in_order(numbers: list[Decimal], text: str) -> bool:
    """各数が、この順に、ほかの数の一部ではない形で現れるか。付録Aの「2,000字」のような桁区切りも認める。"""
    position = 0
    for number in numbers:
        forms = "|".join(re.escape(form) for form in {format(number, "f"), format(number, ",f")})
        found = re.compile(rf"(?<![\d.,])(?:{forms})(?![\d,]|\.\d)").search(text, position)
        if not found:
            return False
        position = found.end()
    return True


def read_tfvars(text: str, variable: str) -> object | None:
    """tfvars の1行の `変数 = 数` または `変数 = [数, ...]` を読む。見つからなければ None を返す。"""
    for line in text.splitlines():
        match = TFVARS_LINE.match(line)
        if not match or match.group(1) != variable:
            continue
        raw = match.group(2)
        if raw.startswith("[") and raw.endswith("]"):
            return [part.strip() for part in raw[1:-1].split(",") if part.strip()]
        return raw
    return None


def read_yaml_key(text: str, dotted: str) -> object | None:
    node: object = loads(text)
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def check_entry(entry: object, index: int, appendix: dict[str, tuple[str, str]], root: Path) -> list[str]:
    if not isinstance(entry, dict):
        return [f"{index + 1}件目: マッピングでない"]
    key = entry.get("key")
    if not isinstance(key, str) or not KEY.fullmatch(key):
        return [f"{index + 1}件目: key が英小文字・数字・_ の形でない"]
    errors = []
    numbers = as_numbers(entry.get("value"))
    if numbers is None:
        errors.append(f"{key}: value が数、または数の並びでない")
    requirement = entry.get("requirement")
    if not isinstance(requirement, str) or not REQUIREMENT_ID.fullmatch(requirement):
        errors.append(f"{key}: requirement が要件IDの形でない")
    spec = entry.get("appendix")
    if not isinstance(spec, dict) or not isinstance(spec.get("item"), str) or not isinstance(spec.get("text"), str):
        errors.append(f"{key}: appendix に item と text がない")
    elif spec["item"] not in appendix:
        errors.append(f"{key}: 付録Aに項目がない")
    elif spec["text"] not in appendix[spec["item"]][0]:
        errors.append(f"{key}: 付録Aの値と一致しない")
    elif numbers is not None and not numbers_in_order(numbers, spec["text"]):
        errors.append(f"{key}: value が appendix.text の数と一致しない")
    if (
        isinstance(requirement, str)
        and isinstance(spec, dict)
        and spec.get("item") in appendix
        and requirement not in re.findall(r"[A-Z]+(?:-[A-Z]+)*-\d{3}", appendix[spec["item"]][1])
    ):
        errors.append(f"{key}: requirement が付録Aの「記載した要件」にない")
    uses = entry.get("used_in")
    if not isinstance(uses, list) or not uses:
        errors.append(f"{key}: used_in がない")
        return errors
    for use in uses:
        errors.extend(check_use(key, use, numbers, root))
    return errors


def check_use(key: str, use: object, numbers: list[Decimal] | None, root: Path) -> list[str]:
    if not isinstance(use, dict) or not isinstance(use.get("path"), str):
        return [f"{key}: used_in の行に path がない"]
    path = use["path"]
    if path.startswith("/") or ".." in Path(path).parts:
        return [f"{key}: used_in の path がリポジトリの中の相対パスでない"]
    file = root / path
    if not file.is_file():
        return [f"{key}: 使う場所のファイルがない({path})"]
    text = file.read_text(encoding="utf-8")
    if path.endswith(".tfvars") and isinstance(use.get("variable"), str):
        actual = read_tfvars(text, use["variable"])
    elif path.endswith((".yaml", ".yml")) and isinstance(use.get("key"), str):
        try:
            actual = read_yaml_key(text, use["key"])
        except UnsupportedYaml:
            return [f"{key}: 使う場所の YAML を読めない({path})"]
    else:
        return [f"{key}: used_in は tfvars と variable、または YAML と key の組にする({path})"]
    if actual is None:
        return [f"{key}: 使う場所に変数・キーがない({path})"]
    if numbers is not None and as_numbers(actual) != numbers:
        return [f"{key}: 使う場所の値と一致しない({path})"]
    return []


def run(root: Path) -> list[str]:
    try:
        data = loads((root / LIST_FILE).read_text(encoding="utf-8"))
    except (OSError, UnsupportedYaml) as error:
        return [f"{LIST_FILE}: 読めない({type(error).__name__})"]
    if not isinstance(data, dict) or not isinstance(data.get("values"), list):
        return [f"{LIST_FILE}: 最上位に values の並びがない"]
    appendix = parse_appendix((root / REQUIREMENTS).read_text(encoding="utf-8"))
    if not appendix:
        return [f"{REQUIREMENTS}: 付録Aの表を読めない"]
    errors = []
    seen: set[str] = set()
    for index, entry in enumerate(data["values"]):
        errors.extend(check_entry(entry, index, appendix, root))
        key = entry.get("key") if isinstance(entry, dict) else None
        if isinstance(key, str):
            if key in seen:
                errors.append(f"{key}: key が重なっている")
            seen.add(key)
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    errors = run(args.root)
    for error in errors:
        print(f"::error::{error}")
    print(f"{len(errors)} 件の不一致")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("## 運用者が決めた数値の照合\n\n")
            out.write("".join(f"- {error}\n" for error in errors) or "不一致なし\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
