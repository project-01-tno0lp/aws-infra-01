#!/usr/bin/env bash
# Terraform の決定論的テスト(基本設計書 5.2.2)。AWS に接続しない検査だけを行う。
# fmt はリポジトリ全体、それ以外はルートモジュールごとに行う。まだないルートモジュールは飛ばす。
# 対象と検査の内容は docs/detailed-design/cicd.md 11章による。
#
# 使い方: terraform_check.sh(リポジトリの最上位で実行する)
set -euo pipefail

# 基本設計書 1.1.5 のルートモジュール
roots=(org bootstrap environments)
config="$PWD/.tflint.hcl"

echo "::group::terraform fmt"
terraform fmt -check -recursive -diff -no-color
echo "::endgroup::"

# プラグインが入っていれば何もしない(devcontainer ではイメージのビルドの時に入れてある)。
# GITHUB_TOKEN は、プラグインの取得の API の回数の制限を避けるためだけに使い、ほかのツールには渡さない。
token="${GITHUB_TOKEN:-}"
unset GITHUB_TOKEN
GITHUB_TOKEN="$token" tflint --init --config="$config" --no-color
unset token

checked=0
for root in "${roots[@]}"; do
  if ! compgen -G "$root/*.tf" >/dev/null; then
    echo "skip: $root(.tf がない)"
    continue
  fi
  checked=$((checked + 1))
  echo "::group::$root"
  # 依存のロックファイル(.terraform.lock.hcl)を必須にし、ハッシュの合わないプロバイダーを入れない。
  terraform -chdir="$root" init -backend=false -input=false -lockfile=readonly -no-color
  # init は今のプラットフォームのハッシュしか照らさないため、ほかのプラットフォームのハッシュの数を別に確かめる(AC-NFR-SEC-013-03)。
  python3 scripts/ci/check_lock_hashes.py "$root"
  terraform -chdir="$root" validate -no-color
  tflint --chdir="$root" --config="$config" --no-color
  if compgen -G "$root/tests/*.tftest.hcl" >/dev/null; then
    terraform -chdir="$root" test -no-color
  fi
  # Prisma Cloud から何も取得しない(API キーも渡さない。基本設計書 2.10 の F-12)。
  checkov --directory "$root" --framework terraform --quiet --compact --skip-download
  echo "::endgroup::"
done
echo "checked root modules: $checked"
