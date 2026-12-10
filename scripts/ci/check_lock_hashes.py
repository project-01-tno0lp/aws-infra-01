"""`.terraform.lock.hcl` の複数のプラットフォームのハッシュの検査(NFR-SEC-013(6)。AC-NFR-SEC-013-03)。

ルートモジュールごとに、ロックファイルの各プロバイダーの `hashes` に、`h1:` のハッシュが
必要なプラットフォームの数以上あることを確かめる。

`h1:` は、プロバイダーの配布物を展開した中身のハッシュで、プラットフォームごとに1つ記録される
(`terraform providers lock -platform=...` で指定した数だけ入る)。ハッシュはプラットフォームの名前を
持たないため、この検査は数だけを確かめ、どのプラットフォームの分かは確かめない
(docs/detailed-design/cicd.md 11.1)。`zh:` は、レジストリが公開するすべてのプラットフォームの
zip のハッシュで、1つのプラットフォームで init しただけでもすべて入るため、数えない。

ログには、ファイルのパスとプロバイダーの名前と数だけを書き、ハッシュの値を書かない。
terraform_check.sh が、ルートモジュールごとに `terraform init -lockfile=readonly` の後に呼ぶ。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# 基本設計書 1.1.5 のルートモジュール(terraform_check.sh と同じ)
ROOTS = ("org", "bootstrap", "environments")
LOCK_FILE = ".terraform.lock.hcl"
# lock を作るときに指定するプラットフォーム(NFR-SEC-013(6) の2つに、運用者の PC と devcontainer の分を加えた)
PLATFORMS = ("linux_amd64", "linux_arm64", "darwin_arm64", "windows_amd64")

PROVIDER = re.compile(r'^provider\s+"([^"]+)"\s*\{$')
# provider のブロックの中で許す属性(Terraform が書くもの)。ほかの行は読めないとして失敗にする。
ATTRIBUTE = re.compile(r'^(?:version|constraints)\s*=\s*"[^"]*"$')
HASHES_START = re.compile(r"^hashes\s*=\s*\[(.*)$")
# hashes の並びの中の行:引用符で囲んだ値(コンマ区切り)と、閉じ括弧だけ
HASH_ITEMS = re.compile(r'^\s*(?:"[^"]*"\s*,?\s*)*(\])?\s*$')
QUOTED = re.compile(r'"([^"]*)"')


def strip_comment(line: str) -> str:
    """コメントを除く。`h1:` の値は base64 で `//` を含み得るため、`//` は行頭のものだけを除く。
    `#` は、ロックファイルの文字列(アドレス・版・ハッシュ)に現れないため、行の途中のものも除く。"""
    line = line.strip()
    if line.startswith("//"):
        return ""
    return line.split("#", 1)[0].strip()


def parse_lock(text: str) -> tuple[dict[str, list[str]], list[str]]:
    """「プロバイダー → hashes の文字列の並び」と、読めなかった箇所の一覧を返す。

    Terraform が書く形だけを読む。provider のブロックの中では、`version`・`constraints`・
    `hashes = [` から `]` までの並び(引用符で囲んだ値だけ)・閉じ括弧・空行・コメントだけを許し、
    ほかの行は読めない箇所として返す。`hashes` がないプロバイダーは、空の並びとして返す。
    """
    providers: dict[str, list[str]] = {}
    errors: list[str] = []
    current: str | None = None
    in_hashes = False

    def take_items(provider: str, number: int, items: str) -> bool:
        """並びの値を加え、並びが閉じたかを返す。値と閉じ括弧のほかがあれば読めない箇所にする。"""
        match = HASH_ITEMS.match(items)
        if not match:
            errors.append(f"{number}行目: hashes の並びに読めない値がある")
            return "]" in items
        providers[provider] += QUOTED.findall(items)
        return match.group(1) is not None

    for number, raw in enumerate(text.splitlines(), start=1):
        line = strip_comment(raw)
        if not line:
            continue
        if in_hashes and current is not None:
            in_hashes = not take_items(current, number, line)
            continue
        if current is None:
            match = PROVIDER.match(line)
            if match:
                current = match.group(1)
                if current in providers:
                    errors.append(f"{number}行目: プロバイダー {current} が重なる")
                providers[current] = []
            else:
                errors.append(f"{number}行目: provider のブロックの外に読めない行がある")
            continue
        if line == "}":
            current = None
            continue
        if ATTRIBUTE.match(line):
            continue
        match = HASHES_START.match(line)
        if match:
            in_hashes = not take_items(current, number, match.group(1))
            continue
        errors.append(f"{number}行目: provider {current} のブロックに読めない行がある")
    if in_hashes:
        errors.append("hashes の並びが閉じていない")
    elif current is not None:
        errors.append(f"プロバイダー {current} のブロックが閉じていない")
    return providers, errors


def check_lock(text: str, name: str, required: int = len(PLATFORMS)) -> list[str]:
    providers, errors = parse_lock(text)
    messages = [f"{name}: {error}" for error in errors]
    if not providers and not errors:
        messages.append(f"{name}: プロバイダーがない")
    for provider, hashes in providers.items():
        count = len({value for value in hashes if value.startswith("h1:")})
        if count < required:
            messages.append(f"{name}: {provider} の h1: のハッシュが {count} 個(必要な数は {required})")
    return messages


def run(repo: Path, roots: tuple[str, ...] = ROOTS) -> tuple[list[str], int]:
    """(誤りの一覧, 確かめたロックファイルの数)を返す。.tf がないルートモジュールは飛ばす。"""
    errors: list[str] = []
    checked = 0
    for root in roots:
        directory = repo / root
        if not any(directory.glob("*.tf")):
            print(f"skip: {root}(.tf がない)")
            continue
        lock = directory / LOCK_FILE
        name = f"{root}/{LOCK_FILE}"
        if not lock.is_file():
            errors.append(f"{name} がない")
            continue
        checked += 1
        errors += check_lock(lock.read_text(encoding="utf-8"), name)
    return errors, checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("roots", nargs="*", default=list(ROOTS), help="ルートモジュール(既定は org bootstrap environments)")
    args = parser.parse_args(argv)
    for root in args.roots:
        if root not in ROOTS:
            parser.error(f"ルートモジュールでない: {root}")
    errors, checked = run(args.repo, tuple(args.roots))
    for error in errors:
        print(f"::error::{error}")
    print(f"checked lock files: {checked}, {len(errors)} 件の誤り(必要なプラットフォーム: {', '.join(PLATFORMS)})")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
