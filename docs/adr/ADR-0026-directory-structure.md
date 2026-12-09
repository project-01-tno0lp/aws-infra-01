# ADR-0026: 両リポジトリのディレクトリ構成

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(両リポジトリに関わる判断。基本設計書 7.7.1)

## 状態
採用

## 背景
- 基本設計書 1.1.5 は、両リポジトリの Terraform のディレクトリ構成を、この ADR の案として決めた(基本設計書 10.4)。
- 使い捨てる層(dev・stg・prod)は、環境の違いを値と state のキーだけで表す必要がある(CON-009)。
- フェーズ0で、チーム1の Claude Code が動く devcontainer の設定を、リポジトリに置く必要が出た。基本設計書 1.1.5 の構成には `.devcontainer/` がない。
- 基本設計書 7.7.2 は、詳細設計書のファイル名を一覧で決め、一覧にない単位を加える場合は先に基本設計書を改版するとしている。PR #5 で置いた `docs/detailed-design/devcontainer.md` は、この一覧にない。

## 選択肢
- 使い捨てる層の構成
  - A(採用):1つのルートモジュール(`environments/`)にし、環境の違いを `environments/<env>/terraform.tfvars` と state のキーだけで表す。
  - B:環境ごとにルートモジュールを複製する。
- devcontainer の設定
  - A(採用):`.devcontainer/` をコミットし、PR とレビューを経て変える。
  - B:コミットせず、運用者が手元だけで管理する。
- `devcontainer.md` の扱い(改版まで)
  - A(採用):今の名前のまま置き、運用者が次の改版で 7.7.2 の一覧に加える。
  - B:中身を一覧にあるファイル(`security.md`・`cicd.md`)に移す。

## 決定
- 両リポジトリのディレクトリ構成は、基本設計書 1.1.5 のとおりとする。
- aws-infra-01 は、1.1.5 の構成に加えて、ルートに次を置く。
  - `.devcontainer/`:チーム1の devcontainer の設定(運用者の決定。2026-12-08)。中身は `docs/detailed-design/devcontainer.md`。
  - `.claude/`・`CLAUDE.md`・`AGENTS.md`:エージェント向けの指示書と設定(基本設計書 7.4)。
  - `.gitleaks.toml`・`.pre-commit-config.yaml`・`.gitignore`・`.gitattributes`:検査とリポジトリの設定(基本設計書 5.2.1・8.7)。
  - `scripts/ci/`:CI の検査のスクリプト(`docs/detailed-design/cicd.md`)。1.1.5 の `scripts/` の説明(否定テスト・運用者の確認・設定値の検査・図の生成)に、CI の検査を加えたもの。
  - `tests/`(pytest・`terraform test` の共通部分)、`test-results/`(テスト項目書と CI が書く結果)、`reviews/`(否定テスト・運用者の確認・Claude Code の確認の記録):できるフェーズで置く(要件定義書 4.2、基本設計書 8 章)。
- 上の一覧にないものをルートに置くときは、この ADR を直す PR を出す。
- aws-app-01 のルートに置くもの(`.devcontainer/` 等)は、aws-app-01 の詳細設計で決める。
- `docs/detailed-design/devcontainer.md` は、今の名前のまま置く。運用者が次の改版で基本設計書 7.7.2 の一覧に加える(運用者の決定。2026-12-09。正本の改版の依頼は aws-infra-01 の Issue #10)。
  - 詳細設計書のファイル名の CI の検査(AC-NFR-OPS-007-01)を作るときは、改版が済むまで `devcontainer.md` を例外として扱い、検査のスクリプトにその理由(この ADR)を書く。改版が済んだら例外を外す。

## 理由
- 使い捨てる層を1つのルートモジュールにするのは、環境ごとに複製するとコードが環境の間で食い違い、stg・prod の plan で確かめる意味が薄れるためである(基本設計書 1.1.5)。
- `.devcontainer/` は、Claude Code の通信の制限と、マウントする認証情報を決める。コミットしない場合、これらの変更がレビューを経ずに効く。コミットすれば、PR の説明の冒頭で必ず示すファイル(cicd.md 7章)として、運用者が確かめられる。
- devcontainer は、devcontainer のイメージ・通信の制限・認証情報の置き場所という独立した単位であり、`security.md`(IAM・SCP 等の AWS の設計)や `cicd.md`(ワークフロー)に混ぜると、どちらの文書も読みにくくなる。

## 影響
- `.devcontainer/` の変更は、ほかの検査の基盤と同じく、PR の説明の冒頭に書く(CLAUDE.md 2章、AGENTS.md)。Claude Code が `.devcontainer/` を編集するときは、運用者の確認に回る(cicd.md 8.2)。
- 基本設計書 1.1.5 と 7.7.2 は、運用者が次の改版で直す(Issue #10)。
- aws-app-01 の構成は aws-app-01 の詳細設計で具体化する。この ADR は aws-app-01 の Terraform の構成(1.1.5)だけを決める。

## 関係する要件ID
CON-009、NFR-OPS-007、NFR-SEC-008、CON-004
