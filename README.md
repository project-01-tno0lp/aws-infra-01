# aws-infra-01

project-01 の AWS 基盤(Organization のガードレール、共有の土台、各環境のネットワーク等)を Terraform で管理するリポジトリ。アプリケーションは別のリポジトリ(aws-app-01)が扱う。

## 全体像

### アーキテクチャ図

![アーキテクチャ図](docs/diagrams/architecture-overview.svg)

設計の全体像(基本設計書 v1.2 時点の計画)である。実際に作ったものを示す現況図(`aws-current.svg`。フェーズ1b からスクリプトで生成する)ではない。

### 体制図

![体制図](docs/diagrams/team-overview.svg)

上半分は開発時の体制(チーム1・チーム2の統括(main)・実装担当・レビュー担当、社外の Codex、運用者)、下半分は稼働時にアプリの中で動く6つの AI 担当を示す。受付の仕組み(UsageGuard)はコードで動くため、6つの担当には含めない。チーム1の構成は確定している(ADR-0048)。チーム2の構成は案のため、決まり次第、図を更新する。要件定義書の「チーム構成図」(`agent-team.svg`。アプリの中の6つの担当を、フェーズ1b からスクリプトで生成する図)とは別の全体図である。

チーム1の構成は [docs/development-team.md](docs/development-team.md) に基づく。チーム2の構成は、チーム2の作業を始めるときに運用者が決める。

アーキテクチャ図と体制図は運用者が管理する。フェーズ0で作成し、要件定義書・基本設計書を改版するたびに更新する。スクリプトで生成して CI で差分を検査する図(FR-OPS-011)の対象ではない(Issue #10 の No.28)。図の内容の正本は、基本設計書の1章(アカウントと層、経路)、2章(ネットワーク)、7.5(レビューの経路)である。

### 変更を AWS に反映するまでの流れ

![変更を AWS に反映するまでの流れ](docs/diagrams/approval-flow.svg)

AI の実装から、自動の検査、人間の承認を経て AWS に反映するまでの段階と、それぞれの担い手を示す。

### 承認とデプロイの流れ(詳細)

![承認とデプロイの流れ(詳細)](docs/diagrams/governance-sequence.svg)

上の流れを、運用者・Claude Code・GitHub・Codex 等の間のやり取りの順に詳しく示す。

### 想定するリスクと多層防御

![想定するリスクと多層防御](docs/diagrams/threat-defense.svg)

想定するリスクごとに、指示書・開発環境・GitHub・AWS(IAM・SCP・予算)・人間の判断の各層でどう防ぐかを示す。

この3つの図は、基本設計書 v1.2 の設計に基づくもの(開発チームの点検役等は、その後の ADR-0048 による)で、現況(実際に作ったもの)を示す図ではない。図の中の括弧内は、導入する予定のフェーズである。

この3つの図も、アーキテクチャ図・体制図と同じく運用者が管理し、要件定義書・基本設計書を改版するたびに更新する。スクリプトで生成して CI で差分を検査する図(FR-OPS-011)の対象ではない。

### 図に埋め込んだフォント

体制図と、上の3つの図に埋め込んだフォントは Noto Sans CJK JP(SIL Open Font License 1.1)である。体制図は DejaVu Sans Mono(Bitstream Vera のライセンス。DejaVu の変更部分は public domain)も埋め込んでいる。アーキテクチャ図はフォントを埋め込まず、閲覧する環境のフォントで表示する。著作権の表示とライセンスの文は、埋め込んだフォントの中に残している。

## 文書

| 文書 | 内容 |
|---|---|
| [要件定義書](docs/requirements.md) | 要件の正本 |
| [基本設計書](docs/basic-design.md) | 設計の正本 |
| [詳細設計書](docs/detailed-design/) | 領域ごとの詳細設計(例:[CI/CD](docs/detailed-design/cicd.md)) |
| [フェーズの記録](docs/phase-log.md) | 各フェーズの開始・締めの日付 |

### 運用者向け(人が読むための版)

正本を、人が読んで全体を理解するために書き直した参考資料である。正本と内容に差がある場合は、正本を優先する。AI(Claude Code・Codex)の作業の根拠にはしない。

| 文書 | 内容 |
|---|---|
| [要件定義書(標準版)](docs/operator/requirements-standard.md) | 要件定義書 v1.2 を、一般的な企業の粒度に合わせて書き直したもの |
| [基本設計書(標準版)](docs/operator/basic-design-standard.md) | 基本設計書 v1.2 を、図とたとえで要約したもの |

## 作業の進め方
- 実装は Claude Code、コード一次レビューは Codex、最終レビューと承認・マージ・apply は運用者が行う。
- AI エージェント向けの指示:
  - [共通安全ルール(正本)](docs/agent-safety-rules.md)
  - [CLAUDE.md](CLAUDE.md)(Claude Code)
  - [AGENTS.md](AGENTS.md)(Codex)
- main への変更は PR だけで行い、必須ステータスチェック(`required`・`security-required`)と運用者の承認を経る。

## 公開リポジトリとしての注意
このリポジトリは public である。アカウントID・組織ID・ARN・IP アドレス・バケット名・ドメイン名・メールアドレス・シークレットをコミットしない。環境固有の値は、コミットしない設定ファイル(`*.local.tfvars`・`backend.hcl`)か GitHub の Secret から渡す。
