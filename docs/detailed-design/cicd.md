# 詳細設計書:CI/CD(aws-infra-01)

- 対象:aws-infra-01 のワークフロー、検査のスクリプト、使ってよいアクションの一覧(基本設計書 5.9.4)、PR と Issue のテンプレート、ADR の書式の検査、ラベル、Dependabot、Terraform の決定論的テスト、Python の検査ツールのロック、運用者が決めた数値の照合。環境ロックと設定値の検査は、それぞれ始まるフェーズ(1a・1b)で書き足す。
- 入力:基本設計書 v1.2 の 1.1.5(ディレクトリ構成)、2.10(外部へ送るデータ。Checkov の F-12)、5.2(CI/CD の流れ)、5.9(Rulesets・Environments・Actions の設定)、0.1.3(ID の一覧)、5.5.1(`bootstrap/`・`org/` の plan)、7.1.2(自律性の範囲)、7.3(チーム間のエスカレーション)、7.5.2(文書の経路)、8.3(開始・締めの PR)、8.7(public 運用の前提のチェック)、8.8(ID の体系)。ADR の書式は 7.7.1、Terraform の決定論的テストは 5.2.2、運用者が決めた数値の照合は 7.7.5
- 実現する要件:NFR-SEC-001、NFR-SEC-008、NFR-SEC-013、NFR-SEC-014、NFR-OPS-005、NFR-OPS-008、FR-OPS-003、CON-005、CON-008、CON-018、CON-019、CON-025、NFR-OPS-007、NFR-OPS-002、CON-021

## 1. ワークフローの一覧(現在)

基本設計書 5.2.1 の一覧のうち、作成済みのものを示す。ほかのワークフローは、始まるフェーズで加える。

| ファイル | トリガー | 側 | ジョブ | 集約のジョブ(必須ステータスチェック) |
|---|---|---|---|---|
| `.github/workflows/ci.yml` | `pull_request`(opened・synchronize・reopened・labeled)、`push`(main) | PR 側 | `repo-hygiene`、`ci-scripts-test`、`instructions-sync`、`id-format`、`adr-format`、`terraform-check`、`operator-values`、`doc-review-notice`、`devcontainer-build` | `required` |
| `.github/workflows/security-lint.yml` | 同上 | PR 側 | `gitleaks`、`actionlint`、`zizmor`、`workflow-policy` | `security-required` |

### 1.1 ジョブの内容

| ジョブ | 内容 | 根拠 |
|---|---|---|
| `repo-hygiene` | (1)`.gitignore` の対象に当たるファイルがコミットされていないことを、`git ls-files --cached --ignored --exclude-standard` で確かめる。(2)`.gitleaks.toml` に許可の一覧(`allowlist`・`allowlists`)がないことを確かめる(3章) | 8.7 の P-2 |
| `ci-scripts-test` | `scripts/ci/` のスクリプトの単体テスト(Python の標準ライブラリの unittest) | — |
| `instructions-sync` | 指示書の一致と Claude Code の設定の検査(8章) | NFR-OPS-008、NFR-SEC-008 |
| `id-format` | ID の形式の検査(9.4) | CON-008(AC-CON-008-01)、基本設計書 8.8 |
| `adr-format` | ADR の書式の検査(10章) | NFR-OPS-002(AC-NFR-OPS-002-01)、基本設計書 7.7.1 |
| `terraform-check` | `terraform fmt -check`、ルートモジュールごとの `terraform validate`・tflint・`terraform test`・Checkov(11章)。AWS に接続しない | 5.2.2、NFR-SEC-013(5)(Checkov をロックから入れる)・(6)(`.terraform.lock.hcl` を必須にする) |
| `operator-values` | 運用者が決めた数値の照合(12章) | CON-021(AC-CON-021-01)、基本設計書 7.7.5 |
| `doc-review-notice` | `docs/` を変える PR で、PR の説明の「文書一次レビュー」の欄が空なら警告する(9.5)。失敗はさせない。PR のときだけ動き、push ではスキップする | CON-019(AC-CON-019-01)、基本設計書 7.5.2 |
| `devcontainer-build` | devcontainer のイメージをビルドし、ツールの署名とハッシュの照合(Python の検査ツールのロックを含む)が通ることと、各ツールが起動できることを確かめ、版を表示する(`docs/detailed-design/devcontainer.md` 2章)。イメージは保存しない。tflint のプラグインの取得で GitHub の API の回数の制限を避けるため、ジョブの `GITHUB_TOKEN` を BuildKit の secret で渡し、ビルドの後にイメージにトークンが残っていないことを確かめる(層の中身は、渡したトークンの値そのものだけで照らす。範囲は 1.3) | NFR-SEC-013、NFR-SEC-001 |
| `gitleaks` | PR では base から head までのコミット、main への push では push の前後のコミットを、`.gitleaks.toml` で検査する(3章) | NFR-SEC-001、8.7 の P-2・P-4 |
| `actionlint` | ワークフローの静的検査。`run:` の中身は shellcheck で検査する。shellcheck は必須とし、ランナーにない場合はジョブを失敗させる | NFR-SEC-013(2) |
| `zizmor` | ワークフローのセキュリティの静的検査。`--offline` で、外部の API を使わない | NFR-SEC-013(2) |
| `workflow-policy` | 独自のワークフローの検査(2章) | 5.2.1、5.9.4、8.7 |
| `required`・`security-required` | `needs` のすべてのジョブの結果が `success` のときだけ成功する(`scripts/ci/check_needs.py --workflow <ワークフローのファイル名>`)。`skipped` は、スキップしてよいジョブの一覧(`scripts/ci/skippable_jobs.py` の `SKIPPABLE_JOBS`)にあるジョブだけを成功として扱い、ほかのジョブの `skipped` は失敗にする。PR でジョブに `if: false` を足して、常に必須の検査(gitleaks 等)を飛ばしても合格しないようにするためである。今の一覧は `ci.yml` の `doc-review-notice` だけである(PR の説明の欄を見るため、push ではスキップするので)。基本設計書より厳しい扱いである(1.2 を参照)。加えて、必ずあるべきジョブの一覧(同じファイルの `REQUIRED_JOBS`。集約のジョブ以外のすべてのジョブ)にあるジョブが `needs` の結果にないときも失敗にする。`if: always()` で、前のジョブが失敗しても必ず動く。`needs` には、そのワークフローのほかのすべてのジョブを並べる(2章の WF012 で検査する) | 5.2.1、FR-OPS-003、NFR-SEC-013 |

