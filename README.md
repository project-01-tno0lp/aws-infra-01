# aws-infra-01

project-01 の AWS 基盤(Organization のガードレール、共有の土台、各環境のネットワーク等)を Terraform で管理するリポジトリ。アプリケーションは別のリポジトリ(aws-app-01)が扱う。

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
