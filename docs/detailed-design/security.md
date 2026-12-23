# 詳細設計書:セキュリティ(aws-infra-01)

- 対象:管理アカウントの構成 `org/`(SCP、予算と通知、Budget Action とその実行ロール、組織の証跡。1〜10章)と、メンバーアカウントの残す層 `bootstrap/` のうち、S3 バケット4つ、アカウントの初期設定、IAM Access Analyzer、プレフィックスリスト、SSM の公開値(11章)。`bootstrap/` の IAM(OIDC の Role、Claude 確認用 Role、`deny-data-read`、boundary)・SNS・環境ロックのテーブル・環境状態フラグ・シークレットの入れ物・Route 53・ACM は、それぞれを置く PR で書き足す。
- 入力:基本設計書 v1.2 の 1.1.2(リージョン)、1.1.3〜1.1.5(アカウントと層、ディレクトリ構成)、1.3.1・1.3.2(受け渡しの経路と SSM の公開値)、2.7.3(データ退避用バケットの世代の管理)、3.2.1(保持期間)、4.1.2(予算)、4.1.3(Budget Actions)、4.2(Bedrock の予算の絞り込み)、5.4.2(予算の通知用のトピック、state 用・planファイル用のバケットの SSE-S3)、5.4.4(`bootstrap/` の保護の一覧)、5.5.1(手順と state の移行)、5.5.2(`bootstrap/` で作るもの)、5.5.3(SCP の内容)、5.10(命名とタグ)、7.4(安全ルール)。ADR-0036(SCP の内容)、ADR-0046(Dependabot の対象と、メジャーバージョンの扱い)、ADR-0050(ドメインの登録料の除外)。要件定義書 NFR-SEC-016(2)・(4)(自宅IP を plan・state に持たせないこと、プレフィックスリストの最大エントリ数。11.5 で参照する)。Issue #10(要件定義書・基本設計書 v1.3 の改版の候補)。運用者の決定(2026-12-08〜15)
- 実現する要件:FR-INFRA-001、FR-INFRA-002、FR-OPS-002(planファイル用バケットの `plans/` の7日のライフサイクル)、NFR-DATA-004(データ退避用バケットの過去のバージョンのライフサイクル)、NFR-SEC-011、NFR-SEC-012、NFR-COST-001、NFR-COST-002、NFR-OPS-003、NFR-SEC-013、CON-007、CON-021、CON-022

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
- 前提:CloudTrail の信頼されたアクセスを、運用者が手で有効にする(`org/README.md` 2.3)。`bootstrap/` の保存用バケットのポリシーで、この証跡からの書き込みを許し、それ以外からの書き込みを拒否する(11.2)。証跡は `bootstrap/` の apply の後に作るため、`bootstrap/` は証跡の ARN を `org/` の出力 `organization_trail_arn` から受け取らず、管理アカウントの ID と固定の名前・リージョンから組み立てる。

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

## 11. `bootstrap/`(メンバーアカウントの残す層)
`bootstrap/` は、メンバーアカウントの残す層を管理する(要件定義書 FR-INFRA-002、NFR-SEC-012(1)、基本設計書 5.5.1・5.5.2)。この章は、最初の PR で置いた範囲(S3 バケット4つ、アカウントの初期設定、IAM Access Analyzer、プレフィックスリスト、SSM の公開値3つ)を書く。IAM・SNS・環境ロックのテーブル・環境状態フラグ・シークレットの入れ物・Route 53・ACM は、後の PR で加え、この章に書き足す。

### 11.1 方針と構成
- 運用者が PC から plan・apply し、CI は `terraform-check` の検査だけを行う(`org/` と同じ。OPEN-013 の暫定方針)。手順は `bootstrap/README.md` に書く。
- アカウント固有の値(メンバーアカウント・管理アカウントの ID、組織ID、バケット名のランダムな8文字)は、コミットしない `bootstrap.local.tfvars` で渡す。雛形は `bootstrap/example.local.tfvars.example`(値はすべて `<...>`)。要件定義書付録Aの値(planファイルの保存期間)はコミットする `bootstrap/terraform.tfvars` に置く(CON-021)。
- ランダムな8文字は変数で受け取り、`random` プロバイダーは使わない(運用者の決定)。

| ファイル | 内容 |
|---|---|
| `versions.tf` | `required_version = ">= 1.11"`、AWS プロバイダーの版の固定(`org/versions.tf` と同じ版)、backend `s3`(キー `bootstrap/aws-infra-01/terraform.tfstate`、`use_lockfile = true`、`encrypt = true`。バケット名とプロファイルは `backend.hcl`) |
| `providers.tf` | リージョン `ap-northeast-1`、`allowed_account_ids`(メンバーアカウントの ID)、`default_tags`(必須タグ4つ) |
| `main.tf` | 名前の接頭辞、必須タグ、用途ごとのバケット名 |
| `s3.tf` | バケット4つとその設定、バケットポリシー、ライフサイクル(11.2・11.3) |
| `account.tf` | アカウント単位の S3 のパブリックアクセスブロック、EBS の既定の暗号化、IAM Access Analyzer(11.4) |
| `prefix_list.tf` | プレフィックスリスト(11.5) |
| `ssm.tf` | SSM の公開値(11.6) |
| `outputs.tf` | バケットの名前、証跡の保存用バケットの名前、プレフィックスリストの ID(11.6) |
| `variables.tf`・`terraform.tfvars` | 11.7 |
| `tests/*.tftest.hcl`、`tests/mocks/aws.tfmock.hcl` | 11.8 |
| `.terraform.lock.hcl` | `org/` と同じ版・同じ4つのプラットフォーム(linux_amd64・linux_arm64・darwin_arm64・windows_amd64)の `h1:` ハッシュ(2章) |

