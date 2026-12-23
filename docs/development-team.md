# 開発体制と開発チームの構成(aws-infra-01)

> v1.3 の設計成果物(2026-12-22)。開発の再開と、定義ファイルの変更を承認するものではない。0章を新しく加えた。1章以降(チーム1の構成。ADR-0048)は、役割の構成は変更せず、名称だけを決定D34(ADR-0065)の新名称にした(v1.3。一次レビュー IR-092)。リポジトリの定義ファイルの識別子は、開発再開後の専用の PR で変更する(0.5)。

- 対象:0章は、プロジェクト全体の開発に使う AI(Claude、Claude Code、ChatGPT、Codex)と運用者の役割、工程別の担当、AI に提供する情報の管理(決定 D25、ADR-0059)。1章以降は、aws-infra-01 を開発する Claude Code のマルチエージェントのチーム(development-leadとサブエージェント)。アプリが動かすエージェント(6役割。aws-app-01 のチーム構成図 `docs/diagrams/agent-team.svg`)とは別のものである。
- 位置付け:開発チームの構成は、運用者が決めて正式に管理する(運用者の決定。2026-12-10。ADR-0048)。変更する場合は、この文書と `.claude/agents/` の定義ファイルを同じ PR で変更し、運用者が承認する。
- 正本との関係:開発用のサブエージェントの構成は、この文書と ADR-0048 で正式に管理する。要件定義書 3.2 No.15 との以前の違いは、正本の改版で解消した。
- 関係する要件ID:CON-004、CON-015、CON-019、NFR-OPS-008、NFR-SEC-008
- 守るもの:`CLAUDE.md`、共通安全ルール(`docs/agent-safety-rules.md`)。どのエージェントも、これに従う。
- チーム2(aws-app-01)の構成は、チーム2の作業を開始するときに運用者が決めて、この文書に加える。

## 0. 開発体制(v1.3。決定 D25、ADR-0059)

### 0.1 基本方針
- 最終の意思決定と承認は、運用者だけが行う。AI の判断だけで、設計の変更や本番の環境への変更を確定しない。
- 複数の AI で相互に検証し、単一のモデルの判断に依存しない。複数の AI の意見の一致だけを、正しさの根拠にしない(ADR-0060)。
- 運用者が設計の意図を理解し、将来は設計統括を担えることを目標とする。
- 開発に使う AI(本章の AI)と、開発対象のシステムの中で動作する AI エージェント(要件定義書 §5 の6役割。チーム構成図 `agent-team.svg`)を区別する。
- ChatGPT と Claude の間の情報の受け渡しは、運用者が仲介する。API による連携と自動の通信は行わない。

#### 0.1.1 反復型開発と継続的改善の基本方針(本方針の正本。決定D35)
本プロジェクトでは、AI 駆動開発を活用しながら、運用者自身の技術理解と設計判断の能力の向上を重視する。AI が実装できることと、運用者が技術的な判断を行えることを区別する。

各フェーズでは、次のサイクルを基本とする。各段階は既存の規定で行い、本方針のために新しい工程・承認・管理台帳は設けない。

| 段階 | 内容 | 既存の規定 |
|---|---|---|
| 1 設計 | 要件、設計方針、制約条件、採用理由、代替案、検証方法を整理する | 要件定義書・基本設計書・詳細設計書・ADR。詳細設計の作成の時期と実装着手の条件(要件定義書 4.2.0、基本設計書 7.7.2。決定D27) |
| 2 学習 | 運用者が、対象の技術の基礎、公式仕様、設計の意図、採用の理由、制約を理解する | 技術教育・理解度の確認(0.3。ChatGPT)。理解度の段階の評価は学習のカリキュラムの側で管理し、システムの要件や一律の実装の禁止の条件にはしない |
| 3 実装 | 承認済みの設計に基づき、AI 駆動開発で実装する | 実装着手の条件(要件定義書 4.2.0)、共通安全ルール、1〜3章 |
| 4 検証 | テスト、動作の確認、実測、公式仕様との照合を行い、客観的な証跡を記録する | 完了条件 C-2〜C-4、検証記録台帳と C-6、公式仕様の確認の6項目(レビュー規約 7.1〜7.2) |
| 5 問題・改善点の発見 | 設計と実装の差異、想定外の動作、性能・費用・安全性等の改善点を抽出する | 設計との差異の扱いと C-7(基本設計書 7.7.2)、検証記録台帳の未確認事項・残存リスク |
| 6 原因究明 | 発生の原因、根本の原因、影響の範囲、見落とした前提、再発の防止策を整理する | インシデント対応とポストモーテム(NFR-OPS-010、基本設計書 3.7)、検証記録台帳の再検証の条件 |
| 7 設計改善 | 必要に応じて要件定義書、基本設計書、詳細設計書、ADR、実装、テスト仕様書、運用手順書等を更新し、再検証する | 改版の手順(要件定義書 10.5)、ADR、検証記録台帳の再検証(RV-3・RV-4) |

