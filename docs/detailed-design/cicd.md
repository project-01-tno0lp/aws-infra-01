# 詳細設計書:CI/CD(aws-infra-01)

- 対象:aws-infra-01 のワークフロー、検査のスクリプト、使ってよいアクションの一覧(基本設計書 5.9.4)。環境ロックと設定値の検査は、それぞれ始まるフェーズ(1a・1b)で書き足す。
- 入力:基本設計書 v1.2 の 5.2(CI/CD の流れ)、5.9(Rulesets・Environments・Actions の設定)、8.7(public 運用の前提のチェック)
- 実現する要件:NFR-SEC-001、NFR-SEC-013、NFR-SEC-014、NFR-OPS-005、FR-OPS-003

## 1. ワークフローの一覧(現在)

基本設計書 5.2.1 の一覧のうち、作成済みのものを示す。ほかのワークフローは、始まるフェーズで加える。

| ファイル | トリガー | 側 | ジョブ | 集約のジョブ(必須ステータスチェック) |
|---|---|---|---|---|
| `.github/workflows/ci.yml` | `pull_request`(opened・synchronize・reopened・labeled)、`push`(main) | PR 側 | `repo-hygiene`、`ci-scripts-test` | `required` |
| `.github/workflows/security-lint.yml` | 同上 | PR 側 | `gitleaks`、`actionlint`、`zizmor`、`workflow-policy` | `security-required` |

### 1.1 ジョブの内容

| ジョブ | 内容 | 根拠 |
|---|---|---|
| `repo-hygiene` | (1)`.gitignore` の対象に当たるファイルがコミットされていないことを、`git ls-files --cached --ignored --exclude-standard` で確かめる。(2)`.gitleaks.toml` に許可の一覧(`allowlist`・`allowlists`)がないことを確かめる(3章) | 8.7 の P-2 |
| `ci-scripts-test` | `scripts/ci/` のスクリプトの単体テスト(Python の標準ライブラリの unittest) | — |
| `gitleaks` | PR では base から head までのコミット、main への push では push の前後のコミットを、`.gitleaks.toml` で検査する(3章) | NFR-SEC-001、8.7 の P-2・P-4 |
| `actionlint` | ワークフローの静的検査。`run:` の中身は shellcheck で検査する。shellcheck は必須とし、ランナーにない場合はジョブを失敗させる | NFR-SEC-013(2) |
| `zizmor` | ワークフローのセキュリティの静的検査。`--offline` で、外部の API を使わない | NFR-SEC-013(2) |
| `workflow-policy` | 独自のワークフローの検査(2章) | 5.2.1、5.9.4、8.7 |
| `required`・`security-required` | `needs` のすべてのジョブの結果が `success` か `skipped` のときだけ成功する(`scripts/ci/check_needs.py`)。`if: always()` で、前のジョブが失敗しても必ず動く。`needs` には、そのワークフローのほかのすべてのジョブを並べる(2章の WF012 で検査する) | 5.2.1、FR-OPS-003 |

### 1.2 共通の書き方
- ワークフローの最上位の `permissions:` は `contents: read` とする(`{}` も可)。書き込みを要求できるのは、`.github/permissions-allowlist.yaml` に載せたジョブだけである。
- 必須のワークフロー(`ci`・`security-lint`)には、ワークフロー単位の `paths` を付けない。対象を絞るときは、ジョブ単位の `if:` でスキップする(スキップは集約のジョブで成功として扱う)。
- `run:` の中で `${{ }}` を展開しない。値は `env:` で環境変数として渡してから参照する(8.7 の P-3)。
- すべてのジョブに `timeout-minutes` を付ける。
- `actions/checkout` には `persist-credentials: false` を付ける(後のステップに認証情報を残さない)。
- ランナーは `ubuntu-24.04` に固定する(`ubuntu-latest` の切り替わりで、検査の結果が変わらないようにするため)。
- `concurrency` の group は、PR では PR 番号、push ではコミットの SHA で分ける。PR は、同じ PR の新しい実行が始まったら古い実行を取り消す。push は SHA ごとの group のため、どの実行も取り消されず、main のすべてのコミットが検査される。

