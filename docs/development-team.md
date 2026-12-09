# 開発チームの構成(aws-infra-01・チーム1)

- 対象:aws-infra-01 を開発する Claude Code のマルチエージェントのチーム(main エージェントとサブエージェント)。アプリが動かすエージェント(6役割。aws-app-01 のチーム構成図 `docs/diagrams/agent-team.svg`)とは別のものである。
- 位置付け:開発チームの構成は、運用者が決めて正式に管理する(運用者の決定。2026-12-10。ADR-0048)。変えるときは、この文書と `.claude/agents/` の定義ファイルを同じ PR で変え、運用者が承認する。
- 正本との違い:要件定義書 3.2 No.15 は、開発用のサブエージェントの構成を正式な成果物にしないとしており、用語の表のチーム構成図の説明も開発用のサブエージェントを対象外としている。この違いは運用者の決定によるもので、正本は運用者が次の改版で直す(Issue #10)。それまでは、ADR-0048 とこの文書による。
- 関係する要件ID:CON-004、CON-015、CON-019、NFR-OPS-008、NFR-SEC-008
- 守るもの:`CLAUDE.md`、共通安全ルール(`docs/agent-safety-rules.md`)。どのエージェントも、これに従う。
- チーム2(aws-app-01)の構成は、チーム2の作業を始めるときに運用者が決めて、この文書に加える。

## 1. 役割

| 役割(定義ファイル) | 担当すること | 使える道具 | 書いてよい場所 | モデル |
|---|---|---|---|---|
| main(統括。定義ファイルなし) | 計画、割り振り、まとめ、git の操作、PR・Issue の作成、運用者とのやり取り、ADR、PR の説明、指示書と設定。コードは誤字などの小さな直しだけ | すべて(`.claude/settings.json` の拒否・確認の中で) | ADR、`docs/adr/README.md`、この文書、`CLAUDE.md`・`AGENTS.md`・`docs/agent-safety-rules.md`・`.claude/`、変更履歴の行、小さな直し、表のどの担当にも当たらないファイル(下の注) | 運用者が起動したモデル |
| Terraform 実装担当(`tf-implementer`) | Terraform とテスト(`terraform test`)、tfvars、`org/README.md` 等、その領域の詳細設計書 | Read、Grep、Glob、Edit、Write、Bash | `org/`、`bootstrap/`、`environments/`、`modules/`、`config/operator-values.yaml`(付録Aの値をそのまま写す行の追加と、付録Aの改版の写しに限る)、main が指定した詳細設計書 | main と同じ |
| CI 実装担当(`ci-implementer`) | ワークフロー、検査のスクリプトとテスト | Read、Grep、Glob、Edit、Write、Bash | `.github/`、`scripts/ci/`、`.tflint.hcl`、`docs/detailed-design/cicd.md` | main と同じ |
| IaC レビュー担当(`iac-reviewer`) | Terraform を設計書と照らして点検する(構成、命名、タグ、テストのテストケースID) | Read、Grep、Glob | なし | Sonnet |
| セキュリティ担当(`security-reviewer`) | IAM、SCP、信頼ポリシー、公開範囲、秘密の値、ワークフローの権限、指示書と設定 | Read、Grep、Glob | なし | main と同じ |
| コスト担当(`cost-reviewer`) | 費用の見積もり、要件定義書付録Aの数値との照合、課金が残る設定 | Read、Grep、Glob | なし | Sonnet |
| CI レビュー担当(`ci-reviewer`) | ワークフローと検査のスクリプトの変更が、検査を緩めていないかの点検 | Read、Grep、Glob | なし | Sonnet |
| 文書レビュー担当(`doc-reviewer`) | 文書一次レビュー(要件定義書CON-019) | Read、Grep、Glob | なし | Sonnet |

- 表のどの担当の書いてよい場所にも当たらないファイル(`.gitleaks.toml`、`.gitignore`、`.pre-commit-config.yaml`、`.devcontainer/`、`docs/detailed-design/devcontainer.md`、`tests/` の共通部分、評価のスクリプト、テスト項目書、運用手順書、`docs/diagrams/` 等)は、main が書くか、main がどの担当に頼むかを決めて依頼文で場所を指定する。AI が作成・編集しないファイル(共通安全ルール S4 の `test-results/` の結果等)は、誰も書かない。

```mermaid
flowchart LR
  OP[運用者] <--> MAIN[main<br/>計画・割り振り・git・PR]
  MAIN --> TF[tf-implementer]
  MAIN --> CI[ci-implementer]
  MAIN --> R1[iac-reviewer]
  MAIN --> R2[security-reviewer]
  MAIN --> R3[cost-reviewer]
  MAIN --> R4[ci-reviewer]
  MAIN --> R5[doc-reviewer]
```

## 2. 守ること
- git の操作(commit・push・branch・merge 等)と、PR・Issue・コメントの作成は、main だけが行う。
- 実装担当は、書いてよい場所の外のファイルを変えない。外の変更が要るときは、変えずに main に返す。
- 実装担当を同時に動かすのは、書いてよい場所が重ならず、一方の変更が他方の前提にならないときだけとする。例えば、`org/` の新しいルートモジュールと、それを検査する `scripts/ci/terraform_check.sh` の変更は、互いに前提になるため、順に動かす。
- main は、実装担当に依頼する前と受け取った後で、次を比べる(実装担当に Bash を渡すため、道具の一覧だけでは git の操作を止められない。定義ファイルでの禁止と、この確認で補う)。
  - ブランチ名と HEAD(`git branch --show-current`、`git rev-parse HEAD`)、`git stash list`:変わっていれば、実装担当が git の操作をした。
  - `git status --ignored` と `git diff`:書いてよい場所の外の変更と、コミットしないファイル(`*.local.tfvars` 等)への書き込みがないこと。
- 実装担当の Bash の操作で運用者に確認が出たときは、運用者は、git の書き込みの操作、AWS に接続する操作(`terraform plan`・`output`・`show`、backend 付きの `terraform init`)、書いてよい場所の外への書き込みを拒否する。
- 点検役の所見は、合否の証跡にしない(共通安全ルール S4、要件定義書CON-015)。Codex のコード一次レビュー(基本設計書 7.5.1)は、これとは別に行う。
- 点検役への依頼文には、対象のファイルと範囲(節・行)、照らし合わせる正本の節だけを書く。運用者の決定や執筆の経緯は書かない。
- サブエージェントは、ほかのサブエージェントを呼ばない(割り振りは main だけが行う)。
- 点検役の道具が読み取りだけであること、定義がそろっていることは、CI の `instructions-sync` が確かめる(`docs/detailed-design/cicd.md` 8.1)。モデルの指定(`model`)は CI では確かめず、定義ファイルを変える PR の最終レビューで運用者が確かめる。

## 3. 呼ぶ条件

| PR の種類 | 実装 | 点検 |
|---|---|---|
| `org/`・`bootstrap/` | tf-implementer | iac-reviewer、security-reviewer。予算・課金するリソースがあれば cost-reviewer |
| `environments/`・`modules/` | tf-implementer | iac-reviewer、cost-reviewer。IAM・セキュリティグループ・公開・KMS・Secrets があれば security-reviewer |
| `.github/`・`scripts/ci/` | ci-implementer | ci-reviewer。`permissions`・OIDC・Secret・トークンがある場合と、`scripts/ci/check_instructions.py`・`.github/permissions-allowlist.yaml` を変える場合は security-reviewer |
| `.claude/`・`CLAUDE.md`・`AGENTS.md`・`docs/agent-safety-rules.md` | main | security-reviewer、doc-reviewer |
| `docs/`(詳細設計書・運用手順書・図・ADR) | 各担当(ADR は main) | doc-reviewer |
| Dependabot の PR、`docs/` の外の誤字だけの直し | なし | なし(CI と運用者のレビューだけ)。`docs/` の誤字の直しでは doc-reviewer を呼ぶ(CON-019) |

- 1つの PR が複数の種類に当たる場合は、当たる行の点検役を合わせて呼ぶ。
- 呼んだ点検役、呼んだ条件、所見の件数(高・中・低)と対応の要約は、PR の説明の「関わったサブエージェント」の欄に書く。呼ばなかった場合は「なし(理由)」と書く。

## 4. 利用量を増やしすぎない工夫
- 呼ぶ条件を差分で決める:3章の条件に当たる点検役だけを呼ぶ。1つの PR で呼ぶ点検役は、doc-reviewer(CON-019 で必須)を除いて、原則3つまでとする。超えるときは、PR を分けられないかを先に考え、分けられない場合は、PR の説明に理由を書いて呼ぶ(点検役を省いて数を合わせない)。
- 渡す範囲を絞る:点検役には、変更したファイルと節、照らし合わせる正本の節だけを渡す。正本の全体を読ませない。
- 新しく呼ぶのは1つの PR で1回:指摘を直した後の確かめは、同じエージェントに続きで頼み(main が、呼んだエージェントに追加の依頼を送る)、高・中の指摘を直した箇所だけを渡す(新しく呼ぶと、読み直しから始まるため)。
- モデルを使い分ける:判断の重いセキュリティの点検と実装は main と同じモデル、ほかの点検役は Sonnet とする。
- 小さな PR では呼ばない:Dependabot の PR と、`docs/` の外の誤字の直しでは、サブエージェントを使わない。
- main は読み直さない:点検役が読んだファイルを main が全文読み直さず、所見の該当の行だけを確かめる。

## 変更履歴

| フェーズ | 日付 | 変更内容 | 対応 PR |
|---|---|---|---|
| 0 | 2026-12-10 | 初版(チーム1の8つの役割、呼ぶ条件、利用量の工夫) | 開発チームの PR(作成予定) |