- 得られた知見は、必要に応じて検証記録台帳、技術文書、学習の教材、技術書の収録の候補等に蓄積する。
- 問題が発生していない場合も、検証の結果と判断の根拠を記録し、次のフェーズに引き継ぐ(フェーズの締めの PR、`docs/phase-log.md`、検証記録台帳)。

### 0.2 役割
| 担当 | 役割 |
|---|---|
| 運用者 | プロジェクト責任者、要求の定義、予算の管理、設計の承認、最終の意思決定 |
| ChatGPT | 設計統括の補佐、技術選定の支援、設計方針の検討、品質管理、第三者の視点でのレビュー、主要な概要図の作成、日本語校正、技術教育 |
| Claude(claude.ai) | 要件定義書・基本設計書の作成、標準版の作成、ADR の起案、設計の整合性の確認、図の作成指示書の作成、ChatGPT が方針の策定に関与した部分の独立した検証(別のセッション) |
| Claude Code | 詳細設計、Terraform・アプリケーションの実装、テストの実装、障害の調査、修正。1章以降のチームで行う |
| Codex | 独立した設計レビュー(運用者が依頼する)、コードレビュー(CI のコード一次レビュー。FR-OPS-008)、セキュリティレビュー、要件との整合性の確認 |

### 0.3 工程別の担当
| 工程 | 主担当 | レビュー・確認の担当 |
|---|---|---|
| 企画・構想 | 運用者・ChatGPT | Claude |
| 要件定義 | Claude | ChatGPT・Codex |
| 基本設計 | Claude | ChatGPT・Codex |
| 詳細設計 | Claude Code | `documentation-reviewer`(すべて)。重要な設計は ChatGPT・Codex(レビュー規約4章) |
| 技術選定 | ChatGPT・Claude | 運用者。ChatGPT が主導した選定は Claude の別のセッションが検証する |
| 日本語校正 | ChatGPT | Claude・運用者 |
| 設計書の標準版の作成 | Claude | ChatGPT、Codex(レビュー規約 3.1。方針の策定に ChatGPT が関与した部分は、Claude の独立した別のセッションが検証する) |
| AWS 構成図・SRA の図・開発体制図等の主要な概要図 | ChatGPT(作成の指示書は Claude)。v1.4 の公開用の構成図は Claude が作成した | Claude(内容の確認)、運用者(レビュー規約 3.1) |
| Terraform の実装 | Claude Code | Codex |
| アプリケーションの実装 | Claude Code | Codex |
| テスト設計 | Claude・ChatGPT | 相互にレビューする |
| テストの実装 | Claude Code | Codex |
| 障害の調査 | Claude Code・ChatGPT | 運用者 |
| 技術教育・理解度の確認 | ChatGPT | 運用者 |
| 最終承認 | 運用者 | ― |

- 要件定義書・基本設計書のレビューは、実施の有無、範囲、方法、時期、担当を運用者が判断する(決定D40、要件定義書 CON-019)。Claude Code が作成する詳細設計書のレビュー、コードレビュー、CI の必須の検査、マージとデプロイの承認は、従来どおり必須とする。
- レビューの観点、独立性、重要度による範囲は、レビュー規約(`docs/review-standards.md`。リポジトリには未配置)による。

