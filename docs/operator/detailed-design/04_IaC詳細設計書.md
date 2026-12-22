# IaC詳細設計書（人間用・学習資料）

- 更新日：2026-12-20
- 作成：ChatGPT。運用者の学習・読み合わせ用。
- 状態：**既存資料・コードに基づく学習版（差異あり／実環境未検証）**
- 参照：要件定義書 v1.3・基本設計書 v1.3 R4 作業案。正本の設計確定・開発再開は未承認。
- 本書は詳細設計の正本ではない。既存コードと現行設計の差は未解消として区別する。未実施のAWS・GitHub・PoC・テストの結果を合格扱いしない。
- 正本との対応：1.1.5、5.5、5.6、5.10、5.11、7.7.5、CON-021
- 要件正本 SHA-256：5ecc604bed806cbc474b26293bc5f5887ceedbeac62975c4b9f6d379751b3932
- 基本設計正本 SHA-256：dd7017c99f02dc2c9ab1e445b179e1a763a409b3a6ae845aa93378881ee5f886

## 参照資料

- [requirements.md](../../requirements.md)
- [basic-design.md](../../basic-design.md)
- 未完了事項・再開時引継ぎ.md（内部管理資料・公開対象外）
- [README.md](../../../org/README.md)
- [README.md](../../../bootstrap/README.md)
- [main.tf](../../../org/main.tf)
- [scp.tf](../../../org/scp.tf)
- [s3.tf](../../../bootstrap/s3.tf)
- [ssm.tf](../../../bootstrap/ssm.tf)
- [operator-values.yaml](../../../config/operator-values.yaml)

## 1. 現行ソースと設計の境界

ソース上に存在するTerraformのルートはorgとbootstrap。environments/modules、アプリ側infra/shared等は将来の設計として扱う。tfstateや個人用tfvars・秘密情報は読解例に転載しない。実環境のリソース、state、plan、applyの結果は確認していない。

## 2. ルートと責務

| ルート | 実行主体／責務 | 依存 |
|---|---|---|
| org | 管理アカウント。Organizations参照、SCP、予算、Action、組織の証跡、通知 | 組織・対象アカウント・配送先等 |
| bootstrap | ワークロードの残す層の初期設定・S3・prefix list・SSM | アカウント・組織・運用者設定 |
| environments（将来） | 一時VPC・ALB・ECS・RDS等 | 残す層の公開値 |
| app側infra/shared（将来） | アプリ共通リソース | チーム間契約 |

本表は概念的依存であって実行順を承認するものではない。ログ保管専用アカウントへの移行やorg/bootstrapの責務変更は再開前の差異確認が必要。

## 3. Terraformソース宣言の一覧（現物から抽出）

| ファイル | 宣言（値を含まない） |
|---|---|
| org/budget_action.tf | `data.aws_budgets_budget.monthly_bedrock`、`aws_iam_role.budget_action`、`aws_iam_role_policy.budget_action`、`aws_budgets_budget_action.deny_bedrock` |
| org/budgets.tf | `aws_budgets_budget.monthly_total`、`aws_budgets_budget.daily_total` |
| org/cloudtrail.tf | `aws_cloudtrail.organization` |
| org/main.tf | `data.aws_organizations_organization.this` |
| org/scp.tf | `aws_organizations_policy.guardrail`、`aws_organizations_policy_attachment.guardrail`、`aws_organizations_policy.deny_bedrock` |
| org/sns.tf | `aws_sns_topic.budget_alerts`、`aws_sns_topic_policy.budget_alerts`、`aws_sns_topic_subscription.budget_alerts_email` |
| bootstrap/account.tf | `aws_s3_account_public_access_block.this`、`aws_ebs_encryption_by_default.this`、`aws_accessanalyzer_analyzer.external_access` |
| bootstrap/prefix_list.tf | `aws_ec2_managed_prefix_list.operator` |
| bootstrap/s3.tf | `aws_s3_bucket.this`、`aws_s3_bucket_versioning.this`、`aws_s3_bucket_server_side_encryption_configuration.this`、`aws_s3_bucket_public_access_block.this`、`aws_s3_bucket_ownership_controls.this`、`aws_s3_bucket_policy.this`、`aws_s3_bucket_lifecycle_configuration.tfstate`、`aws_s3_bucket_lifecycle_configuration.tfplan`、`aws_s3_bucket_lifecycle_configuration.appdata`、`aws_s3_bucket_lifecycle_configuration.trail` |
| bootstrap/ssm.tf | `aws_ssm_parameter.public` |

## 4. ファイルの読み方

versions.tfはTerraform/providerの条件、providers.tfは接続設定、variables.tfは入力定義、terraform.tfvarsは公開可能な設定、outputs.tfは他の処理へ渡す値。ローカル固有の値は公開しない。main.tfと各機能tfはルートモジュール内で一体として扱われ、ファイル名順でAWSが作られるわけではない。

学習用の構文例（適用しない）：

```hcl
resource "example_resource" "sample" {
  name = var.resource_name
}
output "sample_id" {
  value = example_resource.sample.id
}
```

これは構文説明の架空のリソース名であり実行不可。実際にはorg/scp.tfのaws_organizations_policyとattachmentの参照、bootstrap/s3.tfの各バケットの参照を辿る。

## 5. plan・state・排他

planは差分と予定操作、stateは実物との対応。ハッシュの照合で承認対象を固定しても、実環境が変化するリスクは残る。保存先・秘密の除去・アクセス制限を別に設計する。将来の環境ロックはリポジトリ横断で必要だが、期限切れの自動上書きは禁止。旧処理の収束が未確認なら新しい変更作業を開始しない。

## 6. 設定値・検査

operator-values.yamlから正本付録Aと実際の設定箇所を照合。決定値をAIが独断変更しない。validate・lint・静的検査・テストと、AWSに対する否定試験は目的が異なる。今回は実行しない。

## 7. 課題・練習

- terraform.tfvarsの変数がvariables.tfのどこで定義され、どのresourceで消費されるかを追跡する。
- ポリシー宣言とアタッチメントの違いを説明する。
- S3の暗号化・公開禁止・ライフサイクルが別リソースで定義される理由を説明する。
- org/sns.tfのメール購読宣言とD39(3)の差異、4アカウント・CMK・RCP・環境ロックの未実装範囲を再開時に確認する。