## 2. 独自のワークフローの検査(`scripts/ci/check_workflows.py`)

YAML は、標準ライブラリだけで書いた読み取り器(`scripts/ci/mini_yaml.py`)で読む。CI に依存のパッケージを増やさないためである(NFR-SEC-013(5))。読み取り器は、このリポジトリのワークフローで使う書き方だけに対応し、アンカー、複数行のフロー形式等を見つけると WF000 で止める。止まった場合は、ワークフローの書き方を単純にする。YAML としての正しさは actionlint が確かめる。

| 規則 | 確かめること | 根拠 |
|---|---|---|
| WF000 | ワークフローを読み取れる(対応する書き方だけを使っている) | — |
| WF001 | `pull_request_target` を使っていない | NFR-SEC-014(5) |
| WF002 | 必須のワークフロー(`ci.yml`・`security-lint.yml`)のトリガーに `paths`・`paths-ignore` がない | 5.2.1 |
| WF003 | `run:` の中に `${{` がない | 8.7 の P-3 |
| WF004 | xtrace を使っていない。`set` のオプションの並びのどこかにある `x`(`set -x`・`set -e -x`・`set -euxo pipefail` 等)、`set -o xtrace`、`sh`・`bash` 等の `-x`、`shell:` の `-x`、`SHELLOPTS`・`BASH_XTRACEFD` を見つける | NFR-OPS-005(AC-NFR-OPS-005-01) |
| WF005 | ワークフローの最上位の `permissions:` が `contents: read` だけ(または `{}`)である。`read-all` や、ほかの権限の追加も認めない | NFR-SEC-013(3) |
| WF006 | ジョブが要求する `write` の権限が、許可の一覧にある。`write-all` は使わない | 5.9.4 |
| WF007 | `workflow_run` のワークフローで、`id-token: write` を要求していない。例外は、`phase-close.yml` のジョブ `config-check`(設定値の検査を呼ぶジョブ)だけ | NFR-SEC-014(4)、8.3.2 |
| WF008 | すべてのジョブ(再利用のワークフローを呼ぶものを除く)に `timeout-minutes` がある | 5.3.1 |
| WF009 | アクションと再利用のワークフローが、完全なコミット SHA(40桁)で固定されている。`docker://`、ジョブの `container:`、`services:` のイメージは、ダイジェスト(`@sha256:`)で固定されている | NFR-SEC-013(1)(5)、8.7 の P-7 |
| WF010 | `actions/upload-artifact` の `path` の文字列に、plan・state のファイル名がない | 8.7 の P-8 |
| WF011 | Secret を入れた環境変数を、`echo`・`printf` で出力していない | NFR-OPS-005(AC-NFR-OPS-005-01) |
| WF012 | 必須のワークフローの集約のジョブ(`ci.yml` は `required`、`security-lint.yml` は `security-required`)があり、`if: always()` を持ち、`needs` がそのワークフローのほかのすべてのジョブと一致する | 5.2.1 |

- WF006 の許可の一覧は、基本設計書 5.9.4 が対象とする PR 側のワークフローに加えて、main 側のワークフローも対象にする(main 側の `deploy` 等の `id-token: write` も一覧に載せる)。書き込みの権限の全体を1か所で見られるようにするためである。一覧の各行には、PR 側(`pr`)か main 側(`main`)かを `side` に書く。
- WF008 は、`timeout-minutes` の有無だけを確かめる。承認の後のジョブの上限(170分以下。5.3.1)の検査は、そのジョブを加えるフェーズ1a で WF008 に加える。
- 次の規則は補助の検査であり、すべての書き方を見つけられるわけではない。
  - WF010:`path` にディレクトリ(例:`out/`)を指定した場合、中に plan・state があっても見つけられない。plan・state をディレクトリに置かないことは、コードのレビューで確かめる。
  - WF011:別の変数に入れ直してから出力する書き方は見つけられない(Secret は GitHub がログでマスクする)。
