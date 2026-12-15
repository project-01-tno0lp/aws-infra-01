# 詳細設計書:セキュリティ(aws-infra-01)

- 対象:管理アカウントの構成 `org/`(SCP、予算と通知、Budget Action とその実行ロール、組織の証跡)。IAM(OIDC の Role、Claude 確認用 Role、`deny-data-read`、boundary)と `bootstrap/` は、それぞれを置く PR で書き足す。
- 入力:基本設計書 v1.2 の 1.1.2(リージョン)、1.1.3〜1.1.5(アカウントと層、ディレクトリ構成)、4.1.2(予算)、4.1.3(Budget Actions)、4.2(Bedrock の予算の絞り込み)、5.4.2(予算の通知用のトピック)、5.4.4(`bootstrap/` の保護の一覧)、5.5.1(手順と state の移行)、5.5.3(SCP の内容)、5.10(命名とタグ)、7.4(安全ルール)。ADR-0036(SCP の内容)、ADR-0046(Dependabot の対象と、メジャーバージョンの扱い)、ADR-0050(ドメインの登録料の除外)。運用者の決定(2026-12-08〜11)
- 実現する要件:FR-INFRA-001、NFR-SEC-011、NFR-COST-001、NFR-COST-002、NFR-OPS-003、NFR-SEC-013、CON-007、CON-021、CON-022

## 1. `org/` の方針
- `org/` は、管理アカウントの SCP・予算・Budget Action・予算の通知用のトピック・組織の証跡だけを管理する(FR-INFRA-001)。運用者が PC から plan・apply し、CI は `terraform-check` の検査だけを行う(cicd.md 11.1。plan の要約を PR に出さない。OPEN-013 の暫定方針)。
- 組織そのもの、メンバーアカウント、IAM Identity Center のユーザー・許可セットは、`import` せず Terraform で管理しない(運用者の決定。2026-12-08)。組織は `aws_organizations_organization` のデータソースで読む。`return_organization_only = true` とし、アカウントの一覧(メールアドレスを含む)を state に入れない。
- AWS が作った SCP `DenyLeaveAndCloseAccount` は管理しない(ADR-0036)。
- アカウント固有の値(アカウントID、メールアドレス、バケット名、プレフィックスリストのID、許可セット名)は、コミットしない `org.local.tfvars`(`*.local.tfvars`)で渡す。雛形は `org/example.local.tfvars.example`(値はすべて `<...>`)。予算の数値はコミットする `org/terraform.tfvars` に置き、`config/operator-values.yaml` で付録Aと照合する(CON-021。cicd.md 12章)。
- 手順(準備、初期化、plan の確認、apply、CLI での Bedrock の予算、state の移行、再 apply)は `org/README.md` に書く。

### 1.1 正本との違い(Organizations と IAM Identity Center の管理)
- 要件定義書 FR-INFRA-001 は、管理アカウントの AWS Organizations と IAM Identity Center(組織インスタンス)を、`org/` で管理するとしている。
- 実装では、これらを `import` せず、Terraform で管理しない。組織はデータソースで読むだけとし、メンバーアカウントのIDと運用者の許可セット名は変数で受け取る(運用者の決定。2026-12-08)。
- 正本の直しは、Issue #10(要件定義書・基本設計書 v1.3 の改版の候補)に記録する。
- AC-FR-INFRA-001-01 は、組織の構成(管理アカウントとメンバーアカウント1つ)を、運用者が管理アカウントで確かめるとしている。`org/` の plan にはこれらが現れないため、この確認は Terraform の管理の有無にかかわらず、運用者の画面での確認だけで行う。

## 2. ルートモジュールの構成

| ファイル | 内容 |
|---|---|
| `versions.tf` | `required_version = ">= 1.11"`、AWS プロバイダーの版の固定(版は `org/versions.tf` を正とする)、backend `s3`(キー `bootstrap/org/terraform.tfstate`、`use_lockfile = true`、`encrypt = true`。バケット名とプロファイルは `backend.hcl`) |
| `providers.tf` | リージョン `ap-northeast-1`、`allowed_account_ids`(管理アカウントの ID)、`default_tags`(必須タグ4つ) |
| `main.tf` | 組織のデータソース、名前の接頭辞、必須タグ、メンバーアカウントの ARN |
| `scp.tf` | SCP 5つと、メンバーアカウントへの付け先4つ(3章) |
| `sns.tf` | 予算の通知用のトピック、そのポリシー、メールの購読(4.2) |
| `budgets.tf` | 予算2つ(4.1) |
| `budget_action.tf` | Bedrock の予算のデータソース、Budget Action、実行ロール(5章) |
| `cloudtrail.tf` | 組織の証跡(6章) |
| `outputs.tf` | トピックの ARN、SCP の ID、証跡の ARN(運用者の PC でだけ見る) |
| `variables.tf`・`terraform.tfvars` | 7章 |
| `tests/*.tftest.hcl`、`tests/mocks/aws.tfmock.hcl` | 8章 |
| `.terraform.lock.hcl` | linux_amd64・linux_arm64・darwin_arm64・windows_amd64 の `h1:` ハッシュ(`terraform providers lock -platform=...`。AC-NFR-SEC-013-03) |

- プロバイダーの版:今使っている版は `org/versions.tf` を正とし、本書には書かない(Dependabot が版を上げるたびに本書が古くならないようにするため)。マイナー・パッチの版は、Dependabot の PR で lock ファイルとあわせて上げる。メジャーバージョンは Dependabot に提案させず、運用者が時期を決めて上げる(ADR-0046)。
  - 最初の版の選び方(記録):作成の時点(2026-12-10)で公開から7日以上たった最新の版 `6.74.0`(2026-11-23 公開)とした(NFR-SEC-013(4) の `cooldown` の考え方に合わせた)。公開日時は、Terraform Registry の API(`https://registry.terraform.io/v2/providers/hashicorp/aws?include=provider-versions` の `published-at`)で確かめた(2026-12-10)。より新しい版もあったが、公開から7日に満たなかったため採らなかった。
  - 本書・`org/README.md`・`org/budgets.tf` に出てくる `6.74.0` は、その版で確かめた事実の記録である。今使っている版で同じかは、確かめ直していない。
- state(CON-022):最初の apply は state をローカルに置く。`versions.tf` の backend は S3 のため、コミットしない上書きのファイル `backend_override.tf`(`*_override.tf` は `.gitignore` 済み)で `backend "local" {}` に置き換える。`bootstrap/` の apply の後、上書きのファイルを消し、`terraform init -migrate-state -backend-config=backend.hcl` で移す(基本設計書 5.5.1)。コミットするコードは最初から最終の形(S3 と `use_lockfile`)にしておき、移行のための PR を要らなくするためである。
- backend の読み書きは、メンバーアカウントの運用者のプロファイル(`backend.hcl` の `profile`)で行い、provider は管理アカウントのプロファイル(`AWS_PROFILE`)で動かす(基本設計書 5.5.1)。

### 2.1 破棄の防止(`prevent_destroy`)
- 【決定】ガードレールの SCP 4つ((i)〜(iv))、そのメンバーアカウントへの付け先4つ、Terraform で作る予算2つに、`lifecycle { prevent_destroy = true }` を付ける(運用者の決定。2026-12-11)。
- 理由:これらが誤った destroy や置き換え(名前の変更等)で消えると、ガードレールや予算の通知が、気付かれないまま止まる。plan に破棄が出た時点で、Terraform がエラーで止まるようにする。付け先も対象にするのは、SCP が残っていても付け先が外れると効かないためである。
- deny-bedrock の SCP には付けない(運用者の決定。2026-12-11)。Budget Action・組織の証跡・予算の通知用のトピックにも付けていない。これらの破棄や置き換えが plan に出たら、どの apply でも apply しない(規則は `org/README.md` 10章に1か所でまとめた)。
- 外すとき(名前の変更、組み替え、片付け):先に、対象の `prevent_destroy = true` の行を消す PR を出し、運用者の承認とマージの後に、運用者の PC で plan を確かめてから apply する(`org/README.md` 10章)。コードを手元だけで書き換えて apply しない。
- `terraform test` の後片付けの破棄は、`prevent_destroy` があっても止まらないことを確かめた(Terraform 1.17.2。モックのプロバイダー。2026-12-11)。

