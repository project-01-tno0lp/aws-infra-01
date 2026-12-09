#!/usr/bin/env bash
# CI と devcontainer の検査ツールを、版とチェックサムを固定して入れる(要件定義書 NFR-SEC-013、基本設計書 5.9.4)。
# サードパーティの GitHub Actions を増やさないため、配布元の Release のバイナリを取得して SHA-256 を照合する。
# devcontainer の Dockerfile もこのスクリプトを使い、CI と同じ版を入れる。
# 版を上げるときは、docs/detailed-design/cicd.md の「検査ツールの版の更新」の手順に従い、
# この表と cicd.md の4章の表を同時に変える。
#
# 使い方: install-tools.sh <入れる先のディレクトリ> <ツール名>...
set -euo pipefail

declare -A VERSION=(
  [gitleaks]="8.30.1"
  [actionlint]="1.7.12"
  [zizmor]="1.33.1"
  [gh]="2.106.0"
  [tflint]="0.66.0"
  [terraform]="1.17.2"
)
declare -A URL=(
  [gitleaks]="https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz"
  [actionlint]="https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz"
  [zizmor]="https://github.com/zizmorcore/zizmor/releases/download/v1.33.1/zizmor-x86_64-unknown-linux-gnu.tar.gz"
  [gh]="https://github.com/cli/cli/releases/download/v2.106.0/gh_2.106.0_linux_amd64.tar.gz"
  [tflint]="https://github.com/terraform-linters/tflint/releases/download/v0.66.0/tflint_linux_amd64.zip"
  [terraform]="https://releases.hashicorp.com/terraform/1.17.2/terraform_1.17.2_linux_amd64.zip"
)
declare -A SHA256=(
  [gitleaks]="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
  [actionlint]="8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8"
  [zizmor]="3e6a301c7a820a2501915f5a9de8c0486da82bdec7965f068477538a98743d43"
  [gh]="a476449fa9625413c54a3734eded62e9e480e49f421ff08e7f3b3879c059a033"
  [tflint]="22be11cadc25cd02401e94c0ccc91aa63467debb8485c2a755d98f4c0a9d1e2e"
  # terraform の値は、HashiCorp の署名を確かめたチェックサムの一覧(SHA256SUMS)の値(cicd.md 4.1)
  [terraform]="e6f16b2f0b137ee5729caa8c4e79a3bae4ee261acd198a1fcfa8584a6296605b"
)
# 書庫の中の実行ファイルの場所。書庫の直下にツール名で入っているものは書かない。
declare -A MEMBER=(
  [gh]="gh_2.106.0_linux_amd64/bin/gh"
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
  archive="$work_dir/$tool.archive"
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 \
    --output "$archive" "${URL[$tool]}"
  echo "${SHA256[$tool]}  $archive" | sha256sum --check --quiet
  mkdir -p "$work_dir/$tool"
  case "${URL[$tool]}" in
    *.zip) unzip -q "$archive" -d "$work_dir/$tool" ;;
    *.tar.gz) tar -xzf "$archive" -C "$work_dir/$tool" ;;
    *) echo "unknown archive type: ${URL[$tool]}" >&2; exit 2 ;;
  esac
  install -m 0755 "$work_dir/$tool/${MEMBER[$tool]:-$tool}" "$bin_dir/$tool"
  echo "installed $tool ${VERSION[$tool]}"
done
