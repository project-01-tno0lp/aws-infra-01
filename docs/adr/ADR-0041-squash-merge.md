# ADR-0041: マージの方式(squash)とリポジトリの設定

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(両リポジトリに関わる判断。基本設計書 7.7.1)

## 状態
採用

## 背景
- main は Rulesets で保護し、PR の承認と必須ステータスチェックを経てマージする(NFR-SEC-005(1)。基本設計書 5.9.1)。
- main のコミットごとにデプロイと検査が動く。マージの方式によって、main の1つのコミットが何に当たるかが変わる。
- 基本設計書 5.9.1 は、Rulesets で許可するマージの方式を指定できるかをフェーズ0で確かめ、できない場合はリポジトリの設定だけで強制するとしていた。運用者が画面で確かめ、Rulesets で squash だけに限れることが分かった(2026-12-08)。

## 選択肢
- A(採用):squash だけにする。
- B:マージコミットを許す。
- C:rebase を許す。

## 決定
- マージの方式は squash だけとし、Rulesets とリポジトリの設定(「Allow squash merging」だけをオン)の両方で強制する。
- squash のコミットのメッセージは、PR の題名と本文とする。
- そのほかのリポジトリの設定は、次のとおりとする(基本設計書 5.9.1)。
  - 「Automatically delete head branches」:オン
  - 「Allow auto-merge」:オフ(マージは運用者が行う)
  - 「Always suggest updating pull request branches」:オフ(運用者が「Update branch」を押さないようにするため。NFR-SEC-005(2))

## 理由
- 1つの PR が main の1つのコミットになり、CI の結果のコミットも1つにまとまるため、main のコミットごとに動くデプロイと、切り戻し(revert)が単純になる。
- PR の本文に要件ID を書くため、squash のコミットのメッセージを本文にすると、main の履歴から要件をたどれる。
- B・C は、1つの PR が main の複数のコミットになり、途中のコミットでデプロイや検査の結果が分かれる。B は、Rulesets の「履歴の直線化」(必須。基本設計書 5.9.1)とも両立しない。

## 影響
- PR のブランチを main に追い付かせるときは、Claude Code が `git merge origin/main` で行い、rebase と強制 push をしない(CLAUDE.md 3章)。squash でまとめられるため、マージのコミットは main に残らない。
- squash でマージしたブランチは、`git branch -d` では消せない(Git がマージ済みと判定しない)。手元のブランチは、main との差がないことを確かめてから消す。
- main の Rulesets は、設定値の検査(フェーズ1b。基本設計書 8.4.2。AC-NFR-SEC-005-01)で確かめる。

## 関係する要件ID
NFR-SEC-005、AC-NFR-SEC-005-01
