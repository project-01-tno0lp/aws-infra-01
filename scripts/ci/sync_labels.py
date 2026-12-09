"""ラベルの定義(.github/labels.yml)をリポジトリに同期する(基本設計書 7.3.1)。

既定は確認だけ(変更の予定を表示する)。--apply を付けたときだけ、ラベルを作成・更新する。
定義にないラベルは消さず、一覧に表示する。gh コマンドの認証(PAT)を使う。CI では使わない。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import mini_yaml

COLOR = re.compile(r"[0-9a-f]{6}")
MAX_DESCRIPTION = 100


def load_labels(text: str) -> tuple[list[dict], list[str]]:
    data = mini_yaml.loads(text)
    labels = data.get("labels") if isinstance(data, dict) else None
    if not isinstance(labels, list) or not labels:
        return [], ["labels.yml: labels の一覧がない"]
    errors, names = [], set()
    for index, label in enumerate(labels):
        where = f"labels.yml: {index + 1} 番目"
        if not isinstance(label, dict) or set(label) != {"name", "color", "description"}:
            errors.append(f"{where}: name・color・description の3つだけを書く")
            continue
        if not label["name"] or label["name"] in names:
            errors.append(f"{where}: 名前が空か重複している")
        names.add(label["name"])
        if not COLOR.fullmatch(str(label["color"])):
            errors.append(f"{where}: 色は小文字の16進数6桁で書く")
        if len(str(label["description"])) > MAX_DESCRIPTION:
            errors.append(f"{where}: 説明が {MAX_DESCRIPTION} 文字を超える")
    return labels, errors


def plan(wanted: list[dict], existing: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    current = {label["name"]: label for label in existing}
    create, update = [], []
    for label in wanted:
        found = current.get(label["name"])
        if found is None:
            create.append(label)
        elif found.get("color", "").lower() != label["color"] or (found.get("description") or "") != label["description"]:
            update.append(label)
    names = {label["name"] for label in wanted}
    extra = sorted(name for name in current if name not in names)
    return create, update, extra


def gh(args: list[str]) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def fetch_labels(repo: str) -> list[dict]:
    # gh の版に依らないよう、--paginate ではなくページを順に読む。
    labels, page = [], 1
    while True:
        batch = json.loads(gh(["api", f"repos/{repo}/labels?per_page=100&page={page}"]))
        labels += batch
        if len(batch) < 100:
            return labels
        page += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="<所有者>/<リポジトリ>")
    parser.add_argument("--file", type=Path, default=Path(".github/labels.yml"))
    parser.add_argument("--apply", action="store_true", help="作成・更新を実行する")
    args = parser.parse_args(argv)
    wanted, errors = load_labels(args.file.read_text(encoding="utf-8"))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    existing = fetch_labels(args.repo)
    create, update, extra = plan(wanted, existing)
    for label in create:
        print(f"作成: {label['name']}")
    for label in update:
        print(f"更新: {label['name']}")
    for name in extra:
        print(f"定義にない(消さない): {name}")
    if not args.apply:
        print("確認だけ(--apply を付けると作成・更新する)")
        return 0
    for label in create:
        gh(["api", "--method", "POST", f"repos/{args.repo}/labels",
            "-f", f"name={label['name']}", "-f", f"color={label['color']}", "-f", f"description={label['description']}"])
    for label in update:
        gh(["api", "--method", "PATCH", f"repos/{args.repo}/labels/{quote(label['name'], safe='')}",
            "-f", f"color={label['color']}", "-f", f"description={label['description']}"])
    print(f"作成 {len(create)} 件、更新 {len(update)} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