## 3. SCP(NFR-SEC-011、基本設計書 5.5.3)

### 3.1 分け方と付け先
【決定】基本設計書 5.5.3 の (i)〜(iv) を、それぞれ別の SCP にし、メンバーアカウントに直接付ける。Budget Action で付ける SCP は別に作り、Terraform では付けない。

| SCP の名前 | 内容 | 付け先 | 付ける者 |
|---|---|---|---|
| `project-01-shared-scp-region-limit` | (i) リージョンの制限と Bedrock の推論の例外 | メンバーアカウント | Terraform |
| `project-01-shared-scp-protect-trail` | (ii) 証跡の保護 | メンバーアカウント | Terraform |
| `project-01-shared-scp-deny-leave-org` | (iii) 組織からの離脱の禁止 | メンバーアカウント | Terraform |
| `project-01-shared-scp-protect-bootstrap` | (iv) `bootstrap/` の保護 | メンバーアカウント | Terraform |
| `project-01-shared-scp-deny-bedrock` | Bedrock の呼び出しの拒否(4.1.3) | メンバーアカウント | Budget Action(実行時だけ) |

**付け先をメンバーアカウントにした理由**
- 要件定義書 NFR-SEC-011 は「メンバーアカウントにSCPで次を掛ける」、基本設計書 5.5.3 は「メンバーアカウントに付ける SCP」、4.1.3 は Budget Action の対象を「メンバーアカウント `project-01-workload`」としている。正本の対象はメンバーアカウントであり、ルートとは書いていない。
- ルートに付けると、将来組織に加わるアカウントにも効く。正本はアカウントを2つ(管理とメンバー1つ)としており、その範囲を超える効果を持たせない。管理アカウントには、どちらに付けても SCP は効かない。

**分けた理由**
- (i) は、手順8bの第3の文の追加と、モデルを変えるたびの ID の変更で、ほかより頻繁に変わる。分けておけば、その変更の plan が (i) の1つのポリシーの更新だけになり、運用者が確かめる範囲が小さい。
- (iv) は、`bootstrap/` の apply の後にバケットとプレフィックスリストの文が加わる。ほかの SCP と分けて、加わる範囲を限る。
- 分けても、数と文字数の上限に収まる(次の表)。

**数の上限**(1つの対象に直接付けられる SCP は10個。2026-05-15 に引き上げ。1つの SCP は10,240文字まで。運用者の提示による)

| 対象 | 直接付く SCP | 数 | 上限 |
|---|---|---|---|
| ルート | `FullAWSAccess`(AWS 管理)、`DenyLeaveAndCloseAccount`(AWS が作成。Terraform で管理しない) | 2 | 10 |
| メンバーアカウント(Budget Action の実行前) | `FullAWSAccess`(AWS 管理)、自前のガードレール4つ | 5 | 10 |
| メンバーアカウント(Budget Action の実行中) | 上に `project-01-shared-scp-deny-bedrock` を加える | 6 | 10 |

- メンバーアカウントで効く SCP は、ルートから継承する2つを含めて、Budget Action の実行前は7つ、実行中は8つになる(継承は直接付く数に数えない)。
- `aws_organizations_policy_attachment` の事前条件で、ガードレールの数に変数 `scp_other_attachments_on_member`(既定2。`FullAWSAccess` と deny-bedrock。手で別の SCP を付けたときは増やす)を加えて10以内であることを、`aws_organizations_policy` の事前条件で、各 SCP の文字数(`jsonencode` で空白のない形)が10,240以内であることを確かめる。どちらも、超えると plan が止まることをテストで確かめる(TC-NFR-SEC-011-17・18)。

### 3.2 (i) リージョンの制限と Bedrock の推論の例外
- 第1の文 `DenyOutsideAllowedRegions` と第2の文 `DenyBedrockInvokeOutsideAllowedDestinations` は、基本設計書 5.5.3 の JSON のとおりとする。
- 第3の文 `DenyBedrockInvokeOtherModels` は、変数 `scp_restrict_models`(既定 `false`)が `true` のときだけ加える(手順8b。基本設計書 5.5.1)。
- 第3の文の `NotResource` は次の順に作る。モデルIDと推論プロファイルIDは一次情報でまだ確かめていない(基本設計書 5.5.3)ため、ID は変数にし、既定を空にする(運用者の決定)。
  1. `scp_allowed_inference_profile_ids` の各 ID の `arn:aws:bedrock:*:*:inference-profile/<ID>`
  2. `arn:aws:bedrock:*:*:application-inference-profile/*`(固定)
  3. `scp_allowed_foundation_model_ids` の各 ID の `arn:aws:bedrock:*::foundation-model/<ID>`
- `scp_restrict_models = true` で2つの一覧のどちらかが空なら、変数の検査で plan を止める(空のまま付けると、アプリケーション推論プロファイル以外の呼び出しがすべて拒否されるため)。ID は英小文字・数字・`.`・`:`・`-` だけを認め、ARN のワイルドカードを入れさせない。
- `NotAction` のグローバルなサービスの一覧と Bedrock の推論の操作の名前は、基本設計書のとおりとし、一次情報での確定(基本設計書 5.5.3)はフェーズ0の手順8で行い、ADR-0036 に記録する。

### 3.3 (ii) 証跡の保護、(iii) 組織からの離脱の禁止
- (ii):`cloudtrail:StopLogging`・`cloudtrail:DeleteTrail`・`cloudtrail:UpdateTrail`・`cloudtrail:PutEventSelectors` を、すべてのリソースについて例外なしで拒否する。
- (iii):`organizations:LeaveOrganization` を拒否する。AWS が作った `DenyLeaveAndCloseAccount` と重なるが、自前にも書く(ADR-0036)。

### 3.4 (iv) `bootstrap/` の保護
- 基本設計書 5.4.4 の一覧のリソースの変更・削除を拒否する。例外は、`aws:PrincipalArn` が運用者の許可セットのロールに一致する場合だけとする(条件 `ArnNotLike`)。ただし、証跡のログの削除の拒否(`DenyTrailLogDeletion`)には例外を設けない(下の「証跡のログの削除の拒否」)。パターンは基本設計書 5.5.3 のとおり `arn:aws:iam::*:role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_<運用者の許可セット名>_*` とし、許可セット名は変数 `operator_permission_set_name` で受け取る(英数字と `+=,.@_-` の1〜32文字に限り、`*` 等を入れさせない)。

