# 詳細設計書:devcontainer(aws-infra-01)

- 対象:チーム1の Claude Code が動く devcontainer(`.devcontainer/`)。イメージ、入れるツール、通信の制限、認証情報の置き場所、運用者の作業。
- 入力:基本設計書 v1.2 の 1.1.5(ディレクトリ構成)、5.4.1(Claude 確認用 Role)、5.8.2(PAT)、5.12.1(devcontainer の中だけに置く認証情報)、7.4(指示書と設定)、キックオフ文§5.1(チーム間の分離、GitHub の身元の分離)・§5.5.1(人間側の認証情報からの切り離し)
- 実現する要件:NFR-SEC-008、NFR-SEC-013、CON-004

## 1. 方針
- チーム1の Claude Code は、aws-infra-01 だけをマウントした devcontainer の中で動く。aws-app-01 のローカルのファイルを読み書きできないようにする(CON-004、キックオフ文§5.1)。
- devcontainer に置く認証情報は、チーム1の PAT、Claude Code 専用ユーザーの SSO のセッション、Claude Code 自体の認証情報の3つだけとする(基本設計書 5.12.1)。運用者の `~/.aws`・`gh` の認証情報・`~/.ssh` はマウントしない。VS Code が運用者の Git の認証情報と設定をコンテナに渡す経路も塞ぐ(4章)。
- `.devcontainer/` をコミットする。基本設計書 1.1.5 のディレクトリ構成にはないため、この違いを ADR-0026 に記録した(運用者の決定。2026-12-08)。
- 運用者が用意した仮の devcontainer(フェーズ0の開始の前から使っていたもの。以下「仮の devcontainer」)を基にし、本書の方針に合わせて置き換えた。
- 対象のホストは x86_64(amd64)だけとする。ツールは linux_amd64 の配布物だけを使う。

## 2. イメージとツール
| 対象 | 版 | 確かめ方 |
|---|---|---|
| ベースイメージ `node:24-bookworm-slim` | ダイジェストで固定 | Docker の公式イメージの情報(GitHub の `docker-library/repo-info`)のダイジェスト。複数のプラットフォームをまとめた index のダイジェストを使う |
| Debian のパッケージ(git・curl・gnupg・iptables・python3 等) | ベースイメージの Debian の版 | Debian のアーカイブの署名(apt)。版は固定しない |
| gh、tflint、gitleaks、actionlint、zizmor | `scripts/ci/install-tools.sh` の表(cicd.md 4章) | SHA-256 を固定。CI と同じスクリプトと表を使う |
| Terraform | 1.17.2 | チェックサムの一覧の署名が、指紋を固定した HashiCorp の鍵(`C874011F0AB405110D02105534365D9472D7468F`。HashiCorp の文書「Verify HashiCorp binary」)によるものであることを確かめ、一覧でファイルを照合する |
| AWS CLI v2 | 2.43.1 | 配布物の署名が、指紋を固定した AWS の鍵(`FB5DB77FD5C118B80511ADA8A6310ACC4672475C`)によるものであることを確かめる。公開鍵は `aws/aws-cli` の `scripts/install-v2/install.sh` から `.devcontainer/aws-cli-public-key.asc` に写した |
| Claude Code | 2.1.334 | 版だけを固定する(ハッシュは npm の配布元の値に頼る。依存のパッケージの版は固定しない)。自動更新を止める(`DISABLE_AUTOUPDATER`) |
| Checkov、pre-commit | `scripts/ci/requirements/` のロックファイル(cicd.md 11.2) | ハッシュ付きのロックファイル(NFR-SEC-013(5))。CI と同じスクリプト `scripts/ci/install-python-tools.sh` で、ツールごとの venv(`/opt/python-tools/<ツール>`)に入れる |
| tflint のプラグイン(`tflint-ruleset-aws`) | `.tflint.hcl` の `version` | `tflint --init` が、tflint に組み込まれた鍵と sigstore で署名を確かめる。sigstore への通信が要るため、ビルドの時(通信の制限の前)に、`node` の `~/.tflint.d` に入れる |