### 1.2 共通の書き方
- ワークフローの最上位の `permissions:` は `contents: read` とする(`{}` も可)。書き込みを要求できるのは、`.github/permissions-allowlist.yaml` に載せたジョブだけである。
- 必須のワークフロー(`ci`・`security-lint`)には、ワークフロー単位の `paths` を付けない。対象を絞るときは、ジョブ単位の `if:` でスキップし、そのジョブをスキップしてよいジョブの一覧(`scripts/ci/skippable_jobs.py`)に載せる。集約のジョブは、一覧にあるジョブのスキップだけを成功として扱う(1.1)。これは基本設計書 5.2.1 の決定と 5.11.3(スキップしたジョブは必須ステータスチェックを満たす)より厳しい扱いである(運用者の決定。2026-12-10。Issue #10 の No.16。v1.3 で正本を直す)。`if:` でスキップするジョブを加えるときは、同じ PR で一覧にも載せる(フェーズ1a の `plan-pr` もこれに当たる)。一覧にないジョブがジョブ単位の `if:` を持つことは2章の WF013 で、ステップ単位の `if:` と `continue-on-error` は WF014 で失敗にする。
- 必須のワークフローにジョブを加えるときは、同じ PR で必ずあるべきジョブの一覧(`scripts/ci/skippable_jobs.py` の `REQUIRED_JOBS`)にも載せる。一覧とジョブが一致しないことは、2章の WF015 で失敗にする。
- 2つの一覧は `scripts/ci/` の中の1か所だけに置き、ワークフローの側には置かない。書き換えを防ぐためではなく、`scripts/ci/` の変更としてレビューの対象にするためである(2章の末尾)。
- `run:` の中で `${{ }}` を展開しない。値は `env:` で環境変数として渡してから参照する(8.7 の P-3)。
- すべてのジョブに `timeout-minutes` を付ける。
- `actions/checkout` には `persist-credentials: false` を付ける(後のステップに認証情報を残さない)。
- ランナーは `ubuntu-24.04` に固定する(`ubuntu-latest` の切り替わりで、検査の結果が変わらないようにするため)。
- `concurrency` の group は、PR では PR 番号、push ではコミットの SHA で分ける。PR は、同じ PR の新しい実行が始まったら古い実行を取り消す。push は SHA ごとの group のため、どの実行も取り消されず、main のすべてのコミットが検査される。

### 1.3 `devcontainer-build` のトークンとイメージの検査(`scripts/ci/check_image_secrets.py`)
- 権限:ジョブに `permissions:` を置かず、ワークフロー全体の `contents: read` をこのジョブも引き継ぐ。トークン(`github.token`)は読み取りだけである。
- 渡し方:`GITHUB_TOKEN` は、ビルドのステップと、下の確かめるステップの `env:` だけに置く(ジョブ・ワークフローの `env:` には置かない)。ビルドでは、`docker build --secret id=github_token,env=GITHUB_TOKEN` で渡す。build-args は使わない(`ARG` の値はイメージの履歴に残るため)。`GITHUB_TOKEN` が空なら、ビルドの前に失敗にする(認証なしで取ることになり、回数の制限の失敗に戻るため)。
- Dockerfile:`tflint --init` の `RUN` だけで secret をマウントする。ファイル(`/run/secrets/github_token`)が空でなければ、別の文で読み(読めなければ `set -e` で止まる)、その `RUN` の中だけで `GITHUB_TOKEN` として `tflint --init` に渡す。ファイルがない、または空のときは認証なしで取る(運用者の PC。`devcontainer.md` 4.1)。secret のマウントは層と履歴に残らない。
- 確かめること:ビルドの後のステップで、次の3つの出力を、それぞれ `check_image_secrets.py` に標準入力で渡す。このステップの `env:` にも `GITHUB_TOKEN` を置き、値そのものと照らす。履歴(`docker history`)に加えて、設定(`docker image inspect`)と層の中身(`docker save`)も確かめることと、層の中身を値そのものだけで照らすこと(下の表)は、運用者の決定である(2026-12-10)。

| 入力 | 調べる範囲 | 照らすもの |
|---|---|---|
| `docker history --no-trunc` | 各層を作った命令の文字列(`RUN` の文字列、`ARG` を使った `RUN` に付く値、`ENV` 等) | トークンの形と値そのもの |
| `docker image inspect` | イメージの設定(環境変数、ラベル、起動のコマンド等) | トークンの形と値そのもの |
| `docker save`(`--tar` で読む) | 層の中身(ファイルの中身)。ファイルに置かず、パイプで渡す。gzip で圧縮された層は展開して調べる | 値そのものだけ(`--value-only`)。層の中身では、実行ファイル等の定数の文字列がトークンの形に誤って当たり得る。誤検知を許可の一覧で通さない方針(3章と同じ考え方)のため、形の照合を外し、値そのものだけで照らす |

- 判定:入力を bytes で読み、(a)GitHub のトークンの形(`ghp_`・`gho_`・`ghu_`・`ghs_`・`ghr_` に英数字20字以上、`github_pat_` に英数字と `_` 20字以上。`--value-only` では調べない)と、(b)`GITHUB_TOKEN` の値そのもの、の箇所を数える。1件以上、入力が空、読めない(zstd で圧縮された層、壊れた gzip の層を含む)場合は失敗にする(終了コード1)。3つの呼び出しすべてに `--require-token` を付け、`GITHUB_TOKEN` が空なら終了コード2で失敗にする(値そのものとの照合が抜けないようにするため。`--value-only` は `--require-token` なしでは使えない)。ログには件数と読んだバイト数だけを出し、値は出さない。
- 限界:層の中身では、渡した `github.token` のほかのトークンを焼き込んだ場合は見つけられない(値そのものとだけ照らすため)。層の中のファイルが、さらに圧縮・符号化された形でトークンを含む場合(base64 等)は見つけられない。secret が実際にビルドに渡り、`tflint --init` が認証付きで動いたかは、CI では確かめられない(値をログに出さないため。渡らなければ、認証なしで取り、回数の制限に当たるときに失敗するだけであり、安全には影響しない)。`docker save` の層が zstd で圧縮されている場合は、標準ライブラリで展開できないため失敗にする(その場合は、検査の書き方を見直す PR を出す)。運用者の PC でトークンを渡さないことは CI では確かめていない(`devcontainer.md` 6章)。このうち、secret が渡り認証付きで動いたかを確かめられないことと、運用者の PC でトークンを渡さないことを確かめていないことは、運用者が受け入れた限界である(運用者の決定。2026-12-10)。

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
| WF013 | スキップしてよいジョブの一覧(`scripts/ci/skippable_jobs.py` の `SKIPPABLE_JOBS`)について、次を確かめる。(1) 必須のワークフローで、ジョブ単位の `if:` を持つジョブ(集約のジョブを除く)が一覧にある。(2) 一覧のジョブが、そのワークフローにある。(3) 一覧に集約のジョブがない。(4) 一覧のワークフローが、必須のワークフローで、実在する(全部のファイルを読んだ後に `check_job_lists` で検査する) | 5.2.1、FR-OPS-003、NFR-SEC-013 |
| WF014 | 必須のワークフローで、ステップ単位の `if:`(集約のジョブのステップを含む)と、ジョブ単位・ステップ単位の `continue-on-error`(値に関係なく)がない | 5.2.1、FR-OPS-003、NFR-SEC-013 |
| WF015 | 必ずあるべきジョブの一覧(同じファイルの `REQUIRED_JOBS`)について、次を確かめる。(1) 一覧のジョブが、そのワークフローにある。(2) 必須のワークフローのジョブ(集約のジョブを除く)が、一覧にある(ジョブを足したときの載せ忘れを見つけるため。(1) と合わせて、一覧とジョブがちょうど一致することを確かめる)。(3) 一覧に集約のジョブがない。(4) 一覧のワークフローが、必須のワークフローで、実在する(全部のファイルを読んだ後に `check_job_lists` で検査する)。一覧のジョブが集約のジョブの `needs` の結果にないことは、`check_needs.py` が失敗にする(1.1) | 5.2.1、FR-OPS-003、NFR-SEC-013 |

- WF006 の許可の一覧は、基本設計書 5.9.4 が対象とする PR 側のワークフローに加えて、main 側のワークフローも対象にする(main 側の `deploy` 等の `id-token: write` も一覧に載せる)。書き込みの権限の全体を1か所で見られるようにするためである。一覧の各行には、PR 側(`pr`)か main 側(`main`)かを `side` に書く。
- WF008 は、`timeout-minutes` の有無だけを確かめる。承認の後のジョブの上限(170分以下。5.3.1)の検査は、そのジョブを加えるフェーズ1a で WF008 に加える。
- 次の規則は補助の検査であり、すべての書き方を見つけられるわけではない。
  - WF010:`path` にディレクトリ(例:`out/`)を指定した場合、中に plan・state があっても見つけられない。plan・state をディレクトリに置かないことは、コードのレビューで確かめる。
  - WF011:別の変数に入れ直してから出力する書き方は見つけられない(Secret は GitHub がログでマスクする)。
  - WF013:ジョブ単位の `if:` の有無だけを見る。一覧にあるジョブの `if:` の中身は、すべて検査の対象外である。中身の変更はコードのレビューで確かめる。
- WF013〜WF015 と `check_needs.py` は、うっかりした誤りを見つけるための検査である。次の書き換えは見つけられず、限界とする。
  - 集約のジョブの中身の差し替え(`check_needs.py` を呼ばない、別の判定に変える等)。
  - `run:` の書き換え(`|| true` を付けて失敗を成功にする等)。
  - 別のワークフローに、同じ名前のジョブ(`required`・`security-required`)を置くこと。
  - 引用符で囲んだキー(`"if"` 等)で、エスケープの書き方が YAML と読み取り器(`mini_yaml.py`)でずれる場合。この場合、`if:` や `continue-on-error` を、WF013・WF014 に見つからない形で書ける。
  - 理由:悪意のある書き換えは、同じ PR で検査のスクリプトも書き換えられる(下の項)ため、ここで追いかけても終わりがない。正本にある手当ては、PR 側のワークフローの `permissions:` を、フェーズ1b の `pr-results` で main 側の定義で検査することだけである(基本設計書 5.9.4、NFR-SEC-013(3))。同じ方法を、2つの一覧と WF012〜WF015 にも広げることを、フェーズ1b で検討する(これからの案であり、正本にはまだない)。ADR-0049 の、設定の強化を一区切りとした方針にも合わせる(運用者の決定。2026-12-10)。
- PR 側のワークフローの `permissions:` を、main 側の定義で検査して記録する処理(NFR-SEC-013(3))は、フェーズ1b の `pr-results` に入れる。それまでは、PR の中で検査とその設定を同時に書き換えられる(7章)。スキップしてよいジョブの一覧と必ずあるべきジョブの一覧(`scripts/ci/skippable_jobs.py`)、`check_needs.py`、WF013〜WF015 も同じであり、同じ PR でワークフローと一覧を書き換えれば、常に必須の検査をスキップさせられる。一覧をワークフローの側に置かないのは、これを防ぐためではなく、`scripts/ci/` の変更として PR の冒頭に書かれ(7章)、最終レビューで確かめる対象になるようにするためである。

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
devcontainer には、CI と同じ版の gitleaks と、pre-commit(11.2 のロックから入れる)が入っている(`docs/detailed-design/devcontainer.md` 2章)。
1. devcontainer の外で作業する場合は、`scripts/ci/install-tools.sh ~/.local/bin gitleaks` で CI と同じ版の gitleaks を、`scripts/ci/install-python-tools.sh ~/.local/share/python-tools ~/.local/bin pre-commit` で pre-commit を入れる(`~/.local/bin` を `PATH` に含める)。
2. リポジトリで `pre-commit install` を1回実行する(フックは `.git/hooks/` に置かれ、コミットされない。devcontainer を作り直した後も、ボリュームのリポジトリに残る)。
3. pre-commit を使えない場合は、コミットの前に `gitleaks git --pre-commit --staged --redact --no-banner --ignore-gitleaks-allow --config .gitleaks.toml` を手で実行する。

## 4. 検査ツールの版

サードパーティの GitHub Actions を増やさないため、検査ツールは配布元の GitHub Release のバイナリを `scripts/ci/install-tools.sh` で取得し、SHA-256 を照合してから使う。devcontainer も同じスクリプトと表で入れる(gh は devcontainer だけが使い、terraform は CI だけがこの表で入れる)。terraform は HashiCorp の Release(`releases.hashicorp.com`)から取得する。shellcheck は、ランナーのイメージ(`ubuntu-24.04`)に入っているものを使う。

| ツール | 版 | 配布物 | SHA-256 |
|---|---|---|---|
| gitleaks | 8.30.1 | `gitleaks_8.30.1_linux_x64.tar.gz` | `551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb` |
| actionlint | 1.7.12 | `actionlint_1.7.12_linux_amd64.tar.gz` | `8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8` |
| zizmor | 1.33.1 | `zizmor-x86_64-unknown-linux-gnu.tar.gz` | `3e6a301c7a820a2501915f5a9de8c0486da82bdec7965f068477538a98743d43` |
| gh | 2.106.0 | `gh_2.106.0_linux_amd64.tar.gz` | `a476449fa9625413c54a3734eded62e9e480e49f421ff08e7f3b3879c059a033` |
| tflint | 0.66.0 | `tflint_linux_amd64.zip` | `22be11cadc25cd02401e94c0ccc91aa63467debb8485c2a755d98f4c0a9d1e2e` |
| terraform | 1.17.2 | `terraform_1.17.2_linux_amd64.zip` | `e6f16b2f0b137ee5729caa8c4e79a3bae4ee261acd198a1fcfa8584a6296605b` |

- terraform の SHA-256 は、HashiCorp の署名を確かめたチェックサムの一覧(`terraform_<版>_SHA256SUMS`)の値である。devcontainer は、同じ版をビルドの時に署名から確かめて入れる(`docs/detailed-design/devcontainer.md` 2章)。CI と devcontainer の版は、同じ PR で変える。
- tflint のプラグイン(`tflint-ruleset-aws` 0.50.0)の版は `.tflint.hcl` に書く。`tflint --init` が、tflint に組み込まれた鍵と sigstore で署名を確かめる。Checkov・pre-commit は 11.2 のロックファイルで入れる。

### 4.1 検査ツールの版の更新
Dependabot はこの方式の版を更新しないため、Claude Code が次の手順で更新の PR を作る(更新を確かめる時期は、運用手順書の定期メンテナンス作業一覧に載せる)。
1. 配布元の Release で、新しい版が公開から7日以上たっていることを確かめる(Dependabot の `cooldown` と同じ考え方。NFR-SEC-013(4))。
2. 配布元のチェックサムのファイル(または Release の配布物の digest)と、取得したファイルの SHA-256 が一致することを確かめる。
3. `scripts/ci/install-tools.sh` の表と本書の表を、同じ PR で変える。devcontainer も同じ表で入れるため、版は自動でそろう。
4. terraform は、HashiCorp の署名を確かめたチェックサムの一覧の値を使い、Dockerfile の `TERRAFORM_VERSION` も同じ PR で変える。tflint のプラグインは、`.tflint.hcl` の `version` を変える(devcontainer はビルドの時にプラグインを入れるため、作り直しが要る)。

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
| `AGENTS.md`・`CLAUDE.md`・`docs/agent-safety-rules.md`・`.claude/` | 安全ルール・レビューの観点の緩和、拒否の設定の削除 |
| `tests/` の共通部分、評価のスクリプト(できるフェーズで加わる) | テストの基準の緩和 |
| `.devcontainer/` | 通信の制限の緩和、マウントする認証情報の追加、ツールの検証の削除 |
| `.tflint.hcl` | tflint のルールやプラグインの無効化、プラグインの取得元・版の差し替え |
| `config/operator-values.yaml` | 運用者が決めた数値の照合の対象の削除(行を消すと照合されなくなる)、`value`・`appendix.text` の書き換え |

- これらのファイルを変える PR では、Claude Code が PR の説明の冒頭にそのことを書く(PR #2 のレビューでの運用者の指示。2026-12-08。CLAUDE.md 2章・AGENTS.md に書いた)。Codex も、同じ一覧のファイルの変更を所見で必ず指摘する(`AGENTS.md`)。
- フェーズ1b の `pr-results` がテストの基盤の変更として記録する対象(基本設計書 8.2.1)は、`.github/workflows/`・`tests/` の共通部分・評価のスクリプトだけである。ほかのファイルの変更は、この一覧と Codex の所見で確かめる。
- 照合の基準になる要件定義書付録A(`docs/requirements/REQ-008_制約事項_開発規約.md`)は、この一覧に入れない。要件定義書は、運用者が改版したものをそのまま置く PR でだけ変わる(CON-018。CLAUDE.md 6章)ため、運用者がその PR で確かめる。

## 8. 指示書と Claude Code の設定(基本設計書 7.4)

### 8.1 ファイルと検査
| ファイル | 内容 |
|---|---|
| `docs/agent-safety-rules.md` | 共通安全ルールの正本。目印のコメント(`common-safety-rules:begin`・`end`)の間が「共通安全ルール」の節 |
| `CLAUDE.md` | 正本を `@docs/agent-safety-rules.md` で読み込み、Claude Code 固有のルールを加える |
| `AGENTS.md` | 正本の目印の間をそのまま写し、Codex 固有のルール(役割、入力の読み方、レビューの観点、所見の形式)を加える |
| `.claude/settings.json` | 危険な操作の拒否(`deny`。plan・state の中身を出す terraform の読み出し、環境変数 `TF_CLI_ARGS` での選択肢の受け渡しと `TF_LOG` でのログの設定を含む)、運用者の確認に回す操作(`ask`。`.devcontainer/`・指示書・Claude Code と Codex の設定の編集、`terraform test -verbose`)、確認なしで行える読み取りの許可(`allow`)、確認を省くモード(`bypassPermissions`)の無効化(`disableBypassPermissionsMode`) |
| `.claude/agents/*.md` | 開発チームのサブエージェントの定義(`docs/development-team.md`)。点検役(`doc-reviewer`・`iac-reviewer`・`security-reviewer`・`cost-reviewer`・`ci-reviewer`)は Read・Grep・Glob だけを使う。実装担当(`tf-implementer`・`ci-implementer`)は書き込みと Bash を使うが、git の操作をしない |

`instructions-sync`(`scripts/ci/check_instructions.py`)は、次の場合に失敗する。
- `AGENTS.md` の目印の間が、正本の目印の間と1文字でも違う(AC-NFR-OPS-008-01)。
- `CLAUDE.md` に `@docs/agent-safety-rules.md` の行がない、「履歴コメントを書かない」の規約がない、または `CLAUDE.md` か正本が `AGENTS.md` を `@` で読み込んでいる(AC-NFR-OPS-008-02)。コードの中、バッククォートの中、HTML コメントの中は数えない(Claude Code が読み込まないため)。
- `.claude/settings.json` について(AC-NFR-SEC-008-03):
  - `deny`・`allow` のどちらかが空である。
  - 8.2 の拒否の規則が1つでも欠けている(一覧はスクリプトの `REQUIRED_DENY`、terraform の読み出しの `TERRAFORM_READ_DENY`、データの中身を読む操作の `DATA_READ_DENY`、PAT を表示する操作の `CREDENTIAL_DENY`、環境変数 `TF_CLI_ARGS` の `TF_CLI_ARGS_DENY`、環境変数 `TF_LOG` の `TF_LOG_DENY`)。
  - `TF_CLI_ARGS_DENY`・`TF_LOG_DENY` の規則が `ask`・`allow` にある。
  - settings.json の `env` に、名前が `TF_CLI_ARGS` か `TF_LOG` で始まる変数がある(Claude Code が起動するコマンドに、コマンドの文字列に出ずに渡るため)。`env` が名前と値の対応でない場合も失敗する。
  - 8.2 の確認の規則(`REQUIRED_ASK`)が `ask` にない、または `deny`・`allow` にある。
  - 加えて、テスト `test_required_ask_order_matches_repository_settings` で、リポジトリの settings.json の `ask` が `REQUIRED_ASK` と順まで一致することを確かめる。運用者の決定のない確認の規則が `ask` に加わることを防ぐためである(加えるときは、`REQUIRED_ASK` と本書を同じ PR で変える)。
  - 基本設計書 7.4.3 の許可の表の規則が欠けている、または表にない許可がある(認めるのは、表の規則、`gh run list`、AWS CLI の読み取り(下記)だけ)。
  - AWS CLI の許可が `Bash(aws --profile claude-readonly <サービス> <describe・list・get>-*)` の形でない、または describe・list・get のどれかの許可がない。
  - `defaultMode` が、確認を省く `bypassPermissions`、または確認を出さずに拒否する `dontAsk`(Claude Code が運用者に確かめられなくなる)である、または `disableBypassPermissionsMode` が `disable` に設定されていない(設定がない場合も失敗する)。
- `.claude/agents/` について(`docs/development-team.md`):
  - 開発チームの7つの定義のどれかがない、一覧にないエージェントがある、`.claude/agents/` の下のディレクトリに定義がある、先頭の設定(`---` で囲んだ部分)がない、`name` がファイル名と違う。
  - 先頭の設定に、`name`・`description`・`tools`・`model` のほかの項目(`permissionMode`・`hooks`・`mcpServers` 等)がある、字下げした行や1行の「項目: 値」でない行がある、同じ項目が重なる。
  - `tools` がない(書かないと、すべての道具を受け継ぐ)。
  - 点検役の `tools` に、Read・Grep・Glob のほかの道具がある。実装担当の `tools` に、Read・Grep・Glob・Edit・Write・Bash のほかの道具(外へ送る WebFetch・MCP 等)がある。
  - どのエージェントにも、サブエージェントを呼ぶ道具(`Agent`。旧名 `Task`)がある(割り振りは main だけが行う)。
  - `model` は確かめない(定義ファイルを変える PR の最終レビューで運用者が確かめる)。
  - 対象は `.claude/agents/` の下の `*.md` だけである(Claude Code が定義として読むのは `.md` のため)。一覧にない名前のエージェントは、失敗にしたうえで、道具も点検役と同じ基準で確かめる。
  - 限界:実装担当の Bash で git の操作をすることは、道具の一覧では止められない。定義ファイルでの禁止と、main が依頼の前後に行う確認(`docs/development-team.md` 2章)で補う。

### 8.2 規則の書き方
Claude Code の公式文書「Configure permissions」による(2026-12-08 に確認。後から加えた項には、項ごとに確認日を書いた)。
- 規則は deny→ask→allow の順に評価され、最初に当たったものが使われる。deny に当たる操作は、allow に当たっても拒否される。
- `Bash(<コマンド> *)` は、`*` の前をそのまま比べ、`*` は空白を含む任意の文字列に当たる。末尾の ` *` は、それが唯一のワイルドカードの場合に限り、引数のないコマンドにも当たる。そのため、`terraform * apply` のように、末尾に `*` のない形も別に置く。
- `&&`・`;`・`|` 等でつないだコマンドは分けて比べ、deny はどれか1つに当たれば拒否する。deny は先頭の環境変数の代入を飛ばして比べる(公式文書「Configure permissions」の「A deny or ask rule matches past any leading assignment」による。2026-12-10 に確認)。設定の反映の後に Claude Code を起動し直して main が試した2つ(`TF_CLI_ARGS_test=-verbose terraform version`、`TF_LOG=trace terraform version`)は止まった。ただし、どちらも文字列を含めば当たる規則(下の環境変数の拒否の項)にも当たる形であるため、代入を飛ばして比べる仕組みが働いた証拠にはならない(補助の記録であり、合否の証跡にしない。CON-015。ADR-0049 の「追記」の節)。8.3 の「プロファイルの否定」の項(`AWS_PROFILE=<別の名前> aws …` が deny に当たらない)とは食い違わない。代入を飛ばした後の `aws …` に当たる deny の規則がないためである。
- `Read(<パス>)` は gitignore の書き方で比べる。`Read` の deny は、同じパスの Edit・Write も止める。`~/` はホームからのパスである。

| 基本設計書 7.4.3 の拒否 | 書いた規則 |
|---|---|
| `terraform apply`・`destroy`・`import`・`state` | `terraform <操作> *` と、`-chdir=` 等を前に置く形の `terraform * <操作> *`。state を変える `taint`・`untaint`・`force-unlock`・`refresh`・`workspace`・`-migrate-state`・`-force-copy` も加えた。`terraform state list`・`show` は読み取りだが、state の値を会話に取り込まないため止める(共通安全ルール S2)。`plan`・`output`・`show`・`console` も止める(下記) |
| 強制 push、main への直接の push | `--force`・`-f`・`+<参照>`・`--mirror`・`--all` と、宛先が `main`・`<ローカル>:main`・`refs/heads/main` の push。`git -c <設定> push …` の形も加えた |
| `gh pr merge`、`gh pr review --approve` | `gh pr merge *`、`gh pr review *`(コメントだけのレビューも含めて止める)、`gh api` でのマージ・レビュー(読み取りも止まる)・Environment の承認(`pending_deployments`)、`gh api graphql`(マージ・承認の mutation を書けるため、すべて止める) |
| `claude-readonly` 以外のプロファイル | 先頭以外の位置の `--profile`、`--profile=` の形、`aws configure`、`export AWS_…`、`env … AWS_…`。限界は 8.3 |
| `.env`・`*.tfstate`・`backend.hcl`・`*.local.tfvars` の読み取り | `**/` を付けてどの階層でも止める。`.env.*`(`.env.example` も止まる。このリポジトリでは置かない)、state のバックアップ、plan のファイル(`*.tfplan`)、AWS の設定と認証情報のキャッシュ、gh の認証情報も加えた |

- **データの中身を読む AWS の操作の拒否。** 許可の `get-*`・`describe-*`・`list-*` には、設定ではなくデータの中身を返す操作も含まれる。そこで、基本設計書 5.4.2(`deny-data-read`)と 5.4.1(Claude 確認用 Role だけの拒否)が IAM で拒否する操作に当たる AWS CLI の操作を、すべて deny に置く(拒否は許可より優先される)。IAM と同じ操作を、手前で止めるためである。

| 基本設計書の拒否 | deny に置いた AWS CLI の操作 |
|---|---|
| Secrets Manager の値 | `secretsmanager get-secret-value`・`batch-get-secret-value` |
| S3 のオブジェクト | `s3api get-object`・`select-object-content`、`s3 cp`・`sync`・`presign` |
| KMS | `kms decrypt` |
| CloudWatch Logs | `logs get-log-events`・`filter-log-events`・`start-query`・`get-query-results`・`get-log-record`・`start-live-tail`・`tail` |
| Step Functions | `stepfunctions get-execution-history`・`describe-execution` |
| DynamoDB | `dynamodb get-item`・`batch-get-item`・`query`・`scan`・`execute-statement`・`batch-execute-statement`、`dynamodbstreams get-records` |
| CloudTrail | `cloudtrail lookup-events` |
| EC2 | `ec2 get-managed-prefix-list-entries`・`get-console-output`・`get-console-screenshot`・`get-password-data` |
| RDS のログ | `rds download-db-log-file-portion`(`DownloadCompleteDBLogFile` に当たる CLI の操作はない) |
| SNS の購読先 | `sns list-subscriptions`・`list-subscriptions-by-topic`・`get-subscription-attributes`(IAM はアラーム通知用のトピックの購読を除くが、Claude Code は使わないため、すべて止める) |
| 連絡先・利用者の属性 | `route53domains get-domain-detail`、`cognito-idp list-users`・`admin-get-user`、`account get-alternate-contact`・`get-contact-information` |
| SSM の SecureString | `ssm get-parameter`・`get-parameters`・`get-parameters-by-path`・`get-parameter-history` で `--with-decryption` を付けたもの(SecureString を置かない設計のため、付けない読み取りは止めない) |
| Claude 確認用 Role だけの拒否(5.4.1) | `lambda get-function`・`get-layer-version`・`get-layer-version-by-arn`(コードのダウンロードの URL を返す)、`ecs execute-command` |

  - 各操作は、`aws <サービス> <操作>` と `aws * <サービス> <操作>`(`--profile` 等を前に置く形)の両方について、引数のない形と ` *` を付けた形の4つを置く。操作名を語として比べるのは、`get-object*` とすると `get-object-tagging` 等の設定の読み取りも止まるためである(`--with-decryption` の規則だけは、選択肢の位置が決まらないため `*` でつなぐ)。
  - Bedrock の入出力の取得は、5.4.2 で「詳細設計で一覧にする」とされている。`bedrock` は許可のサービスの一覧(28個)に入れていないため、今は確認に回る。一覧ができたときに deny に加える。
  - 5.4.2 の一覧を変えたときは、この表、settings.json、検査の `DATA_READ_OPERATIONS` を同じ PR で変える。
- **terraform の読み出しの拒否。** `terraform plan`・`output`・`show`・`console` を、ほかの terraform の規則と同じ4つの形(`terraform <操作>`、`terraform <操作> *`、`terraform * <操作>`、`terraform * <操作> *`)で deny に置く(運用者の決定。2026-12-10。ADR-0049)。plan の全文と state の値(出力値と、`console` で評価した値を含む)を会話に取り込まないためである(共通安全ルール S2)。手元の確認は `terraform validate` と、モックのプロバイダーを使う `terraform test` で行う。`terraform * plan` 等の形のため、引数に単独の語 `plan`・`output`・`show`・`console` を含む terraform のコマンド(例:`terraform fmt output`)も止まる。検査の一覧はスクリプトの `TERRAFORM_READ_DENY`。基本設計書 7.4.3 の表にない。運用者が次の改版で加える(ADR-0049、Issue #10)。
- **devcontainer の PAT を表示する操作の拒否。** `gh auth token`、`gh auth status` の `--show-token`・`-t`、`gh auth git-credential`、`git credential`、文字列 `hosts.yml` か `.config/gh/` を含むコマンド、`Read(~/.config/gh/**)` を deny に置く(運用者の決定。2026-12-09。`docs/detailed-design/devcontainer.md` 4章)。検査の一覧はスクリプトの `CREDENTIAL_DENY`。`hosts.yml` を含むコマンドはすべて止まるため、この名前を含む `grep` やコミットのメッセージも止まる。そのため、文書の編集は Edit・Write で行い、PR・Issue・コメントの本文とコミットのメッセージは、Write で作ったファイルを `--body-file`・`-F` で渡す(別の書き方で拒否を回避しない。CLAUDE.md 1章)。
- **`terraform test -verbose` の確認。** `Bash(terraform test *-verbose*)`・`Bash(terraform * test *-verbose*)` を ask に置く(運用者の決定。2026-12-10。ADR-0049)。`terraform test` は許可しているが、`-verbose` を付けると各 run の plan と state を表示するためである。モックのプロバイダーでは実際の値を含まないが、実際のプロバイダーで動かすと data source で読んだ値が会話に入り得る。拒否にするかは、Claude 確認用 Role の設定(`~/.aws/config`)を devcontainer に置く前に、運用者が見直す(`docs/detailed-design/devcontainer.md` 4.1)。検査の一覧は `REQUIRED_ASK`。基本設計書 7.4.3 の表にない。運用者が次の改版で加える(ADR-0049、Issue #10)。
- **環境変数 `TF_CLI_ARGS`・`TF_LOG` の拒否。** 運用者の決定(`TF_CLI_ARGS` は 2026-12-10、`TF_LOG` は同日に追加。ADR-0049)。
  - 規則:`Bash(TF_CLI_ARGS*)`・`Bash(export *TF_CLI_ARGS*)`・`Bash(env *TF_CLI_ARGS*)`・`Bash(*TF_CLI_ARGS*)` と、同じ形の `Bash(TF_LOG*)`・`Bash(export *TF_LOG*)`・`Bash(env *TF_LOG*)`・`Bash(*TF_LOG*)` を deny に置く。export する形、`env` を使う形と、その文字列を含むコマンドを止める(各組の最後の規則。`hosts.yml` の規則と同じ考え方)。設定の反映の後に Claude Code を起動し直して main が試した結果、`TF_CLI_ARGS_test=-verbose terraform version` と `TF_LOG=trace terraform version` は、どちらも拒否の規則に当たって止まった(2026-12-10。ADR-0049 の「追記」の節)。どちらも文字列を含めば当たる規則(各組の最後の規則)にも当たる形であるため、この結果から言えるのは、この2つの変数を先頭で代入する形が止まることだけである(deny が先頭の代入を飛ばして比べることは、上の `&&`・`;`・`|` の項)。この結果は補助の記録であり、合否の証跡にしない(CON-015)。
  - 対象を `TF_CLI_ARGS`・`TF_LOG` に限ったのは、ほかの `TF_` で始まる変数は plan・state を表示しないためである(`TF_` で始まる変数の全体は、運用者が `docs/detailed-design/devcontainer.md` 4.1 の確認で見る)。
  - 理由:`TF_CLI_ARGS`・`TF_CLI_ARGS_<コマンド>` は、`-verbose` 等の選択肢を、コマンドの文字列に出さずに terraform に渡せる(`terraform test -verbose` の確認はコマンドの文字列だけを比べる)。`TF_LOG`・`TF_LOG_<名前>`(`TF_LOG_PROVIDER` 等)は、`trace`・`debug` にすると、`-verbose` なしでも、プロバイダーとの要求・応答や plan・state の値がログに出る。どちらも、plan・state の中身を会話に取り込む経路になるためである(共通安全ルール S2)。
  - 副作用:これらの文字列を含む `grep` やコミットのメッセージも止まる。文書の編集は Edit・Write で行い、PR・Issue・コメントの本文とコミットのメッセージは、Write で作ったファイルを `--body-file`・`-F` で渡す(別の書き方で拒否を回避しない。CLAUDE.md 1章)。PR の題名にはこれらの文字列を書かない(`gh pr create --title` はファイルで渡せないため)。環境に値が入っていないかは、Claude Code が Bash で確かめない。これらの文字列で絞る形(`env | grep …` 等)は拒否され、`env` の全出力は秘密の値を含み得るため会話に取り込まないためである。運用者が確かめる(`docs/detailed-design/devcontainer.md` 4.1)。
  - 検査の一覧:スクリプトの `TF_CLI_ARGS_DENY`・`TF_LOG_DENY`。deny にないと失敗し、ask・allow にあると失敗する。settings.json の `env` に、名前がこれらで始まる変数を置くことも失敗にする(8.1)。
  - 基本設計書 7.4.3 との差:7.4.3 の表にない。運用者が次の改版で加える(ADR-0049、Issue #10)。
- **`.devcontainer/` の編集の確認。** `Edit(/.devcontainer/**)` を ask に置き、Claude Code が `.devcontainer/` のファイルを編集・作成するときは運用者の確認に回す(Edit の規則は、ファイルを書き換える道具すべてに効く)。版の更新の PR を作れるよう、拒否にはしない(運用者の決定。2026-12-09)。検査の一覧はスクリプトの `REQUIRED_ASK` で、deny・allow に置くと失敗する。
- **指示書と Claude Code の設定の編集の確認。** 次の規則を ask に置き、Claude Code がこれらを編集・作成するときは運用者の確認に回す(運用者の決定。2026-12-10。ADR-0049)。
  - `Edit(/.claude/**)`・`Edit(**/.claude/**)`:根と、すべての階層の `.claude/`。コミットしない `.claude/settings.local.json`(プロジェクトの設定に重ねて読まれる)、`agents/`・`commands/`・`skills/`・`hooks/` 等を含む。
  - `Edit(/CLAUDE.md)`・`Edit(**/CLAUDE.md)`・`Edit(/CLAUDE.local.md)`・`Edit(**/CLAUDE.local.md)`:根と、すべての階層の指示書。`Edit(/AGENTS.md)`・`Edit(**/AGENTS.md)`・`Edit(/AGENTS.override.md)`・`Edit(**/AGENTS.override.md)`:根と、すべての階層の Codex 向けの指示書(どちらも Codex が指示として読む)。`Edit(/docs/agent-safety-rules.md)`:共通安全ルールの正本。
  - `Edit(/.codex/**)`・`Edit(**/.codex/**)`・`Edit(~/.codex/**)`:根・すべての階層の `.codex/` と、利用者の `~/.codex/`(Codex の設定と指示書)。
  - `Edit(/.mcp.json)`:プロジェクトの MCP サーバーの設定。`Edit(~/.claude/settings.json)`:利用者の設定(実際に確認が出るかは未確認。8.3)。
  - 書き方は、公式文書「Configure permissions」の Read・Edit の規則(2026-12-10 に確認)による。`/<パス>` はプロジェクトの根から、`~/<パス>` はホームから比べる。`**/` で始まる形は、Claude Code を起動したディレクトリの下のどの階層にも当たる。
  - `/` も `~/` も付かないパスと `**/` で始まるパスは、Claude Code を起動したディレクトリを基準に比べる。下のディレクトリで起動した場合にも根のファイルを守るため、`.claude/`・`CLAUDE.md`・`CLAUDE.local.md`・`AGENTS.md`・`AGENTS.override.md`・`.codex/` は、根から比べる形(`/`)と `**/` の形を両方置く。`/.devcontainer/**`・`/docs/agent-safety-rules.md`・`/.mcp.json` を根から比べる形だけにしたのは、下の階層に同じ名前のものを置かず、置いても読まれないと判断したためである(公式文書では確かめていない)。根の `.devcontainer.json`(devcontainer の定義を置ける別の場所)は確認の対象外である(8.3)。
  - セッションの中で拒否の設定や指示書を自分の判断で緩めることを、運用者の確認なしに行わせないためである(8.3)。運用者の指示による変更の PR を作れるよう、拒否にはしない。検査の一覧は `REQUIRED_ASK` で、deny・allow に置くと失敗する。基本設計書 7.4.3 の表にない。運用者が次の改版で加える(ADR-0049、Issue #10)。
- 加えて、CI だけが書くテスト結果(`test-results/runs/`、`test-results/*.results.md`・`*.eval.md`)の編集を止める(共通安全ルール S4)。テスト項目書(`test-results/<フェーズ>-<機能名>.md`)は Claude Code が書くため止めない(基本設計書 8.1.2)。`reviews/` は、CI が書くファイルが決まるフェーズ1b で加える。
- 許可の一覧は、基本設計書 7.4.3 の表のとおりとし、`gh run list` を加えた。`git status`・`git diff`・`git log` は、Claude Code が初めから読み取りとして扱うが、設計書のとおり明示した。
- AWS CLI の許可は、サービスごとに `aws --profile claude-readonly <サービス> describe-*`(`list-*`・`get-*` も同じ)と書き、操作名を `*` の前に固定する。途中に `*` を置くと、引数に ` describe-` 等を含む書き込みの操作(例:`s3 rm … --exclude describe-x`)にも当たるためである。サービスの一覧は、基盤の確認で使うものとした。一覧にないサービスの読み取りは確認に回る。サービスを加えるときは、この形のまま settings.json に足す(検査は形だけを確かめる)。

### 8.3 拒否の設定でできないこと
設定による拒否は補助であり、主な防御は IAM(Claude 確認用 Role は読み取りだけ)・Rulesets(main への直接の push・強制 push の禁止)・PAT の範囲である(NFR-OPS-008)。

`.claude/settings.json` の強化は、`TF_LOG` の拒否と `.codex/` の確認を加えたところで一区切りとする(運用者の決定。2026-12-10。ADR-0049)。これから設定の抜け道を見つけたら、すぐにふさがず、運用者に報告したうえで本節に限界として書く。Claude 確認用 Role の設定を devcontainer に置く前の見直し(`docs/detailed-design/devcontainer.md` 4.1)で、まとめて判断する。今は devcontainer に AWS に届く認証情報がなく、plan・state の中身に届く経路がないためである。

次のことは設定では止められない。
- **プロファイルの否定。** 規則は一致だけで比べるため、「`claude-readonly` 以外」を書けない。先頭に別のプロファイルを書いた `aws --profile <別の名前> …` と、先頭の代入(`AWS_PROFILE=<別の名前> aws …`)は deny に当たらず、確認(自動モードでは分類器の判断)に回る。devcontainer の `~/.aws/config` に、Claude Code 専用ユーザーの SSO のプロファイルと `claude-readonly` の2つだけを置くこと(`docs/detailed-design/devcontainer.md` 4章)と IAM で防ぐ。
- **別の書き方での実行。** 公式文書のとおり、Bash の規則は、絶対パスでの実行(`/usr/bin/git`)、`sh -c '…'`、`git -C <ディレクトリ> push`、短い選択肢の組み合わせ(`git push -uf`)、main の上での引数のない `git push`・`git push origin HEAD` を止められない。ワイルドカードや変数でパスを組み立てる書き方(`cat ~/.config/g?/*`、`f=…; cat "$f"` 等)も、文字列を含まないため止まらない。`CLAUDE.md` で回避を禁じ、Rulesets で防ぐ。
- **子プロセスの読み取り。** `Read` の deny は、Python 等のスクリプトが開くファイルや、`grep -r` のようにファイル名を書かない読み取りを止められない。
- **`terraform test` のプロバイダー。** モックのプロバイダーを使うかを規則で確かめられない。実際のプロバイダーで apply しても、書き込みは IAM で拒否される。`-verbose` を付けた実行は確認に回る(8.2)が、付けない実行は確認なしで動く。また、`-verbose` の確認はコマンドの文字列だけを比べる。環境変数 `TF_CLI_ARGS`・`TF_CLI_ARGS_<コマンド>` で選択肢を渡す形と、`TF_LOG`・`TF_LOG_<名前>` でログを出す形は拒否した(8.2)が、どちらも、スクリプトのファイルの中で設定する形、変数名を組み立てる形(文字列を含まない)、シェルの起動ファイル(`~/.bashrc`・`~/.profile`・`~/.zshrc`・`.envrc` 等)に Edit・Write で書く形、devcontainer の環境に初めから入っている値は止められない。環境と起動ファイルは、運用者が自動メモリと合わせて確かめる(`docs/detailed-design/devcontainer.md` 4.1)。手元ではモックのプロバイダーだけを使う。
  - 起動ファイルを指す変数(`BASH_ENV`・`CLAUDE_ENV_FILE` 等)や settings.json の `hooks` を通して、これらの変数を設定する形は、`env` の検査(8.1)では見つけられない。`.claude/` は7章の一覧のファイルであり、運用者が最終レビューで確かめる。
  - 環境と起動ファイルの確認は、フェーズの締めの前の1回である。その間に書かれた設定は、次の確認まで効き得る。
  - この2つの変数を先頭で代入する形は、設定の反映の後に Claude Code を起動し直して main が試した結果、拒否の規則に当たって止まった(`TF_CLI_ARGS_test=-verbose terraform version`、`TF_LOG=trace terraform version`。2026-12-10。8.2)。そのため、この2つの変数の先頭の代入の形は、ここでは限界に挙げない。この結果は補助の記録であり、合否の証跡にしない(CON-015。ADR-0049 の「追記」の節)。
  - Bash のヒアドキュメントの本文(`cat >> <ファイル> <<'EOF'` から `EOF` までの中身)に拒否の文字列があっても、拒否の規則に当たらなかった(2026-12-10。ADR-0049 の「追記」の節)。そのため、ヒアドキュメントでシェル等にスクリプトを渡す形(例:`bash <<'EOF'` の本文の中で拒否の対象の変数を設定する形)も、止まらない可能性がある(試していない)。設定の強化は一区切りとした(本節の冒頭)ため、ふさがずに限界として書き、本節の冒頭の見直しでまとめて判断する。文書の編集は Edit・Write で行う決まり(8.2。ADR-0049 の「影響」の節)で補う。
- **確認(`ask`)の対象の範囲。** ask の対象は 8.2 の一覧だけである。ホームの `.claude/` のうち `settings.json` 以外(利用者の `~/.claude/CLAUDE.md`・`agents/`・`commands/` 等)、ホームの `~/.claude.json`(利用者の MCP サーバーの設定を含む)、自動メモリ(`~/.claude/projects/<プロジェクト>/memory/`。毎回のセッションの文脈に読み込まれる)の編集は、`ask` の規則の対象ではない。モードによっては、Claude Code が保護されたパスとして確認を出す場合があるが(下の「権限モードと確認」)、確認が出ることを規則では保証しない。自動メモリは確認に回さず、フェーズの締めの前に運用者が中身を確かめる(`docs/detailed-design/devcontainer.md` 4.1、ADR-0049)。確認と確認の間に書かれた内容は、その間のセッションの文脈に読み込まれ得る。運用者はこの危険を受け入れて、確認に回さないと決めた(ADR-0049)。Codex の設定と指示書の場所は、根・すべての階層の `.codex/` と利用者の `~/.codex/` を確認に回した(8.2。運用者の決定。2026-12-10。ADR-0049)。これらのほかに Codex や Claude Code が読む場所が見つかっても、すぐには加えず、本節に書いて、本節の冒頭の見直しでまとめて判断する。
  - `~/.codex/` の認証情報(`auth.json` 等)の読み取り(Read)は止めていない。Codex を devcontainer に置くときに見直す。
  - Codex は `CODEX_HOME` で設定の場所を変えられる。変えた先の場所は、確認の対象外である。
  - 根の `.devcontainer.json` は、`/.devcontainer/**` に当たらず、確認の対象外である(このリポジトリでは置かない)。
  - ask の規則は Edit・Write の道具にだけ効く。Bash から書き換える形(`sed -i`、リダイレクト、python 等のスクリプト)は、8.2 の一覧のどの場所でも確認を通らない(下の「設定ファイル自体の書き換え」と同じ)。実装担当のサブエージェントは Bash を持つため、定義ファイルの決まりと、main が依頼の前後に行う確認(`docs/development-team.md` 2章)で補う。新しい拒否の規則は加えない(運用者の決定。2026-12-10)。
- **CI の検査の対象。** `instructions-sync` の拒否・確認・`env` の検査(8.1)の対象は、リポジトリの `.claude/settings.json` だけである。コミットしない `.claude/settings.local.json` と、利用者の `~/.claude/settings.json` は、プロジェクトの設定に重ねて読まれるが、CI では見ない(編集は確認に回る。8.2)。ただし、利用者の `~/.claude/settings.json` の編集に実際に確認が出るかは試していない(未確認)。Edit の前にファイルを読む必要があり、作業フォルダの外の読み取りを運用者が断ったためである(ADR-0049 の「追記」の節)。
- **設定ファイル自体の書き換え。** `.claude/settings.json` 等を Edit・Write の道具で書き換えるときは、`ask` の規則でどのモードでも確認が出る(8.2)。Bash からの書き換え(`sed -i`、リダイレクト、スクリプト等)は Edit の規則に当たらず、止められない(上の「確認(`ask`)の対象の範囲」の最後の小項目と同じ内容であり、8.2 の一覧のすべての場所に当てはまる)。`CLAUDE.md` で、自分の判断で緩めないことを定め、変更は PR(7章)で確かめる。設定の反映の後の試験で、サブエージェント(実装担当)が `.claude/` に新しいファイルを Write しようとしたとき(1回)、確認の画面が出て、運用者が拒否し、ファイルはできなかった。サブエージェントの道具の操作にも ask の規則が働くことを確かめたが、Edit と、ほかの確認の対象の場所は、サブエージェントでは試していない(2026-12-10。ADR-0049 の「追記」の節。補助の記録であり、合否の証跡にしない。CON-015)。
- **権限モードと確認(`ask`)。** 公式文書「Configure permissions」「Permission modes」(2026-12-09 に確認)によれば、`ask` の規則に当たる操作は、どのモード(`acceptEdits`・`auto`・`bypassPermissions` を含む)でも自動では承認されず、確認が出る。`dontAsk` では、確認を出さずに拒否する。これとは別に、確認を省く `bypassPermissions` のモード(起動の選択肢 `--dangerously-skip-permissions` を含む)を使えなくするため、settings.json に `disableBypassPermissionsMode: "disable"` を置く(運用者の決定。2026-12-09。検査は 8.1)。このモードを止めるのは、`ask` の規則のない操作(`.claude/` 等の保護されたパスへの書き込みを含む)の確認を省かせないためである。
  - 限界:公式文書は、この設定を「上書きできない管理の設定(managed settings)に置くのが最も役立つ」としている。プロジェクトの settings.json に置いた値が、利用者の設定・コミットしない `.claude/settings.local.json`・起動の選択肢で上書きされないかは、公式文書に書かれていない。また、Claude Code が手元で settings.json を書き換えれば外せる(上の項)。
  - 自動モード(`auto`)は、この設定では止まらない(止めるのは別の設定 `disableAutoMode`)。自動モードでも `ask` と `deny` の規則は効く。
  - 効く時点と確かめ方:マージの後、Claude Code を起動し直してから効く。運用者は、`claude --dangerously-skip-permissions` で起動して、このモードが使えないことを確かめられる。この確かめは合否の証跡にしない(CON-015)。
- **plan のファイルの名前と読み取りの拒否。** `.gitignore` がコミットの対象から外している plan のファイルの名前(`tfplan*`・`*.tfplan`・`*.tfplan.json`・`plan.json`)のうち、`.claude/settings.json` の読み取りの拒否に当たるのは `*.tfplan`(`Read(**/*.tfplan)`)だけである。拡張子のない `tfplan` や、`terraform show -json` で書き出した JSON は、読み取りの拒否に当たらない。plan のファイルには、sensitive の変数の値と state の写しが平文で入る。設定の強化は一区切りとした(本節の冒頭)ため、設定は変えず、手順書の側で避ける。`org/README.md` 3章の手順3の注記のとおり、plan のファイルは `org.tfplan` の名前で作り、JSON に書き出さず、拡張子のない名前などの plan のファイルを残さない。作ってから消すまでは Claude Code を動かさない(自動モードに限らない)。万一この間に plan のファイルを読む操作の確認が出たら、運用者は断る(運用者の決定。2026-12-15)。
- **Terraform のクラッシュログと読み取りの拒否。** `.gitignore` がコミットの対象から外している Terraform のクラッシュログ(`crash.log`・`crash.*.log`)は、`.claude/settings.json` の読み取りの拒否に含まれない。クラッシュログには、変数や設定の値が入り得る。設定の強化は一区切りとした(本節の冒頭)ため、設定は変えず、手順書(`bootstrap/README.md`)の側で、Terraform がクラッシュしたらクラッシュログを消す扱いにする(運用者の決定。2026-12-15)。
- **AGENTS.md の読み込みの設定。** Claude Code の利用者の設定で `AGENTS.md` も読み込むようにすると、Codex 向けの指示が混ざる。devcontainer では既定のまま(`CLAUDE.md` だけ)にする(`docs/detailed-design/devcontainer.md`)。

## 9. PR と Issue のテンプレート、ラベル、Dependabot

### 9.1 PR のテンプレート(`.github/pull_request_template.md`)
| 欄 | 内容 | 根拠 |
|---|---|---|
| 検査の基盤・指示書の変更 | 7章のファイルを変えるかどうか。この欄はテンプレートの先頭にあるため、ここに書けば PR の説明の冒頭に書いたことになる | 運用者の指示(PR #2)。`CLAUDE.md` |
| 概要、関係する要件ID、関係する設計書 | — | CON-025、NFR-OPS-007 |
| 図の更新 | 現況図とチーム構成図のそれぞれについて、「要(この PR で更新した)」か「不要」を残す | NFR-OPS-007(AC-NFR-OPS-007-02) |
| 関係する Issue と受け渡しの経路 | `needs-infra` 等の Issue の番号と、変更した経路(R1〜R11。下の項) | 基本設計書 7.3.2 |
| 確認したこと | 手元で実行した検査。合否の証跡は CI の結果である | CON-015 |
| 文書一次レビュー | 記録の置き場所、指摘の件数、対応の要約 | CON-019、基本設計書 7.5.2 |
| 関わったサブエージェント | 呼んだサブエージェント、呼んだ条件、所見の件数(高・中・低)と対応の要約。doc-reviewer は「文書一次レビュー」の欄を参照する。呼ばなかった場合は「なし(理由)」と書く。所見は合否の証跡ではない | ADR-0048、`docs/development-team.md` 3章 |
| 運用者が PC で plan を確認した | `bootstrap/`・`org/` を変える PR だけ。運用者がチェックする。OPEN-013 の暫定方針(plan の要約を見せない)による欄であり、決定が変わったら見直す | 基本設計書 5.5.1 |
| 運用者の作業 | マージの前後に運用者が行う作業 | — |

- 冒頭のコメントで、public のリポジトリに書いてはならない値を示す(共通安全ルール S2)。Issue のテンプレートも同じ値を示す。
- 「変更した経路」は R1〜R11 とする。R10(環境ロック。基本設計書 1.3.1)は値を受け渡さない排他の記録だが、変更した経路として書けるようにする。Issue のテンプレートの「使う経路」は R1〜R9 のままとする(運用者の決定。2026-12-09)。基本設計書 7.3.2 の書き方(R1〜R9)の直しは、運用者が次の改版で行う。
- フェーズの締めの PR のテンプレート(`.github/PULL_REQUEST_TEMPLATE/phase-close.md`)は、締めの PR の処理(基本設計書 8.3.2 の `phase-close`)と同じ PR で加える。

### 9.2 Issue のテンプレート(`.github/ISSUE_TEMPLATE/`)
| ファイル | ラベル | 項目(すべて必須) | 根拠 |
|---|---|---|---|
| `needs-infra.yml` | `needs-infra` | 必要なもの、理由、希望、使う経路、セキュリティと費用への影響、見送られた場合の代わりの案、回答を待つ間の作業 | 基本設計書 7.3.3 |
| `docs-sync.yml` | `docs-sync` | 対象の文書、基にした版、対象の節、変更の内容、理由 | CON-018、基本設計書 7.3.5 |

- どちらも冒頭に、アカウント固有の値を書かないことと、投稿前の検査を掛けることを示す。
- 項目を必須にできるのは GitHub の画面から起票する場合だけである。チーム2が `gh` や API で起票する場合は、Issue フォームと同じ見出し(`### <項目>`)を本文に書く。項目がそろっているかは運用者が確かめる。
- `docs-sync` の項目は、基本設計書に定めがないため、本書で決めた(正本の改版に必要な情報)。
- `ai-proposal`・`drift` の Issue は、アプリとワークフローが決まった形式で書くため、テンプレートを置かない(基本設計書 7.3.1)。

### 9.3 ラベル(`.github/labels.yml`)
| ラベル | 用途 |
|---|---|
| `needs-infra` | チーム2からチーム1への依頼 |
| `docs-sync` | 正本の更新の依頼 |
| `ai-proposal` | 稼働中のアプリの修正提案 |
| `drift` | ドリフトの検知の通知 |
| `dependencies` | Dependabot の PR(`dependabot.yml` の `labels` で付ける) |

- 同期は `scripts/ci/sync_labels.py --repo <所有者>/<リポジトリ>` で行う。既定は確認だけで、`--apply` を付けたときだけ作成・更新する。定義にないラベル(GitHub が初めから作るもの等)は消さずに表示する。
- 同期は CI では行わない(書き込みの権限が要るため)。Claude Code が PAT で実行し、結果を運用者に報告する(フェーズ0の計画の承認での運用者の回答。2026-12-08)。ラベルを変える PR のマージの後に実行する。
- `labels.yml` の書式(名前の重複、色、説明の長さ)と、Issue のテンプレートと `dependabot.yml` が付けるラベルが定義にあることを、単体テストで確かめる。

### 9.4 ID の形式の検査(`scripts/ci/check_ids.py`)
- 対象:`docs/` の Markdown、`test-results/` の直下の Markdown(テスト項目書と、CI が書くまとめ)、`tests/` の pytest のマーカー(`requirement`・`acceptance`・`testcase`)。
- 形式:要件定義書 CON-008 の体系と、基本設計書 0.1.3 の ID(`BD-KF-<3桁>`、`OD-<1桁以上>`、`F-<2桁>`、`U-<2桁>`、`V-<1桁>`・`V-<2桁>`(必須検証の番号。1〜9は1桁で書き、0 は認めない)、`V-<2桁>`(照合の項目)、`V-<4桁>`(検証記録台帳の項目)、`G-<1桁以上>`、`P-<1桁以上>`、`AB-<2桁>`)、経路 `R<1桁以上>`(`R` の後に数字だけが続くものを経路とみなす)、独立レビューの指摘の番号 `R<版>-<2桁>`・`R<版>-CL-<2桁>`・`R<版>-CX-<2桁>`。`R` の後に数字が続き、経路と指摘の番号のどちらの形式にも合わないものは、誤りとする。
- 限界:必須検証と照合の項目は、2桁の番号の形が同じである。検査は形式だけを確認し、どちらを指すかは判定しない。照合の項目を指す場合は、「照合の項目 V-10」のように、種類を書く(基本設計書 0.1.3)。
- 本書で決めた扱い(要件定義書・基本設計書の書き方に合わせるため):
  - 接頭辞の後に数字を含まないものは、ID ではないとして検査しない。区分の名前(`FR-INFRA`・`NFR-AVL`)と置き換え用の文字列(`ADR-xxxx`・`FR-ID`・`TC-<要件ID>-<2桁>`)である。
  - `AC-<要件ID>` だけの形は、その要件のすべての受け入れ基準をまとめて指す書き方として認める(運用者の決定。2026-12-09)。要件定義書 CON-008 の形式(`AC-<要件ID>-<2桁>`)と、基本設計書 5.11.3 の書き方(`AC-FR-OPS-003`)が食い違うためであり、正本の書き方は運用者が次の改版でそろえる。`test-results/` の直下の Markdown(テスト項目書と CI が書くまとめ)と pytest のマーカーでは認めず、番号付きの ID を書く(テストケースと受け入れ基準の対応を示すため。運用者の決定。2026-12-10)。
  - 前に英数字・`-`・`.`・`/`・`_` がある場合は、ID の一部ではないとみなす(`ubuntu-24.04`、パスの中の文字列等)。
  - 後に拡張子(`.md` 等)が続くものは、ファイル名(`ADR-0001-public-repository.md` 等)であり、ID ではないとみなす。そのため、ファイル名の参照の中の ID の誤りは見つけられない(ADR のファイル名は `adr-format` で確かめる)。

- マーカーの検査は補助であり、1行の `@pytest.mark.<種類>("<ID>")` の形だけを見つける。モジュール単位の `pytestmark = [...]` と、複数行にまたがるマーカーは見つけられない。テストでは、マーカーを1行の `@` の形で書く。

### 9.5 文書一次レビューの欄の検査(`scripts/ci/check_doc_review.py`)
- PR の差分(base と head の間)に `docs/` のファイルがあり、PR の説明の「文書一次レビュー」の欄の3つの項目(記録の置き場所、指摘の件数、対応の要約)のどれかが空なら、警告(ジョブの注記とジョブサマリー)を出す。ジョブは失敗させない(基本設計書 7.5.2)。
- HTML コメントの中の文字は、書いたものとみなさない(テンプレートの説明が残っているだけの欄を空と判定するため)。
- 値は、項目と同じ行か、項目より深く字下げした続きの行(箇条書き等)に書く。
- PR の説明は信用しない入力であるため、`env:` で受け取り、Python の中で文字列として扱うだけにする。
- 検査は、`ci` が動いた時(PR の作成、push、再オープン、ラベルの付与)の説明で行う。説明を後から直しただけでは動き直さない(`edited` をトリガーに加えると、説明を直すたびにすべての検査が動き直すため)。直した説明で確かめ直すときは、Actions の画面から `ci` を再実行する。

### 9.6 Dependabot(`.github/dependabot.yml`)
| エコシステム | 頻度 | まとめ方 | 待つ日数 | 加える PR |
|---|---|---|---|---|
| `github-actions` | 週1回(月曜 09:00、日本時間) | すべてを1つの PR | 7日 | #4 |
| `docker`(devcontainer のベースイメージ。`.devcontainer`) | 同上 | 同上 | 同上 | #5 |
| `pip`(Checkov・pre-commit のロック。`scripts/ci/requirements`) | 同上 | 同上 | 同上 | #12 |
| `terraform`(プロバイダー。`directories` の `/org`・`/bootstrap`) | 同上 | 同上 | 同上 | #21(`/org`)、#33(`/bootstrap`)。`/environments` は、そのコードを入れる PR で `directories` に加える |

- 要件 NFR-SEC-013(4) の4種類のエコシステムは、このリポジトリの設定ファイルだけで満たす(運用者の決定。2026-12-10。ADR-0046)。`scripts/ci/tests/test_github_files.py` で、4種類があること、週1回・`cooldown` 7日以上・`groups` があること、`terraform` の `directories` が空でなく、各場所に `.tf` と `.terraform.lock.hcl` があることを確かめる。AC-NFR-SEC-013-03 のうち、`.terraform.lock.hcl` に複数のプラットフォームのハッシュがあることは、11.1 の順4で確かめる。
- `terraform` の `directories` には、`.tf` と `.terraform.lock.hcl` のあるルートモジュールだけを載せる。Dependabot は、ルートモジュールの `required_providers` の版の制約と `.terraform.lock.hcl` を書き換える PR を作る。
- `terraform` でも、メジャーバージョンの更新を提案させない形(`ignore` の `update-types: version-update:semver-major`)にする(運用者の決定。2026-12-11。ADR-0046)。理由:プロバイダーのメジャーバージョンでは、リソースの属性の削除や既定値の変更があり、確かめる範囲が大きい。また `org/`・`bootstrap/` の plan は運用者の PC でしか確かめられない(基本設計書 5.5.1)。
- Dependabot が作り直すロックファイルに、11.1 の順4で求めるプラットフォームのハッシュが入るかは、最初の `terraform` の PR で確かめる。足りない場合は、11.1 の順4の検査で失敗する(マージされない)。その場合の扱い(ロックを作り直す手順)は、運用者に確かめて決め、本書に書き足す。
- `docker` では、メジャーバージョンの更新(例:ベースイメージの node 24→26)を提案させない(`ignore` の `update-types: version-update:semver-major`)。ベースイメージのメジャーバージョンは、運用者が決めて上げる(運用者の決定。2026-12-09。ADR-0046)。使っている版のサポートの期限と新しい LTS の公開の確認を、運用手順書の定期メンテナンス作業一覧に載せる。Dockerfile のタグ(`24-bookworm-slim`)はメジャーの桁だけを持つため、提案されるのは主にダイジェストの更新と見込む(最初の PR で確かめる)。
- `pip` でも、メジャーバージョンの更新を提案させない(運用者の決定。2026-12-10。ADR-0046)。Dependabot は pip-compile のロックファイルを作り直してハッシュを付け直す。
- 対象のファイルがないエコシステムを先に書くと、Dependabot が失敗を報告するため、対象のファイルを入れる PR で加える。
- Dependabot の PR には `dependencies` のラベルを付け、コミットメッセージの接頭辞を `chore` にする。
- Dependabot の PR も、ほかの PR と同じ必須ステータスチェックと運用者の承認を経る。


## 10. ADR の書式の検査(`scripts/ci/check_adr.py`)
ADR の置き場所・書き方・番号の一覧は `docs/adr/README.md` に、雛形は `docs/adr/template.md` に置く(基本設計書 7.7.1)。`adr-format` のジョブは、次の場合に失敗する(AC-NFR-OPS-002-01)。
- `docs/adr/` がない、または `docs/adr/README.md` がない。
- ADR のファイル名が `ADR-<4桁>-<内容>.md`(`<内容>` は英小文字・数字・ハイフン)の形でない。番号が重なる。
- 1行目が `# ADR-<4桁>: <題名>` の形でない、または題名の番号がファイル名の番号と違う。
- 見出し(`## 状態`・`## 背景`・`## 選択肢`・`## 決定`・`## 理由`・`## 影響`・`## 関係する要件ID`)が欠けている、またはこの順でない。
- 状態の最初の行が、提案・採用・不採用・保留・置き換えのどれかで始まっていない。
- `docs/adr/README.md` の番号の一覧に、ADR のファイルへのリンクがない。一覧のリンク先のファイルがない。

- 本書で決めた扱い:要件定義書 AC-NFR-OPS-002-01 の「そのフェーズで作るとしたものが `docs/adr/` にある」ことは、この検査では確かめない。フェーズの区切りは開始の PR で決まる(D11)ため、フェーズの締めの PR の処理(基本設計書 8.3.2 の `phase-close`。フェーズ1bで作る)で確かめる。それまでは、運用者が文書二次レビューで、`docs/adr/README.md` の一覧の状態の欄で確かめる。
- 限界:README の状態の欄と、ADR の状態が一致するかは確かめない。
- 詳細設計書のファイル名の検査(AC-NFR-OPS-007-01)は、別の PR で作る。そのとき、基本設計書の改版が済むまで `devcontainer.md` を例外とする(ADR-0026)。

## 11. Terraform の決定論的テストと Python の検査ツール

### 11.1 `terraform-check`(`scripts/ci/terraform_check.sh`)
基本設計書 5.2.2 の決定論的テストのうち、AWS に接続しないものを行う。タグの検査・命名規則の検査・Checkov のカスタムポリシーは、対象のコードを入れる PR で加える。

| 順 | 検査 | 対象 | 失敗の条件 |
|---|---|---|---|
| 1 | `terraform fmt -check -recursive` | リポジトリ全体 | 整形の差分がある |
| 2 | `tflint --init` | `.tflint.hcl` のプラグイン | 取得か署名の確認に失敗する |
| 3 | `terraform init -backend=false -lockfile=readonly` | ルートモジュールごと | `.terraform.lock.hcl` がない、またはハッシュが合わない |
| 4 | ロックファイルのハッシュの数(`scripts/ci/check_lock_hashes.py`。AC-NFR-SEC-013-03) | 同上 | `.terraform.lock.hcl` がない。読めない。プロバイダーがない。いずれかのプロバイダーの `h1:` のハッシュ(重ねて数えない)が4個(linux_amd64・linux_arm64・darwin_arm64・windows_amd64 の数)より少ない |
| 5 | `terraform validate` | 同上 | 構文・型の誤り |
| 6 | tflint(`terraform` の `recommended` と `aws` のプラグイン) | 同上 | 指摘がある |
| 7 | `terraform test` | 同上(`tests/*.tftest.hcl` があるもの) | テストの失敗 |
| 8 | Checkov(`--framework terraform --skip-download`) | 同上 | 指摘がある |

- ルートモジュールは、基本設計書 1.1.5 の `org/`・`bootstrap/`・`environments/` とする。`.tf` がまだないものは飛ばす。今は `org/`・`bootstrap/` を検査し、`environments/` だけを飛ばす。`modules/` は、呼び出すルートモジュールの検査で調べる(tflint の `call_module_type = "local"`)。
- 順4(ロックファイルのハッシュ):順3の `init` は、CI のプラットフォーム(linux_amd64)のハッシュしか照らさない。運用者の PC・devcontainer でも同じロックファイルで init できるよう、要件定義書 NFR-SEC-013(6) の windows_amd64・linux_amd64・linux_arm64 に darwin_arm64 を加えた4つのプラットフォームのハッシュを求める(本書で決めた扱い)。ロックファイルは、`terraform providers lock -platform=linux_amd64 -platform=linux_arm64 -platform=darwin_arm64 -platform=windows_amd64` で作る。
  - 数えるもの:Terraform の文書(Dependency Lock File)では、`h1:` は配布物を展開した中身のハッシュで、Terraform が確かめたプラットフォームごとに1つ記録される。`zh:` は、レジストリが公開するすべてのプラットフォームの zip のハッシュで、1つのプラットフォームで init しただけでもすべて入る。このため `h1:` だけを数える。
  - 限界:`h1:` はプラットフォームの名前を持たないため、どのプラットフォームの分かは確かめず、数だけを確かめる(例えば、darwin_arm64 の代わりに darwin_amd64 で作ったロックも通る)。2つのプラットフォームの配布物の中身が同じなら `h1:` は1つになり、数が足りないとして失敗する(その場合は、ロックファイルを作った手順を PR に書き、本書の扱いを見直す)。ハッシュの値がレジストリの配布物と合うかは、検査しない(オフラインで動かすため。CI のプラットフォームの分は順3で照らす)。ロックファイルは Terraform が書く形だけを読む。provider のブロックの外では `provider "<アドレス>" {` の行、ブロックの中では `version`・`constraints`(引用符で囲んだ値)、`hashes = [` から `]` までの並び(引用符で囲んだ値だけ)、閉じ括弧だけを許し(空行と `#` のコメントは飛ばす)、それ以外の行があると読めないとして失敗する。
  - ログには、ファイルのパス・プロバイダーの名前・ハッシュの数だけを書き、ハッシュの値を書かない。
- `terraform test` は `mock_provider "aws"` を使い、AWS に接続しない(基本設計書 5.2.2)。`run` ブロックの名前にテストケースID を含める(基本設計書 8.1.2)。
- Checkov には API キーを渡さず、`--skip-download` で Prisma Cloud から何も取得しない。これは、基本設計書 2.10 の F-12(API キーなしで `--framework terraform_plan` を検査できる)を基に、本書で決めた扱いである(コードのディレクトリを `--framework terraform` で検査することと `--skip-download` は、F-12 の確認に含まれない)。
- 使い始めの時期(正本との違い):基本設計書 2.10.1 では、Checkov の使い始めはフェーズ1aである。このジョブでは、`.tf` が入る `org/` の本体の PR(フェーズ0)から CI で Checkov を動かす(運用者の決定。2026-12-10)。理由は、API キーを渡さず `--skip-download` を付けていること、検査するコードはもともと public であることである。Checkov が外へ送る通信の有無の確認(基本設計書 2.10.1 の F-12 と表の下の記述。要件定義書OPEN-022 と同じ扱い)は、フェーズ1aのままとする。それまでの間、CI のこのステップには、シークレットも `GITHUB_TOKEN` も渡さない(`terraform_check.sh` で消している)。devcontainer の中の Checkov は、通信の制限(`devcontainer.md` 3章)により、許可した宛先のほかには届かない。基本設計書の時期の記述は次の改版で直し、改版までの決定の記録は Issue #10 とする。
- Checkov の指摘を対象外にするときは、リソースの中に `checkov:skip=<ルールID>:<理由>` のコメントを書き、PR の説明にルールID と理由を書く。運用者が最終レビューで確かめる。
- tflint のプラグインの取得では、GitHub の API の回数の制限を避けるため、ジョブの `GITHUB_TOKEN`(`contents: read` だけ)を使う。ステップの `env:` で受け取り、スクリプトが `tflint --init` だけに渡して、ほかのツール(terraform・Checkov)の環境からは消す。
- 限界:`terraform validate` と `terraform test` は、プロバイダーのスキーマとモックで確かめるだけであり、AWS の API が受け付けるかは、運用者の PC の plan と apply で確かめる(`org/`・`bootstrap/`。基本設計書 5.5.1)。

### 11.2 Python の検査ツールのロック(`scripts/ci/requirements/`)
Checkov と pre-commit は、ハッシュ付きのロックファイルから、ツールごとの venv に入れる(要件定義書 NFR-SEC-013(5))。CI と devcontainer は、同じスクリプト `scripts/ci/install-python-tools.sh` と同じロックファイルを使う。

| ツール | 版 | 直接の指定 | ロックファイル | 使う場所 |
|---|---|---|---|---|
| Checkov | 3.4.14 | `checkov.in` | `checkov.txt` | CI(`terraform-check`)、devcontainer |
| pre-commit | 4.7.0 | `pre-commit.in` | `pre-commit.txt` | devcontainer(3.1) |

- 入れ方:`pip install --require-hashes --no-deps --only-binary :all:` の後に `pip check`。ロックにないハッシュの配布物、ロックの外の依存、ソースからのビルドを拒み、依存の不足は `pip check` で失敗させる。
- ロックの作り直し:Dependabot の `pip`(9.6)が、週1回、`*.in` と `*.txt` を pip-compile で作り直す PR を作る。手で作り直すときは、`scripts/ci/requirements/` で次を実行する。`PIP_UPLOADED_PRIOR_TO=P7D` で、公開から7日たった版だけを選ぶ(NFR-SEC-013(4))。pip の `--uploaded-prior-to` の設定であり、pip 26.3 の `pip install --help` で、ISO 8601 の日時と期間を受け付けることを確かめた(2026-12-10)。設定はロックの見出しに残らないため、作った後に、ロックの各版の公開日を PyPI の JSON API(`https://pypi.org/pypi/<名前>/<版>/json` の `upload_time_iso_8601`)で確かめ、PR に結果を書く。
  - `PIP_UPLOADED_PRIOR_TO=P7D pip-compile --generate-hashes --allow-unsafe --strip-extras --no-emit-index-url --output-file <ツール>.txt <ツール>.in`
  - pip-tools は、devcontainer の中の一時的な venv(例:`~/.cache/locktools`)に入れて使う。イメージとリポジトリには入れない。devcontainer が PyPI に届くのは、この作業のためである(`devcontainer.md` 3章)。
- Python の版:devcontainer は Debian の Python 3.11、CI は `ubuntu-24.04` の Python 3.12 を使い、ロックは 3.11 で作る。ロックは版ごとの配布物のハッシュをすべて含むため、両方で入る。依存の条件(マーカー)が版によって分かれ、3.12 でだけ要る依存がロックにない場合は、`--no-deps` のため入れる時には失敗せず、その後の `pip check` で失敗する(CI の `terraform-check` と `devcontainer-build`)。
- devcontainer は、ロックファイルを変えたら作り直す。

## 12. 運用者が決めた数値の照合(`scripts/ci/check_operator_values.py`)
要件定義書付録Aの数値と、設定ファイル・Terraform の変数の値が一致することを確かめる(CON-021。AC-CON-021-01。基本設計書 7.7.5)。

一覧のファイル `config/operator-values.yaml` の書き方:

```yaml
values:
  - key: budget_monthly_total_usd     # 英小文字・数字・_。重ねない
    value: 35                         # 数、または数の並び([50, 80, 100])
    requirement: NFR-COST-001         # 付録Aの「記載した要件」の1つ
    appendix:
      item: 月額予算(全体)            # 付録Aの「項目」の欄と同じ文字列
      text: 35 USD                    # 付録Aの「値」の欄にそのまま含まれる文字列
    used_in:                          # 1つ以上
      - path: org/terraform.tfvars    # tfvars なら variable、YAML なら key(. でつなぐ)
        variable: budget_monthly_total_usd
```

| 比べ方 | 失敗の条件(ログとサマリーに書く不一致の種類) |
|---|---|
| 1(付録A) | 付録Aに項目がない。`requirement` がその行の「記載した要件」にない。`text` が値の欄に含まれない。`value` の数が `text` の中にこの順に現れない(ほかの数の一部、例えば 55 の中の 5 は数えない) |
| 2(使う場所) | ファイルがない。変数・キーがない。値が一致しない |
| 一覧の形 | `key`・`value`・`requirement`・`appendix`・`used_in` が欠けている、形が違う、`key` が重なる、`path` がリポジトリの外を指す |

- ログとジョブサマリーには、キーと不一致の種類だけを書き、値を書かない(7.7.5)。本書で決めた扱いとして、使う場所の不一致にはファイルのパスを加える(1つのキーを複数の場所で使う場合に、どこが違うかを示すため。パスは値ではない)。`key` が読めない行は「<N>件目」と書く。
- 数値を変えるときは、基本設計書 7.7.5 のとおり、先に要件定義書を改版し(運用者が決める)、その版を入れた PR の中で、一覧と使う場所を同時に変える。
- tfvars は、1行の `変数 = 数` と `変数 = [数, ...]` だけを読む。複数行の値や式は読めず、「変数・キーがない」として失敗する。その場合は、値を1行で書く。
- 一覧には、このリポジトリで使う値だけを、使う場所のファイルを置く PR で加える(7.7.5)。今は、予算の数値(使う場所は `org/terraform.tfvars`)と、plan のファイルの保存期間(付録Aの「planファイルの保存期間」7日。FR-OPS-002。使う場所は `bootstrap/terraform.tfvars` の `tfplan_plans_expiration_days`)を載せている。予算の数値は `org/` を置く PR で、plan のファイルの保存期間は `bootstrap/` を置く PR(#33)で加えた。
- 限界:一覧に載せ忘れた数値は見つけられない。付録Aのどの行をこのリポジトリで使うかは、運用者が最終レビューで確かめる。

## 13. v1.5 の設計で変わる範囲(未実装)

基本設計書 v1.5 で決めた内容のうち、本書に関係するものを示す。**いずれも未実装であり、1〜12章は現在の実装を示す。** 詳細は、各フェーズの開始後に書き足す。

| 項目 | 現在 | v1.5 の設計 | 時期 | 基本設計書 |
|---|---|---|---|---|
| 公開リポジトリへの書き込み | チーム1の PAT で、AI が push する | 公開ゲートが検査したコミットだけを送る。AI の認証情報は読み取りだけにする | 0の後半。設置と PAT の変更は別に承認 | 5.8.5 |
| push の前の確認(暫定) | pre-commit と、手元での gitleaks | 公開ゲートの導入まで、差分、コミットの履歴、gitleaks の結果を運用者が確認する | 現在から | 5.8.5 |
| Codex のコード一次レビュー | 未実装 | 入力の変換、レビュー、投稿の3つのジョブに分け、PR の内容を名前を変更した資料として渡す | 1b。V-25 に合格した後 | 7.5.3 |
| 共通ワークフロー | なし | 機密情報、形式、リンクなどの検査を共通化する。必須の検査の集約は、このリポジトリに残す | 0で設計、1b | 8.10 |
| ハーネスの版の照合 | なし | 配置した部品のハッシュを、承認済みの版の記録と照合する | 正式版の導入時 | 7.9.3 |

送る前に、公開していないすべてのコミットを検査する場合は、次のコマンドを使う。

`gitleaks git --redact --no-banner --ignore-gitleaks-allow --config .gitleaks.toml --log-opts="origin/main..HEAD"`

## 変更履歴

| フェーズ | 日付 | 変更内容 | 対応 PR |
|---|---|---|---|
| 0 | 2026-12-08 | 初版。`ci`・`security-lint`、独自のワークフローの検査、gitleaks の設定、検査ツールの版、使ってよいアクションの一覧 | #2 |
| 0 | 2026-12-08 | `instructions-sync` を加え、8章(指示書と Claude Code の設定。データの中身を読む AWS の操作の拒否を含む)を加えた。7章に指示書のファイル、`tests/` の共通部分、評価のスクリプトを加えた | #3 |
| 0 | 2026-12-09 | `id-format`・`doc-review-notice` を加え、9章(PR と Issue のテンプレート、ラベル、Dependabot)を加えた | #4 |
| 0 | 2026-12-09 | `devcontainer-build` を加え、検査ツールに gh と tflint を加えた。3.1 を devcontainer の前提に書き換えた。7章に `.devcontainer/` を加えた。8.3 の devcontainer の記述を `devcontainer.md` に合わせた。Dependabot に docker を加えた | #5 |
| 0 | 2026-12-09 | 8.1・8.2 に、devcontainer の PAT を表示する操作の拒否と、`.devcontainer/` の編集の確認(`ask`)を加えた。8.3 に、パスの組み立てと権限モードの限界を加えた | #7 |
| 0 | 2026-12-09 | `disableBypassPermissionsMode` を必須にした(8.1・8.3)。8.3 の権限モードと `ask` の記述を、公式文書に合わせて直した | #8 |
| 0 | 2026-12-09 | 9.1 の経路を R1〜R10 にした。9.4・9.6 の「暫定」を外し、運用者の決定を書いた。9.6 に、docker のメジャーバージョンを提案させないことを加えた | #9 |
| 0 | 2026-12-10 | `adr-format` を加え、10章(ADR の書式の検査)を加えた。9.4 で、`test-results/` の直下の Markdown でも番号のない `AC-<要件ID>` を認めないことにし、ファイル名を ID とみなさない扱いを加えた。9.6 の ADR-0046 の参照を直した。7章の ADR の記録の扱いを直した | #11 |
| 0 | 2026-12-10 | `terraform-check`・`operator-values` を加え、11章(Terraform の決定論的テストと Python の検査ツールのロック)と12章(運用者が決めた数値の照合)を加えた。4章に terraform と tflint のプラグインを加えた。3.1 に pre-commit の用意を書いた。9.6 に `pip` を加え、4種類をこのリポジトリで満たす扱いに直した。冒頭の対象・入力・実現する要件、1.1 の `devcontainer-build`、4.1 の手順4を直した。7章に `.tflint.hcl` と `config/operator-values.yaml` を加えた(運用者の決定。2026-12-10)。11.1 で、Checkov の CI での使い始めをフェーズ0にした(正本との違い。運用者の決定。2026-12-10。Issue #10) | #12 |
| 0 | 2026-12-10 | 8.1 に、開発チームのサブエージェントの定義と、その検査(点検役の道具を読み取りだけに限る)を加えた。9.1 に「関わったサブエージェント」の欄を加えた | #13 |
| 0 | 2026-12-10 | 8.1・8.2 に、terraform の読み出し(`plan`・`output`・`show`)の拒否と、指示書と Claude Code の設定の編集の確認(`ask`)を加えた(運用者の決定。ADR-0049)。8.3 に、Bash からの書き換え、`terraform console`、`terraform test -verbose`、確認の対象の範囲の限界を加えた | #14 |
| 0 | 2026-12-10 | 8.2 で、terraform の読み出しの拒否に `console` を加え、確認(`ask`)の一覧を、根とすべての階層の `.claude/`・`CLAUDE.md`・`CLAUDE.local.md`、`.mcp.json`、利用者の `settings.json`、`terraform test -verbose` に広げた(書き方の根拠を加えた)。8.1 の `.claude/settings.json` の行に `terraform test -verbose` の確認を加えた。8.3 から `terraform console` の項を外し(拒否にしたため)、`terraform test`(環境変数で `-verbose` を渡す限界)・確認の対象の範囲(自動メモリ、下の階層の `AGENTS.md` 等)・設定ファイル自体の書き換え(サブエージェントの確認)の項を、これに合わせて直した(運用者の決定。ADR-0049) | #15 |
| 0 | 2026-12-10 | 8.1・8.2 に、環境変数 `TF_CLI_ARGS` での選択肢の受け渡しの拒否(検査の `TF_CLI_ARGS_DENY`)と、settings.json の `env` にこの変数を置くことの検査を加えた。8.1 に、`ask` が `REQUIRED_ASK` と順まで一致することをテストで確かめることを加えた。8.2 の確認(`ask`)の一覧に、すべての階層の `AGENTS.md` と、根とすべての階層の `AGENTS.override.md` を加えた。8.3 の `terraform test`(拒否を置いたうえでの限界、シェルの起動ファイル、`TF_LOG`)と確認の対象の範囲(下の階層の `AGENTS.md` 等を外し、自動メモリはフェーズの締めの前に運用者が確かめることにした。その間の危険と、Codex の `.codex/` 等が対象外であること)の項を直した(運用者の決定。ADR-0049) | #16 |
| 0 | 2026-12-10 | 8.1・8.2 に、環境変数 `TF_LOG` でのログの設定の拒否(検査の `TF_LOG_DENY`)と、settings.json の `env` にこの変数を置くことの検査を加えた。8.2 の確認(`ask`)の一覧に、根・すべての階層の `.codex/` と利用者の `~/.codex/` を加えた。8.2 で、先頭の代入の形が当たるかを未確認と書き、対象の変数を限った理由、環境を Bash で確かめない理由、根の形だけにした規則の理由を加えた。8.3 の冒頭に、設定の強化を一区切りとし、これから見つかった抜け道は運用者に報告したうえで限界として書き、見直しでまとめて判断することを加えた。8.3 の `terraform test`(`TF_LOG` の限界を外し、先頭の代入の形が当たらない場合はふさがずに限界とすることにした。起動ファイルを指す変数・`hooks`、確認の間隔の限界を加えた)と確認の対象の範囲(Codex の場所、`~/.codex/` の認証情報、`CODEX_HOME`)の項を直し、CI の検査の対象の項を加えた(運用者の決定。ADR-0049。同じ PR で ADR-0049 と `devcontainer.md` 4.1 も変えた) | #17 |
| 0 | 2026-12-10 | `devcontainer-build` で、tflint のプラグインの取得に使うトークンを secret で渡し、イメージの履歴・設定(トークンの形と値そのもの)と層の中身(値そのもの)にトークンが残っていないことを確かめるようにした(1.1、1.3 を加えた。検査は `scripts/ci/check_image_secrets.py`)。secret で渡すことと履歴の確認は運用者の決定(2026-12-10)。設定・層の中身の確認と、層の中身を値そのものだけで照らすことは、点検の指摘を受けた main の判断で、運用者に確かめている | #18 |
| 0 | 2026-12-10 | #18 の行の「運用者に確かめている」とした判断を、運用者が決定した(2026-12-10)。1.3 に、#18 の判断(設定・層の中身も確かめること、層の中身を値そのものだけで照らすこと)が運用者の決定であることと、secret が渡り認証付きで動いたかを CI で確かめられないこと・運用者の PC でトークンを渡さないことを確かめていないことが運用者の受け入れた限界であることを書いた。8.2 に、deny が先頭の代入を飛ばして比べることの根拠(公式文書。2026-12-10 に確認)と、8.3 のプロファイルの否定と食い違わない理由を書いた。8.2・8.3 に、設定の反映の後の試験の結果を範囲を限って書いた(試した2つの変数を先頭で代入する形は止まったが、代入を飛ばして比べる仕組みの証拠にはならない。サブエージェントは `.claude/` への Write の1回で確認が出た。Edit とほかの場所は試していない。利用者の `~/.claude/settings.json` の確認は未確認で、8.2 の一覧にも書いた)。8.3 の先頭の代入の形の項を、この2つの変数の結果に限って置き換えた。8.3 に、ヒアドキュメントの本文の拒否の文字列が規則に当たらない限界(シェルにスクリプトを渡す形も止まらない可能性。試していない)を加えた。試験の結果は ADR-0049 の追記に記録した(`~/.claude/settings.json` を未確認として残すことは運用者の決定。2026-12-10)。ヒアドキュメントの限界は、試験の後に分かった限界として ADR-0049 の追記に記録し、設定の強化を一区切りとした決定(8.3 の冒頭。ADR-0049)に従い、ふさがずに限界として書いた | #19 |
| 0 | 2026-12-10 | 1.1 の `required`・`security-required` を、`skipped` をスキップしてよいジョブの一覧(`scripts/ci/skippable_jobs.py`)にあるジョブだけで成功として扱い、必ずあるべきジョブが `needs` の結果にないとき、`--workflow` に必須のワークフローでない名前を渡したときも失敗にする形に変えた。1.2 に、基本設計書 5.2.1・5.11.3 より厳しい扱いであること(運用者の決定。Issue #10 の No.16。v1.3 で正本を直す)と、ジョブを加えるときに同じ PR で一覧にも載せることを書いた。2章に WF013(スキップしてよいジョブの一覧)・WF014(ステップ単位の `if:`、`continue-on-error`)・WF015(必ずあるべきジョブの一覧と、必須のワークフローの集約のジョブ以外のジョブがちょうど一致すること)と、その限界(集約のジョブの中身の差し替え、`run:` の書き換え、別のワークフローの同じ名前のジョブ、引用符で囲んだキーのずれ)を加え、限界の理由で、正本にある手当て(`permissions:` の `pr-results`)と、フェーズ1b で検討する案を分けて書いた。2章の末尾の限界に一覧と `check_needs.py` を加えた。8.3 の確認(`ask`)の対象の範囲に、Bash からの書き換えが確認を通らないことを加え、「設定ファイル自体の書き換え」の項と互いに参照した(運用者の決定)。同じ PR で、`ci.yml`・`security-lint.yml`(`check_needs.py` の呼び出しとコメント)と `scripts/ci/`(`skippable_jobs.py` の新設、`check_needs.py`・`check_workflows.py` とそのテスト)を変えた | #20 |
| 0 | 2026-12-10 | 9.6 に Dependabot の `terraform`(`directories` の `/org`。メジャーバージョンを提案させない形にし、この扱いは運用者の判断待ち)を加え、4種類のエコシステムと `directories` の各場所の `.tf`・ロックファイルの確認のテストと、Dependabot が作り直すロックファイルの確認を書いた。表の加える PR の欄を GitHub の番号だけにした。11.1 に、順4として `.terraform.lock.hcl` の `h1:` のハッシュの数の検査(`scripts/ci/check_lock_hashes.py`。AC-NFR-SEC-013-03)と、その数え方・読む形・限界を加え、後の順の番号を1つずつずらした。`terraform_check.sh` で順4が init の後・validate の前にあることを、テストで確かめる | #21 |
| 0 | 2026-12-11 | 9.6 の `terraform` のメジャーバージョンを提案させない扱いを、運用者の決定として書き直した(ADR-0046) | #21 |
| 0 | 2026-12-15 | 8.3 に、`.gitignore` で外している plan のファイルの名前のうち読み取りの拒否に当たるのは `*.tfplan` だけである限界と、設定を変えずに手順書(`org/README.md` 3章の手順3)の側で避ける扱い(plan のファイルを作ってから消すまでは Claude Code を動かさないことを含む)を加えた(運用者の決定。2026-12-15) | #30 |
| 0 | 2026-12-15 | 9.6 の Dependabot の `terraform` の `directories` に `/bootstrap` を加えた(`bootstrap/` の `.tf` と `.terraform.lock.hcl` を入れる PR で加える扱いによる)。11.1 のルートモジュールの記述を、今は `org/`・`bootstrap/` を検査し `environments/` だけを飛ばす形に直した。12章に、`config/operator-values.yaml` に plan のファイルの保存期間(`tfplan_plans_expiration_days`。付録A。FR-OPS-002。使う場所は `bootstrap/terraform.tfvars`)を加えたことを書いた(同じ PR で一覧も変えた)。8.3 に、Terraform のクラッシュログ(`crash.log`・`crash.*.log`)が読み取りの拒否に含まれない限界と、設定を変えずに手順書(`bootstrap/README.md`)でクラッシュしたらログを消す扱いを加えた(運用者の決定。2026-12-15) | #33 |
| 0 | 2026-12-22 | 9.4 の ID の形式に、検証記録台帳の項目の `V-<4桁>` を加え、2桁の `V-` を照合の項目と書き分けた。同じ PR で `scripts/ci/check_ids.py` とそのテスト(4桁の `V-` を受け付けること、1桁・3桁・5桁と英字の続くものを誤りとすること)を変えた | #35 |
| v1.5 改訂(フェーズ0の停止中) | 2026-12-24 | 13章(v1.5 の設計で変わる範囲)を加えた。1〜12章と実装は変更していない | #(この PR の番号) |
