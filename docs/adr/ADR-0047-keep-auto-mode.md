# ADR-0047: Claude Code の自動モードを止めない

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(チーム1の Claude Code の設定。`.claude/settings.json`)

## 状態
採用

## 背景
- Claude Code には、確認の出し方を変える権限モードがある。自動モード(`auto`)は、決まった確認を出さず、操作の前に分類器が依頼の意図に合うかを確かめる。
- aws-infra-01 では、確認を省く `bypassPermissions` のモードを、`.claude/settings.json` の `disableBypassPermissionsMode` で使えなくした(PR #8。cicd.md 8.3)。
- 自動モードも、別の設定 `disableAutoMode` で使えなくできる。止めるかを決める必要があった。
- 公式文書(2026-12-09 に確認)によれば、自動モードでも、`deny` の規則は拒否し、`ask` の規則は確認を出す。

## 選択肢
- A(採用):自動モードを止めない(`disableAutoMode` を設定しない)。
- B:`disableAutoMode` を設定し、自動モードを使えなくする。

## 決定
- 自動モードを止めない。`.claude/settings.json` に `disableAutoMode` を加えない(運用者の決定。2026-12-09)。

## 理由
- 確認が多すぎると、運用者が中身を読まずに承認する「形だけの承認」になりやすい。確認は、`ask` の規則で決めた重要な操作(`.devcontainer/` の編集等)に絞るほうが、承認の意味を保てる。
- 自動モードでも、`deny` と `ask` の規則は効く。terraform の apply・destroy、main への push、PR のマージ・承認、データの中身を読む AWS の操作、PAT を表示する操作は、deny の規則に当たる書き方であれば、どのモードでも拒否される(cicd.md 8.2)。別の書き方(`sh -c`、絶対パス、`git -C` 等)は規則では止められず、CLAUDE.md の回避の禁止と、Rulesets・IAM・PAT の範囲で防ぐ(cicd.md 8.3)。
- 守りが重なっている。
  - devcontainer の通信の制限(許可した宛先だけ。`docs/detailed-design/devcontainer.md` 3章)
  - PAT の範囲(aws-infra-01 だけ)
  - Rulesets(main への直接の push・強制 push の禁止、運用者の承認)
  - AWS の認証情報がない(Claude 確認用 Role ができるまで。できた後も読み取りだけ)

## 影響
- 自動モードの分類器が許可した操作は、運用者の確認なしで動く。`deny`・`ask` の規則にない危険な操作は、CLAUDE.md と共通安全ルールで止める(cicd.md 8.3 の「設定でできないこと」)。
- AWS の認証情報を devcontainer に置いた後(Claude 確認用 Role ができた後)や、守りの前提(通信の制限、PAT の範囲)が変わったときは、この判断を見直す。

## 関係する要件ID
NFR-SEC-008、NFR-OPS-008、NFR-SEC-005