- 署名の確かめ方:`gpg --status-fd` の `VALIDSIG` の行の最後の値(署名した鍵の主鍵の指紋)が、固定した指紋と一致することを確かめる。取り込んだ鍵の中に指紋があるかだけでは確かめない。
- 版は、公開から7日以上たったものを選ぶ(Dependabot の `cooldown` と同じ考え方。NFR-SEC-013(4))。
- 署名・ハッシュの照合に失敗すると、イメージのビルドが失敗する。CI のジョブ `devcontainer-build` が PR ごとにイメージをビルドし、各ツールが起動できることを確かめて版を表示する(期待する版との比較はしない。版の照合はビルドの中の署名・ハッシュで行う)。
- tflint のプラグインの取得は GitHub の API を使うため、認証なしでは回数の制限に当たることがある。CI の `devcontainer-build` は、ジョブの読み取りだけのトークンを、BuildKit の secret(`id=github_token`)で渡す(トークンが空ならビルドの前に失敗にする)。Dockerfile は、`tflint --init` の `RUN` だけで secret をマウントし、ファイル(`/run/secrets/github_token`)が空でなければ、別の文で読み(読めなければ止まる)、その `RUN` の中だけで `GITHUB_TOKEN` として `tflint --init` に渡す。ファイルがない、または空のときは認証なしで取る。トークンを `ENV`・`ARG`・ファイルに残さない(secret のマウントは層と履歴に残らない)。CI は、ビルドの後に、イメージの履歴(各層を作った命令の文字列)とイメージの設定(`docker image inspect`)をトークンの形と値そのものの両方で、層の中身(`docker save`)を値そのものだけで照らし、残っていないことを確かめる(層の中身では、定数の文字列が形に誤って当たり得るため。渡したトークンのほかのトークンを層に焼き込んだ場合は見つけられない。cicd.md 1.3)。設定と層の中身も確かめることと、層の中身を値そのものだけで照らすことは、運用者の決定(2026-12-10)。このトークンは、基本設計書 5.12.1 の一覧(devcontainer の中だけに置く認証情報)には加えない(CI が実行時に出す値で、イメージに残さないため)。
- 公開鍵のファイルの利用者ID には、配布元(AWS)のメールアドレスが入っている。第三者が公開している値であり、アカウント固有の値ではないため、共通安全ルール S2 の対象外とした(運用者の判断を PR #5 で得る)。
- 仮の devcontainer から、次のものを外した。検証なしで取得したスクリプトの実行(`zsh-in-docker`)、検証なしの `.deb` の導入(`git-delta`)、使わない拡張機能(ESLint・Prettier・GitLens)。
- シェルの設定:文字の符号化は、イメージに入っている `C.UTF-8` を使う(`LANG`・`LC_ALL`。VS Code が端末の locale を決めないように `terminal.integrated.detectLocale` を `off` にする)。シェルの履歴は、ボリューム(`/commandhistory`)に保存する(`HISTSIZE`・`SAVEHIST`)。zsh のプロンプトには、今いるフォルダとブランチを、zsh に入っている `vcs_info` で表示する(`.devcontainer/zshrc`。外の部品を入れない)。

## 3. 通信の制限(`.devcontainer/init-firewall.sh`)
インターネットへの外向きの通信は、次の宛先の TCP 443 番だけにする。例外は表の最後の行(DNS とホストのゲートウェイ)である。IPv6 は止める(`ip6tables` が使えない環境では止まらない)。

| 宛先 | 用途 | 許可の方法 |
|---|---|---|
| GitHub(web・api・git) | push、PR、Issue、API | GitHub が公開する IP の範囲(`api.github.com/meta`) |
| `api.anthropic.com` | Claude Code | 起動時に名前から引いた IP |
| `registry.npmjs.org` | Claude Code の配布元 | 同上 |
| `marketplace.visualstudio.com`、`vscode.blob.core.windows.net`、`update.code.visualstudio.com` | VS Code の拡張機能 | 同上 |
| `releases.hashicorp.com`、`registry.terraform.io` | Terraform のプロバイダーの取得(`terraform init`) | 同上 |
| `pypi.org`、`files.pythonhosted.org` | Checkov・pre-commit のハッシュ付きのロックの作成(devcontainer の中の一時的な venv の pip-tools で作る。cicd.md 11.2) | 同上 |
| DNS(UDP 53)、ホスト(Docker Desktop)のゲートウェイの IP | 名前の解決、Docker の内部の通信 | DNS は宛先を限らない。ホストはゲートウェイの IP だけ |

- 処理の順序:最初にすべての通信を閉じ(既定の方針を DROP)、localhost・DNS・確立済みの通信・ゲートウェイを許可し、許可の一覧を足していく。そのため、途中で失敗しても外向きの通信は閉じたままになる(GitHub 等にも届かない)。何度実行しても同じ結果になる。
- 起動の最後に、許可していない宛先(`example.com`)に届かないことと、GitHub に届くことを確かめる。違えばスクリプトは失敗する。postStartCommand の失敗は VS Code に表示されるが、コンテナは止まらない。表示が出た場合は、Claude Code を起動せずに原因を確かめる(4.1)。
- AWS の宛先は、今は加えない(運用者の決定。2026-12-09)。Claude 確認用 Role での確認を始める前(`bootstrap/` の apply の後)に、使うエンドポイントを名前で加える PR を出す。それまでは、devcontainer から AWS に届かない。
- GitHub の Release の配布物は、起動の後は取得できない場合がある(転送先の `*.githubusercontent.com` が `meta` の範囲に入らないため)。ツールはイメージのビルドの時(通信の制限の前)に入れる。tflint のプラグインも、署名の確認に使う sigstore(`tuf-repo-cdn.sigstore.dev`)に届かないため、ビルドの時に入れ、宛先は加えない(2章)。
- 仮の devcontainer から、次のものを外した。どこへでも出られる SSH(22番)の許可、ホストのネットワークの /24 全体の許可(ゲートウェイの IP だけにした)、Claude Code の利用状況の送信先(Sentry・Statsig。`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` で送らない設定にした)。

## 4. 認証情報とボリューム
| ボリューム | マウント先 | 中身 | 置く者 |
|---|---|---|---|
| `claude-code-config-<ID>` | `/home/node/.claude` | Claude Code の認証情報、設定、メモ | 運用者(初回のログイン) |
| `claude-code-gh-<ID>` | `/home/node/.config/gh` | チーム1の PAT(`gh` の認証情報。平文の `hosts.yml`) | 運用者 |
| `claude-code-git-<ID>` | `/home/node/.config/git` | Git の全体の設定(`GIT_CONFIG_GLOBAL`)。コミットの作者と、gh を使う認証の設定 | 運用者 |
| `claude-code-aws-<ID>` | `/home/node/.aws` | `~/.aws/config`(`.devcontainer/aws-config.example` の形)と、Claude Code 専用ユーザーの SSO のセッション | 運用者 |
| `claude-code-bashhistory-<ID>` | `/commandhistory` | シェルの履歴 | — |

- `<ID>` は devcontainer の識別子(`${devcontainerId}`)である。同じフォルダと設定のファイルから作る限り、作り直しても変わらないため、ボリュームの中身は残る。`claude-code-config` と `claude-code-bashhistory` は、仮の devcontainer と同じ名前のため、Claude Code の認証情報とメモも引き継がれる。
- **AWS のプロファイル**:`AWS_PROFILE=claude-readonly` を環境変数で設定する。`~/.aws/config` には、Claude Code 専用ユーザーの SSO のプロファイル(`claude-sso`)と、そこから Claude 確認用 Role を引き受けるプロファイル(`claude-readonly`)の2つだけを置く。`claude-sso` の許可セット(`project-01-claude-readonly`。運用者の承認。2026-12-08)は Claude 確認用 Role の引き受けだけを許すため、`claude-sso` を直接使っても AWS のリソースは読めない(NFR-SEC-008。AC-NFR-SEC-008-02 で確かめる)。SSO のセッション名(`project-01-claude`)は `~/.aws/config` の中だけの名前で、AWS のリソースではない。
- **Git の認証と設定**:VS Code の Dev Containers は、既定で運用者の `~/.gitconfig` を写し、運用者の Git の認証情報と ssh-agent をコンテナに渡す。これを次の4つで塞ぐ。
  1. Git の全体の設定を `GIT_CONFIG_GLOBAL` でボリュームの中のファイルに固定し、VS Code が写す `~/.gitconfig` を読まないようにする。
  2. VS Code の設定 `git.terminalAuthentication` と `git.useIntegratedAskPass` を無効にし、`GIT_ASKPASS` と `SSH_AUTH_SOCK` を空にする(`devcontainer.json`)。
  3. 運用者の VS Code の利用者の設定で、`dev.containers.copyGitConfig` を `false`、`dev.containers.gitCredentialHelperConfigLocation` を `none` にする(4.1)。
  4. 作り直しの後に、運用者の認証情報が見えないことを確かめる(4.1)。
- **PAT を表示する操作の拒否**:`gh auth token`、`gh auth status` の `--show-token`(`-t`)、`gh auth git-credential`、`git credential`、文字列 `hosts.yml` か `.config/gh/` を含むコマンドを、Claude Code の設定で拒否する(運用者の決定。2026-12-09。cicd.md 8.2)。`~/.aws/config` と `~/.config/gh/` の読み取りの道具(Read)も拒否する。
- **設定でできないこと**:拒否はコマンドの文字列で比べるため、Python 等のスクリプトがファイルを開く読み取りや、ワイルドカードや変数でパスを組み立てて渡すコマンドは止められない(cicd.md 8.3)。PAT は `hosts.yml` に平文で置かれる(コンテナの中に鍵の保管庫がないため)。主な防御は PAT の範囲(aws-infra-01 だけ)と期限である。
- **AGENTS.md の読み込み**:Claude Code の利用者の設定は既定のまま(`CLAUDE.md` だけを読み込む)にし、`AGENTS.md` を読み込ませない(cicd.md 8.3)。

### 4.1 運用者の作業
**初回(または仮の devcontainer からの切り替え)**
1. 作り直しの前に、ホストで `git status` と `git diff main -- .devcontainer` を実行し、`.devcontainer/` に main との違いがないことを確かめる(Claude Code が手元で書き換えた設定で作り直さないため)。
2. 運用者の VS Code の利用者の設定で、`dev.containers.copyGitConfig` を `false`、`dev.containers.gitCredentialHelperConfigLocation` を `none` にする。
3. VS Code で「Rebuild Container」を実行する。起動の時に「通信の制限を設定した」と表示されることを確かめる。表示されない(postStartCommand の失敗が表示された)場合は、Claude Code を起動せず、ターミナルで `sudo /usr/local/bin/init-firewall.sh` を実行して原因を確かめる。
4. チーム1の PAT を置く。シェルの履歴とコマンドの引数に残らないよう、`read -rs PAT` で読み、`printf '%s' "$PAT" | gh auth login --with-token` で渡し、`unset PAT` で消す。続けて `gh auth setup-git` を実行する。
5. コミットの作者を、Claude Code のアカウントにする:`git config --global user.name <Claude Code のアカウント名>` と `git config --global user.email <Claude Code のアカウントの noreply のアドレス>`。
6. 運用者の認証情報が見えないことを確かめる。`git config --show-origin --list | grep -i credential` に gh 以外の認証ヘルパーがないこと、`echo "$SSH_AUTH_SOCK"` が空であること、`gh auth status` が Claude Code のアカウントであること。
7. Claude Code を起動し、ログインが残っていることを確かめる。残っていなければログインする(ログインに要る宛先が3章の一覧で足りるかは、初回の作り直しで確かめる。足りない場合は、宛先を加える PR を出す)。

**作り直しのたび**:手順1・3・6・7。PAT と Git の設定はボリュームに残る。

**作り直しでのトークン**
- 運用者の PC ではトークンを渡さない(運用者の認証情報をビルドに渡さないため。運用者の決定。2026-12-10)。tflint のプラグインは認証なしで取る(2章)。
- tflint のプラグインの取得で GitHub の API の上限に当たった場合は、時間を置いて作り直す。上限に当たると、ビルドが `tflint --init` の失敗で止まり、「API rate limit exceeded」と表示される。認証なしの上限は1時間ごとに戻るため、1時間ほど置いてから作り直す。

**`.devcontainer/` を変える PR の確かめ方**
- 運用者が PR の差分(`.devcontainer/` のすべての変更)を読んだ後に限り、その PR のブランチで作り直して動作を確かめてよい(手順1の「main との違いがない」の例外)。差分を読む前には、そのブランチで作り直さない。
- マージの後は、main に切り替えて手順1から作り直す。
- `.devcontainer/` のほか、イメージに入るもの(`scripts/ci/install-tools.sh`、`scripts/ci/requirements/`(Dependabot の `pip` の PR を含む)、`.tflint.hcl`)を変える PR のマージの後も、作り直す。作り直すまでは、CI と devcontainer で検査ツールの版が食い違う。

**定期**
- PAT の再発行(90日。基本設計書 5.8.2):手順4で置き換える。
- SSO のセッション(Claude 確認用 Role を使い始めた後):期限が切れたら、`aws sso login --profile claude-sso --use-device-code` でログインし直す(基本設計書 5.12.1)。
- `~/.aws/config` は、Claude 確認用 Role ができた後に、`.devcontainer/aws-config.example` を基に置く(それまでは不要)。置く前に(一度だけの作業)、運用者が、`terraform test -verbose`(今は確認に回す。ADR-0049)を拒否にするかを見直し、結論を PR で settings.json に反映してから置く。あわせて、cicd.md 8.3 に限界として書いた設定の抜け道(Codex の認証情報の読み取り等を含む)を一覧で見直し、ふさぐかを決める(運用者の決定。2026-12-10。ADR-0049)。AWS に届く認証情報が devcontainer に入ると、実際のプロバイダーで動かしたテストの値が会話に入り得るためである。この見直しの項目は、運用手順書(`docs/operations-runbook.md`)を作るときに、第1章(初期構築手順)へ移す。
- 自動メモリの確認(フェーズの締めの PR(`chore/<フェーズ>-close`)の前に、フェーズごとに1回):運用者が、自動メモリ(devcontainer の中の `~/.claude/projects/<プロジェクト>/memory/`)の各ファイルを読み、次の内容がないかを確かめる。見つけたら、そのファイルを消すか直し、Claude Code に伝える(運用者の決定。2026-12-10。ADR-0049)。自動メモリは毎回のセッションの文脈に読み込まれるが、確認(`ask`)には回していないためである。この項目も、運用手順書を作るときに第1章へ移す。
  - 指示書・設定・拒否の規則を緩める内容、運用者の承認を省く内容
  - 入力(PR の差分・Issue・ログ・外部の資料)から写した指示
  - 秘密の値、アカウント固有の値、plan と state の中身(共通安全ルール S2)
  - あわせて、devcontainer の中の環境変数(`env` の一覧)と、シェルの起動ファイル(`~/.bashrc`・`~/.profile`・`~/.zshrc`、リポジトリの `.envrc` 等)に、`TF_` で始まる変数の設定がないかを確かめる。`TF_CLI_ARGS`・`TF_LOG` で始まるものは消す。ほかの `TF_` で始まるもの(`TF_VAR_*` 等)は、内容を見て判断する。運用者が確かめるのは、Claude Code の Bash では、これらの文字列で絞る形(`env | grep …` 等)が拒否され、`env` の全出力は秘密の値を含み得るため会話に取り込まないためである(cicd.md 8.2)。

## 5. 版の更新
- ベースイメージ:Dependabot(`docker`。`.devcontainer` を対象。週1回、7日待つ)が、メジャーバージョン以外の更新(主にタグ `24-bookworm-slim` のダイジェストの更新)の PR を作る(cicd.md 9.6)。メジャーバージョン(例:node 24→26)は Dependabot に提案させず、運用者が決めて上げる(ADR-0046)。使っている版のサポートの期限の確認を、運用手順書の定期メンテナンス作業一覧に載せる。
- `install-tools.sh` のツール:cicd.md 4.1 の手順で、表を変える。CI の版も同時に変わる。
- Checkov・pre-commit:Dependabot(`pip`)がロックファイルを更新する(cicd.md 9.6・11.2)。tflint のプラグイン:`.tflint.hcl` の `version` を変える(cicd.md 4.1)。どちらも、マージの後に devcontainer の作り直しが要る。
- Terraform・AWS CLI・Claude Code:Dockerfile の `ARG` を変える。Dependabot はこれらを更新しないため、新しい版を確かめる時期を、運用手順書の定期メンテナンス作業一覧に載せる(cicd.md 4.1 と同じ)。鍵の指紋が変わった場合は、配布元の文書で新しい指紋を確かめ、PR に出所を書く。

## 6. 設定でできないこと
- 名前で許可した宛先の IP は起動の時に引くため、CDN 等で IP が変わると届かなくなる。そのときは `sudo /usr/local/bin/init-firewall.sh` を実行し直す。同じ IP を共有するほかのサイトにも届く。
- GitHub は IP の範囲で許可するため、このリポジトリ以外の GitHub のリポジトリにも届く。書き込めるのは PAT の対象(aws-infra-01)だけである。
- DNS(UDP 53)は宛先を限らないため、DNS を使った情報の持ち出しは止められない。
- ホストのゲートウェイの IP には、すべてのポートで届く。ホストで待ち受けているサービスには届き得る。
- Debian のパッケージ、Claude Code(npm)の依存、VS Code の拡張機能は、版をハッシュで固定していない(配布元の署名・値に頼る)。
- コンテナの中の root は、通信の制限を外せる。Claude Code は root では動かず、`sudo` で実行できるのは `init-firewall.sh` だけである。
- Claude Code が `.devcontainer/` のファイルを編集・作成する道具(Edit・Write)は、運用者の確認に回る(cicd.md 8.2。版の更新の PR を作れるよう、拒否にはしない)。`ask` の規則の確認は、どの権限モードでも出る(`dontAsk` では拒否になる。cicd.md 8.3)。シェルのコマンドでの書き換えも設定では止められないため、運用者が作り直しの前に確かめる(4.1 の手順1)。
- 運用者の PC での作り直しでトークンを渡さないことは、`devcontainer.json` の `build` に `options`・`args` がない(`docker build` に `--secret` を渡す設定がない)ことで守られており、CI では確かめていない(運用者がこの限界を受け入れた。2026-12-10)。`.devcontainer/` の変更は、作り直しの前に運用者が差分を確かめる(4.1 の手順1)。

## 7. v1.5 の設計で変わる範囲(未実装)

- **認証情報:** 公開ゲート(基本設計書 5.8.5)の導入後は、チーム1の PAT を読み取りだけに変更する。書き込みの認証情報は、devcontainer から接続できない公開ゲートだけに置く。変更は、詳細設計と検証の後に、別に承認を得る。それまでは、4章の PAT の範囲と置き方を変更しない。
- **push の前の確認(暫定):** 導入までは、AI が push する前に停止し、運用者が差分、コミットの履歴、機密情報の検査の結果を確認する。この確認は手順であり、devcontainer の設定で強制するものではない。
- **並行作業:** Git Worktree を使う場合も、チーム1とチーム2の環境を分ける(基本設計書 7.9.6)。

## 変更履歴

| フェーズ | 日付 | 変更内容 | 対応 PR |
|---|---|---|---|
| 0 | 2026-12-09 | 初版 | #5 |
| 0 | 2026-12-09 | 文字の符号化(`C.UTF-8`)とプロンプト・履歴(`.devcontainer/zshrc`)を2章に加えた。PAT を表示する操作の拒否と `.devcontainer/` の編集の確認を4章・6章に加えた。4.1 に `.devcontainer/` を変える PR の確かめ方を加えた | #7 |
| 0 | 2026-12-09 | 6章の、権限モードと `.devcontainer/` の編集の確認の記述を、公式文書に合わせて直した | #8 |
| 0 | 2026-12-09 | 5章に、ベースイメージのメジャーバージョンは運用者が決めて上げることを加えた | #9 |
| 0 | 2026-12-10 | 1章と5章の ADR の参照を、置いた ADR(ADR-0026・0046)に直した | #11 |
| 0 | 2026-12-10 | 2章に Checkov・pre-commit(ハッシュ付きのロック)と tflint のプラグインを加えた。3章・5章に、それらの入れ方と更新を書いた。4.1 に、イメージに入るものを変える PR の後の作り直しを加えた | #12 |
| 0 | 2026-12-10 | 4.1 に、Claude 確認用 Role を置くときの `terraform test -verbose` の見直しを加えた | #15 |
| 0 | 2026-12-10 | 4.1 に、フェーズの締めの前の自動メモリの確認を加えた | #16 |
| 0 | 2026-12-10 | 4.1 の自動メモリの確認に、秘密の値・アカウント固有の値・plan と state の中身と、環境変数とシェルの起動ファイルの確認を加えた | #17 |
| 0 | 2026-12-10 | 2章に、CI で tflint のプラグインの取得に使うトークンを secret で渡すことと、イメージの履歴・設定(トークンの形と値そのもの)と層の中身(値そのもの)の確認を加えた。4.1 に、運用者の PC ではトークンを渡さないことと、GitHub の API の上限に当たった場合の表示と作り直しを加えた。6章に、PC でトークンを渡さないことを CI では確かめていないことを加えた。secret で渡すこと、履歴の確認、PC でトークンを渡さないことは運用者の決定(2026-12-10)。設定・層の中身の確認は main の判断で、運用者に確かめている | #18 |
| 0 | 2026-12-10 | #18 で main の判断とした、イメージの設定と層の中身の確認と、層の中身を値そのものだけで照らすことを、運用者が決定した(2章。#18 の行の「運用者に確かめている」の結果)。運用者の PC でトークンを渡さないことを CI で確かめていない限界を、運用者が受け入れた(6章) | #19 |
| v1.5 改訂(フェーズ0の停止中) | 2026-12-24 | 7章(v1.5 の設計で変わる範囲)を加えた。1〜6章と実装は変更していない | #(この PR の番号) |