| 文 | 対象 | 拒否する操作 |
|---|---|---|
| `ProtectBootstrapRoles` | `role/*project-01-shared-role-gha-*`、`role/*project-01-shared-role-claude-readonly` | ポリシーの付け外し(`Attach`・`Detach`・`Put`・`DeleteRolePolicy`)、boundary の設定と削除、信頼ポリシー・ロールの設定・説明の変更、タグの付け外し、ロールの削除 |
| `ProtectBootstrapPolicies` | `policy/*project-01-shared-policy-app-boundary`、`policy/*project-01-shared-policy-deny-data-read` | 版の作成・削除・既定の版の変更、タグの付け外し、ポリシーの削除 |
| `ProtectGitHubOidcProvider` | `oidc-provider/token.actions.githubusercontent.com` | クライアントIDの追加・削除、拇印の変更、タグの付け外し、削除 |
| `ProtectEnvLockTable` | `table/project-01-shared-ddb-envlock` | テーブル・TTL・継続的バックアップ・Contributor Insights・レプリカの自動スケーリング・Kinesis のストリーミングの送信先(有効化と無効化)・リソースポリシーの変更、タグの付け外し、削除(項目の読み書きは拒否しない。5.4.4) |
| `ProtectChangeNotifyTopic` | `project-01-shared-sns-change-notify` と、その購読(`project-01-shared-sns-change-notify:*`) | 属性・権限・データ保護ポリシーの変更、購読の追加・解除・購読の属性の変更、タグの付け外し、削除(通知の発行 `sns:Publish` は拒否しない。購読の解除の限界は下の注) |
| `ProtectBootstrapBuckets` | 変数 `bootstrap_bucket_names` の4つのバケット | `s3:PutBucket*`・`s3:DeleteBucket*`(ポリシー・バージョニング・パブリックアクセスブロック・所有者の強制等の設定と削除)、暗号化・ライフサイクル・レプリケーション・インベントリ・分析・メトリクス・転送の高速化・Intelligent-Tiering の設定(オブジェクトの読み書きは拒否しない) |
| `ProtectOperatorPrefixList` | 変数 `operator_prefix_list_id` のプレフィックスリスト | 基本設計書 5.4.4 の4つ(`ec2:CreateManagedPrefixList`・`ModifyManagedPrefixList`・`DeleteManagedPrefixList`・`RestoreManagedPrefixListVersion`) |
| `DenyTrailLogDeletion` | 変数 `organization_trail_bucket_name` のバケットのオブジェクト全体(`arn:aws:s3:::<証跡の保存用バケット名>/*`) | オブジェクトの削除(`s3:DeleteObject`・`s3:DeleteObjectVersion`)。例外なし(条件を付けない) |

- IAM のロールとポリシーは、`bootstrap/` のパスがまだ決まっていないため、名前の前に `*` を置いて、どのパスでも当たるようにした。
- バケット名(ランダムの接尾辞を含み、コミットしない。CON-007)と、プレフィックスリストの ID(ARN が名前ではなく ID を含む)は、`bootstrap/` の apply の後でないと決まらない。そのため変数で受け取り、空の間は、その文を作らない。`bootstrap/` の apply の後の再 apply(`org/README.md` 5.2。`create_organization_trail = true` と `organization_trail_bucket_name` を同時に設定する回)で渡す。この再 apply は、基本設計書 5.5.1 の手順7(GitHub の Secrets の登録)より前に行い、CI の Role が動き始める前に守る。
- `bootstrap_bucket_names` は、空か、重ならない4つとする(変数の検査)。一部だけを渡すと、残りのバケットが守られないまま気付かれないためである。
- **証跡のログの削除の拒否**(運用者の決定。2026-12-11):
  - 【決定】`DenyTrailLogDeletion` を (iv) に加え、証跡の保存用バケットのオブジェクトの削除(`s3:DeleteObject`・`s3:DeleteObjectVersion`)を拒否する。バケット名は変数 `organization_trail_bucket_name` から組み立て、空の間は文を作らない(バケット・プレフィックスリストの文と同じ作り方)。`organization_trail_bucket_name` を渡した時点で加わる(`create_organization_trail` とは独立。`org/README.md` 5.2 では両方を同時に設定する)。
  - **基本設計書 5.5.3 (iv)・5.4.4 との違い**:5.5.3 の (iv) は、運用者の許可セットのロールを例外にしている。5.4.4 は、証跡の保存用バケットについて、バケットポリシーと設定の変更、バケットの削除を対象にしており、オブジェクトの削除を挙げていない。要件定義書 NFR-SEC-011 の (iv) も、オブジェクトの削除を挙げていない。実装では、オブジェクトの削除を例外なしで拒否する(運用者の決定。2026-12-11)。正本の直しは、Issue #10 の No.21 に記録した。
  - 対象をオブジェクト全体にした理由:証跡の保存用バケットは、要件定義書 FR-INFRA-002 の4つのバケットの1つで、state・plan のファイル・退避のデータとは別の、証跡だけの専用のバケットである(基本設計書 5.4.4 の一覧と 5.7 のリソースの所有区分でも、別のバケットとして並ぶ)。中に置かれるのは証跡のログだけのため、オブジェクト全体を対象にしても、ほかの用途の削除を止めない。state・plan・退避と同じバケットであれば、CI の削除を止めないよう、`AWSLogs/` の下だけを対象にする必要があった。
  - 例外を設けない理由:証跡は操作の記録であり、運用者の許可セットを含めて、誰も消せないようにする。消す必要があるとき(片付け等)は、この文を外す PR を出し、運用者の承認とマージの後に apply してから消す。
  - 止まらないもの:CloudTrail の書き込みはサービス自身が行い、SCP の影響を受けない。365日のライフサイクルによる削除(基本設計書 3.2.1)は S3 自身が行うため、止まらない。
  - 否定テスト 0-11 で、メンバーアカウントで(運用者の許可セットを含めて)証跡の保存用バケットのログを消せないこと(`s3:DeleteObject`・`s3:DeleteObjectVersion` が SCP で拒否されること)を確かめる。
- 操作の一覧は、5.4.4 の「変更・削除・ポリシーの付け外し」を、各サービスの操作の名前に展開したものである。操作の名前は、サービス認可リファレンスの名前として確かめた(Checkov 3.4.14 に同梱された policy_sentry 0.13.2 の `iam-definition.json`。2026-12-10)。展開の漏れは、フェーズ0の否定テスト 0-11(IAM のポリシーシミュレーター)で確かめる。
- **範囲を広げたものと、その理由**(5.4.4 の文言にない操作):
  - IAM のタグの付け外し(ロール・ポリシー・OIDC プロバイダ):タグを条件にした権限があると、タグの変更が権限の変更になり得るため。
  - 管理外の変更の通知用のトピックの購読の追加・解除・購読の属性の変更:購読を足すと通知の中身が外へ流れ、解除や属性の変更(配信の絞り込み等)をすると通知が届かなくなるため。
  - バケットの `s3:PutBucket*` に当たらない設定の操作(インベントリ・分析・メトリクス・転送の高速化・Intelligent-Tiering):バケットの中身の一覧を別の場所へ出す設定や、費用のかかる設定を、`bootstrap/` の外から変えられないようにするため。
  - 環境ロックのテーブルの Contributor Insights・レプリカの自動スケーリング・Kinesis のストリーミングの送信先:テーブルの設定の変更であり、ストリーミングの送信先は項目の中身を外へ流す経路になるため。
  - 証跡の保存用バケットのオブジェクトの削除:上の「証跡のログの削除の拒否」(運用者の決定。2026-12-11)。
- **広げなかったもの**:
  - 管理外の変更の通知用のトピックへの通知の発行(`sns:Publish`):管理外の変更を知らせる仕組みが発行するため。
  - 環境ロックのテーブルの項目の読み書き:apply 用 Role・app-deploy 用 Role が環境ロックに使うため(5.4.4)。
  - バケットのオブジェクトの読み書き(証跡の保存用バケットのオブジェクトの削除を除く):CI が state・plan のファイル・退避のデータを読み書きするため。
  - ロールの作成(`iam:CreateRole`)などの作成の操作(5.4.4 が挙げるプレフィックスリストの作成を除く):5.4.4 の一覧にない。作った後の変更と削除を拒否するため、既にあるものは守られる。
