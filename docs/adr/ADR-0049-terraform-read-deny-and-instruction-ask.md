# ADR-0049: Terraform の state・plan を読む操作の拒否と、指示書と設定の編集の確認を加える

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(チーム1の Claude Code の設定の判断。基本設計書 7.7.1)

## 状態
採用

## 背景
- 開発チーム(ADR-0048)で、実装担当のサブエージェントに Bash を渡すことにした。Bash を持つエージェントが増えると、設定で止めていない操作の影響が広がる。
- 基本設計書 7.4.3 の拒否の表は、`terraform apply`・`destroy`・`import` と、`terraform state` の変更の操作を挙げている(`state list`・`show` の拒否は、cicd.md 8.2 で加えた)。`terraform plan`・`output`・`show` は表になく、拒否していなかった。これらは state の値や plan の中身を出力し、会話に取り込まれる(共通安全ルール S2)。
- `.claude/settings.json` の確認(`ask`)は、`.devcontainer/` の編集だけだった。実装担当の書いてよい場所の制限は定義ファイルの文だけで、指示書と設定(`.claude/settings.json`、`.claude/agents/`、`CLAUDE.md`、`AGENTS.md`、`docs/agent-safety-rules.md`)の編集は、編集を自動で受け入れるモードでは止まらない。一方、`ask` の規則は、どの権限モードでも確認を出す(Claude Code の公式文書「Configure permissions」「Permission modes」。2026-12-09 に確認。cicd.md 8.3)。
- この2点は、開発チームの PR(#13)の security-reviewer の所見で見つかり、運用者に確かめた。

## 選択肢
- A(採用):`terraform plan`・`output`・`show` を拒否に加え、指示書と設定の編集を確認に加える。
- B:設定は変えず、定義ファイルの禁止と、運用者が確認の画面で拒否することで補う。

## 決定
- `terraform plan`・`terraform output`・`terraform show` を、`.claude/settings.json` の拒否に加える(運用者の決定。2026-12-10)。手元の確認は、`terraform validate` と、モックのプロバイダーの `terraform test` で行う。plan は、運用者が PC で行う(`org/`・`bootstrap/`。基本設計書 5.5.1)か、CI のジョブが行う。
- `.claude/settings.json`、`.claude/agents/**`、`CLAUDE.md`、`AGENTS.md`、`docs/agent-safety-rules.md` の編集を、確認(`ask`)に加える(運用者の決定。2026-12-10)。割り振り役の main(Claude Code 本体)の編集でも確認が出る。サブエージェントの Edit・Write にも効くかは公式文書で確かめておらず、設定の反映の後に試して確かめる。
- CI の `instructions-sync` が、これらの規則があることを確かめる(`docs/detailed-design/cicd.md` 8.2)。

## 理由
- plan と state の値は、アカウント固有の値や秘密の値を含み得る。基本設計書と共通安全ルール S2 は、plan の全文と state の中身をどこにも書かないとしている。会話に取り込まないことが、その前提になる。手元の確認は、AWS に接続しない検査で足りる。
- 指示書と設定は、拒否や点検の仕組みそのものである。Edit・Write の道具での書き換えを確認に回すことで、エージェントが自分の制限を緩める経路のうち、主なものを運用者が確かめられる。ADR-0047 の考え方(確認が多すぎると形だけの承認になる)を保ち、変えることのまれな数個の設定ファイルに限った。ADR-0047 を置き換えるものではない。
- 案B は、確認の画面に頼るため、編集を自動で受け入れるモードでは止まらない。

## 影響
- Claude Code は、`terraform plan` の結果を見て直すことができない。plan で分かる誤り(AWS の API が受け付けない値等)は、運用者の PC の plan か CI で見つかり、PR の説明か運用者の報告で受け取る。
- 限界(cicd.md 8.3):
  - Bash からの書き換え(`sed -i`、リダイレクト等)は `ask` に当たらない。実装担当は Bash を持つため、定義ファイルでの禁止と、main の依頼の前後の確認(`docs/development-team.md` 2章)で補う。
  - `terraform console` は state の値を出力できるが、拒否の一覧にない(確認に回る)。`terraform test` は許可しており、`-verbose` を付けると plan と state を表示する。手元ではモックのプロバイダーだけを使う。
  - `ask` の対象は上の5つと `.devcontainer/` だけで、`.claude/settings.local.json`、利用者の設定、`CLAUDE.local.md`、下の階層の `CLAUDE.md`、`.claude/` のほかの場所、`.mcp.json` の編集は `ask` の規則の対象ではない(モードによっては保護されたパスとして確認が出る場合があるが、規則では保証しない)。
  - これらを規則に加えるかは、運用者に確かめていない。加える場合は、この ADR を書き直す。
- 基本設計書 7.4.3 の表にない判断であり、運用者が次の改版で表に加える(Issue #10)。
- 設定の変更は、Claude Code を起動し直した後に効く。

## 関係する要件ID
NFR-SEC-008、NFR-SEC-003、NFR-OPS-008、CON-013
