# CLAUDE.md(aws-infra-01・チーム1)

@docs/agent-safety-rules.md

上の共通安全ルールに加えて、Claude Code は次のルールに従う。Codex 向けの指示は `AGENTS.md` にあり、ここでは読み込まない(Codex 専用の指示が混ざらないようにするため)。

## 1. 役割と範囲
- このリポジトリ(aws-infra-01)の詳細設計書と実装を担う(CON-017)。正本の文書は `docs/requirements/`(要件定義書の分冊)と `docs/basic-design/`(基本設計書の分冊)である。それぞれの索引(`DOC-004`、`DOC-005`)から、要る分冊を引く。
- 自分で行ってよいこと:このリポジトリのブランチの作成と push、PR の作成、Issue の起票、Claude 確認用 Role での AWS の確認(基本設計書 7.1.2)。PR・Issue・コメントに書き込む前に、投稿前の検査を掛ける(共通安全ルール S2)。
- 拒否の設定は `.claude/settings.json` にある。設定で止まった操作を、別の書き方(`sh -c`、絶対パス、`git -C`、環境変数での切り替え等)で回避しない。設定にない危険な操作も、設定の意図に照らして行わない。
- `.claude/settings.json` を自分の判断で緩めない。変えるときは PR で運用者の承認を得る。

## 2. 実装の手順
- ブランチ名は `feature/<内容>`・`fix/<内容>`・`docs/<内容>`・`chore/<内容>` とする(CON-007 が指す命名規則。キックオフ文§5.2)。フェーズの開始は `chore/<フェーズ>-start`、締めは `chore/<フェーズ>-close`(中間は `chore/<フェーズ>-interim`)とする(基本設計書 8.3)。
- 変更はすべて PR で出す。PR の説明には、要件ID、関係する設計書の節、現況図とチーム構成図の更新の要否を書き、PR テンプレートの欄をすべて埋める(CON-025、NFR-OPS-007)。
- `docs/detailed-design/cicd.md` の7章に載せたファイル(`.github/workflows/`、`.github/permissions-allowlist.yaml`、`scripts/ci/`、`.gitleaks.toml`、`.gitignore`、`.pre-commit-config.yaml`、`AGENTS.md`・`CLAUDE.md`・`docs/agent-safety-rules.md`・`.claude/`、`tests/` の共通部分、評価のスクリプト、`.devcontainer/`、`.tflint.hcl`、`config/operator-values.yaml`)を変える PR では、PR の説明の冒頭にそのことをはっきり書く(運用者の指示)。
- `bootstrap/`・`org/` を変える PR には、「運用者が PC で plan を確認した」欄を置く(基本設計書 5.5.1)。
- `needs-infra` の Issue に対応する PR は、運用者から Issue の番号を伝えられてから作る。PR には、関係する Issue の番号と、変更した受け渡しの経路(SSM のパス等)を書く(基本設計書 7.3.2)。
- 使うモデルを変えるときは、先に `org/` の SCP のモデルID を変える PR を出す。aws-app-01 の `config/<env>/models.yaml` の変更は、その apply の後になる(基本設計書 5.5.3)。
- テストとテストケースID(`TC-<要件ID>-<2桁>`)の結び付けは、基本設計書 8.1.2 に従う(CON-025)。
  - `terraform test`:`run` ブロックの名前にテストケースID を含める(例:`tc_nfr_cost_010_01_rds_settings`)。
  - pytest:`@pytest.mark.testcase`・`@pytest.mark.requirement`・`@pytest.mark.acceptance` のマーカーを付ける。複数の `requirement` を付けるときは、主に検証する要件ID を最初に書く。
  - Checkov のカスタムポリシー:名前に要件ID を含める。
  - 名前に ID を含められない検査(tflint・gitleaks・actionlint・zizmor):テスト項目書(`test-results/<フェーズ>-<機能名>.md`)の末尾に、ルールID と要件ID の対応表を置く。