### 0.4 AI に提供する情報の管理
- 対象:Claude(claude.ai)、Claude Code、ChatGPT、Codex と、将来導入する外部の AI。
- 原則:公開リポジトリに置ける情報だけを提供する。
- 提供しないもの:シークレット、認証情報(パスワード、アクセスキー、トークン、秘密鍵)、個人情報(実名、メールアドレス、住所等)、アカウント固有の情報(アカウントID、ARN、IP アドレス、バケット名、ドメイン名、組織ID)、機密情報、plan の全文、state の中身。
- 「提供」は、チャットへの貼り付け、ファイルの添付、プロンプトへの記載を指す。Claude Code が実行環境の中で、権限制御(Claude 確認用 Role の読み取り、`.claude/settings.json` の拒否の設定)のもとで扱う値は、出力に書かない(共通安全ルール S2)ことで管理する。
- 文書に値が必要な場合は、`<アカウントID>`・`<ドメイン名>` 等の置き換えの表記を使う(共通安全ルール S2)。
- 誤って提供した場合は、運用者がその値の無効化・更新の要否を判断し、記録する(値そのものは記録しない)。
- 共通安全ルール S2 は「公開する場所に書かない」規則であり、本節は「AI に渡さない」規則である。両者は対象が異なり、矛盾しない。S2 に本節への参照を加える案は、`CLAUDE_AGENTS_参照の更新案.md` に示す。

### 0.5 命名規約(v1.3。決定D34、ADR-0065)
- 接尾辞:`-lead`(開発統括)、`-engineer`(設計・実装・テスト)、`-reviewer`(独立した点検・レビュー)、`-coordinator`(申請・調整・管理の支援)。英語の識別子は小文字の kebab-case とし、日本語の表示名を併記する。
- `development-lead` は Claude Code のメインセッションの論理的な役割名であり、定義ファイルはない。
- 開発に使う AI の名前に、接頭辞のない `reviewer` を使わない(アプリの AI エージェント `Reviewer` と区別する)。
- 旧名称(main、tf-implementer、ci-implementer、ci-reviewer、doc-reviewer)と新名称の対応は ADR-0065 による。リポジトリの定義ファイルと識別子は、開発再開後の専用の PR で新名称に変更する。それまでは定義ファイルの実際の識別子は旧名称のままである。

## 1. 役割

| 役割(定義ファイル) | 担当すること | 使用可能なツール | 書いてよい場所 | モデル |
|---|---|---|---|---|
| development-lead(開発統括。Claude Code のメインセッションの論理的な役割名。定義ファイルなし) | 計画、割り振り、まとめ、git の操作、PR・Issue の作成、運用者とのやり取り、ADR、PR の説明、指示書と設定。コードは誤字などの小さな直しだけ | すべて(`.claude/settings.json` の拒否・確認の中で) | ADR、`docs/adr/README.md`、この文書、`CLAUDE.md`・`AGENTS.md`・`docs/agent-safety-rules.md`・`.claude/`、変更履歴の行、小さな直し、表のどの担当にも当たらないファイル(下の注) | 運用者が起動したモデル |
| Terraform 開発担当(`terraform-engineer`) | Terraform とテスト(`terraform test`)、tfvars、`org/README.md` 等、その領域の詳細設計書 | Read、Grep、Glob、Edit、Write、Bash | `org/`、`bootstrap/`、`environments/`、`modules/`、`config/operator-values.yaml`(付録Aの値をそのまま写す行の追加と、付録Aの改版の写しに限る)、development-lead が指定した詳細設計書 | development-lead と同じ |
| CI/CD 開発担当(`cicd-engineer`) | ワークフロー、検査のスクリプトとテスト | Read、Grep、Glob、Edit、Write、Bash | `.github/`、`scripts/ci/`、`.tflint.hcl`、`docs/detailed-design/cicd.md` | development-lead と同じ |
| インフラ実装レビュー担当(`iac-reviewer`) | Terraform の実装を、要件定義書・基本設計書・詳細設計書と照合して点検する(構成、命名、タグ、テストのテストケースID) | Read、Grep、Glob | なし | Sonnet |
| セキュリティレビュー担当(`security-reviewer`) | IAM、SCP、信頼ポリシー、公開範囲、機密情報、ワークフローの権限、指示書と設定 | Read、Grep、Glob | なし | development-lead と同じ |
| クラウドコストレビュー担当(`cost-reviewer`) | 費用の見積もり、要件定義書付録Aの数値との照合、課金が残る設定 | Read、Grep、Glob | なし | Sonnet |
| CI/CD レビュー担当(`cicd-reviewer`) | ワークフローと検査のスクリプトの変更が、検査を緩めていないかの点検 | Read、Grep、Glob | なし | Sonnet |
| 技術文書レビュー担当(`documentation-reviewer`) | 文書一次レビュー(要件定義書CON-019) | Read、Grep、Glob | なし | Sonnet |

