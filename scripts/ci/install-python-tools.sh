#!/usr/bin/env bash
# Python で書かれた検査ツール(Checkov・pre-commit)を、ハッシュ付きのロックファイルから入れる(要件定義書 NFR-SEC-013(5))。
# ツールごとに別の venv を作り、依存が混ざらないようにする。devcontainer の Dockerfile もこのスクリプトを使い、CI と同じ版を入れる。
# ロックの作り直しは docs/detailed-design/cicd.md 11章の手順による。
#
# 使い方: install-python-tools.sh <venv を置くディレクトリ> <実行ファイルを置くディレクトリ> <ツール名>...
set -euo pipefail

if [[ $# -lt 3 ]]; then
  echo "usage: $0 <venv-root> <bin-dir> <tool>..." >&2
  exit 2
fi

venv_root="$1"
bin_dir="$2"
shift 2
lock_dir="$(cd "$(dirname "$0")" && pwd)/requirements"
mkdir -p "$venv_root" "$bin_dir"

for tool in "$@"; do
  lock="$lock_dir/$tool.txt"
  if [[ ! -f "$lock" ]]; then
    echo "unknown tool: $tool" >&2
    exit 2
  fi
  python3 -m venv "$venv_root/$tool"
  # --require-hashes で一覧にないハッシュを拒み、--no-deps でロックの外の依存を解決させない。
  "$venv_root/$tool/bin/pip" install --quiet --no-cache-dir --disable-pip-version-check \
    --require-hashes --no-deps --only-binary :all: -r "$lock"
  # --no-deps では足りない依存に気付けないため、入れた後に依存がそろっていることを確かめる。
  "$venv_root/$tool/bin/pip" check --disable-pip-version-check
  ln -sf "$venv_root/$tool/bin/$tool" "$bin_dir/$tool"
  echo "installed $tool $("$bin_dir/$tool" --version | tail -n 1)"
done
