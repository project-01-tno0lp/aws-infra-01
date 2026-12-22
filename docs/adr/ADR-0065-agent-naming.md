# ADR-0065: 開発に使う AI の命名規約と、旧名称と新名称の対応

- 日付:2026-12-17(v1.3 改訂。フェーズ0の新しい実装の停止中)
- 置き場所:aws-infra-01(開発チームの構成に関わる判断。ADR-0048 を補う)

## 状態
提案(運用者が命名規約の採用を決定済み。2026-12-17。決定D34)。リポジトリの定義ファイル・識別子・検査のスクリプトの変更は、開発の再開の後の専用の PR で一括して行う

## 背景
- 開発チームの役割と責任分界を、名称からも理解できるようにする。
- Claude Code のサブエージェントの `name` は一意の識別子で256文字まで、`:` は使えず、ファイル名と一致しなくてよい。小文字に限る規則はない(検証記録台帳 V-0108)。
- アプリの中で動く AI エージェント(Orchestrator・Scanner・Analyst・Fixer・Reviewer・RunbookGenerator)と区別する必要がある。

## 選択肢
- 接尾辞で役割の種類を表す命名規約にそろえる:採用した(決定D34)
- `cost-reviewer` を `finops-reviewer` に改める:採用していない。評価では、FinOps が予算の管理・配分の意思決定を含む広い実践を指すため、予算の権限を持つと誤解されうる点を挙げた。責務を FinOps 全般に広げる場合に再検討する(決定D34)
- 特権アクセス管理の支援担当を `access-manager` とする(導入前の案の名称):採用していない。`manager` は承認や管理の権限を持つと誤解されうるため、`access-coordinator` とした

## 決定
- 接尾辞:`-lead`(開発統括)、`-engineer`(設計・実装・テスト)、`-reviewer`(独立した点検・レビュー)、`-coordinator`(申請・調整・管理の支援)。
- 開発に使う AI の英語の識別子は小文字の kebab-case に統一し、定義ファイル名も識別子と同じにする。日本語の表示名を併記する。
- 開発に使う AI の名前に、接頭辞のない `reviewer` を使わない。アプリの AI エージェントは PascalCase で表す。
- `development-lead` は Claude Code のメインセッションの論理的な役割名であり、定義ファイルを作らない。
- 名称の変更によって、権限、責務、使える道具、エージェント間の呼び出しの制限を変えない。

| 旧名称(既存実装・採用済みの記録) | 新名称(設計) | 日本語の表示名 |
|---|---|---|
| main(main エージェント) | development-lead(論理名。Claude Code のメインセッション) | 開発統括 |
| tf-implementer | terraform-engineer | Terraform 開発担当 |
| ci-implementer | cicd-engineer | CI/CD 開発担当 |
| iac-reviewer | iac-reviewer(変更なし) | インフラ実装レビュー担当 |
| security-reviewer | security-reviewer(変更なし) | セキュリティレビュー担当 |
| cost-reviewer | cost-reviewer(変更なし) | クラウドコストレビュー担当 |
| ci-reviewer | cicd-reviewer | CI/CD レビュー担当 |
| doc-reviewer | documentation-reviewer | 技術文書レビュー担当 |
| access-manager(導入前の案の名称) | access-coordinator | 特権アクセス管理支援担当 |

- 将来、cost-reviewer の責務を FinOps 全般に広げた場合は、`finops-reviewer` への改名を再検討する。
- 適用:要件定義書・基本設計書・標準版・規約・図の作成の指示書・役割分担表は v1.3 の最終確定の前に新名称で統一する。リポジトリの定義ファイル、識別子、`scripts/ci/check_instructions.py` とそのテスト、`CLAUDE.md`、PR のテンプレート、図は、開発の再開の後の専用の PR で一括して変える。それまでの設計と実装の差異は、差異一覧(G-17)と本 ADR の対応表で管理する。
- 採用済みの ADR、過去のレビュー記録、検証記録、PR・Issue の履歴は変更しない。引用するときは「旧名(新名)」と併記する。

## 理由
- 接尾辞で役割の種類が分かり、作成と点検の分離(ADR-0048)が名称に表れる。
- `manager` を避けることで、承認や管理の権限を持つという誤解を防ぐ。

## 影響
- 専用の PR では、旧名と新名の定義ファイルが共存しないよう、1つの PR で入れ替える(同じ名前の定義の扱いによる)。security-reviewer と documentation-reviewer の点検、ChatGPT・Codex の追加のレビューを経る。

## 関係する要件ID
CON-017、CON-019
