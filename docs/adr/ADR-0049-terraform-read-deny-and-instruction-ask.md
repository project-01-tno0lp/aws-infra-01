# ADR-0049: Terraform の state・plan を読む操作の拒否と、指示書と設定の編集の確認を加える

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(チーム1の Claude Code の設定の判断。基本設計書 7.7.1)

## 状態
採用(2026-12-10。同日の運用者の追加の決定を、決定の節に「#14 の後」「#15 の後」「#16 の後」の追加として分けて書いた)

## 背景
- 開発チーム(ADR-0048)で、実装担当のサブエージェントに Bash を渡すことにした。Bash を持つエージェントが増えると、設定で止めていない操作の影響が広がる。
- 基本設計書 7.4.3 の拒否の表は、`terraform apply`・`destroy`・`import` と、`terraform state` の変更の操作を挙げている(`state list`・`show` の拒否は、cicd.md 8.2 で加えた)。`terraform plan`・`output`・`show` は表になく、拒否していなかった。これらは state の値や plan の中身を出力し、会話に取り込まれる(共通安全ルール S2)。
- `.claude/settings.json` の確認(`ask`)は、`.devcontainer/` の編集だけだった。実装担当の書いてよい場所の制限は定義ファイルの文だけで、指示書と設定(`.claude/settings.json`、`.claude/agents/`、`CLAUDE.md`、`AGENTS.md`、`docs/agent-safety-rules.md`)の編集は、編集を自動で受け入れるモードでは止まらない。一方、`ask` の規則は、どの権限モードでも確認を出す(Claude Code の公式文書「Configure permissions」「Permission modes」。2026-12-09 に確認。cicd.md 8.3)。
- この2点は、開発チームの PR(#13)の security-reviewer の所見で見つかり、運用者に確かめた。
- #14 の security-reviewer と ci-reviewer の所見で、次の3点が残った。`terraform console` は state の値を評価して出力できる。`terraform test -verbose` は各 run の plan と state を表示する。確認の対象は根の5つのファイルだけで、コミットしない `.claude/settings.local.json`、`.claude/` のほかの場所、下の階層の `CLAUDE.md`、`CLAUDE.local.md`、`.mcp.json`、利用者の `~/.claude/settings.json` は対象の外だった。運用者に確かめ、2026-12-10 に決めた(決定の節の「#14 の後の追加」)。

## 選択肢
- A(採用):`terraform plan`・`output`・`show`・`console` を拒否に加え、`terraform test -verbose` と、指示書と設定の編集を確認に加える。
- B:設定は変えず、定義ファイルの禁止と、運用者が確認の画面で拒否することで補う。

## 決定
- `terraform plan`・`terraform output`・`terraform show` を、`.claude/settings.json` の拒否に加える(運用者の決定。2026-12-10)。手元の確認は、`terraform validate` と、モックのプロバイダーの `terraform test` で行う。plan は、運用者が PC で行う(`org/`・`bootstrap/`。基本設計書 5.5.1)か、CI のジョブが行う。
- #14 の後の追加(運用者の決定。2026-12-10):
  - `terraform console` も拒否に加える(state の値を評価して出力できるため)。
  - `terraform test -verbose` は確認(`ask`)に回す。`terraform test` は許可のままとする。Claude 確認用 Role の設定(`~/.aws/config`)を devcontainer に置く前に(`docs/detailed-design/devcontainer.md` 4.1)、拒否にするかを見直す。
  - 次の編集を、確認(`ask`)に回す:すべての階層の `.claude/` の中(コミットしない `.claude/settings.local.json`、`agents/`・`commands/`・`skills/`・`hooks/` 等を含む)、すべての階層の `CLAUDE.md` と `CLAUDE.local.md`、`.mcp.json`、`AGENTS.md`(#15 の後に、すべての階層の `AGENTS.md`・`AGENTS.override.md` に広げた。下記)、`docs/agent-safety-rules.md`、利用者の `~/.claude/settings.json`(と既存の `.devcontainer/`)。書き方は公式文書「Configure permissions」の Read・Edit の規則による(2026-12-10 に確認。`/path` はプロジェクトの根から、`~/path` はホームから比べる。`**/` で始まる形は、Claude Code を起動したディレクトリの下のどの階層にも当たる)。起動したディレクトリがプロジェクトの根でない場合にも根のファイルを守るため、根から比べる形(`/`)と `**/` の形の両方を置く。割り振り役の main(Claude Code 本体)の編集でも確認が出る。サブエージェントの Edit・Write にも効くかは公式文書で確かめておらず、設定の反映の後に試して確かめる。
- #15 の後の追加(運用者の決定。2026-12-10):
  - すべての階層の `AGENTS.md` と `AGENTS.override.md`(Codex が指示として読む)の編集も、確認(`ask`)に回す。根から比べる形と `**/` の形の両方を置く。
  - 環境変数 `TF_CLI_ARGS`・`TF_CLI_ARGS_<コマンド>` を設定するコマンドを止めるため、文字列 `TF_CLI_ARGS` を含むコマンドをすべて拒否する。`export` する形、コマンドの前に代入を書く形(`TF_CLI_ARGS_test=… terraform test`)、`env` を使う形の規則も明示する。`-verbose` 等の選択肢を、コマンドの文字列に出さずに渡せるためである。コマンドの前に代入を書く形が拒否の規則に当たるかは、公式文書に明記がない(2026-12-10 に確認)。設定の反映の後に試して確かめる。当たらない場合も、許可の規則はこの変数の代入を越えて当たらないため、確認に回る(自動モードでは分類器の判断に回る。cicd.md 8.3)。
  - 自動メモリ(`~/.claude/projects/<プロジェクト>/memory/`)は確認に回さない(運用者の決定。2026-12-10)。代わりに、フェーズの締めの前に、運用者がメモの中身を読み、指示書・設定・拒否を緩める内容や、入力(PR の差分・Issue・ログ・外部の資料)から写した指示がないかを確かめる(`docs/detailed-design/devcontainer.md` 4.1。運用手順書ができたら第1章へ移す)。
- #16 の後の追加(運用者の決定。2026-12-10):
  - 環境変数 `TF_LOG`・`TF_LOG_<名前>`(`TF_LOG_PROVIDER` 等)を設定するコマンドも、`TF_CLI_ARGS` と同じ形で拒否する(文字列 `TF_LOG` を含むコマンドをすべて止める)。`trace`・`debug` にすると、`-verbose` なしでも、プロバイダーとの要求・応答や plan・state の値がログに出るためである。
  - すべての階層の `.codex/` と、利用者の `~/.codex/`(Codex の設定と指示書)の編集も、確認(`ask`)に回す。
  - 自動メモリの確認の項目に、秘密の値・アカウント固有の値・plan と state の中身と、`TF_` で始まる環境変数とシェルの起動ファイルを加える(Claude Code の Bash では、これらの文字列を含むコマンドで確かめられないため、運用者が確かめる)。
  - コマンドの前に代入を書く形が試験で拒否の規則に当たらなかった場合は、ふさがずに限界として cicd.md 8.3 に書く。
  - `.claude/settings.json` の強化は、ここで一区切りとする。これから見つかった設定の抜け道は、すぐにふさがず、運用者に報告したうえで cicd.md 8.3 に限界として書く。Claude 確認用 Role の設定を devcontainer に置く前の見直し(`docs/detailed-design/devcontainer.md` 4.1)で、まとめて判断する。
- CI の `instructions-sync` が、これらの規則があることを確かめる(`docs/detailed-design/cicd.md` 8.2)。

## 理由
- plan と state の値は、アカウント固有の値や秘密の値を含み得る。`terraform console` も、state の値を評価して出力できる。基本設計書と共通安全ルール S2 は、plan の全文と state の中身をどこにも書かないとしている。会話に取り込まないことが、その前提になる。手元の確認は、AWS に接続しない検査で足りる。
- `terraform test` は手元の確認に要るため、許可のままとし、plan と state を表示する `-verbose` だけを確認に回す。今は devcontainer に AWS に届く認証情報がなく、モックのプロバイダーでは実際の値を含まないため、拒否まではしない。
- 指示書と設定は、拒否や点検の仕組みそのものである。Edit・Write の道具での書き換えを確認に回すことで、エージェントが自分の制限を緩める経路のうち、主なものを運用者が確かめられる。ADR-0047 の考え方(確認が多すぎると形だけの承認になる)を保ち、Claude Code が指示や設定として読む場所のうち、変えることのまれなものに限った。コミットしない `.claude/settings.local.json` と、利用者の `~/.claude/settings.json` は、プロジェクトの設定に重ねて読まれ、レビューを経ずに規則を緩められるため、対象に含めた。ADR-0047 を置き換えるものではない。
- 自動メモリは、Claude Code が作業の中で日常的に書く。確認に回すと、確認が多くなり、形だけの承認になる(ADR-0047 と同じ考え方)。中身は、フェーズごとにまとめて運用者が読むほうが、見落としを防げる。
- 設定の強化を一区切りとするのは、基本設計書 7.4.3 のとおり、設定による拒否は補助で、本来の防御は IAM・GitHub の保護・PAT の範囲であるためである。今は devcontainer に AWS の認証情報がなく、plan・state の中身に届く経路がない。抜け道を見つけるたびに設定を変える PR を重ねるより、AWS に届く認証情報を置く前に、まとめて判断するほうがよい。
- 案B は、確認の画面に頼るため、編集を自動で受け入れるモードでは止まらない。

## 影響
- Claude Code は、`terraform plan` の結果を見て直すことができない。plan で分かる誤り(AWS の API が受け付けない値等)は、運用者の PC の plan か CI で見つかり、PR の説明か運用者の報告で受け取る。
- 限界(cicd.md 8.3):
  - Bash からの書き換え(`sed -i`、リダイレクト等)は `ask` に当たらない。実装担当は Bash を持つため、定義ファイルでの禁止と、main の依頼の前後の確認(`docs/development-team.md` 2章)で補う。
  - `terraform test` は `-verbose` を付けなければ確認なしで動く。実際のプロバイダーで動かすと値が出力され得るため、手元ではモックのプロバイダーだけを使う。
  - 確認の対象は、決めた名前の場所だけである。利用者の `~/.claude/` のほかのファイル(`~/.claude/settings.json` を除く)、利用者の `~/.claude.json`(MCP サーバーの設定を含む)は対象外である。設定の強化を一区切りとしたため、これから見つかった対象外の場所は、cicd.md 8.3 に書き、上記の見直しでまとめて判断する。
  - 自動メモリも対象外である。毎回のセッションの文脈に読み込まれるため、フェーズの締めの前の運用者の確認(上記)で補う。確認と確認の間に書かれた内容は、その間のセッションに読み込まれ得る。運用者は、この危険を受け入れて確認に回さないと決めた。
  - `-verbose` の確認と `TF_CLI_ARGS` の拒否は、コマンドの文字列だけを比べる。スクリプトのファイルや、シェルの起動ファイル(`~/.bashrc` 等)の中で設定する形、変数名を組み立てる形、devcontainer の環境に初めから入っている値は止められない。`TF_LOG` の拒否も同じである(cicd.md 8.3)。環境と起動ファイルの確認はフェーズの締めの前の1回であり、その間に書かれた設定は、次の確認まで効き得る。
  - コマンドの前に代入を書く形が拒否の規則に当たるかは、設定の反映の後に main が試して運用者に報告する。当たらない場合は、限界として cicd.md 8.3 に書く(上記)。
  - `TF_CLI_ARGS`・`TF_LOG` の拒否は、これらの文字列を含むコマンドをすべて止める。そのため、この文字列を `grep` で探すこと、PR の題名に書くこと、環境の値をこの文字列で絞って確かめること(`env | grep …` 等)もできない。`env` の全出力は秘密の値を含み得るため会話に取り込まず、環境と起動ファイルの確認は運用者が行う(devcontainer.md 4.1)。文書の編集は Edit・Write で行い、PR・コミットの本文はファイルで渡す。
  - `~/.codex/` の認証情報の読み取りは止めていない。`CODEX_HOME` で変えた先の場所と、根の `.devcontainer.json` は確認の対象外である(cicd.md 8.3。上記の見直しで判断する)。
  - サブエージェントの Edit・Write に確認が出るかは、設定の反映の後に試して確かめる(結果は運用者への報告に書き、合否の証跡にしない)。
- 拒否は Claude Code の Bash の規則であり、CI のジョブ(plan の要約を作る `terraform show -json` 等)には効かない。手元で plan の中身が要る検査は、モックのプロバイダーの `terraform test` の中で行う。
- 基本設計書 7.4.3 の表にない判断であり、運用者が次の改版で表に加える(Issue #10)。
- 設定の変更は、Claude Code を起動し直した後に効く。

## 関係する要件ID
NFR-SEC-008、NFR-SEC-003、NFR-OPS-008、CON-013
