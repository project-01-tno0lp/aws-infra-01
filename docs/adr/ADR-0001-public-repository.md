# ADR-0001: リポジトリを作成時から public で運用し、無料の GitHub Organization の所有にする

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(両リポジトリに関わる判断。基本設計書 7.7.1)

## 状態
採用

## 背景
- 本プロジェクトは GitHub Free(運用者の個人アカウントと、無料の Organization)で進める。
- 無料のプランの private のリポジトリでは、次の2つが使えない(キックオフ文§5.4.1)。
  - ブランチの保護(main への直接の push の禁止、必須ステータスチェック等。Rulesets を含む)
  - Environments のデプロイの保護(required reviewers によるデプロイの承認)。private で使うには GitHub Enterprise が要る
- このままでは、本プロジェクトの中核である人間の承認ゲート(マージの承認・デプロイの承認)を、GitHub の仕組みとして強制できない(CON-010、NFR-SEC-005)。

## 選択肢
| 案 | 内容 | 失うもの |
|---|---|---|
| A(採用) | 両リポジトリを作成した時点から public にする | 一度公開した情報は取り消せない。シークレットとアカウント固有の値を、仕組みで公開から守る必要がある |
| B | private のまま、承認をワークフローの手動実行で代わりにする | 承認したという記録が GitHub に構造として残らない。仕組みで強制できない |
| C | private のまま、GitHub Pro にする | Environments とデプロイ先のブランチの制限は使えるが、デプロイの承認(required reviewers)は使えない。使えるのは Enterprise だけで、個人の学習プロジェクトの費用に見合わない |
| D | private のまま、apply を CI で行わず、運用者が自分の PC で実行する | 「承認した plan と同じものを、決まった権限で適用する」ことと、その記録を GitHub に残すことができない |

## 決定
- aws-infra-01・aws-app-01 を、作成した時点から public のリポジトリとして運用する(CON-010)。
- 2つのリポジトリを、無料の GitHub Organization の所有にする。

## 理由
- public であれば、無料のプランでも Rulesets と Environments の required reviewers を使え、承認ゲートを仕組みで強制できる。public のリポジトリでは GitHub ホストランナーの実行時間も無料になる。
- Organization の所有にするのは、チームごとに fine-grained PAT の対象のリポジトリを絞るためである(キックオフ文§5.1。チーム1の PAT は aws-infra-01 だけ)。Organization にしても、無料のプランのため、private では承認ゲートを使えない点は変わらない。

## 影響
- 一度でも公開された情報は取り消せないことを前提に、NFR-SEC-001〜003・NFR-DATA-006 を守る。
  - gitleaks(pre-commit・CI)、Push protection、投稿前の検査、Secret によるマスク、plan の要約だけの表示、アカウント固有の値を書かない規則(共通安全ルール S2)を、フェーズ0で仕組みにする(RISK-006)。
- private に戻す場合は、Environments の保護ルールが無視されることをこの ADR に追記し、運用者が承知したうえで行う(CON-010。基本設計書 8.7)。
- AC-CON-010-01 は、設定値の検査で両リポジトリが public であることと、この ADR があることを確かめる。

## 関係する要件ID
CON-010、NFR-SEC-001、NFR-SEC-005、AC-CON-010-01