- 管理外の変更の通知用のトピックの購読の解除(`sns:Unsubscribe`)と購読の属性の変更(`sns:SetSubscriptionAttributes`)は、上のサービス認可リファレンスの写しでは、リソースの種類が書かれていない(リソースで絞れない操作の可能性がある)。その場合、購読の ARN を `Resource` にした拒否は当たらない(9章)。
- **限界(購読の解除)**:SCP の拒否(`sns:Unsubscribe` 等)は残し、効くかを否定テスト 0-11 で確かめる。ただし、メールの購読は、通知のメールにある「配信停止」のリンクからも解除できる。このリンクからの解除は AWS の認証を経ないため、SCP では止められない。メールを読める者(運用者のメールボックス)は解除できることになる。

### 3.5 Budget Action で付ける SCP
- `project-01-shared-scp-deny-bedrock`:`bedrock:InvokeModel*` と `bedrock:ApplyGuardrail` を、すべてのリソースについて拒否する。Converse API・ConverseStream API も、`InvokeModel*` に当たる権限で判定される。
- **基本設計書 4.1.3 との違い**:4.1.3 は `bedrock:InvokeModel`・`bedrock:InvokeModelWithResponseStream`・`bedrock:ApplyGuardrail` の3つを挙げている。実装では、前の2つを `bedrock:InvokeModel*` にした(要件定義書 NFR-COST-002 の書き方)。将来の呼び出し方(たとえば双方向のストリーム)も、予算の超過のときに止めるためである(運用者の決定。2026-12-11)。基本設計書の直しは Issue #10(v1.3)に記録する。
- Terraform では付け先を作らない。付け先を Terraform で管理すると、Budget Action の付け外しと食い違い、apply のたびに外れたり付いたりするためである。

## 4. 予算と通知(NFR-COST-001、基本設計書 4.1.2)

### 4.1 予算

| 予算 | 作り方 | 金額 | アラート | 絞り込み |
|---|---|---|---|---|
| `project-01-shared-budget-monthly-total` | Terraform | `budget_monthly_total_usd`(35 USD)。`budget_monthly_total_final_check_enabled = true` の間は `budget_monthly_total_final_check_usd`(55 USD) | 実績 50%・80%・100%、予測 100% | `LINKED_ACCOUNT` がメンバーアカウント、かつ `RECORD_TYPE` が `Credit`・`Refund` でない、かつ `SERVICE` が `budget_monthly_total_excluded_services`(既定 `["Amazon Registrar"]`。ADR-0050)でない |
| `project-01-shared-budget-daily-total` | Terraform | `budget_daily_total_usd`(4 USD/日) | 実績 100% | `LINKED_ACCOUNT` がメンバーアカウント、かつ `RECORD_TYPE` が `Credit`・`Refund` でない |
| `project-01-shared-budget-monthly-bedrock` | 運用者が AWS CLI で作る(`org/README.md` 4章) | 15 USD | 実績 80%・100% | プロダクト属性 `provider` が `Anthropic`(基本設計書 4.2.1)、かつ `RECORD_TYPE` が `Credit`・`Refund` でない |

- 要件定義書・基本設計書の Route 53 Domains の費用は、Budgets のサービス名では `Amazon Registrar` として計上される(ADR-0050)。
- 予算の種類は `COST`、比較は `GREATER_THAN`、しきい値の種類は `PERCENTAGE` とする。通知先は予算の通知用のトピックだけとし、メールアドレスを予算に直接書かない。
- 絞り込みは `filter_expression` で書く。プロバイダー 6.74.0 では、`filter_expression` を使う予算に `metrics` の指定が要った(今使っている版では確かめ直していない)ため、絞り込みのない予算の既定(非ブレンドのコスト)に合わせて `UnblendedCost` とする。CLI で作る Bedrock の予算も同じにする。費用の種類の指定(`cost_types`)は使わない(次の項)。
- **クレジットと返金の除外**(運用者の決定。2026-12-11):3つの予算すべてで、料金の種類(次元 `RECORD_TYPE`)の `Credit`・`Refund` を、`filter_expression` の `not` で除く。クレジットで費用が相殺されて実績が小さく出ると、通知と Budget Action が届かないためである。
  - **基本設計書 4.1.2 との違い**:4.1.2 の表の絞り込みの列は、`RECORD_TYPE` の `Credit`・`Refund` の除外を挙げていない。正本の直しは、Issue #10 の No.22 に記録した。
  - `cost_types` を使わない理由:プロバイダー 6.74.0 では `cost_types` と `metrics` を同時に指定できない(validate のエラー "conflicts with")。また、AWS CLI の `create-budget` のリファレンスは、`FilterExpression` と `Metrics`、または `CostFilters` と `CostTypes` のどちらか一方の組だけを使い、新しい `FilterExpression` と `Metrics` を推奨している(運用者が確認)。値の名前 `Credit`・`Refund` は、運用者が AWS の文書「Budget filters」の Charge type で確かめた。
  - 除く値は `org/budgets.tf` の `locals` の `budget_excluded_record_types` に1か所で書く(付録Aの数値ではないため、変数にしない)。CLI で作る Bedrock の予算の JSON(`org/README.md` 4章)も同じ値にする。
- Terraform で作る2つの予算の絞り込みは、常に `and` でつなぐ。月額予算(全体)は、メンバーアカウント・`RECORD_TYPE` の除外・(除外するサービスの一覧が空でなければ)`SERVICE` の除外の順に並べ、日額予算(全体)は、メンバーアカウント・`RECORD_TYPE` の除外を並べる。CLI で作る Bedrock の予算は、`FilterExpression` の `And` に、`ProductAttributes` と、`Not` の `Dimensions`(`RECORD_TYPE`)を並べる。
- 運用者の確認:apply の後(Bedrock の予算は CLI で作った後)に、運用者が管理アカウントの予算の画面で、3つの予算の絞り込みの除外に `Credit` と `Refund` が出ていることを確かめる(`org/README.md` 3章の6、4章の4)。この確認は、フェーズ0のテスト項目書(作成予定)の運用者の確認の項目に載せる。モックのテストでは、AWS が受け付けて除外が効くことまでは確かめられない(8章)。
- 金額としきい値は `org/terraform.tfvars` に1行ずつ書き、`config/operator-values.yaml` で付録Aと照合する(cicd.md 12章)。`terraform test` も、このファイルの値で実行される。
- Bedrock の予算:`aws_budgets_budget` の `filter_expression` は、次元・タグ・コストカテゴリだけを持ち、プロダクト属性を持たない(プロバイダー 6.74.0 のスキーマで確認。2026-12-10)。基本設計書 0.3 の U-03 の「対応していない場合」に当たるため、基本設計書 4.2.1 の1のとおり AWS CLI で作り、手順を `org/README.md` に書く。CLI の入力の形(`FilterExpression` の `ProductAttributes`、`Key` に `provider`、`MatchOptions` に `EQUALS`)は、AWS CLI v2.43.1 に同梱された Budgets のサービスモデルの記述で確かめた(2026-12-10)。この予算は Terraform の外で作るため、タグ `ManagedBy` は `manual` とする。
  - 運用者が `org/README.md` 4章の手順で、この予算を作った(2026-12-15。運用者の報告による)。AWS は、`FilterExpression` の `And` の中に `ProductAttributes`(`provider` が `Anthropic`)と、`Not` の `Dimensions`(`RECORD_TYPE` の `Credit`・`Refund`)を並べた形を受け付けた。describe の結果と、管理アカウントの予算の画面(含有フィルターに Model provider の Anthropic、除外フィルターに請求タイプの `Credit`・`Refund`、アラートに80%・100%)が、4章の4の期待する値と一致した。
  - AWS CLI 2.35.6 では、`ProductAttributes` が CLI の手元の検査(ParamValidation)で拒否された。2.44.0 に上げると通った(運用者の報告による)。そのため、`org/README.md` 4章に CLI の版の注記を置いた。
  - 割合のしきい値の通知は、`describe-notifications-for-budget` の返事に `ThresholdType` が含まれなかった(Terraform で作った月額予算(全体)も同じ。運用者の報告による)。割合であることは、`describe-subscribers-for-notification` に `ThresholdType=PERCENTAGE` を指定して見つかることと、予算の画面のアラートの表示で確かめる(`org/README.md` 4章の4)。