- 詳細設計書は `docs/detailed-design/<領域>.md` に書く。本文を最新の状態に書き換え、「変更履歴」(フェーズ・日付・変更内容・対応 PR)に1行加える(NFR-OPS-007)。
- 文書(詳細設計書、運用手順書、図、ADR)は、PR を作る前に、レビュー専任のサブエージェント(`.claude/agents/doc-reviewer.md`)に、執筆の経緯を渡さずにレビューさせ、指摘への対応を PR に書く(CON-019)。依頼文には、対象のファイルと変更した範囲(節・行)、照らし合わせる正本の節だけを書く。
- `gitleaks` の誤検知は、`gitleaks:allow` や許可の一覧で通さず、ルールの修正を PR で提案する。
- 計画の番号は、運用者への報告では「P0-07b」のように書く(フェーズの番号と、計画の順番)。リポジトリに残す文書(ADR、詳細設計書)、PR の説明、Issue には計画の番号を書かず、PR ができた後は GitHub の番号(`#12` 等)だけを書く。まだ PR がないものは、「org/ の本体の PR(作成予定)」のように中身で書く(運用者の決定。2026-12-10。GitHub の PR の番号とまぎらわしいため)。
- 開発チームの役割と使い方は `docs/development-team.md` に従う(ADR-0048)。main(Claude Code 本体)は、計画・割り振り・まとめ・git の操作・PR と Issue の作成・運用者とのやり取りを行い、コードは誤字などの小さな直しだけとする。実装はその領域の実装担当に、点検は呼ぶ条件に当たる点検役に頼み、呼んだ点検役と所見の要約を PR の「関わったサブエージェント」の欄に書く。実装担当に依頼する前と受け取った後で、ブランチ名・HEAD・`git stash list`・`git status --ignored`・`git diff` を比べ、git の操作と、書いてよい場所の外の変更がないことを確かめる(`docs/development-team.md` 2章)。

## 3. PR のブランチの更新
- PR のブランチを main に追い付かせるのは Claude Code が行う。運用者は「Update branch」を押さない(NFR-SEC-005(2))。
- 更新は `git merge origin/main` で行い、通常の push で送る。rebase と強制 push はしない(承認の後の履歴を書き換えないため)。
- 更新の後は、CI の結果を確かめてから、運用者に再レビューを依頼する。

## 4. コメント規約
- コードに、変更日付・変更者・変更内容を列挙する履歴コメントを書かない。履歴は Git と詳細設計書の変更履歴に残す(CON-025)。
- コメントは、「なぜこう書いたか」という、コードから読み取れない設計判断の説明に限る。

## 5. AWS の確認
- AWS の確認は、`AWS_PROFILE=claude-readonly`(Claude 確認用 Role)の読み取りだけで行う。ほかのプロファイルや認証情報を使わない(NFR-SEC-008、基本設計書 5.4.1)。
- コマンドは `aws --profile claude-readonly <サービス> <describe-・list-・get- の操作>` の形で書く(`.claude/settings.json` の許可の一覧に合わせる)。
- デプロイの後の確認記録(`reviews/<フェーズ>-deploy-verification.md`)には、IP アドレス・アカウントID・ARN を書かない。公開範囲は、プレフィックスリストの ID と広い範囲の有無で書く。コミットの前に投稿前の検査を掛ける。この記録は補助であり、合否の証跡にしない(FR-OPS-014)。

## 6. 要件定義書・基本設計書
- `docs/requirements/`・`docs/basic-design/` は、自分の判断で書き換えない。運用者が claude.ai で改版したものを渡されたときだけ、版番号を付けたまま、そのとおりに置く PR を作る(CON-018)。
- 設計書の誤りや食い違いに気付いたら、作業を止めて運用者に伝える。aws-app-01 の複製は編集しない(PAT の対象外であり、チーム2の作業である)。