- state(CON-022):`org/` と同じく、最初の apply は state をローカルに置き(コミットしない `backend_override.tf`)、state 用バケットができたら `terraform init -migrate-state -backend-config=backend.hcl` で移す(基本設計書 5.5.1)。コミットするコードは最初から最終の形にする。
- backend と provider は、どちらもメンバーアカウントの運用者のプロファイルで動かす。provider の `allowed_account_ids` で、管理アカウント等のプロファイルでの plan・apply を止める。

**破棄の防止(`prevent_destroy`)**
- 【決定】SSM の公開値と IAM Access Analyzer を除く、すべてのリソースに `lifecycle { prevent_destroy = true }` を付ける。対象は、4つのバケットと、その設定(バージョニング・暗号化・パブリックアクセスブロック・所有者の強制・バケットポリシー)・ライフサイクル(4つ)、アカウント単位の S3 のパブリックアクセスブロック、EBS の既定の暗号化、プレフィックスリストである。
- 理由:`org/` の考え方(2.1。誤った destroy や置き換えで、守りや通知が気付かれないまま止まるものに付ける)にそろえた。`bootstrap/` は残す層であり、各リソースの破棄は次のどちらかになる。
  - データを失う:バケット(state・証跡のログ・退避のデータ)。バケット名の接尾辞を変えると置き換えになり、SCP (iv) と組織の証跡が古い名前を指したままになる。
  - 守りが外れる:バケットの設定の破棄で、バージョニングの停止、パブリックアクセスブロック・TLS 以外の拒否・所有者の強制の解除、組織の証跡の書き込みの許可の削除が起きる。ライフサイクルの破棄で、plan のファイル(sensitive の値を平文で含む)が7日を過ぎても残る。アカウント単位の設定の破棄で、守りが止まる。プレフィックスリストの置き換えで ID が変わり、SCP (iv) と SSM の公開値が古い ID を指す。
- SSM の公開値には付けない。値は名前と ID だけで、作り直しても同じ値になり、なくなれば読む側(app の CI 等)が失敗して気付けるためである。破棄や置き換えが plan に出たときは、PR の説明になければ apply しない(`bootstrap/README.md` 9章)。
- 【決定】IAM Access Analyzer には、名前が仮(11.4)の間は付けない(運用者の決定。2026-12-15)。消されても同じ設定で作り直せること、決まった名前への置き換えのときに守りを外す PR が要らないことによる。破棄や置き換えが plan に出たときは、SSM の公開値と同じく、PR の説明になければ apply しない(`bootstrap/README.md` 9章)。Terraform の外での削除は、`prevent_destroy` があっても止まらない(11.10 の残るリスク)。
- 外すとき(名前の変更、片付け)は、`org/` と同じく、先に `prevent_destroy = true` の行を消す PR を出す(`bootstrap/README.md` 9章)。
- `terraform test` の後片付けの破棄は、`prevent_destroy` があっても止まらない(2.1 の確認と同じ)。

### 11.2 S3 バケット(FR-INFRA-002。AC-FR-INFRA-002-01)
- 名前:`project-01-shared-s3-<用途>-<ランダム8文字>`。用途は `tfstate`(state 用)・`tfplan`(planファイル用)・`appdata`(データ退避用)・`trail`(証跡の保存用)とする(運用者の決定)。ランダムな8文字は変数 `bucket_name_suffix` で受け取り、英小文字と数字の8文字に限る(変数の検査)。用途が `tfstate`・`appdata` の名前が最長の37文字で、`tfplan`(36文字)・`trail`(35文字)は短い。どれも上限63文字に収まる(基本設計書 5.10.1)。
- 4つに共通の設定(`for_each` でそろえる):

| 設定 | 値 | 根拠 |
|---|---|---|
| バージョニング | 有効 | FR-INFRA-002 |
| 暗号化 | SSE-S3(`AES256`) | 基本設計書 5.4.2(state 用・planファイル用。`kms:Decrypt` の拒否が読み取りを妨げないため)。データ退避用と証跡の保存用も、カスタマー管理キーの月額の費用を避けて同じにした |
| バケットのパブリックアクセスブロック | 4つの設定をすべて `true` | FR-INFRA-002 |
| 所有者の強制 | `BucketOwnerEnforced`(ACL を無効にする) | FR-INFRA-002 |
| バケットポリシー | 文 `DenyInsecureTransport`:`aws:SecureTransport` が `false` の `s3:*` を、バケットとオブジェクト(`<バケットの ARN>`・`<バケットの ARN>/*`)について、すべての主体に拒否する | FR-INFRA-002 |
| `force_destroy` | 付けない(既定の `false`) | 中身があるバケットを消せないようにする |

- 証跡の保存用バケットのポリシーには、AWS の文書(CloudTrail の組織の証跡の Amazon S3 バケットポリシー)の形で、組織の証跡(`org/cloudtrail.tf`。管理アカウント、`ap-northeast-1`、名前 `project-01-shared-trail-org`)からの書き込みを許す3つの文と、それ以外の書き込みを拒否する1つの文を加える(TLS 以外の拒否と合わせて5つ)。