- 最終確認の月の切り替え:運用者が `org.local.tfvars` で `budget_monthly_total_final_check_enabled = true` にして apply し、月末までに戻す(要件定義書4.2の6-3)。

### 4.2 予算の通知用のトピック
- `project-01-shared-sns-budget-alerts`(東京リージョン)。メールの購読は、変数 `budget_alert_email`(`sensitive`)から Terraform で作る(基本設計書 5.10.3)。購読の承認は運用者がメールで行う。
- トピックのポリシーは、`budgets.amazonaws.com` の `sns:Publish` を、`aws:SourceAccount` が管理アカウントで、`aws:SourceArn` がその管理アカウントの予算(`arn:aws:budgets::<管理アカウントID>:*`)の場合だけ許す。管理アカウントの ID は変数から作り、provider の `allowed_account_ids` で、実際の接続先と一致することを保証する。
- あわせて、Principal を `*` とする拒否の文で、`aws:SecureTransport` が `false`(TLS を使わない要求)の次の8つの操作を拒否する:`sns:Publish`・`sns:Subscribe`・`sns:GetTopicAttributes`・`sns:SetTopicAttributes`・`sns:AddPermission`・`sns:RemovePermission`・`sns:DeleteTopic`・`sns:ListSubscriptionsByTopic`。この8つを書いたトピックのポリシーは、運用者の2回目の apply(2026-12-11。#26 の後)で受け付けられた(運用者の報告による)。
  - `sns:*` は使わない。運用者の最初の apply(2026-12-11)で、`sns:*` を書いたトピックのポリシーの作成が `InvalidParameter`(Policy statement action out of service scope)で失敗した。原因は、`sns:*` に `CreateTopic`・`ListTopics` 等のトピックに対しない操作が含まれるためと考えられる。
  - AWS の文書(Amazon SNS API permissions: Actions and resources reference。運用者が確認、2026-12-11)では、トピックのポリシーに書ける操作は11個である。そのうち、AWS がトピックを作るときに付ける既定のポリシーにある8つを選んだ。この8つは、このトピックで使う操作(Budgets の発行、メールの購読、Terraform によるトピックの属性の読み書きと削除)を含む。
  - 残る `sns:GetDataProtectionPolicy`・`sns:PutDataProtectionPolicy`・`sns:ListTagsForResource` は入れない。文書には載っているが、apply で受け付けられるかは確かめておらず、apply をもう一度失敗させないためである。この3つは TLS 以外でも拒否されない。影響は小さい。要求は SigV4 で署名され、このポリシーはほかのアカウントに許可を与えておらず、データ保護ポリシーとタグに秘密は入らないためである。
- このトピックはメンバーアカウントの Role から届かないため、`deny-data-read` の対象外である(基本設計書 5.4.2)。

## 5. Budget Action(NFR-COST-002、基本設計書 4.1.3)

| 項目 | 設定 |
|---|---|
| 予算 | `project-01-shared-budget-monthly-bedrock`(データソースで名前から読む) |
| 種類 | `APPLY_SCP_POLICY` |
| 承認 | `AUTOMATIC` |
| しきい値 | 実績(`ACTUAL`)の `budget_action_threshold_percent`(100%。`PERCENTAGE`) |
| 付ける SCP と対象 | `project-01-shared-scp-deny-bedrock` を、メンバーアカウントだけに |
| 通知 | 予算の通知用のトピック |
| 実行ロール | `project-01-shared-role-budget-action` |

- Bedrock の予算は CLI で後から作るため、予算がないときにデータソースで plan が失敗しないよう、Budget Action とデータソースは変数 `create_bedrock_budget_action`(既定 `false`)が `true` のときだけ作る(運用者の決定)。
- データソースの事後条件で、CLI で作った予算が、月額のコストの予算で、金額が `budget_monthly_bedrock_usd`、アラートが `budget_monthly_bedrock_actual_thresholds` の実績のしきい値だけで、通知先が予算の通知用のトピックであることを確かめる。違えば plan が止まり、Budget Action は作られない。絞り込みの条件(プロダクト属性と、`RECORD_TYPE` の `Credit`・`Refund` の除外)はデータソースで読めないため、運用者が管理アカウントで確かめる(AC-FR-INFRA-001-01、D8)。
- 実行ロール:信頼するのは `budgets.amazonaws.com` だけで、条件 `aws:SourceAccount` を管理アカウントに、`aws:SourceArn` を `arn:aws:budgets::<管理アカウントID>:budget/project-01-shared-budget-monthly-bedrock/action/*`(Bedrock の予算の Budget Action。値は変数から組み立てる)にする。Budgets がこれらの値を渡すかは未確認である(9章)。権限は `organizations:AttachPolicy`・`organizations:DetachPolicy` だけで、対象を deny-bedrock の SCP の ARN とメンバーアカウントの ARN(`arn:aws:organizations::<管理アカウントID>:account/<組織ID>/<メンバーアカウントID>`)に限る。実行ロールはデータソースに依存しないため、Budget Action の有無にかかわらず作る。

## 6. 組織の証跡(FR-INFRA-001)
- `project-01-shared-trail-org`:組織の証跡(`is_organization_trail`)、すべてのリージョン(`is_multi_region_trail`)、グローバルなサービスのイベントを含め、ログファイルの検証を有効にする。記録するのは管理イベントだけ(既定のイベントセレクター)とする。
- すべてのリージョンにした理由:SCP は us-east-1 の操作を拒否しないため、東京だけの証跡では us-east-1 の操作が記録されない。管理イベントの最初の1コピーは無料である(基本設計書 4.3.1)。
- メンバーアカウントでは、管理イベントを記録する証跡を別に作らない。組織の証跡が1コピー目になり、2コピー目からは課金されるためである。
- 保存用バケットは `bootstrap/` がメンバーアカウントに作り、名前を変数 `organization_trail_bucket_name` で受け取る。変数 `create_organization_trail`(既定 `false`)で作るかを切り替え、手順6の最初の apply では作らず、`bootstrap/` の apply の後の再 apply で作る(運用者の決定)。`true` で名前が空なら、変数の検査で止める。
- 前提:CloudTrail の信頼されたアクセスを、運用者が手で有効にする(`org/README.md` 2.3)。`bootstrap/` の保存用バケットのポリシーで、この証跡からの書き込みを許す(`bootstrap/` を置く PR で書く。証跡の ARN は出力 `organization_trail_arn`)。

## 7. 変数

| 変数 | 既定 | 置き場所 | 内容 |
|---|---|---|---|
| `management_account_id`・`member_account_id` | なし(`sensitive`) | `org.local.tfvars` | 12桁の数字。2つが同じなら変数の検査で止める。plan の表示やエラーに値を出さないよう `sensitive` にする(運用者の決定。2026-12-11) |
| `operator_permission_set_name` | なし | `org.local.tfvars` | (iv) の例外。英数字と `+=,.@-` の1〜32文字(`*` と `_` は使えない。`_` を認めると、`<名前>_` で始まる別の許可セットに例外が広がるため) |
| `scp_other_attachments_on_member` | `2` | 既定のまま | メンバーアカウントに直接付く、ガードレール以外の SCP の数(数の上限の事前条件に使う) |
| `budget_alert_email` | なし(`sensitive`) | `org.local.tfvars` | 予算の通知のメールアドレス |
| `scp_restrict_models` | `false` | `org.local.tfvars` | 第3の文の有無(手順8b) |
| `scp_allowed_inference_profile_ids`・`scp_allowed_foundation_model_ids` | `[]` | `org.local.tfvars` | 第3の文で許可する ID(ADR-0036 に記録した値) |
| `bootstrap_bucket_names`・`operator_prefix_list_id` | `[]`・`""` | `org.local.tfvars` | (iv) のバケット(空か、`project-01-shared-s3-` で始まる重ならない4つ)とプレフィックスリスト(`pl-` で始まる ID) |
| `create_organization_trail`・`organization_trail_bucket_name` | `false`・`""` | `org.local.tfvars` | 組織の証跡 |
| `create_bedrock_budget_action` | `false` | `org.local.tfvars` | Budget Action |
| `budget_monthly_total_final_check_enabled` | `false` | `org.local.tfvars` | 最終確認の月の切り替え |
| `budget_monthly_total_excluded_services` | `["Amazon Registrar"]` | 既定のまま | ADR-0050 |
| 予算の金額としきい値(9つ) | なし | `org/terraform.tfvars` | 付録Aの値。`config/operator-values.yaml` で照合する。金額は0より大きく、しきい値の一覧は空でなく各値が0より大きいこと(変数の検査)。`org.local.tfvars` に書かない(付録Aの値を上書きし、照合で見つけられないため) |

## 8. テスト
`org/tests/*.tftest.hcl` は `mock_provider "aws"`(`tests/mocks/aws.tfmock.hcl`)で動き、AWS に接続しない(cicd.md 11.1)。`run` の名前にテストケースID を含める(基本設計書 8.1.2)。
- 架空のアカウントID・組織ID・バケット名は、gitleaks のルール(`.gitleaks.toml`)に当たらない形にする。12桁のアカウントIDはテストの変数で `format("%012d", 1)` のように関数で作り、モックの ARN のアカウントの欄には provider の ARN の検査が認める語 `aws` を置く。
- 予算の金額としきい値は、テストでも `org/terraform.tfvars` の値が使われるため、付録Aの値でテストされる。

| テストケースID | run の名前 | 確かめること |
|---|---|---|
| TC-NFR-SEC-011-01 | `tc_nfr_sec_011_01_scp_region_limit` | 既定で (i) が第1・第2の文だけで、リージョンと `unspecified` の条件、`NotAction` が設計のとおり |
| TC-NFR-SEC-011-02 | `tc_nfr_sec_011_02_scp_restrict_models_enabled` | `scp_restrict_models = true` で第3の文が加わり、`NotResource` が変数の ID の ARN になる |
| TC-NFR-SEC-011-03 | `tc_nfr_sec_011_03_scp_restrict_models_requires_ids` | `true` で ID が空なら変数の検査で止まる |
| TC-NFR-SEC-011-04 | `tc_nfr_sec_011_04_scp_protect_trail` | (ii) の4つの操作 |
| TC-NFR-SEC-011-05 | `tc_nfr_sec_011_05_scp_deny_leave_org` | (iii) |
| TC-NFR-SEC-011-06 | `tc_nfr_sec_011_06_scp_protect_bootstrap` | (iv) の5つの文の対象(通知用のトピックの購読を含む)、運用者の許可セットの例外、テーブルとトピックの拒否する操作、通知の発行と項目の書き込みを拒否しないこと |
| TC-NFR-SEC-011-07 | `tc_nfr_sec_011_07_scp_protect_bootstrap_buckets_and_prefix_list` | 変数を渡すとバケット(設定の操作を含む)とプレフィックスリストの文が加わり、2つの文も運用者の許可セットのロールだけを例外にする(`ArnNotLike` の `aws:PrincipalArn`) |
| TC-NFR-SEC-011-08 | `tc_nfr_sec_011_08_scp_count_size_and_target` | 最大の形(証跡のログの削除の拒否を含む (iv) の8つの文)で、付け先がメンバーアカウントの4つ、数が10以内、文字数が10,240以内 |
| TC-NFR-SEC-011-09 | `tc_nfr_sec_011_09_scp_permission_set_name_validation` | 許可セット名に `*` を入れると止まる |
| TC-NFR-SEC-011-10 | `tc_nfr_sec_011_10_scp_permission_set_name_rejects_underscore` | 許可セット名に `_` を入れると止まる |
| TC-NFR-SEC-011-11 | `tc_nfr_sec_011_11_scp_restrict_models_requires_foundation_ids` | `true` で基盤モデルの ID だけが空でも止まる |
| TC-NFR-SEC-011-12 | `tc_nfr_sec_011_12_scp_restrict_models_requires_profile_ids` | `true` で推論プロファイルの ID だけが空でも止まる |
| TC-NFR-SEC-011-13 | `tc_nfr_sec_011_13_scp_model_ids_reject_wildcard` | ID に `*` を入れると止まる |
| TC-NFR-SEC-011-14 | `tc_nfr_sec_011_14_scp_bucket_names_prefix` | バケット名の接頭辞が違うと止まる |
| TC-NFR-SEC-011-15 | `tc_nfr_sec_011_15_scp_bucket_names_count` | バケット名が4つでないと止まる |
| TC-NFR-SEC-011-16 | `tc_nfr_sec_011_16_scp_prefix_list_id_format` | プレフィックスリストの ID の形が違うと止まる |
| TC-NFR-SEC-011-17 | `tc_nfr_sec_011_17_scp_count_limit_precondition` | 直接付く数が10を超えると、事前条件で止まる |
| TC-NFR-SEC-011-18 | `tc_nfr_sec_011_18_scp_size_limit_precondition` | SCP が10,240文字を超えると、事前条件で止まる |
| TC-NFR-SEC-011-19 | `tc_nfr_sec_011_19_scp_deny_trail_log_deletion` | 証跡の保存用バケットの名前を渡すと、(iv) に `DenyTrailLogDeletion` が加わり、`Resource` がそのバケットのオブジェクト全体、`Action` が `s3:DeleteObject`・`s3:DeleteObjectVersion` で、`Condition` がない |
| TC-NFR-SEC-011-20 | `tc_nfr_sec_011_20_scp_no_trail_log_statement_without_bucket` | 証跡の保存用バケットの名前が空なら、`DenyTrailLogDeletion` を作らない |
| TC-NFR-COST-001-01 | `tc_nfr_cost_001_01_monthly_total_budget` | 35 USD、4つのアラート、通知先、メンバーアカウントと Amazon Registrar の除外(`and` の3つ目) |
| TC-NFR-COST-001-02 | `tc_nfr_cost_001_02_monthly_total_final_check_month` | 切り替えで55 USD |
| TC-NFR-COST-001-03 | `tc_nfr_cost_001_03_monthly_total_without_exclusion` | 除外するサービスが空でも、メンバーアカウントで絞り、`RECORD_TYPE` を除き、`SERVICE` の除外がない |
| TC-NFR-COST-001-04 | `tc_nfr_cost_001_04_daily_total_budget` | 4 USD/日、実績100%、メンバーアカウントと `RECORD_TYPE` の除外 |
| TC-NFR-COST-001-05 | `tc_nfr_cost_001_05_budget_alert_topic` | トピックの名前、メールの購読、トピックのポリシー(`aws:SourceAccount`・`aws:SourceArn`・`Resource`・TLS 以外の拒否と、その拒否の文の操作が4.2の8つと一致し `sns:*` を含まないこと・文が許可と拒否の2つだけであること) |
| TC-NFR-COST-001-06 | `tc_nfr_cost_001_06_budget_amounts_positive` | 予算の金額と Budget Action のしきい値が0以下なら止まる |
| TC-NFR-COST-001-07 | `tc_nfr_cost_001_07_budget_thresholds_not_empty` | しきい値の一覧が空なら止まる |
| TC-NFR-COST-001-08 | `tc_nfr_cost_001_08_budget_thresholds_positive` | しきい値に0以下の値があれば止まる |
| TC-NFR-COST-001-09 | `tc_nfr_cost_001_09_budgets_exclude_credits_and_refunds` | 月額予算(全体)と日額予算(全体)が、`RECORD_TYPE` の `Credit`・`Refund` を `not` で除き、絞り込みを `and` だけでつなぎ、集計の方法が `UnblendedCost` |
| TC-NFR-COST-002-01 | `tc_nfr_cost_002_01_deny_bedrock_scp` | deny-bedrock の操作(`bedrock:InvokeModel*`・`bedrock:ApplyGuardrail`)と、Terraform で付けないこと |
| TC-NFR-COST-002-02 | `tc_nfr_cost_002_02_budget_action_role_scope` | 実行ロールの信頼(`aws:SourceAccount`・`aws:SourceArn`)と、権限が SCP の付け外しで対象が2つだけ |
| TC-NFR-COST-002-03 | `tc_nfr_cost_002_03_budget_action_disabled_by_default` | 既定で Budget Action とデータソースを作らない |
| TC-NFR-COST-002-04 | `tc_nfr_cost_002_04_budget_action_enabled` | 種類・承認・しきい値・SCP・対象・実行ロール・通知 |
| TC-NFR-COST-002-05 | `tc_nfr_cost_002_05_bedrock_budget_amount_mismatch` | CLI の予算の金額が違えば止まる |
| TC-NFR-COST-002-06 | `tc_nfr_cost_002_06_bedrock_budget_topic_mismatch` | CLI の予算の通知先が予算の通知用のトピックでなければ止まる(04 の apply でできたトピックを使う) |
| TC-NFR-COST-002-07 | `tc_nfr_cost_002_07_bedrock_budget_threshold_mismatch` | CLI の予算のしきい値が違えば止まる |
| TC-FR-INFRA-001-01 | `tc_fr_infra_001_01_trail_disabled_by_default` | 既定で証跡を作らない |
| TC-FR-INFRA-001-02 | `tc_fr_infra_001_02_trail_enabled` | 組織の証跡・すべてのリージョン・検証・バケット名 |
| TC-FR-INFRA-001-03 | `tc_fr_infra_001_03_trail_requires_bucket` | バケット名なしで止まる |
| TC-FR-INFRA-001-04 | `tc_fr_infra_001_04_management_account_id_digits` | 管理アカウントの ID が12桁でなければ止まる |
| TC-FR-INFRA-001-05 | `tc_fr_infra_001_05_member_account_id_digits` | メンバーアカウントの ID が12桁でなければ止まる |
| TC-FR-INFRA-001-06 | `tc_fr_infra_001_06_member_differs_from_management` | 管理とメンバーのアカウントの ID が同じなら止まる |
| TC-NFR-OPS-003-01 | `tc_nfr_ops_003_01_default_tags` | `default_tags` の必須タグ4つ |

- `tests/budget_action.tftest.hcl` の run は state を引き継ぐ。02・04 の apply で予算の通知用のトピックが state にでき、06 はそれを使うため 04 より後に置く。この依存はファイルの先頭のコメントにも書き、番号と並びをそろえる。

- 限界:モックのプロバイダーでは、`default_tags` が各リソースの `tags_all` に入ることや、AWS の API が設定を受け付けるか(SCP の `NotResource`、Budgets の `filter_expression` 等)は確かめられない。予算の `RECORD_TYPE` の除外が受け付けられ、クレジットと返金が実績から除かれるかも確かめられない。これらは運用者の PC の plan と apply、否定テスト(0-11・0-12)、運用者の管理アカウントでの確認(D8。3つの予算の画面で、除外に `Credit` と `Refund` が出ていること)で確かめる。
- Checkov の対象外(`checkov:skip`):

| ルールID | リソース | 理由 |
|---|---|---|
| CKV_AWS_26 | `aws_sns_topic.budget_alerts` | Budgets から KMS で暗号化したトピックに送るには、Budgets に使わせるカスタマー管理キー(月額の費用)が要る。通知の中身は予算の名前と金額だけ |
| CKV_AWS_35 | `aws_cloudtrail.organization` | カスタマー管理キーは月額の費用がかかる。保存用バケットは `bootstrap/` で暗号化・パブリックアクセスブロック・TLS 以外の拒否を設定する |
| CKV_AWS_252 | `aws_cloudtrail.organization` | 証跡の SNS 通知は設計にない |
| CKV2_AWS_10 | `aws_cloudtrail.organization` | CloudWatch Logs への送信は設計にない。CloudWatch Logs は取り込みが従量課金のため。証跡は S3 に365日保存する(基本設計書 3.2.1) |

## 9. 未確認の事項
次は一次情報で確かめていない。フェーズ0の運用者の apply・否定テスト・確認で確かめ、違えば本書と `org/` を直す。確かめた事項は表から外し、確かめた事実を該当の節に書く。例えば、TLS 以外を拒否する文の8つの操作を書いたトピックのポリシーを AWS が受け付けることは 4.2 に、CLI の `FilterExpression` で Bedrock の予算を作れたことは 4.1 に書いた。

| 事項 | 確かめる時 |
|---|---|
| 予算の通知を、東京リージョンの SNS トピックに送れるか。Budgets の発行に、トピックのポリシーの条件 `aws:SourceAccount`・`aws:SourceArn` が渡されるか(渡されないと通知が届かない)。TLS 以外を拒否する文(4.2)が Budgets の発行を妨げないか | 最初の apply(通知の作成)と、最初のアラート |
| 4.2 で外した、文書には載っているが apply で受け付けられるかは未確認の3つの操作(`sns:GetDataProtectionPolicy`・`sns:PutDataProtectionPolicy`・`sns:ListTagsForResource`)を、トピックのポリシーに書けるか | 未定(運用者が、拒否の文に加えて apply で試すと決めた時) |
| Budgets の実行ロールの引き受けで、条件 `aws:SourceAccount` と `aws:SourceArn`(`arn:aws:budgets::<管理アカウントID>:budget/project-01-shared-budget-monthly-bedrock/action/*` の形)が渡されるか(渡されないと、Budget Action が SCP を付けられない)。SCP の付け外しに、`AttachPolicy`・`DetachPolicy` のほかの操作が要らないか | Budget Action の作成(`org/README.md` 5.2 の再 apply)と、フェーズ4の確認(要件定義書4.2の4-5) |
| CLI の `FilterExpression` の `ProductAttributes` で作った予算に、Budget Action を設定できるか(基本設計書 4.2.1 の2) | `org/README.md` 5.2 |
| 返事に `ThresholdType` がない通知を、データソース `aws_budgets_budget` が `threshold_type` を `PERCENTAGE` と読むか(読まないと、予算が正しくても Budget Action の事後条件のアラートの一致で plan が失敗する) | `org/README.md` 5.2 の再 apply の plan |
| 月額予算(全体)の除外に使うサービス名 `Amazon Registrar` が、Budgets の `SERVICE` の値として正しいか(ADR-0050 は Cost Explorer での確認)。`filter_expression` の `and` の中の `not` と `SERVICE` の次元を、Budgets の API が受け付けるか | 最初の apply(予算の作成)と、最初の請求の月(登録・更新料が実績に入っていないかを、運用者が確かめる。AC-NFR-COST-001-02) |
| 運用者の許可セットのロールの ARN が、基本設計書 5.5.3 のパターン(`sso.amazonaws.com/` の後にリージョン等の階層が1つある形)に一致するか | 最初の apply の前(`org/README.md` 2.3 の4) |
| SCP で `NotResource` を使えるか(第3の文) | 手順8b の apply と否定テスト 0-11 |
| `sns:Unsubscribe`・`sns:SetSubscriptionAttributes` を、購読の ARN の `Resource` で拒否できるか(サービス認可リファレンスの写しにリソースの種類がない) | 否定テスト 0-11(IAM のポリシーシミュレーター) |
| Terraform で作る2つの予算で、`filter_expression` の `and` の中の `not` と `RECORD_TYPE` の次元(`Credit`・`Refund`)を Budgets の API が受け付け、予算の画面の除外に `Credit` と `Refund` が出るか。クレジットと返金が実績から除かれるか | 最初の apply(予算の作成。運用者が予算の画面で確かめる。`org/README.md` 3章の6)と、クレジットか返金が出た最初の月 |
| 証跡のログの削除の拒否(`DenyTrailLogDeletion`)で、メンバーアカウントから(運用者の許可セットを含めて)証跡の保存用バケットのオブジェクトを消せないか。CloudTrail の書き込みとライフサイクルによる削除が止まらないか | 否定テスト 0-11(消せないこと)、組織の証跡を作る再 apply の後のログの到着(`org/README.md` 5.2 の4)、作成から365日の後のライフサイクルの削除 |

## 10. 運用者の判断の結果
点検で挙がり、運用者の判断に回したものと、その結果(2026-12-11)。

| 事項 | 結果 | 実装 |
|---|---|---|
| (iv) の例外のパターン | 今のまま(基本設計書 5.5.3 の1つの形)で承認。運用者が、運用者の許可セットのロールのパスにリージョンの段があることと、許可セット名に `_` がないことを確かめた | 変更なし。手順は `org/README.md` 2.3 の4 |
| deny-bedrock の操作 | `bedrock:InvokeModel*` と `bedrock:ApplyGuardrail` にする | 3.5 |
| `prevent_destroy` | ガードレールの SCP 4つ、その付け先、Terraform で作る予算2つに付ける。deny-bedrock には付けない | 2.1 |
| アカウントID の変数の `sensitive` | 付ける | 7章 |
| lock ファイルの darwin_arm64 のハッシュ | 承認 | 2章 |
| CLI で作る Bedrock の予算のタグ `ManagedBy=manual`(基本設計書 5.10.3 の表にない) | 承認 | 4.1 |
| Dependabot の terraform のメジャーバージョン | 承認(ADR-0046 の直しは別に行う) | — |
| ADR-0050(ドメインの登録料の除外) | 採用 | 4.1 |
| 証跡の保存用バケットのログ(オブジェクト)の削除を、SCP (iv) で拒否するか | 拒否する。証跡の保存用バケットは専用のバケットのため、オブジェクト全体を対象にし、運用者の許可セットも例外にしない(案A) | (iv) に `DenyTrailLogDeletion`(`s3:DeleteObject`・`s3:DeleteObjectVersion`)を加えた。バケット名が空の間は文を作らない(3.4)。基本設計書 5.5.3 (iv)・5.4.4 との違いは、Issue #10 の No.21 に記録した |
| 予算の費用の種類(クレジットと返金を含めない) | 運用者は、3つの予算すべてで含めないと決めた(理由:クレジットで費用が相殺されて実績が小さく出ると、通知と Budget Action が届かないため) | `filter_expression` の `not` で、`RECORD_TYPE` の `Credit`・`Refund` を除いた(Bedrock の予算は CLI の `FilterExpression` の `And`)。`cost_types` は使わない。プロバイダー 6.74.0 では `metrics` と同時に指定できず、API リファレンスも `FilterExpression` と `Metrics` の組を推奨するため(4.1)。基本設計書 4.1.2 との違いは、Issue #10 の No.22 に記録した |

## 変更履歴

| フェーズ | 日付 | 変更内容 | 対応 PR |
|---|---|---|---|
| 0 | 2026-12-10 | 初版。`org/`(SCP の分け方と付け先、予算と通知、Budget Action と実行ロール、組織の証跡、変数、テスト)を書いた。点検の指摘を受けて、正本との違い(1.1)、(iv) の操作の追加と範囲の理由(3.4)、変数の検査、トピックの TLS 以外の拒否、実行ロールの `aws:SourceArn`、未確認の事項(9章)と運用者の判断待ち(10章)を加えた | #21 |
| 0 | 2026-12-11 | 運用者の判断(2026-12-11)を反映した。deny-bedrock を `bedrock:InvokeModel*` にした(3.5。基本設計書 4.1.3 との違い)。`prevent_destroy` を加えた(2.1)。アカウントID の変数を `sensitive` にした(7章)。購読の解除の限界を書いた(3.4)。10章を判断の結果に置き換えた | #21 |
| 0 | 2026-12-11 | 運用者の決定(2026-12-11)を反映した。3つの予算で、`RECORD_TYPE` の `Credit`・`Refund` を `filter_expression` の `not` で除いた(4.1。`cost_types` は使わない)。(iv) に、証跡のログの削除を例外なしで拒否する `DenyTrailLogDeletion` を加えた(3.4)。テスト(8章)、未確認の事項(9章)、運用者の判断の結果(10章)を直した。文書のレビューを受けて、正本との違いの記録先(3.4・4.1・10章)、`prevent_destroy` のない対象の扱いの参照先(2.1)、`DenyTrailLogDeletion` が加わる時点(3.4)を直した | #21 |
| 0 | 2026-12-11 | プロバイダーの今の版を本書に書かず、`org/versions.tf` を正とする書き方にした(2章。Dependabot の #22 で版が上がったため)。その版で確かめた事実の記録(4.1・10章の 6.74.0 等)は、番号を残し、今使っている版では確かめ直していないことを書いた | #25 |
| 0 | 2026-12-11 | 予算の通知用のトピックのポリシーで、TLS 以外を拒否する文の操作を `sns:*` から、トピックのポリシーに書ける8つの操作に直した(4.2。`sns:*` ではトピックのポリシーの作成が失敗したため)。テスト(8章)の TC-NFR-COST-001-05 に、拒否の文の操作の確認を加えた。未確認の事項(9章)に、8つの操作のポリシーを AWS が受け付けるか、外した3つの操作を書けるか、TLS 以外の拒否が Budgets の発行を妨げないかを加えた | #26 |
| 0 | 2026-12-15 | 予算の通知用のトピックのポリシーで、TLS 以外を拒否する文の8つの操作を書いたポリシーが運用者の2回目の apply(2026-12-11)で受け付けられたことを 4.2 に書き、未確認の事項(9章)から外した。外した3つの操作の行は未確認のまま残した | #30 |
| 0 | 2026-12-15 | 運用者が CLI で Bedrock の予算を作れたこと(`FilterExpression` の `And` の中の `ProductAttributes` と `Not` の `Dimensions`(`RECORD_TYPE`)、予算の画面の除外)、CLI の版(2.35.6 で拒否、2.44.0 で通った)、割合の通知の describe の返事に `ThresholdType` が含まれないことを 4.1 に書いた(運用者の報告による)。未確認の事項(9章)から予算の作成の2つを外して Budget Action の設定の行を残し、返事に `ThresholdType` がない通知をデータソース `aws_budgets_budget` が `PERCENTAGE` と読むかを加えた | #31 |
