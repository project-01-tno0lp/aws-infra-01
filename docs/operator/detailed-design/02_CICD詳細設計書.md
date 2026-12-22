# CI/CD詳細設計書（人間用・学習資料）

- 更新日：2026-12-20
- 作成：ChatGPT。運用者の学習・読み合わせ用。
- 状態：**既存資料・コードに基づく学習版（差異あり／実環境未検証）**
- 参照：要件定義書 v1.3・基本設計書 v1.3 R4 作業案。正本の設計確定・開発再開は未承認。
- 本書は詳細設計の正本ではない。既存コードと現行設計の差は未解消として区別する。未実施のAWS・GitHub・PoC・テストの結果を合格扱いしない。
- 正本との対応：5.2、5.3、5.9、5.11、7.5、7.7、8章、FR-OPS-003・006・012
- 要件正本 SHA-256：5ecc604bed806cbc474b26293bc5f5887ceedbeac62975c4b9f6d379751b3932
- 基本設計正本 SHA-256：dd7017c99f02dc2c9ab1e445b179e1a763a409b3a6ae845aa93378881ee5f886

## 参照資料

- [requirements.md](../../requirements.md)
- [basic-design.md](../../basic-design.md)
- 未完了事項・再開時引継ぎ.md（内部管理資料・公開対象外）
- [cicd.md](../../detailed-design/cicd.md)
- [ci.yml](../../../.github/workflows/ci.yml)
- [security-lint.yml](../../../.github/workflows/security-lint.yml)
- [check_workflows.py](../../../scripts/ci/check_workflows.py)
- [check_operator_values.py](../../../scripts/ci/check_operator_values.py)
- [terraform_check.sh](../../../scripts/ci/terraform_check.sh)

## 1. 目的

AIの変更を即時AWSに反映させず、機械判定・独立した点検・人の承認の順に進める。現在ローカルで確認できるワークフローはci.ymlとsecurity-lint.ymlの2本。apply・destroy等の実行ワークフローは将来の設計と区別する。

![変更からAWS反映まで（作図案）](../../diagrams/approval-flow.svg)

## 2. 現行CIのジョブ構成

| ジョブ | 検査内容 |
|---|---|
| repo-hygiene | コミット禁止ファイルの検査 |
| ci-scripts-test | CIスクリプト自身のテスト |
| instructions-sync | AI指示書の共通ルールの一致 |
| id-format | IDの形式 |
| adr-format | ADR書式 |
| terraform-check | Terraformの決定論的検査 |
| operator-values | 運用者の決定値との照合 |
| doc-review-notice | 文書一次レビュー欄の確認（警告） |
| devcontainer-build | イメージのビルド、秘密の残留、ツール版 |
| required | 先行ジョブの結果を集約 |

ci.ymlはpull_request・pushを契機とし、基本の権限はcontents: read。PRではconcurrencyにより旧実行を取消す設定がある。requiredはalways()で実行し、許可されたスキップ以外を成功扱いにしない。

## 3. セキュリティCI

| ジョブ | 役割 |
|---|---|
| gitleaks | 追加コミットの秘密情報検査 |
| actionlint | Actionsの構文・runの検査 |
| zizmor | Actionsのセキュリティ静的検査 |
| workflow-policy | 独自の権限・利用アクション等の規則 |
| security-required | 結果の集約 |

必須チェック名が存在するだけではマージ禁止が成立しない。Rulesets、権限、送信元の条件と否定試験を確認する。

## 4. 将来のデプロイ契約（未実装）

![詳細な承認・デプロイ（作図案）](../../diagrams/governance-sequence.svg)

- PR検査 → 運用者のマージ承認 → マージ後plan → 内容・ハッシュの照合 → 環境承認 → OIDCによる一時権限 → apply → スモークテスト。
- org/bootstrapは運用者のPCから管理する。CIの一時作業環境とは範囲を区別する。
- plan・state・未マスクのログを公開PRに出力しない。
- prod等の公開・削除・復旧を単純に同じ承認で扱わない。正本のゲート一覧を参照する。
- R4でP-1の取り下げ、期限切れ環境ロックの自動取得禁止。AWS処理結果が不明な場合の解除は残件あり。

## 5. 学習用コード読解

ci.ymlのneedsをrequiredから逆に追い、各ジョブが何をfailとするか読む。check_operator_values.pyは要件付録A、設定値、参照箇所の照合を担当する。check_workflows.pyやpermissions-allowlist.yamlはワークフローを制約するが、実際のGitHub設定を代替しない。

## 6. テスト観点

| ケース | 期待 |
|---|---|
| 共通指示の不一致 | 必須検査が失敗する |
| 許可外のワークフロー権限 | 検査が検出する |
| 必須ジョブが失敗 | 集約ジョブが成功しない |
| 変更plan不一致 | 将来のapplyを禁止 |
| 未承認のデプロイ | AWSの書込み権限を取得できないことを検証 |
| PR中断・ロック残存 | 自動上書きせず状態を保全することを検証 |

いずれもこの資料では実行していない。

## 7. 再開時の優先事項

CIのv1.3への差異、規約の必須独立レビュー状態、J-52 PR Artifactsの仕様・未確認事項、結果の保護と外部配信の許容範囲を確認する。PR Artifactsは延期せずフェーズ0再開後のCI/CD整備・検証時に扱う。
