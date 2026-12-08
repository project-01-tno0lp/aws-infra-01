#!/usr/bin/env bash
# CI の検査ツールを、版とチェックサムを固定して入れる(要件定義書 NFR-SEC-013、基本設計書 5.9.4)。
# サードパーティの GitHub Actions を増やさないため、配布元の Release のバイナリを取得して SHA-256 を照合する。
# 版を上げるときは、docs/detailed-design/cicd.md の「検査ツールの版の更新」の手順に従い、
# この表と cicd.md の4章の表を同時に変える。
#
# 使い方: install-tools.sh <入れる先のディレクトリ> <ツール名>...
set -euo pipefail

declare -A VERSION=(
  [gitleaks]="8.30.1"
  [actionlint]="1.7.12"
  [zizmor]="1.33.1"
)
declare -A URL=(
  [gitleaks]="https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz"
  [actionlint]="https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz"
  [zizmor]="https://github.com/zizmorcore/zizmor/releases/download/v1.33.1/zizmor-x86_64-unknown-linux-gnu.tar.gz"
)
declare -A SHA256=(
  [gitleaks]="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
  [actionlint]="8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8"
  [zizmor]="3e6a301c7a820a2501915f5a9de8c0486da82bdec7965f068477538a98743d43"
)

if [[ $# -lt 2 ]]; then
  echo "usage: $0 <bin-dir> <tool>..." >&2
  exit 2
fi

bin_dir="$1"
shift
mkdir -p "$bin_dir"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

for tool in "$@"; do
  if [[ -z "${URL[$tool]:-}" ]]; then
    echo "unknown tool: $tool" >&2
    exit 2
  fi
  archive="$work_dir/$tool.tar.gz"
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 \
    --output "$archive" "${URL[$tool]}"
  echo "${SHA256[$tool]}  $archive" | sha256sum --check --quiet
  mkdir -p "$work_dir/$tool"
  tar -xzf "$archive" -C "$work_dir/$tool"
  install -m 0755 "$work_dir/$tool/$tool" "$bin_dir/$tool"
  echo "installed $tool ${VERSION[$tool]}"
done