- PR 側のワークフローの `permissions:` を、main 側の定義で検査して記録する処理(NFR-SEC-013(3))は、フェーズ1b の `pr-results` に入れる。それまでは、PR の中で検査とその設定を同時に書き換えられる(7章)。

## 3. gitleaks の設定

| ファイル | 内容 |
|---|---|
| `.gitleaks.toml` | 既定のルールに、次の独自のルールを加える |
| `.pre-commit-config.yaml` | コミットの前に、ステージした変更を gitleaks で検査する(手元のバイナリを使う `local` のフック) |

| ルール | 見つけるもの | 根拠 |
|---|---|---|
| `project-01-aws-account-id` | 前後が英数字でない12桁の数字(アカウントID の可能性) | 8.7 の P-4 |
| `project-01-aws-account-id-hyphenated` | 4桁ずつハイフンで区切った12桁の数字(コンソールが表示するアカウントID の形) | 8.7 の P-4 |
| `project-01-aws-arn-with-account` | アカウントID を含む ARN | 8.7 の P-4 |
| `project-01-aws-organization-id` | 組織ID(`o-…`)、OU の ID(`ou-…`) | キックオフ文§5.4.3 の項目3 |
| `project-01-bucket-name` | ランダムな接尾辞の付いた実際のバケット名(`project-01-<shared・dev・stg・prod>-s3-<用途>-<英数字8文字>`。用途はハイフンを含んでよい) | CON-007 |
| `project-01-terraform-state` | state の中身(state にだけ現れる `"lineage"` の UUID) | 8.7 の P-2 |
| `project-01-terraform-plan-json` | plan の JSON の中身(`"planned_values"`・`"resource_changes"`・`"prior_state"` の後に `{`・`[` が続くもの) | 8.7 の P-2 |

- 行末の `gitleaks:allow` による許可は使わない。CI と pre-commit の両方で `--ignore-gitleaks-allow` を付けて、許可の印を無効にする。
- `.gitleaks.toml` に許可の一覧(`[allowlist]`・`[[rules.allowlists]]` 等)を置かない。`repo-hygiene` で検査する。誤検知は、ルールの正規表現を見直して直す。許可の印や許可の一覧は残り続け、本物の漏洩の見落としにつながるためである。
- CI では `--redact` で、検出した値をログに出さない。
- PR の検査では、マージコミットも対象にする(`--no-merges` を付けない)。ただし、`git log -p` はマージコミットの差分を出さないため、main を取り込むマージで競合の解消として加えた内容は、PR の検査では見つからない場合がある。マージの方式は squash だけのため(5.9.1)、main への push の検査が、PR の変更の全体を1つのコミットとして検査し、これを補う。
- 自宅の IP アドレスは、gitleaks では検査しない(バージョン番号等との区別ができないため)。投稿前の検査(フェーズ1a)とログの検索(8.7 の P-12)で確かめる。

### 3.1 手元での gitleaks の用意
devcontainer に gitleaks と pre-commit を入れるまで(PR-5 で正式な devcontainer を入れる予定)は、次の手順で用意する。
1. `scripts/ci/install-tools.sh ~/.local/bin gitleaks` で、CI と同じ版の gitleaks を入れる(`~/.local/bin` を `PATH` に含める)。
2. pre-commit を入れ、リポジトリで `pre-commit install` を実行する。
3. pre-commit を使えない間は、コミットの前に `gitleaks git --pre-commit --staged --redact --no-banner --ignore-gitleaks-allow --config .gitleaks.toml` を手で実行する。

## 4. 検査ツールの版