| 文 | 効果と主体 | 操作 | 対象 | 条件 |
|---|---|---|---|---|
| `AWSCloudTrailAclCheck` | 許可。`cloudtrail.amazonaws.com` | `s3:GetBucketAcl` | バケット | `aws:SourceArn` が組織の証跡の ARN |
| `AWSCloudTrailWrite` | 許可。`cloudtrail.amazonaws.com` | `s3:PutObject` | `AWSLogs/<管理アカウントID>/*` | `aws:SourceArn` が組織の証跡の ARN、`s3:x-amz-acl` が `bucket-owner-full-control` |
| `AWSCloudTrailOrganizationWrite` | 許可。`cloudtrail.amazonaws.com` | `s3:PutObject` | `AWSLogs/<組織ID>/*` | 同上 |
| `DenyPutObjectExceptOrganizationTrail` | 拒否。すべての主体(`*`) | `s3:PutObject` | オブジェクト全体(`<バケットの ARN>/*`) | `aws:SourceArn` が組織の証跡の ARN と一致しない(`StringNotEquals`) |

  - 主体は `cloudtrail.amazonaws.com` とする。`aws:SourceArn` で、組織の証跡からの要求だけに限る(混乱した代理の防止)。
  - 組織の証跡の ARN は `arn:aws:cloudtrail:ap-northeast-1:<管理アカウントID>:trail/project-01-shared-trail-org` の形で組み立てる。証跡は `bootstrap/` の apply の後に作るため(6章)、`org/` の出力からは受け取れない。
  - 管理アカウントID と組織ID は、変数(`sensitive`)で受け取る。そのため、plan ではこのポリシーが `(sensitive value)` と表示され、中身は PR の差分で確かめる(`bootstrap/README.md` 3章)。
  - `s3:x-amz-acl` の条件は、AWS の文書の形のとおりに残した。所有者の強制(ACL の無効化)をしたバケットでも、`bucket-owner-full-control` の ACL を付けた書き込みは受け付けられる。
