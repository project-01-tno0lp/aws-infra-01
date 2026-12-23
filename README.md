# aws-infra-01 | AWS AI駆動開発・運用ガバナンス基盤のインフラ

**― 品質管理・安全性検証・変更分析・監査証跡 ―**

> 掲載する設計・機能はv1.4の設計に基づきます。設計は確定していますが、実装・検証は未完了です。構成図の一部はv1.3の目標構成のままで、順次v1.4版に差し替えます。

[project-01](https://github.com/project-01-tno0lp) のインフラ・組織管理・CI/CD・セキュリティをTerraformとGitHub Actionsで管理するリポジトリです。アプリケーションは [aws-app-01](https://github.com/project-01-tno0lp/aws-app-01) が担当します（予定範囲を含む）。

AWSを活用したAI駆動開発・運用ガバナンス基盤の設計・構築を通じて、要件定義から設計、実装、テスト、デプロイ、運用までの一連の工程を対象とした、企業環境にも応用可能な開発・運用モデルの実現を目指しています。

AIによる開発・運用の自動化を積極的に推進しながら、品質管理、安全性検証、変更影響分析、監査証跡、権限管理、費用管理の仕組みを整備し、安全性と保守性を備えた半自律的な開発・運用を目指します。

人間は重要な設計判断と最終承認を担い、システムは定型処理と安全制御を実行し、AIは分析・提案・実装・検証を支援するという方針で開発を進めています。

**現在はフェーズ0（基盤の整備）の途中で、要件定義と設計を進めています。実装と検証は段階的に行う予定です。以下の構成図は目標構成であり、実際に構築した環境の図ではありません。**

## 全体アーキテクチャ

[![AWS全体アーキテクチャ（v1.3目標構成案）](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/architecture-overview.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/architecture-overview.svg)

### AWS Organizations とアカウント分離

| アカウント | 目的 |
|---|---|
| 管理 | Organizations、組織ポリシー、予算、組織の証跡 |
| ワークロード | アプリ・ECS・Bedrock・共通リソース |
| ログ保管専用 | 監査ログ・ネットワークログの保護 |
| セキュリティ専用 | 検出結果の集約、対応、証跡保全（4a） |

4アカウント構成は設計上の目標です。既存のorg/・bootstrap/との違いや、監査ログの移行方法、権限の設定などを確認したうえで反映します。

### リソースのライフサイクル

| 領域 | 責務・現状 |
|---|---|
| org/ | 組織ポリシー、予算、証跡、通知のTerraform。旧版のコードあり |
| bootstrap/ | 永続層の初期設定、S3、SSM、プレフィックスリスト等。コードあり、実環境の反映・検証は未確認 |
| 環境別の一時リソース | VPC、ALB、ECS、RDS等。構築・検証・撤去を繰り返す設計 |
| アプリ共有・一時リソース | aws-app-01の所有範囲。インフラから必要な公開値を受け渡す設計 |

通常はdevを必要時だけ構築し、stg/prodはplanによる確認を基本とします。prodはフェーズ6の最終検証で一度構築・確認・撤去する計画です。

## ネットワークとアプリ実行環境

[![ネットワーク構成案](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/network.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/network.svg)

- VPCをpublic・private-ecs・private-rdsに分離し、ALBからアプリ、アプリからDBへの通信を必要な経路に絞る。
- 管理用アクセス元を制限し、通常のアクセスと期間限定の公開デモで、許可する接続元を切り替える。
- NAT GatewayとS3のVPCエンドポイント、VPC Flow Logs等を組み合わせ、通信と監査を管理する。
- 外向き通信の制限・PrivateLinkの採否はFUT-004として費用と制限できる通信の範囲を検証する。

[![ECS内部構成案](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/ecs-app-runtime.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/ecs-app-runtime.svg)

アプリはECS Fargateで動かし、AIの呼び出しにはAmazon Bedrockを利用する計画です。Web/API、処理の振り分け、6つのAI役割、利用上限や緊急停止、データ保存の責任を分けています。MCPは条件を満たした段階で導入する予定です。

## 開発チームと設計上の判断

[![開発体制・稼働時のアプリAI（構成案）](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/team-overview.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/team-overview.svg)

| 方針 | 理由 |
|---|---|
| infra/appのAIチームは直接対話しない | IssueやSSM公開値を利用し、契約と判断の記録を残す |
| 実装とレビューを分離 | AIの誤生成や見落としを異なる視点で確認する |
| 人間が承認・マージ・変更適用を判断 | 費用やセキュリティへの責任を運用者が保持する |
| DevContainer・最小権限 | AIの操作範囲を隔離し、認証情報の境界を設ける |
| 予算と利用制御を分ける | 請求の反映には遅れがあるためアプリによる受付制御を併用する |
| 正式仕様・実測・検証記録による判断 | AIの意見の一致や機械照合だけで成立性を保証しない |

チーム内では統括が実装担当・レビュー担当を呼び出します。既存のチーム1定義は [development-team.md](docs/development-team.md)（ADR-0048など）を参照します。チーム2は図に役割構成の候補を示しており、正式な構成と名称は着手時に運用者が決定します。図の上段は開発時のAIチームと承認の関係、下段はデプロイ後にアプリ内で動く6役割を示します。両者は別の体制です。

- [各工程のAI・運用者の役割](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/dev-ai-roles.svg)

## CI/CD・人間による承認

[![変更をAWSに反映する流れ（設計案）](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/approval-flow.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/approval-flow.svg)

- PRに対してCIとセキュリティ検査を実施し、独立した点検結果を残す。
- mainへのマージと各環境へのデプロイは、運用者がそれぞれ承認する。
- 承認したplanと適用する内容が一致していることを確認し、OIDCとIAMの条件によって未承認の変更適用を防ぐ。
- org/・bootstrap/はCIのRoleに変更権限を持たせず、PR・検査・マージを経て運用者のPCでplanを確認・applyする方針。
- 異常終了後は、環境ロックを期限切れだけで再取得しない。以前の処理が終わっているかを確認し、安全に作業を再開できる条件を検証する。

[![承認とデプロイの詳細（設計案）](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/governance-sequence.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/governance-sequence.svg)

既存コードにはci.ymlとsecurity-lint.ymlがあり、required・security-requiredによる集約、指示の同期、秘密情報検査、Terraformの検査、権限・ワークフロー検査等を備えています。実際のGitHub設定・新しいOIDCの実効性・将来のデプロイ等は再確認が必要です。

- [CI/CDの構成・検査フロー](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/cicd.svg)
- PR Artifacts（J-52）：フェーズ0再開後のCI/CD整備・検証時に導入する予定。最新仕様と未確認事項を確認する。

## セキュリティ・運用・FinOps

[![想定リスクと多層防御（設計案）](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/threat-defense.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/threat-defense.svg)

| 領域 | 設計方針 |
|---|---|
| IAM・組織制御 | 最小権限・SCP・RCP（4aのShould）・Permissions Boundary |
| データ保護 | S3公開禁止、用途別暗号化、監査ログ保護・完全性検証 |
| アプリAI | 入力検査・マスク・構造化出力・決定論的ツール制御 |
| サプライチェーン | CIでの静的検査、秘密情報検査、署名やSBOM等の導入計画 |
| 検知・復旧 | CloudTrail、Config、Security Hub等の集約、承認付き対応 |
| 費用 | 予算アラート、Bedrockの制限、受付時予約・精算、削除忘れ検知 |

GuardDutyはフェーズ4aで基本機能だけを検証し、試用の実績をもとに継続を判断します。RCPやCMK、権限変更、緊急停止、復旧の仕組みには、まだ確認や試験が必要な点があります。セキュリティ参照アーキテクチャ（SRA）の図も、設計との対応や版を確認してから掲載する予定です。

基本の月額予算は100 USDとし、フェーズごとに段階的に引き上げます。上限を超える場合は運用者が個別に承認し、自動では引き上げません。AWS上の設定は、運用者が承認するまで変更しません。予算による制限は即時の請求上限ではありません。AWS BudgetsやCost Anomaly Detectionから送られる通知は、本文の内容を確認して承認するまでは外部に送信しない方針です。既存コードにはメール購読の設定が残っているため、開発再開時に確認・対応します。

- [監視・インシデント対応](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/incident-response.svg)
- [設計・学習・実装・検証・改善サイクル](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/improvement-cycle.svg)

緊急停止からの再開、費用精算の異常終了、評価ジョブとの競合、環境ロック、公開期限、復旧中断後のSCPの復帰などには、まだ確認すべき条件が残っています。設計書に記載できていることと、実際に安全に動くことは分けて判断します。

### セキュリティ参照アーキテクチャ（SRA）

[![project-01 セキュリティ参照アーキテクチャ（SRA・目標構成案）](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/project-01-SRA.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/project-01-SRA.svg)

AWSの[Security Reference Architecture](https://docs.aws.amazon.com/prescriptive-guidance/latest/security-reference-architecture/architecture.html)を参考に、project-01の4アカウント構成と、主要な10のセキュリティ対策・要件・検証方法を整理した独自の図です。v1.3の目標構成案であり、AWSの公式構成図や実装済みの環境を示すものではありません。GuardDutyの継続、費用、実環境での有効性は今後確認します。


## 将来拡張（フェーズ7以降）

[![EKS内部・CPU/GPU推論の構成案](https://github.com/project-01-tno0lp/aws-infra-01/raw/main/docs/diagrams/eks-app-runtime.svg)](https://github.com/project-01-tno0lp/aws-infra-01/blob/main/docs/diagrams/eks-app-runtime.svg)

FUT-001〜005として、用途別MCP、AIゲートウェイ、外向き通信の制限、EKSとGPU自前推論、AIレッドチーミングを計画しています。CPUノードとGPUノードを分け、S3にモデルを保管し、マウント方式等は詳細設計で検証します。ECS・BedrockとEKS・自前推論の品質・性能・費用・運用負担を比較します。検証専用環境でのレッドチーミングはフェーズ7完了後の着手条件に従います。

## 図の管理

全体構成図や体制図、承認フローなどの説明図は、設計書や関連ADRを変更したときに運用者が更新します。実際の環境を示す現況図や自動生成する図（FR-OPS-011）とは別に管理します。掲載予定の図は2026-12-19以降の作図案（12/21に開発体制図と承認・デプロイ詳細図を更新）と、12/20に確認・修正した公開用SRAです。フォントは閲覧環境のものを使用し、フォントファイルを埋め込んでいません。AWSサービスアイコン等の扱いは [図の素材・出典](docs/diagrams/ASSET-NOTICE.md) を参照してください。

## 進捗・ロードマップ

| フェーズ | 内容 | 状況（v1.4） |
|---|---|---|
| 0 | AWS組織・ガードレール・CI/CD・予算・開発環境 | 途中、開発停止中・学習と確認 |
| 1a | 最小インフラ・アプリ・DB接続 | 設計案 |
| 1b | レビュー・評価・現況図・証跡 | 設計案 |
| 2a | 6役割・修正と再レビュー | 設計案 |
| 2b | コア3機能・品質・安全 | 設計案 |
| 3 | 自律監視・分析・改善提案 | 設計案 |
| 4a | 組織の保護・検知・対応 | 設計案 |
| 4b | 堅牢化・本番相当の防御・復旧 | 設計案 |
| 5a | 運用ダッシュボード・半自律型の修復・外部公開 | 設計案 |
| 5b | 外部サービス連携 | 設計案 |
| 6 | 文書・図・prod最終確認 | 設計案 |
| 7 | EKS・MCP・AIゲートウェイ・GPU推論 | 将来拡張 |
| 7完了後 | AIレッドチーミングと継続的セキュリティ検証 | 将来拡張 |

### フェーズ0：記録とソースの現状

| 対象 | 状況 |
|---|---|
| CI・DevContainer・チーム1 | 12/15時点で旧READMEに検証・実装済みと記録。v1.4との差異の確認と再検証は未実施 |
| org/ | 12/11初回apply、12/15 Bedrock予算手動作成と旧READMEに記録。現時点のAWS実環境・v1.4との適合性は未確認 |
| bootstrap/ | 現在ローカルにS3・SSM・prefix list等のコードあり。apply・否定試験・OIDCの導入状況は別途確認 |
| 設計文書 | v1.4の設計レビューは終了。必須検証は未実施で、関係する機能の実装前または有効化前に行う。実装の開始とAWS環境への適用は未承認 |

### 定量的な記録（旧記録のスナップショット）

以下は現行README（2026-12-15時点）に記載されている数値であり、最新の実績として再集計した値ではありません。

| 項目 | 2026-12-15時点の記録 |
|---|---|
| 期間 | 2026-12-08から8日間 |
| マージしたPR | 26件（Dependabot 1件） |
| ADR | 14件 |
| 正本文書 | 要件1,287行・基本設計4,485行・詳細設計3文書 |
| 自動テスト | 検査スクリプトのテスト関数184件・orgのTerraform runブロック43件 |
| Claude Code設定 | 拒否282・確認19・許可94 |
| レビュー指摘・開発時間・利用量・費用 | 旧計画の締め時に集計 |

テスト数は関数・runブロックの数であり、最新の全件合格を示すものではありません。公開時には必要に応じて実際のPR・ADR・テスト記録を確認して更新します。

## 文書

| 文書 | 内容 |
|---|---|
| [要件定義書](docs/requirements/DOC-004_要件定義書索引.md) | 要件の正本(v1.4。9分冊) |
| [基本設計書](docs/basic-design/DOC-005_基本設計書索引.md) | 基本設計の正本(v1.4。9分冊) |
| [詳細設計書](docs/detailed-design/) | リポジトリの正式な詳細設計書 |
| [ADR](docs/adr/) | 技術選定・設計判断と理由 |
| [フェーズの記録](docs/phase-log.md) | 開始・締めの履歴 |
| [共通安全ルール](docs/agent-safety-rules.md) | AIエージェントの共通ルール |

### 運用者向け資料

| 文書 | 内容 |
|---|---|
| [要件定義書（標準版）](docs/operator/requirements-standard.md) | v1.3の要件・目的・ロードマップを読むための資料 |
| [基本設計書（標準版）](docs/operator/basic-design-standard.md) | v1.3の構成・技術・費用・安全条件の理解 |
| [運用者用詳細設計資料（索引）](docs/operator/detailed-design/00_索引・作成範囲.md) | 既存資料・コードに基づく学習版5冊と、基本設計に基づく準備版8冊 |

運用者向けの資料は、正式な設計書とコードを理解するための参考資料です。現在の版はv1.3に基づくため、v1.4と異なる箇所は正本を参照してください。正式な詳細設計や実装が変わったらChatGPTが内容を照らし合わせて更新し、運用者が読み合わせを行います。AIが実装する場合は正本を参照し、正式なレビューや実環境での検証は別途行います。

## 作業の進め方

- [CLAUDE.md](CLAUDE.md)・[AGENTS.md](AGENTS.md)に従い、Claude Codeは所定の詳細設計・実装、Codex等は規約に従う独立レビュー、運用者は最終判断・承認を行う。
- mainへの反映はPRを経由し、必要なステータスチェックと運用者の承認を経る。
- 正本改版・新しい実装への着手は残存課題、公式仕様、必要なレビュー、運用者の承認を確認してから行う。未確認事項を合格扱いにしない。

## 公開リポジトリとしての注意

アカウントID・組織ID・ARN・実IPアドレス・環境固有のバケット名・ドメイン名・メールアドレス・シークレット等は公開しない。環境固有値は公開しない設定ファイル（*.local.tfvars・backend.hcl）や承認済みの秘密管理経路で扱う。plan/state・未マスクのログ・通知や、ローカル資料の機密情報を公開しない。文書・図の公開前にも検査を行う。