- 表のどの担当の書いてよい場所にも当たらないファイル(`.gitleaks.toml`、`.gitignore`、`.pre-commit-config.yaml`、`.devcontainer/`、`docs/detailed-design/devcontainer.md`、`tests/` の共通部分、評価のスクリプト、テスト項目書、運用手順書、`docs/diagrams/` 等)は、development-lead が書くか、development-lead がどの担当に頼むかを決めて依頼文で場所を指定する。AI が作成・編集しないファイル(共通安全ルール S4 の `test-results/` の結果等)は、誰も書かない。

```mermaid
flowchart LR
  OP[運用者] <--> MAIN[development-lead<br/>計画・割り振り・git・PR]
  MAIN --> TF[terraform-engineer]
  MAIN --> CI[cicd-engineer]
  MAIN --> R1[iac-reviewer]
  MAIN --> R2[security-reviewer]
  MAIN --> R3[cost-reviewer]
  MAIN --> R4[cicd-reviewer]
  MAIN --> R5[documentation-reviewer]
```

## 2. 守ること
- git の操作(commit・push・branch・merge 等)と、PR・Issue・コメントの作成は、development-lead だけが行う。
- 開発担当は、書いてよい場所の外のファイルを変更しない。外の変更が必要な場合は、変更せずに development-lead に返す。
- 開発担当を同時に動かすのは、書いてよい場所が重ならず、一方の変更が他方の前提にならない場合のみとする。例えば、`org/` の新しいルートモジュールと、それを検査する `scripts/ci/terraform_check.sh` の変更は、互いに前提になるため、順に動かす。
- development-lead は、開発担当に依頼する前と受け取った後で、次を比較する(開発担当に Bash を渡すため、ツールの一覧だけでは git の操作を停止できない。定義ファイルでの禁止と、この確認で補う)。
  - ブランチ名と HEAD(`git branch --show-current`、`git rev-parse HEAD`)、`git stash list`:変わっていれば、開発担当が git の操作をした。
  - `git status --ignored` と `git diff`:書いてよい場所の外の変更と、コミットしないファイル(`*.local.tfvars` 等)への書き込みがないこと。
- 開発担当の Bash の操作で運用者に確認が出た場合は、運用者は、git の書き込みの操作、AWS に接続する操作(`terraform plan`・`output`・`show`、backend 付きの `terraform init`)、書いてよい場所の外への書き込みを拒否する。
- レビュー担当の所見は、合否の証跡にしない(共通安全ルール S4、要件定義書CON-015)。Codex のコード一次レビュー(基本設計書 7.5.1)は、これとは別に行う。
- レビュー担当への依頼文には、対象のファイルと範囲(節・行)、照らし合わせる正本の節を書く。運用者の決定や執筆の経緯は書かない。(R3。差分再レビュー R2 の所見 D21)ただし、レビュー規約 3.2・8章が渡すとする資料(要求・制約・公式資料・既存実装の根拠)が対象の節だけでは不足する場合は、それらも渡す(執筆の経緯は渡さない)。
- サブエージェントは、他のサブエージェントを呼ばない(割り振りは development-lead だけが行う)。
- レビュー担当のツールが読み取りだけであること、定義がそろっていることは、CI の `instructions-sync` が確認する(`docs/detailed-design/cicd.md` 8.1)。モデルの指定(`model`)は CI では確認せず、定義ファイルを変更する PR の最終レビューで運用者が確認する。