サードパーティの GitHub Actions を増やさないため、検査ツールは配布元の GitHub Release のバイナリを `scripts/ci/install-tools.sh` で取得し、SHA-256 を照合してから使う。shellcheck は、ランナーのイメージ(`ubuntu-24.04`)に入っているものを使う。

| ツール | 版 | 配布物 | SHA-256 |
|---|---|---|---|
| gitleaks | 8.30.1 | `gitleaks_8.30.1_linux_x64.tar.gz` | `551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb` |
| actionlint | 1.7.12 | `actionlint_1.7.12_linux_amd64.tar.gz` | `8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8` |
| zizmor | 1.33.1 | `zizmor-x86_64-unknown-linux-gnu.tar.gz` | `3e6a301c7a820a2501915f5a9de8c0486da82bdec7965f068477538a98743d43` |

### 4.1 検査ツールの版の更新
Dependabot はこの方式の版を更新しないため、Claude Code が次の手順で更新の PR を作る(更新を確かめる時期は、運用手順書の定期メンテナンス作業一覧に載せる)。
1. 配布元の Release で、新しい版が公開から7日以上たっていることを確かめる(Dependabot の `cooldown` と同じ考え方。NFR-SEC-013(4))。
2. 配布元のチェックサムのファイル(または Release の配布物の digest)と、取得したファイルの SHA-256 が一致することを確かめる。
3. `scripts/ci/install-tools.sh` の表と本書の表を、同じ PR で変える。devcontainer(PR-5 で入れる予定)も同じツールを入れるため、その版もそろえる。

## 5. 使ってよいアクションの一覧(5.9.4)

Organization とリポジトリの設定「使えるアクション」は、GitHub が作成したもの(設定の「Allow actions created by GitHub」。`actions` と `github` の Organization のアクション)と、次の一覧のものだけにする。一覧の追加は、この表を変える PR で行い、運用者が設定を変える。

| アクション | 作成者 | 版 | 固定する SHA | 使う場所 |
|---|---|---|---|---|
| `actions/checkout` | GitHub | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` | すべてのジョブ |

- 現時点では、サードパーティのアクション(GitHub が作成したもの以外)は使っていない。
- 「Require actions to be pinned to a full-length commit SHA」により、GitHub が作成したアクションも SHA で固定する。

## 6. 必須ステータスチェック

| チェック名 | ワークフロー | 設定する時期 |
|---|---|---|
| `required` | `ci` | 本書を加えた PR のマージの後(フェーズ0の手順5) |
| `security-required` | `security-lint` | 同上 |

- Rulesets で、送信元を GitHub Actions に限り、最新化を必須にする(厳格モード。5.9.1)。

## 7. 最終レビューで必ず確かめるファイル

PR 側のワークフローは PR のブランチの定義で動くため、PR の中で検査そのものやその設定を書き換えれば、必須ステータスチェックを通せてしまう。運用者は、次のファイルを変える PR を、最終レビューで必ず確かめる(フェーズ1b からは、`pr-results` がテストの基盤の変更として記録する)。

| ファイル | 書き換えられた場合に起こること |
|---|---|
| `.github/workflows/` | 検査のジョブの削除、集約のジョブを常に成功させること |
| `.github/permissions-allowlist.yaml` | 書き込みの権限の追加 |
| `scripts/ci/` | 検査の規則の削除・緩和 |
| `.gitleaks.toml` | ルールの削除・緩和 |
| `.gitignore` | コミットしてはならないファイルの除外の削除 |
| `.pre-commit-config.yaml` | 手元の検査の無効化 |

## 変更履歴

| フェーズ | 日付 | 変更内容 | 対応 PR |
|---|---|---|---|
| 0 | 2026-12-08 | 初版。`ci`・`security-lint`、独自のワークフローの検査、gitleaks の設定、検査ツールの版、使ってよいアクションの一覧 | #2 |
