# aws-infra-01

project-01 の AWS 基盤(Organization のガードレール、共有の土台、各環境のネットワーク等)を Terraform で管理するリポジトリ。アプリケーションは別のリポジトリ(aws-app-01)が扱う。

## 全体像

### アーキテクチャ図

![アーキテクチャ図](docs/diagrams/architecture-overview.svg)

設計の全体像(基本設計書 v1.2 時点の計画)である。実際に作ったものを示す現況図(`aws-current.svg`。フェーズ1b からスクリプトで生成する)ではない。

### 体制図

![体制図](docs/diagrams/team-overview.svg)

上半分が開発時の AI チーム(チーム1・チーム2の統括(main)・実装担当・レビュー担当と、Codex・運用者)、下半分が稼働時にアプリの中で動く6つの AI 担当である。受付の仕組み(UsageGuard)はコードであり、6つの担当に含めない。チーム1の構成は確定している(ADR-0048)。チーム2の構成は案であり、決まったら図を直す。要件定義書の「チーム構成図」(`agent-team.svg`。フェーズ1b からスクリプトで生成する、アプリの中の6役の図)とは別の、手作業の全体図である。

図に埋め込んだフォントは、Noto Sans CJK JP(SIL Open Font License 1.1)と DejaVu Sans Mono(Bitstream Vera のライセンス。DejaVu の変更部分は public domain)である。著作権の表示とライセンスの文は、埋め込んだフォントの中に残してある。

チーム1の構成は [docs/development-team.md](docs/development-team.md) による。チーム2の構成は、チーム2の作業を始めるときに運用者が決める。

この2つの図は、運用者が手作業(draw.io 等)で作り、直す。フェーズ6を待たずに置き、要件定義書・基本設計書を改版するたびに直す。スクリプトで生成して CI で差分を検査する図(FR-OPS-011)の対象ではない(Issue #10 の No.28)。図の内容の正本は、基本設計書 1章(アカウントと層、経路)・2章(ネットワーク)・7.5(レビューの経路)である。

## 文書

| 文書 | 内容 |
|---|---|
| [要件定義書](docs/requirements.md) | 要件の正本 |
| [基本設計書](docs/basic-design.md) | 設計の正本 |
| [詳細設計書](docs/detailed-design/) | 領域ごとの詳細設計(例:[CI/CD](docs/detailed-design/cicd.md)) |
| [フェーズの記録](docs/phase-log.md) | 各フェーズの開始・締めの日付 |

## 作業の進め方
- 実装は Claude Code、コード一次レビューは Codex、最終レビューと承認・マージ・apply は運用者が行う。
- AI エージェント向けの指示:
  - [共通安全ルール(正本)](docs/agent-safety-rules.md)
  - [CLAUDE.md](CLAUDE.md)(Claude Code)
  - [AGENTS.md](AGENTS.md)(Codex)
- main への変更は PR だけで行い、必須ステータスチェック(`required`・`security-required`)と運用者の承認を経る。

## 公開リポジトリとしての注意
このリポジトリは public である。アカウントID・組織ID・ARN・IP アドレス・バケット名・ドメイン名・メールアドレス・シークレットをコミットしない。環境固有の値は、コミットしない設定ファイル(`*.local.tfvars`・`backend.hcl`)か GitHub の Secret から渡す。