- **組織の証跡以外の書き込みの拒否(`DenyPutObjectExceptOrganizationTrail`)**:正本にない追加である(運用者の決定。2026-12-15。Issue #10 の No.43)。
  - 理由:バージョニングがあるため、証跡のログと同じキーにオブジェクトを書き込む(上書きする)と、元のログは過去のバージョンになり、ライフサイクル(11.3。過去のバージョンを翌日に消す)で消える。SCP (iv) の `DenyTrailLogDeletion`(3.4)は削除の操作(`s3:DeleteObject`・`s3:DeleteObjectVersion`)だけを拒否するため、上書きで回り込めた。そこで、組織の証跡以外からの書き込みそのものを、バケットポリシーで拒否する。
  - 条件の演算子は `StringNotEquals` とする。否定の演算子は、要求に `aws:SourceArn` のキーがないときも一致するため、キーを持たない要求(人間・ロールの直接の書き込み)も拒否される。
  - 主体を限らないため、運用者の許可セットでも、このバケットに書き込めない。書き込む必要があるときは、この文を外す PR を出す。
  - 条件の値を誤ると、組織の証跡の書き込みも止まる。許可の3つの文と拒否の文は、同じ `locals` の組織の証跡の ARN を使い、テスト(TC-FR-INFRA-002-15)で値が同じことを確かめる。実際に書き込めることは、`org/README.md` 5.2 の4(ログの到着の確認)で必ず確かめる(11.10)。
- apply の後、運用者が PC で4つのバケットのポリシーを読み、文の数・主体・条件が期待どおりかを確かめる(`bootstrap/README.md` 3章の5)。plan では証跡の保存用バケットのポリシーが `(sensitive value)` と表示されるためである。
- 証跡の保存用以外の3つのバケットのポリシーは、TLS 以外の拒否の文だけとし、許可の文を置かない(各 Role の権限は IAM のポリシーで与える。後の PR)。

### 11.3 ライフサイクル(基本設計書 3.2.1・2.7.3)

| バケット | 規則 | 値の出どころ |
|---|---|---|
| state 用 | バケット全体。過去のバージョンを、新しいものから30世代残し(`newer_noncurrent_versions = 30`)、それより古いものを、過去のバージョンになった翌日(`noncurrent_days = 1`)に消す。現行のバージョンは期限切れにしない | 基本設計書 3.2.1(コードの `locals`) |
| planファイル用 | `plans/` だけ。現行のバージョンを7日で期限切れにし、過去のバージョンを翌日に消す。期限切れの削除マーカーを消す(2つ目の規則) | 要件定義書付録A(`terraform.tfvars` の `tfplan_plans_expiration_days`) |
| データ退避用 | バケット全体。削除・上書きされた過去のバージョンを、過去のバージョンになってから30日後(`noncurrent_days = 30`)に消す。現行のバージョンの期限切れと、削除マーカーの規則は置かない | 基本設計書 2.7.3(付録B。コードの `locals`) |
| 証跡の保存用 | バケット全体。現行のバージョンを365日で期限切れにし、過去のバージョンを翌日に消す。期限切れの削除マーカーを消す(2つ目の規則) | 基本設計書 3.2.1(コードの `locals`) |

- planファイル用バケットの `drift/`・`costs/` のライフサイクルは、v1.3 で決めるため設定しない(運用者の決定。Issue #10 の No.42)。未決なのはこの2つだけである(No.42 はデータ退避用バケットも未決としていたが、基本設計書 2.7.3 に決定があるため、Issue #10 で訂正した)。
- **データ退避用バケット**(基本設計書 2.7.3。NFR-DATA-004):
  - 過去のバージョンの30日の削除だけを設定する。現行の退避ファイルを新しいものから10世代残すのは、退避のタスク(aws-app-01)が保存の後に件数で消す方式であり、ライフサイクルでは設定しない。
  - 現行のバージョンを日数で期限切れにしないのは、2.7.3 の選定理由のとおり、dev を長く作らなかったときに唯一の退避ファイルまで消えるのを防ぐためである。
  - 削除マーカーの規則も置かない。2.7.3 が決めているのは過去のバージョンの30日だけである。
- **バージョニングがあるバケットで、期限切れで本当に消えるようにした理由**(planファイル用・証跡の保存用):
  - バージョニングが有効なバケットでは、現行のバージョンの期限切れ(`expiration` の `days`)はオブジェクトを消さず、削除マーカーを置いて、元のデータを過去のバージョンとして残す。過去のバージョンの期限切れがなければ、データは消えないまま残り続ける。
  - plan のファイルは sensitive の値と state の写しを平文で含むため、7日を過ぎたら過去のバージョンとしても残さない。そこで、過去のバージョンを、過去のバージョンになった翌日に消す(`noncurrent_days` は1が最小)。
  - 過去のバージョンがすべて消えると、削除マーカーだけが残る(期限切れの削除マーカー)。これを消す規則(`expired_object_delete_marker = true`)を加える。この設定は `days` と同じ `expiration` に書けないため、規則を2つに分けた。
  - 結果として、現行のバージョンは7日で読めなくなり(通常の取得では見つからない)、過去のバージョンはその翌日以降に消える。S3 のライフサイクルの処理は非同期で、日数の数え方は UTC の午前0時に丸められるため、過去のバージョンが実際に削除されるのは、7日の後になる。**完了の時刻は保証されず、数日から数週間の遅れが生じる場合がある**(公式資料。2026-12-23 に確認)。以前は「1〜2日ほど」と見込んでいた(2026-12-15 に運用者が受け入れ)。2026-12-23 に運用者が、設定値を変更せず、機密情報が含まれていた場合は自動削除を待たずに対応する方針を承認した(基本設計書 3.2.1)。付録Aの7日は変更しない。手順書(`bootstrap/README.md` 4章)にも記載した。
  - 証跡の保存用バケットも同じ形にし、365日で実際に消えるようにした(過去のバージョンが残ると、保持期間を超えて保存の費用がかかり続けるため)。SCP (iv) の `DenyTrailLogDeletion`(3.4)は、S3 自身のライフサイクルによる削除を止めない。
- **state 用バケットに、期限切れの削除マーカーの規則を置かない理由**:基本設計書 3.2.1 は、state 用バケットについて過去のバージョンの世代数(30世代)だけを決めている。現行の state は消さないため、削除マーカーが置かれるのは state のファイルを消したときに限られ、そのときも過去の30世代が残るため、削除マーカーは期限切れ(過去のバージョンがない状態)にならない。規則を置いても働く場面がない。
- ライフサイクルは、バージョニングの設定の後に作る(`depends_on`)。
- `expired_object_delete_marker` は、`days` と同じ `expiration` に置かない(S3 が受け付けない組み合わせのため)。テスト(TC-FR-INFRA-002-06・07)で、日数の規則の `expired_object_delete_marker` が `false` であることを確かめる。
- 未完了のマルチパートアップロードの中止の期間(Checkov の CKV_AWS_300)は加えない(運用者の決定。2026-12-15)。基本設計書 3.2.1・2.7.3 にない設定のためである。理由は Checkov の対象外の理由(11.8)に書いた。

### 11.4 アカウントの初期設定と IAM Access Analyzer(NFR-SEC-012(1)。AC-NFR-SEC-012-01)
- アカウント単位の S3 のパブリックアクセスブロック(`aws_s3_account_public_access_block`):4つの設定をすべて `true`(基本設計書 5.5.1 の表)。
- EBS の既定の暗号化(`aws_ebs_encryption_by_default`):基本設計書 5.5.1 のとおり、東京リージョン(provider のリージョン)だけで有効にする(運用者の決定。2026-12-15)。この設定はリージョンごとであり、SCP (i) が操作を許している us-east-1 には効かない。us-east-1 に設定するかは、Issue #10 の No.46 に記録した(11.10 の残るリスク)。
- 代替連絡先は、個人情報を含むため Terraform で持たない(運用者が画面で設定する。基本設計書 5.5.1)。
- IAM Access Analyzer(`aws_accessanalyzer_analyzer`):外部アクセスの分析で、種類はアカウント(`ACCOUNT`)、東京リージョンに1つ作る。検出結果は経路 R8 で app 側が読む(基本設計書 1.3.1)。
  - **名前は仮**である:`project-01-shared-analyzer-external-access`。基本設計書 5.10.2 のリソース種別の略語に Access Analyzer がなく、略語は v1.3 で決める(Issue #10 の No.39)。決まった名前に変えると置き換えになる。名前が仮の間は `prevent_destroy` を付けない(11.1)。

### 11.5 プレフィックスリスト(FR-INFRA-002。AC-FR-INFRA-002-04)
- `project-01-shared-pl-operator`:IPv4、最大のエントリ数2(運用者の決定。AC-FR-INFRA-002-04 と NFR-SEC-016(4) の「小さい値」。付録Aの値ではないため、コードの `locals` に置く)。
- エントリ(運用者の自宅の IP アドレス)は Terraform で持たず、`lifecycle { ignore_changes = [entry] }` とし、運用者が AWS CLI で登録する(`bootstrap/README.md` 7章。基本設計書 5.5.1 の手順7)。
- plan にエントリの値が出ないこと(AC-FR-INFRA-002-04)と、エントリが state に入るか(要件定義書 OPEN-022。基本設計書 5.5.2)は未確認である(11.10)。基本設計書 5.5.2 のとおり、state には入るものとして扱う。
- 確かめる順(`bootstrap/README.md` 7章):
  1. 運用者がエントリを登録する(コマンドの引数の IP アドレスはシェルの履歴に残るため、登録の後に履歴から消すか、画面で登録する)。
  2. plan(ファイルに保存しない)で、値が出ないことを確かめる。値が出たときは、3・4に進まず、作業を止めて Claude Code の側に伝える(OPEN-022 は未確認のまま残る)。
  3. 運用者が、内容を確かめてから `terraform apply -refresh-only` を行う。plan は state を書き換えないため、AWS の今の値を state に取り込んでから見る。`-refresh-only` の画面にも値が出るため、画面の写しを取らない・貼らない。
  4. `terraform state show` で、`entry` に値が入るかを見る。
- 結果は、運用者が自分で、有無だけを `reviews/phase0-negative-tests.md` に記録し、値は書かない。Claude Code はこのファイルを作成・編集しない(共通安全ルール S4)。state に入るときの扱いは、基本設計書 5.5.2 のとおり、運用者が NFR-SEC-016(2) の例外として判断し、リスクの一覧に加える。

### 11.6 SSM の公開値と出力
- SSM の公開値(経路 R1。基本設計書 1.3.2)を3つ作る。種類はすべて `String` とする。

| パス | 値 |
|---|---|
| `/project-01/shared/data/tfplan-bucket` | planファイル用バケットの名前 |
| `/project-01/shared/data/appdata-bucket` | データ退避用バケットの名前 |
| `/project-01/shared/access/operator-prefix-list-id` | プレフィックスリストの ID |

- 1.3.2 のうち `bootstrap/` が書くほかの値(環境状態フラグ、`/project-01/shared/network/*`)と、5.5.2 の `/project-01/prod/data/restore-snapshot-id` は、後の PR で加える。
- `/project-01/shared/*` の公開値は、基本設計書 5.4.4 の一覧にも SCP (iv) にもなく、守られていない(Issue #10 の No.44)。後の IAM の PR への申し送りを 11.11 に書いた。
- 出力(運用者の PC でだけ見る。PR・Issue に貼らない):`bucket_names`(用途ごとの4つの名前)、`organization_trail_bucket_name`、`operator_prefix_list_id`。`org/` の state の移行(`backend.hcl`)と再 apply の変数に使う(`org/README.md` 5.1・5.2、`bootstrap/README.md` 6章)。

### 11.7 変数

| 変数 | 既定 | 置き場所 | 内容 |
|---|---|---|---|
| `member_account_id` | なし(`sensitive`) | `bootstrap.local.tfvars` | 12桁の数字。provider の `allowed_account_ids` |
| `management_account_id` | なし(`sensitive`) | `bootstrap.local.tfvars` | 12桁の数字。メンバーアカウントの ID と同じなら変数の検査で止める。証跡の保存用バケットのポリシーに使う |
| `organization_id` | なし(`sensitive`) | `bootstrap.local.tfvars` | `o-` と英小文字・数字の10〜32文字。証跡の保存用バケットのポリシー(`AWSLogs/<組織ID>/`)に使う |
| `bucket_name_suffix` | なし | `bootstrap.local.tfvars` | 英小文字と数字の8文字(CON-007)。バケット名は plan に表示されてよい値として扱い(`org/` の `organization_trail_bucket_name` と同じ)、`sensitive` にしない。コミットはしない |
| `tfplan_plans_expiration_days` | なし | `bootstrap/terraform.tfvars` | 付録Aの「planファイルの保存期間」の7。1以上の整数(変数の検査)。`config/operator-values.yaml` で照合する |

### 11.8 テスト
`bootstrap/tests/*.tftest.hcl` は `mock_provider "aws"`(`tests/mocks/aws.tfmock.hcl`)で動き、AWS に接続しない(cicd.md 11.1)。`run` の名前にテストケースID を含める(基本設計書 8.1.2)。
- 架空のアカウントID・組織ID・バケット名は、gitleaks のルール(`.gitleaks.toml`)に当たらない形にする。アカウントID は `format("%012d", 1)`、組織ID は `join("", ["o-", "..."])` のように関数で作り、バケット名は `${var.bucket_name_suffix}` を埋めた式で書く(接尾辞の付いた名前をそのまま書かない)。
- planファイルの保存期間は、テストでも `bootstrap/terraform.tfvars` の値が使われるため、付録Aの値でテストされる。

- 境界の内側の値(組織ID の10文字・32文字)は、`expect_failures` を置かず、plan が通ることを確かめる。
- `expired_object_delete_marker` は provider が値を決める属性で、plan では値が分からない。TC-FR-INFRA-002-06・07 はモックの apply で動かし、日数の規則に `true` を書いていないこと(設定に書かないとモックでは `false` になる)を確かめる。
- 「AC との対応」の列は、その run が受け入れ基準のどの部分を確かめるかを書く。対応する受け入れ基準がないもの(基本設計書の決定、変数の検査、正本にない追加)は「—」とし、根拠を括弧に書く。

| テストケースID | run の名前 | 確かめること | AC との対応 |
|---|---|---|---|
| TC-FR-INFRA-002-01 | `tc_fr_infra_002_01_bucket_names` | バケットが4つで、名前が `project-01-shared-s3-<用途>-<接尾辞>`。`force_destroy` を付けない | AC-FR-INFRA-002-01(4つのバケット) |
| TC-FR-INFRA-002-02 | `tc_fr_infra_002_02_bucket_baseline_settings` | 4つのバケットのバージョニング・SSE-S3・パブリックアクセスブロック(4つ `true`)・所有者の強制と、各設定が同じ用途のバケットに付くこと | AC-FR-INFRA-002-01(バージョニング・暗号化・パブリックアクセスブロック・所有者の強制)。データ退避用バケットのバージョニングは AC-NFR-DATA-004-01 |
| TC-FR-INFRA-002-03 | `tc_fr_infra_002_03_deny_insecure_transport` | 4つのバケットのポリシーの TLS 以外の拒否(主体・操作・対象・条件)と、証跡の保存用以外は文がそれだけであること | AC-FR-INFRA-002-01(`aws:SecureTransport` による拒否) |
| TC-FR-INFRA-002-04 | `tc_fr_infra_002_04_trail_bucket_policy` | 証跡の保存用バケットのポリシーが5つの文で、`s3:GetBucketAcl` と2つの `s3:PutObject`(`AWSLogs/<管理アカウントID>/*`・`AWSLogs/<組織ID>/*`)が組織の証跡の ARN の条件で許されること | —(AC-FR-INFRA-001-02 のログの到着の前提。到着は運用者が確かめる) |
| TC-FR-INFRA-002-15 | `tc_fr_infra_002_15_trail_bucket_deny_other_put` | 証跡の保存用バケットのポリシーで、`aws:SourceArn` が組織の証跡の ARN と一致しない `s3:PutObject` を、オブジェクト全体について、すべての主体に `StringNotEquals` で拒否すること。許可の文の `aws:SourceArn` が拒否の文と同じ値であること | —(正本にない追加。Issue #10 の No.43) |
| TC-FR-INFRA-002-05 | `tc_fr_infra_002_05_tfstate_lifecycle` | state 用バケットが、過去のバージョンを30世代残し、現行のバージョンを期限切れにしない | AC-FR-INFRA-002-01(state 用バケットの過去のバージョンのライフサイクル) |
| TC-FR-INFRA-002-06 | `tc_fr_infra_002_06_tfplan_lifecycle` | planファイル用バケットの規則が `plans/` だけで、7日の期限切れ・過去のバージョンの翌日の削除・削除マーカーの削除。日数の規則の `expired_object_delete_marker` が `false`(モックの apply) | —(FR-OPS-002 の「7日でライフサイクル削除」。対応する AC はない) |
| TC-FR-INFRA-002-07 | `tc_fr_infra_002_07_trail_lifecycle` | 証跡の保存用バケットの365日の期限切れ・過去のバージョンの翌日の削除・削除マーカーの削除。日数の規則の `expired_object_delete_marker` が `false`(モックの apply) | —(基本設計書 3.2.1) |
| TC-NFR-DATA-004-01 | `tc_nfr_data_004_01_appdata_lifecycle` | データ退避用バケットの規則が1つで、過去のバージョンを30日後に消し(世代数の指定なし)、現行のバージョンを期限切れにしない | AC-NFR-DATA-004-01(ライフサイクルの規則) |
| TC-FR-INFRA-002-08 | `tc_fr_infra_002_08_operator_prefix_list` | プレフィックスリストの名前・IPv4・最大のエントリ数2 | AC-FR-INFRA-002-04(最大エントリ数。plan にエントリの値が含まれないことは、運用者が `bootstrap/README.md` 7章の4で確かめる) |
| TC-FR-INFRA-002-09 | `tc_fr_infra_002_09_ssm_public_values_and_outputs` | SSM の公開値3つ(種類 `String`、値)と出力3つ(モックの apply) | —(基本設計書 1.3.2) |
| TC-FR-INFRA-002-10 | `tc_fr_infra_002_10_member_account_id_digits` | メンバーアカウントの ID が12桁でなければ止まる | —(変数の検査) |
| TC-FR-INFRA-002-11 | `tc_fr_infra_002_11_management_account_id_digits` | 管理アカウントの ID が12桁でなければ止まる | —(変数の検査) |
| TC-FR-INFRA-002-12 | `tc_fr_infra_002_12_management_differs_from_member` | 管理とメンバーのアカウントの ID が同じなら止まる | —(変数の検査) |
| TC-FR-INFRA-002-13 | `tc_fr_infra_002_13_organization_id_format` | 組織ID の形が違えば止まる | —(変数の検査) |
| TC-FR-INFRA-002-17 | `tc_fr_infra_002_17_organization_id_length_min` | 組織ID の `o-` の後が10文字(下限)なら通る | —(変数の検査) |
| TC-FR-INFRA-002-18 | `tc_fr_infra_002_18_organization_id_too_short` | 組織ID の `o-` の後が9文字なら止まる | —(変数の検査) |
| TC-FR-INFRA-002-19 | `tc_fr_infra_002_19_organization_id_length_max` | 組織ID の `o-` の後が32文字(上限)なら通る | —(変数の検査) |
| TC-FR-INFRA-002-20 | `tc_fr_infra_002_20_organization_id_too_long` | 組織ID の `o-` の後が33文字なら止まる | —(変数の検査) |
| TC-FR-INFRA-002-14 | `tc_fr_infra_002_14_plans_expiration_days_positive` | planファイルの保存期間が0なら止まる | —(変数の検査) |
| TC-FR-INFRA-002-16 | `tc_fr_infra_002_16_plans_expiration_days_integer` | planファイルの保存期間が小数(7.5)なら止まる | —(変数の検査) |
| TC-NFR-SEC-012-01 | `tc_nfr_sec_012_01_account_public_access_block` | アカウント単位の S3 のパブリックアクセスブロックの4つの設定が `true` | AC-NFR-SEC-012-01(S3 のアカウント単位のパブリックアクセスブロック) |
| TC-NFR-SEC-012-02 | `tc_nfr_sec_012_02_ebs_encryption_by_default` | EBS の既定の暗号化が有効 | AC-NFR-SEC-012-01(EBS の既定の暗号化) |
| TC-NFR-SEC-012-03 | `tc_nfr_sec_012_03_access_analyzer` | IAM Access Analyzer の種類がアカウント | AC-NFR-SEC-012-01(IAM Access Analyzer の外部アクセスの分析) |
| TC-CON-007-01 | `tc_con_007_01_bucket_name_suffix_length` | 接尾辞が7文字なら止まる | —(変数の検査。CON-007 の接尾辞の形) |
| TC-CON-007-02 | `tc_con_007_02_bucket_name_suffix_too_long` | 接尾辞が9文字なら止まる | —(同上) |
| TC-CON-007-03 | `tc_con_007_03_bucket_name_suffix_uppercase` | 接尾辞に英大文字があれば止まる | —(同上) |
| TC-CON-007-04 | `tc_con_007_04_bucket_name_suffix_symbol` | 接尾辞に記号(`-`)があれば止まる | —(同上) |
| TC-CON-007-05 | `tc_con_007_05_bucket_name_suffix_empty` | 接尾辞が空文字なら止まる | —(同上) |
| TC-NFR-OPS-003-02 | `tc_nfr_ops_003_02_default_tags` | `default_tags` の必須タグ4つ | —(AC-NFR-OPS-003-01 の `tags_all` の検査は、CI の別の検査) |

- 限界:モックのプロバイダーでは、AWS の API が設定を受け付けるか(ライフサイクルの規則の組み合わせ、組織の証跡のバケットポリシー等)、`default_tags` が各リソースの `tags_all` に入ること、plan と state にプレフィックスリストのエントリが入るかは確かめられない。これらは運用者の PC の plan と apply、組織の証跡のログの到着、`bootstrap/README.md` 7章の確認で確かめる。backend の `use_lockfile = true` と `required_version`(AC-CON-022-01)は、`terraform test` では読めないため、このテストでは確かめない。
- Checkov の対象外(`checkov:skip`):

| ルールID | リソース | 理由 |
|---|---|---|
| CKV_AWS_144 | `aws_s3_bucket.this` | クロスリージョンレプリケーションは設計にない。複製先のバケットと転送の費用がかかり、リージョンは東京に限る(基本設計書 1.1.2) |
| CKV_AWS_145 | `aws_s3_bucket.this` | カスタマー管理キーは月額の費用がかかる。state 用・planファイル用は SSE-S3 と決めている(基本設計書 5.4.2)。ほかの2つも SSE-S3 にそろえる |
| CKV_AWS_18 | `aws_s3_bucket.this` | サーバーアクセスログは設計にない。ログの置き場所のバケットと保存の費用がかかる。バケットの設定の変更は組織の証跡の管理イベントに記録される |
| CKV2_AWS_62 | `aws_s3_bucket.this` | イベントの通知は設計にない |
| CKV2_AWS_61 | `aws_s3_bucket.this` | 4つとも、ライフサイクルを設定している(11.3)。Checkov が `for_each` のバケットと、キーで指したライフサイクルの設定を結び付けられずに失敗するため、対象外にする。設定は terraform test(TC-FR-INFRA-002-05〜07・TC-NFR-DATA-004-01)で確かめる |
| CKV_AWS_300 | `aws_s3_bucket_lifecycle_configuration.tfstate`・`.tfplan`・`.appdata`・`.trail` | 未完了のマルチパートアップロードの中止の期間は、基本設計書 3.2.1・2.7.3 にない設定のため加えない(運用者の決定。2026-12-15) |
| CKV2_AWS_34 | `aws_ssm_parameter.public` | 基本設計書 1.3.2 で、公開値はすべて `String` と決めている。値は名前と ID だけで、秘密を含まない |

### 11.9 正本との違い
各項目の末尾に、正本の直しの記録先(Issue #10 の番号)を書く。記録しないものは、その理由を書く。

- **バケットの名前の付け方**:要件定義書 CON-007 は、ランダム8文字の接尾辞を付けるバケットを、state 用・planファイル用・データ退避用の3つとしている。実装では、証跡の保存用バケットも同じ形(`project-01-shared-s3-trail-<ランダム8文字>`)にした(運用者の決定)。名前はコミットしない。記録先:Issue #10 の No.40(4つのバケットの名前を基本設計書 5.5.2・5.10.1 に書く)。
- **データ退避用・証跡の保存用バケットの暗号化**:基本設計書 5.4.2 が SSE-S3 と決めているのは state 用・planファイル用である。ほかの2つも SSE-S3 にした(11.2)。記録先:なし(5.4.2 はほかの2つの暗号化の方式を決めておらず、FR-INFRA-002 の「暗号化」の範囲の中で方式を選んだもので、正本と食い違わないため)。
- **ライフサイクルの過去のバージョンと削除マーカー**:基本設計書 3.2.1 は「`plans/` を7日で削除」「365日で削除」とだけ書いている。実装では、バージョニングがあっても実際に消えるよう、過去のバージョンの翌日の削除と、期限切れの削除マーカーの削除を加えた(11.3)。過去のバージョンが実際に削除される時刻は保証されない(11.3)。記録先:なし(3.2.1 の「削除」を、バージョニングのあるバケットで実際に消える形にしたもので、日数は変えていないため)。
- **planファイル用バケットの `drift/`・`costs/` のライフサイクル**:基本設計書 3.2.1 に決定がないため、設定しない(11.3)。記録先:Issue #10 の No.42(データ退避用バケットを含めていた点は、2.7.3 に決定があるため訂正済み)。
- **証跡の保存用バケットの、組織の証跡以外の書き込みの拒否**:基本設計書 5.4.4・5.5.3 にない追加である(11.2。運用者の決定。2026-12-15)。記録先:Issue #10 の No.43。
- **IAM Access Analyzer の名前**:基本設計書 5.10.2 に略語がないため、仮の名前にした(11.4)。記録先:Issue #10 の No.39。
- この PR では、FR-INFRA-002 と基本設計書 5.5.2 の一覧のうち、11章の冒頭の範囲だけを作る。残りは後の PR で作る(正本との違いではない)。

### 11.10 未確認の事項、残るリスク、運用者の判断の結果
次は一次情報で確かめていない。フェーズ0の運用者の apply と確認で確かめ、違えば本書と `bootstrap/` を直す。

| 事項 | 確かめる時 |
|---|---|
| 管理アカウントの組織の証跡が、メンバーアカウントのバケット(11.2 のポリシー)に書き込めるか。`s3:x-amz-acl` の条件が、所有者の強制をしたバケットで CloudTrail の書き込みを妨げないか。組織の証跡以外の書き込みを拒否する文(`DenyPutObjectExceptOrganizationTrail`)が、組織の証跡の書き込みを止めないか(両方のアカウントのログについて) | `org/README.md` 5.2 の再 apply の後の、ログの到着の確認(5.2 の4。必ず確かめる) |
| apply の後のバケットポリシーが、文の数・主体・条件ともコードのとおりか | 最初の apply の後(`bootstrap/README.md` 3章の5。運用者が PC で読む) |
| plan にプレフィックスリストのエントリの値が出ないか(AC-FR-INFRA-002-04)。「Objects have changed outside of Terraform」の欄にも出ないか | エントリの登録の後(`bootstrap/README.md` 7章の4) |
| プレフィックスリストのエントリが state に入るか(要件定義書 OPEN-022。基本設計書 5.5.2) | エントリの登録と plan の後、plan で値が出なかったときだけ、運用者が `terraform apply -refresh-only` で state に取り込んでから(`bootstrap/README.md` 7章の4〜6)。結果は運用者が有無だけを `reviews/phase0-negative-tests.md` に記録する |
| ライフサイクルの規則(バケット全体の `filter {}` と `newer_noncurrent_versions`、同じ `plans/` に対する2つの規則、`expired_object_delete_marker`、データ退避用バケットの過去のバージョンだけの規則)を S3 の API が受け付けるか | 最初の apply |
| planファイル用バケットの `plans/` のオブジェクトの過去のバージョンと削除マーカーが、7日の後に実際に消えるか。消えるまでの遅れ | フェーズ1a 以降、CI が `plans/` に書き込んでから8〜9日の後(運用者が、バージョンの一覧で確かめる) |
| 東京リージョンに、既に IAM Access Analyzer の分析器がないか(あると、作成が失敗するか、重なる) | 最初の apply の前(`bootstrap/README.md` 2.4 の1) |

残るリスク(この PR では塞がず、記録して残すもの):

| リスク | 内容 | 記録先・扱い |
|---|---|---|
| アカウント単位の S3 のパブリックアクセスブロック、EBS の既定の暗号化、IAM Access Analyzer が、SCP (iv) で守られていない | 基本設計書 5.4.4 の一覧にも SCP (iv) にもない。`prevent_destroy` は Terraform の外からの変更・削除を止めないため、権限を持つ主体が外すと、気付きにくい | Issue #10 の No.45 |
| SSM の `/project-01/shared/*` の公開値が守られていない | 5.4.4 の一覧にも SCP (iv) にもない。後の PR で apply 用の Role の SSM の権限を広く書くと、プレフィックスリストの ID の公開値を別のリストに差し替える経路になり得る | Issue #10 の No.44。後の IAM の PR への申し送り(11.11) |
| EBS の既定の暗号化が us-east-1 にない | SCP (i) は us-east-1 の操作を拒否しないため、us-east-1 で作る EBS は既定では暗号化されない。基本設計書 5.5.1 のとおり東京だけにした(運用者の決定。2026-12-15) | Issue #10 の No.46 |
| planファイルの過去のバージョンが、7日を過ぎても残る。残る日数の上限は示せない | S3 のライフサイクルの処理は非同期であり、完了の時刻は保証されない(11.3) | 認証情報などが含まれていた場合は、自動削除を待たずに無効化または変更する。変更できない情報は、アクセス制限、影響範囲の確認、残存データへの対応を行う(2026-12-23 に運用者が承認)。付録Aの7日は変更しない |

運用者の判断の結果(2026-12-15):

| 事項 | 結果 |
|---|---|
| 未完了のマルチパートアップロードの中止の期間(CKV_AWS_300)をライフサイクルに加えるか | 加えない(基本設計書にないため)。Checkov の対象外の理由に書いた(11.8) |
| planファイル用バケットの過去のバージョンが、付録Aの7日から1〜2日ほど遅れて消えること(11.3)を受け入れるか | 受け入れる。付録Aの7日は変えない。手順書(`bootstrap/README.md` 4章)にも書いた |
| IAM Access Analyzer の仮の名前に `prevent_destroy` を付けるか | 名前が仮の間は付けない(消されても作り直せるため。11.1) |
| EBS の既定の暗号化を us-east-1 にも設定するか | 基本設計書 5.5.1 のとおり東京だけにする。us-east-1 は Issue #10 の No.46 に記録した |
| データ退避用バケットのライフサイクル | 基本設計書 2.7.3 のとおり、過去のバージョンを30日後に消す規則を、この PR で設定する(11.3)。現行の10世代は退避のタスクの担当 |
| 証跡の保存用バケットで、組織の証跡以外の書き込みを拒否するか | 拒否する文を、この PR で加える(11.2。Issue #10 の No.43) |

### 11.11 後の PR への申し送り
- **後の IAM の PR**(GitHub Actions 用の Role 等を加える PR):apply 用の Role に、SSM の `/project-01/shared/*` の書き込み・削除を許さない。`bootstrap/` が書く公開値(バケット名、プレフィックスリストの ID)は SCP (iv) で守られておらず(11.10)、apply 用の Role から書き換えられると、プレフィックスリストの ID を別のリストに差し替える経路になるためである(Issue #10 の No.44)。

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
| 0 | 2026-12-15 | `bootstrap/` の11章を加えた(S3 バケット4つとその設定・バケットポリシー・ライフサイクル、アカウントの初期設定、IAM Access Analyzer(仮の名前)、プレフィックスリスト、SSM の公開値3つ、出力、変数、テスト、Checkov の対象外、正本との違い、未確認の事項・残るリスク・運用者の判断の結果、後の PR への申し送り)。運用者の決定(2026-12-15)により、データ退避用バケットの過去のバージョンの30日の削除(基本設計書 2.7.3)と、証跡の保存用バケットの組織の証跡以外の書き込みの拒否(正本にない追加)を加え、IAM Access Analyzer の `prevent_destroy` を外し、CKV_AWS_300 を加えないこと・EBS の既定の暗号化を東京だけにすること・planファイルの過去のバージョンの1〜2日の遅れを受け入れることを書いた。OPEN-022 の確かめ方を `-refresh-only` の後の `state show` にした。冒頭の対象・入力・実現する要件(FR-OPS-002・NFR-DATA-004 を加えた)と、6章の保存用バケットのポリシーの記述を合わせた | #33 |
