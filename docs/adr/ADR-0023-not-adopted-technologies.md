# ADR-0023: 採用しない技術(X-Ray SDK・Daemon、`pull_request_target`、稼働中のアプリの GitHub への書き込みに使う PAT)

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(両リポジトリに関わる判断。基本設計書 7.7.1)

## 状態
採用

## 背景
- CON-023 は、採用しない技術を挙げ、理由を ADR に記録するとしている。基本設計書 1.1.6 は、それぞれの技術の代わりに使うものと、記録する ADR を示している。
- このうち、ほかの ADR で扱わない次の3つを、この ADR に記録する。要件定義書 8.2 の題名にあるインターフェース型 VPC エンドポイントは ADR-0011、Bedrock Agents(Classic)と AgentCore Runtime は ADR-0010、そのほかの技術は基本設計書 1.1.6 の表の ADR(ADR-0016・0017・0018)で扱う。

## 選択肢
| 対象 | 採用しない技術 | 代わりに使うもの(採用) |
|---|---|---|
| トレース | AWS X-Ray SDK・Daemon | OpenTelemetry(ADOT)。送信先は X-Ray |
| PR で動くワークフローのトリガー | `pull_request_target` | `pull_request` と `workflow_run` |
| 稼働中のアプリ(ECS・Lambda)が GitHub に書き込むための認証 | PAT | GitHub App(`project-01-bot-issues`・`project-01-bot-pr`)のインストールトークン |

## 決定
上の表の「採用しない技術」は使わない。代わりに、表の「代わりに使うもの」を使う(CON-023。基本設計書 1.1.6)。

## 理由
- **X-Ray SDK・Daemon**:CON-023 のとおり、計装は OpenTelemetry で行う。計装を特定の送信先に結び付けず、送信先は X-Ray のまま使える。Lambda では、サービスの機能のアクティブトレーシングを使い、X-Ray SDK は使わない(基本設計書 3.2.3)。
- **`pull_request_target`**:このトリガーは、PR の元のリポジトリの文脈で、Secret と書き込みの権限を持って動く。public のリポジトリでは誰でも PR を作れるため、PR のコードを読み込むと、Secret の持ち出しや書き込みに使われるおそれがある。PR のコードは権限のない `pull_request` で動かし、書き込みが要る処理は main の定義で動く `workflow_run` に分ける(基本設計書 1.4.1・5.9.4)。
- **PAT**:PAT は人のアカウントに結び付き、期限が長く、権限の範囲がアプリの用途より広くなりやすい。GitHub App のインストールトークンは有効期限が1時間で、App ごとに権限とリポジトリを絞れる。秘密鍵は Secrets Manager に置く(基本設計書 1.4.1)。

## 影響
- PR の結果を投稿するジョブ等、書き込みが要る処理は、`workflow_run` で main の定義から動かす。独自のワークフローの検査の規則 WF001 で、`pull_request_target` の使用を止めている(cicd.md 2章。NFR-SEC-014(5))。
- GitHub App を2つ作り、秘密鍵を Secrets Manager に置く(フェーズ3以降)。
- チーム1の Claude Code が使う PAT(開発の作業用)は、稼働中のアプリの認証ではないため、この決定の対象外である(基本設計書 5.8.2)。

## 関係する要件ID
CON-023、AC-CON-023-01、NFR-SEC-014