## 3. 呼ぶ条件

| PR の種類 | 実装 | 点検 |
|---|---|---|
| `org/`・`bootstrap/` | terraform-engineer | iac-reviewer、security-reviewer。予算・課金するリソースがあれば cost-reviewer |
| `environments/`・`modules/` | terraform-engineer | iac-reviewer、cost-reviewer。IAM・セキュリティグループ・公開・KMS・Secrets があれば security-reviewer |
| `.github/`・`scripts/ci/` | cicd-engineer | cicd-reviewer。`permissions`・OIDC・Secret・トークンがある場合と、`scripts/ci/check_instructions.py`・`.github/permissions-allowlist.yaml` を変更する場合は security-reviewer |
| `.claude/`・`CLAUDE.md`・`AGENTS.md`・`docs/agent-safety-rules.md` | development-lead | security-reviewer、documentation-reviewer |
| `docs/`(詳細設計書・運用手順書・図・ADR) | 各担当(ADR は development-lead) | documentation-reviewer |
| Dependabot の PR、`docs/` の外の誤字だけの直し | なし | なし(CI と運用者のレビューだけ)。`docs/` の誤字の直しでは documentation-reviewer を呼ぶ(CON-019) |

- 1つの PR が複数の種類に当たる場合は、当たる行のレビュー担当を合わせて呼ぶ。
- 呼んだレビュー担当、呼んだ条件、所見の件数(高・中・低)と対応の要約は、PR の説明の「関わったサブエージェント」の欄に書く。呼ばなかった場合は「なし(理由)」と書く。

## 4. 利用量を増やしすぎない工夫
- 呼び出し条件を差分から判定する:3章の条件に当たるレビュー担当だけを呼ぶ。1つの PR で呼ぶレビュー担当は、documentation-reviewer(CON-019 で必須)を除いて、原則3つまでとする。超える場合は、PR を分けられないかを先に考え、分けられない場合は、PR の説明に理由を書いて呼ぶ(レビュー担当を省いて数を合わせない)。
- 渡す範囲を絞る:レビュー担当には、変更したファイルと節、照らし合わせる正本の節を渡す。正本の全体を読ませない(R3:レビュー規約 3.2・8章の資料が不足する場合は、2章のとおりそれも渡す)。
- 新しく呼ぶのは1つの PR で1回:指摘を修正した後の確かめは、同じエージェントに続きで頼み(development-lead が、呼んだエージェントに追加の依頼を送る)、高・中の指摘を修正した箇所だけを渡す(新しく呼ぶと、再読み取りから開始されるため)。
- モデルを使い分ける:判断の重いセキュリティの点検と実装は development-lead と同じモデル、他のレビュー担当は Sonnet とする。
- 小さな PR では呼ばない:Dependabot の PR と、`docs/` の外の誤字の直しでは、サブエージェントを使わない。
- development-lead は再度読み取らない:レビュー担当が読んだファイルを development-lead が全文読み直さず、所見の該当の行だけを確認する。

## 変更履歴

| フェーズ | 日付 | 変更内容 | 対応 PR |
|---|---|---|---|
| 0 | 2026-12-10 | 初版(チーム1の8つの役割、呼ぶ条件、利用量の工夫) | #13 |
| v1.3 改訂(フェーズ0の停止中) | 2026-12-17 | 0章(開発体制、工程別の担当、AI に提供する情報の管理)を追加(決定 D25、ADR-0059) | (再開後) |
| v1.3 改訂(フェーズ0の停止中) | 2026-12-17〜18 | 反復型開発の基本方針(0.1.1。D35)、命名規約と新名称(0.5・1章。D34、ADR-0065)、access-coordinator の導入の手順(ADR-0064)、標準版・図のレビュー担当の整合(一次レビュー IR-090) | (再開後) |
| v1.4 改訂(フェーズ0の停止中) | 2026-12-23 | 要件定義書・基本設計書のレビューの手続を運用者の判断に改めた(D40)。access-coordinator を採用しない(D67、ADR-0064)。正本との違いの記述を改めた。v1.4 の構成図の作成担当を、実際の経緯に合わせて記録した | (この PR の番号) |
