# bootstrap/(メンバーアカウントの残す層)

メンバーアカウント `project-01-workload` の残す層を管理するルートモジュールである(要件定義書 FR-INFRA-002、NFR-SEC-012(1)、基本設計書 5.5)。運用者が自分の PC から plan・apply する。CI は `bootstrap/` を plan・apply しない(`terraform-check` の検査だけを行う)。設計は `docs/detailed-design/security.md` の11章による。

このファイルにアカウント固有の値(アカウントID・ARN・組織ID・バケット名・IP アドレス)を書かない。手順の中では `<メンバーアカウントID>` のような置き換え用の表記にする。plan の全文・出力の値・state の中身を PR・Issue に貼らない(共通安全ルール S2)。これらが表示された画面の写し(スクリーンショット)も取らない・貼らない。

Terraform がクラッシュして `bootstrap/` に `crash.log` ができたときは、中身を PR・Issue に貼らずに消す。変数の値や state の一部が入ることがあり、Claude Code の読み取りの拒否にも当たらないためである(`docs/detailed-design/cicd.md` 8.3 の限界)。

## 1. 管理するものと、管理しないもの

今は、FR-INFRA-002 の一覧のうち次のものだけを置いている。IAM(OIDC プロバイダ、GitHub Actions 用の Role、Claude 確認用 Role、共通のポリシー、permissions boundary、サービスにリンクされたロール)、SNS、環境ロックのテーブル、環境状態フラグ、シークレットの入れ物、Route 53・ACM は、後の PR で加える(範囲は `docs/detailed-design/security.md` 11.9、後で加える SSM の公開値は 11.6)。

| 管理する(Terraform) | 管理しない |
|---|---|
| S3 バケット4つ `project-01-shared-s3-<用途>-<ランダム8文字>`(用途は `tfstate`・`tfplan`・`appdata`・`trail`)と、そのバージョニング・暗号化(SSE-S3)・パブリックアクセスブロック・所有者の強制・バケットポリシー・ライフサイクル | ランダムな8文字(運用者が決めて `bootstrap.local.tfvars` で渡す。コミットしない) |
| アカウント単位の S3 のパブリックアクセスブロック、EBS の既定の暗号化(東京リージョン) | 代替連絡先(セキュリティ・請求)。運用者がメンバーアカウントの画面で設定する(基本設計書 5.5.1) |
| IAM Access Analyzer の外部アクセスの分析(種類はアカウント。名前は仮。`docs/detailed-design/security.md` 11.4) | |
| プレフィックスリスト `project-01-shared-pl-operator`(IPv4、最大のエントリ数2)の入れ物 | プレフィックスリストのエントリ(運用者の自宅の IP アドレス。運用者が登録する。7章) |
| SSM の公開値 `/project-01/shared/data/tfplan-bucket`・`/project-01/shared/data/appdata-bucket`・`/project-01/shared/access/operator-prefix-list-id`(種類は `String`) | |

## 2. 準備

### 2.1 使うもの
- Terraform(`versions.tf` の `required_version` を満たす版)と AWS CLI v2。
- メンバーアカウントの運用者の許可セットの AWS CLI のプロファイル(以下 `<メンバーアカウントのプロファイル>`)。provider と、state の移行の後の backend は、このプロファイルで動かす(`export AWS_PROFILE=<メンバーアカウントのプロファイル>`)。
- `org/` の最初の apply(`org/README.md` 3章)が済んでいること(基本設計書 5.5.1 の手順6の順)。

### 2.2 ランダムな8文字を決める
バケット名の末尾の8文字(英小文字と数字)を決める。S3 のバケット名はすべての AWS アカウントで重ならない必要があるため、推測されにくい値にする。例えば次のコマンドで作れる。
- bash:`LC_ALL=C tr -dc 'a-z0-9' < /dev/urandom | head -c 8; echo`
- PowerShell:`-join (1..8 | ForEach-Object { [char]((48..57) + (97..122) | Get-Random) })`(1文字ずつ選ぶため、同じ文字が重なることもある)

決めた値は、PR・Issue・コミットするファイルに書かない(CON-007)。一度 apply した後は変えない(変えるとバケットの置き換えになり、`prevent_destroy` で plan が止まる。9章)。最初の apply が、ほかのアカウントと名前が重なる等で失敗したときは、3章の4のとおり、先に作られたものを確かめてから扱いを決める(すぐに値を変えない)。

### 2.3 変数のファイル
1. `bootstrap/example.local.tfvars.example` を `bootstrap/bootstrap.local.tfvars` に写し、`<...>` を実際の値に置き換える。`*.local.tfvars` は `.gitignore` 済みで、コミットされない。
   - `member_account_id`:メンバーアカウントのID(provider の `allowed_account_ids`。ほかのアカウントのプロファイルでは plan が止まる)。
   - `management_account_id`・`organization_id`:管理アカウントのIDと組織ID(証跡の保存用バケットのポリシーに使う)。組織ID は `aws organizations describe-organization --query "Organization.Id" --profile <管理アカウントのプロファイル>` で確かめる。
   - `bucket_name_suffix`:2.2 で決めた8文字。
2. planファイルの保存期間(7日。要件定義書付録A)は `bootstrap/terraform.tfvars`(コミット済み)にあり、自動で読まれる。ここは変えない(変えるときは、先に要件定義書を改版する。CON-021)。`bootstrap.local.tfvars` にも書かない(書くと付録Aの値を上書きし、CI の照合では見つけられない)。

### 2.4 メンバーアカウントでの事前の確認
最初の apply の前に一度だけ行う。

1. **IAM Access Analyzer が既にないか。** 次の出力に、東京リージョンの分析器があるかを見る。
   ```
   aws accessanalyzer list-analyzers --region ap-northeast-1 --profile <メンバーアカウントのプロファイル>
   ```
   既に分析器(特に種類が `ACCOUNT` のもの)があれば、apply せずに作業を止め、扱い(手で作った分析器を消すか)を決める。`import` はしない。
2. **同じ名前のプレフィックスリストがないか。**
   ```
   aws ec2 describe-managed-prefix-lists --filters "Name=prefix-list-name,Values=project-01-shared-pl-operator" --region ap-northeast-1 --profile <メンバーアカウントのプロファイル>
   ```
   見つかったら、apply せずに作業を止める(名前は重なっても作れるが、SCP (iv) と SSM の公開値がどちらを指すか分からなくなる)。
3. アカウント単位の S3 のパブリックアクセスブロックと EBS の既定の暗号化は、既に画面で設定していても、そのまま apply してよい(同じ設定を上書きするだけで、`import` は要らない)。

## 3. 最初の apply(基本設計書 5.5.1 の手順6の中ほど)

state 用バケットはまだないため、最初は state をローカルに置く。`versions.tf` の backend は S3 のため、ローカルの backend に置き換える上書きのファイルを、コミットしない形で作る(`org/` と同じ方式)。

1. `bootstrap/backend_override.tf` を次の内容で作る(`*_override.tf` は `.gitignore` 済み)。
   ```hcl
   terraform {
     backend "local" {}
   }
   ```
2. 初期化する。`.terraform.lock.hcl` のハッシュと合わないプロバイダーは入らない。
   ```
   cd bootstrap
   terraform init "-lockfile=readonly"
   ```
3. plan を作り、内容を4章の一覧と照らして確かめる。plan のファイル `bootstrap.tfplan` は `.gitignore`(`*.tfplan`)済みで、コミットしない。
   ```
   terraform plan "-var-file=bootstrap.local.tfvars" "-out=bootstrap.tfplan"
   ```
   注記:
   - plan の画面には、バケット名(接尾辞を含む)が表示される。画面の写しを取らない・貼らない。
   - plan のファイルは、拡張子 `.tfplan` の名前(`bootstrap.tfplan`)にする。Claude Code の読み取りの拒否(`.claude/settings.json` の `Read(**/*.tfplan)`)は拡張子 `.tfplan` に当たり、拡張子のない名前には当たらない。
   - plan のファイルには、sensitive の変数(`member_account_id`・`management_account_id`・`organization_id`)の値と state の写しが平文で入る。画面の `(sensitive value)` は表示を隠すだけである。
   - 拒否で止まるのは、Claude Code の Read 等の道具と、`terraform show` 等の読み出しである。Bash のほかのコマンドやスクリプトでの読み取りは止まらない(`docs/detailed-design/cicd.md` 8.3 の限界)。そのため、plan のファイルを作ってから消すまでは、Claude Code を動かさない(自動モードに限らない)。万一この間に Claude Code から plan のファイルを読む操作の確認が出たら、運用者は断る。
   - plan のファイルは `bootstrap.tfplan` 以外の名前にしない。`terraform show -json` 等で JSON に書き出さない(書き出したファイルは読み取りの拒否に当たらない)。拡張子のない `tfplan` などの plan のファイルが `bootstrap/` に残っていれば消す(`.gitignore` 済みだが、残さない)。
   - この手順書のコマンドの例は、`-xxx=…` の形の引数を引用符で囲んで書いている(例:`terraform plan "-var-file=bootstrap.local.tfvars" "-out=bootstrap.tfplan"`)。PowerShell では、囲まないと「Too many command line arguments」になるため、引用符を外さない。この書き方は bash でもそのまま動く。
   - sensitive の変数を含む属性は、plan で `(sensitive value)` と表示される。証跡の保存用バケットのポリシー(`aws_s3_bucket_policy.this["trail"]`)が当たる。SSM の公開値の値(`value`)も、provider が sensitive として扱うため表示されない。これらの中身は PR の差分(`bootstrap/s3.tf`・`bootstrap/ssm.tf`)で確かめ、バケットポリシーは apply の後に5でも確かめる。

   4章の一覧と食い違うときは、apply せず、`bootstrap.tfplan` を消してから、作業を止めて Claude Code の側に伝える(作り直すときは、この3の plan からやり直す)。
4. apply する。保存した plan の apply は確認を求めずに適用されるため、3の確認が済んでから行う。
   ```
   terraform apply bootstrap.tfplan
   ```
   apply の後、`bootstrap.tfplan` を消す。apply が失敗したときも消す(その後の扱いは、次の「apply が途中で失敗したとき」のとおり)。

   **apply が途中で失敗したとき**(バケット名がほかのアカウントと重なった、API が設定を受け付けなかった等):
   1. 次で、既に作られたもの(ローカルの state に入ったもの)を確かめる。一覧は自分の画面で見るだけにし、貼らない。
      ```
      terraform state list
      ```
   2. 何も作られていなければ、原因(重なったときは、2.2 の値を別の値にする)を直して、3の plan からやり直す。
   3. 1つでも作られていれば、接尾辞を変えず、作業を止めて Claude Code の側に伝える(エラーの種類と、作られたリソースの種類と数だけを伝え、名前・ID は伝えない)。接尾辞を変えると、作られたバケットが置き換えの対象になり、`prevent_destroy` で plan が止まるか、Terraform の外に残る。どうするかは運用者が判断する。ローカルの state(`terraform.tfstate`)は消さずに残す。
5. **バケットポリシーを読んで確かめる。** plan では証跡の保存用バケットのポリシーが `(sensitive value)` と表示されるため、apply の後に、運用者が PC で4つのバケットのポリシーを読み、次のとおりかを確かめる。出力にはアカウントID・組織ID・バケット名が入るため、自分の画面で見るだけにし、貼らない(画面の写しも取らない)。
   ```
   aws s3api get-bucket-policy --bucket <バケット名> --query Policy --output text --region ap-northeast-1 --profile <メンバーアカウントのプロファイル>
   ```
   - `tfstate`・`tfplan`・`appdata`:文は1つ(`DenyInsecureTransport`)。主体 `*`、操作 `s3:*`、条件 `aws:SecureTransport` が `false`。
   - `trail`:文は5つ。`DenyInsecureTransport`(同上)、`AWSCloudTrailAclCheck`(主体 `cloudtrail.amazonaws.com`、`s3:GetBucketAcl`)、`AWSCloudTrailWrite`・`AWSCloudTrailOrganizationWrite`(主体 `cloudtrail.amazonaws.com`、`s3:PutObject`、対象が `AWSLogs/<管理アカウントID>/*` と `AWSLogs/<組織ID>/*`、条件 `s3:x-amz-acl` と `aws:SourceArn`)、`DenyPutObjectExceptOrganizationTrail`(主体 `*`、`s3:PutObject`、対象がオブジェクト全体、条件 `StringNotEquals` の `aws:SourceArn`)。
   - `aws:SourceArn` の値が、4つの文(許可3つと拒否1つ)ですべて同じで、`arn:aws:cloudtrail:ap-northeast-1:<管理アカウントID>:trail/project-01-shared-trail-org` の形であること。アカウントID が管理アカウントのものであること(メンバーアカウントのものではない)。

   食い違うときは、作業を止めて Claude Code の側に伝える(どの文のどの項目が違うかだけを伝え、値は伝えない)。
6. 続けて5章(state の移行)を行う。ローカルの state には、sensitive の値(アカウントID・組織ID)が平文で入っているため、残さない。

## 4. 期待する plan(最初の apply)

- 末尾の行が `Plan: 35 to add, 0 to change, 0 to destroy.` である。内訳は次のとおり。

| リソース | 数 | 確かめること |
|---|---|---|
| `aws_s3_bucket.this` | 4 | キーが `tfstate`・`tfplan`・`appdata`・`trail` で、`bucket` が `project-01-shared-s3-<キー>-<2.2 の8文字>`。`force_destroy` が `false` |
| `aws_s3_bucket_versioning.this` | 4 | `status = "Enabled"` |
| `aws_s3_bucket_server_side_encryption_configuration.this` | 4 | `sse_algorithm = "AES256"`(SSE-S3) |
| `aws_s3_bucket_public_access_block.this` | 4 | 4つの設定がすべて `true` |
| `aws_s3_bucket_ownership_controls.this` | 4 | `object_ownership = "BucketOwnerEnforced"` |
| `aws_s3_bucket_policy.this` | 4 | `tfstate`・`tfplan`・`appdata` は、文 `DenyInsecureTransport`(`aws:SecureTransport` が `false` の `s3:*` を拒否)だけ。`trail` は `(sensitive value)` と表示される(3章の3の注記。中身は apply の後に3章の5で確かめる) |
| `aws_s3_bucket_lifecycle_configuration.tfstate` | 1 | 規則1つ。過去のバージョンの期限切れで `newer_noncurrent_versions = 30`・`noncurrent_days = 1` |
| `aws_s3_bucket_lifecycle_configuration.tfplan` | 1 | 規則2つ。どちらも `prefix = "plans/"`。1つは `days = 7` と過去のバージョンの `noncurrent_days = 1`、もう1つは `expired_object_delete_marker = true` |
| `aws_s3_bucket_lifecycle_configuration.appdata` | 1 | 規則1つ。バケット全体。過去のバージョンの期限切れで `noncurrent_days = 30` だけ(現行のバージョンの期限切れ `expiration` はない) |
| `aws_s3_bucket_lifecycle_configuration.trail` | 1 | 規則2つ。バケット全体。1つは `days = 365` と過去のバージョンの `noncurrent_days = 1`、もう1つは `expired_object_delete_marker = true` |
| `aws_s3_account_public_access_block.this` | 1 | 4つの設定がすべて `true` |
| `aws_ebs_encryption_by_default.this` | 1 | `enabled = true` |
| `aws_accessanalyzer_analyzer.external_access` | 1 | `type = "ACCOUNT"`。名前は仮の `project-01-shared-analyzer-external-access`(`prevent_destroy` を付けていない。9章) |
| `aws_ec2_managed_prefix_list.operator` | 1 | 名前 `project-01-shared-pl-operator`、`address_family = "IPv4"`、`max_entries = 2`。エントリ(`entry`)を書いていない |
| `aws_ssm_parameter.public` | 3 | キーが上の3つのパスで、`type = "String"`(値は表示されない。3章の3の注記) |

- planファイル用バケットの `drift/`・`costs/` のライフサイクルはない(v1.3 で決める)。
- planファイル用バケットの `plans/` は、7日で通常の取得では見つからなくなるが、過去のバージョンが実際に消えるのは、S3 のライフサイクルの処理の遅れのため、7日の後さらに1〜2日ほど後になる(運用者が受け入れた。付録Aの7日は変えない。`docs/detailed-design/security.md` 11.3)。
- 消されるもの・置き換えられるものがない。

## 5. state の移行(手順6の中ほど)

最初の apply で state 用バケットができたら、`bootstrap/` の state を `bootstrap/aws-infra-01/terraform.tfstate` に移す(基本設計書 5.5.1、CON-022)。

1. state 用バケットの名前を、自分の画面で確かめる(PR・Issue に貼らない)。出力 `bucket_names` の `tfstate` の値である。
   ```
   terraform output bucket_names
   ```
2. `bootstrap/backend.hcl` を次の内容で作る(`.gitignore` 済み。コミットしない)。
   ```hcl
   bucket  = "<state 用バケット名>"
   profile = "<メンバーアカウントのプロファイル>"
   ```
   キー・リージョン・ロックの方式は `versions.tf` にある。
3. `bootstrap/backend_override.tf` を消す。
4. state を移す。確認を求められたら `yes` と答える。
   ```
   terraform init -migrate-state "-backend-config=backend.hcl" "-lockfile=readonly"
   ```
5. 次の plan で「変更なし」(`No changes.`)となることを確かめる。
   ```
   terraform plan "-var-file=bootstrap.local.tfvars"
   ```
6. 移した後、`bootstrap/` に残ったローカルの `terraform.tfstate` と `terraform.tfstate.backup` を消す(`.gitignore` 済みだが、残さない)。

## 6. org/ の state の移行と再 apply へ進む

続けて、`org/README.md` の 5.1(`org/` の state の移行)と 5.2(組織の証跡・`bootstrap/` の保護・Budget Action を加える再 apply)を行う。そこで使う値は、`bootstrap/` で次の出力を自分の画面で見て写す(PR・Issue に貼らない)。

| `org/` で使う値 | `bootstrap/` の出力 |
|---|---|
| `org/backend.hcl` の `bucket`(5.1) | `terraform output bucket_names` の `tfstate` |
| `organization_trail_bucket_name`(5.2) | `terraform output -raw organization_trail_bucket_name` |
| `bootstrap_bucket_names`(5.2。4つ) | `terraform output bucket_names` の4つ(`org/example.local.tfvars.example` の順に、`tfstate`・`tfplan`・`appdata`・`trail`) |
| `operator_prefix_list_id`(5.2) | `terraform output -raw operator_prefix_list_id` |

- `bootstrap/` の出力は、メンバーアカウントのプロファイルで読む(state がメンバーアカウントのバケットにあるため)。
- 組織の証跡のログが証跡の保存用バケットに届くか(`org/README.md` 5.2 の4)は、このモジュールのバケットポリシーが組織の証跡からの書き込みを受け付けるかの確認を兼ねる(`docs/detailed-design/security.md` 11.10)。特に、組織の証跡以外の書き込みを拒否する文 `DenyPutObjectExceptOrganizationTrail` の条件を誤ると、組織の証跡の書き込みも止まるため、この文があってもログが届くことを必ず確かめる。届かないときは、作業を止めて Claude Code の側に伝える。

## 7. プレフィックスリストのエントリの登録と、OPEN-022 の確認(手順7)

エントリ(運用者の自宅の IP アドレス)は Terraform で持たず、運用者が登録する(`ignore_changes`。FR-INFRA-002)。`org/README.md` 5.2 の再 apply(SCP (iv) でプレフィックスリストを守る)の後に行う。この章の画面には自宅の IP アドレスが表示されることがあるため、画面の写しを取らない・貼らない。

1. プレフィックスリストの ID を、自分の画面に出す(貼らない)。以下の `<プレフィックスリストID>` は、この値である。
   ```
   terraform output -raw operator_prefix_list_id
   ```
2. 今の版を確かめる。
   ```
   aws ec2 describe-managed-prefix-lists --prefix-list-ids <プレフィックスリストID> --query "PrefixLists[0].Version" --region ap-northeast-1 --profile <メンバーアカウントのプロファイル>
   ```
3. エントリを加える。`Description` に個人を特定できる情報を書かない。最大のエントリ数は2である。
   ```
   aws ec2 modify-managed-prefix-list --prefix-list-id <プレフィックスリストID> --current-version <2の版> --add-entries "Cidr=<自宅のIPアドレス>/32,Description=operator" --region ap-northeast-1 --profile <メンバーアカウントのプロファイル>
   ```
   - 引用符は、カンマを含む引数を PowerShell で配列として扱わせないためである(3章の3の注記の引用符と同じ考え方)。
   - このコマンドの引数の IP アドレスは、シェルの履歴に残る。登録の後に履歴から消す。bash では `history` で番号を確かめて `history -d <番号>` を行い、`~/.bash_history` に書き込まれていればその行も消す。PowerShell では、`(Get-PSReadLineOption).HistorySavePath` のファイルからその行を消し、`Clear-History` で今のセッションの履歴も消す。
   - 履歴に残したくなければ、コマンドの代わりに、メンバーアカウントの VPC の画面(マネージドプレフィックスリスト → `project-01-shared-pl-operator` → プレフィックスリストを変更)でエントリを加えてもよい。
4. **plan にエントリの値が出ないか(AC-FR-INFRA-002-04)。** plan を作り(ファイルに保存しない)、「変更なし」であることと、画面のどこにも自宅の IP アドレス(`entry` の `cidr`)が表示されないことを確かめる。「Objects have changed outside of Terraform」の欄も見る。
   ```
   terraform plan "-var-file=bootstrap.local.tfvars"
   ```
   - 自宅の IP アドレスが表示されたときは、5(`apply -refresh-only`)・6に進まない。7のとおり「表示された」とだけ記録し、作業を止めて Claude Code の側に伝える(値は伝えない)。5・6は、4で表示されなかったときだけ行う。
5. **state にエントリを取り込む。** plan は state を書き換えないため、state に入るかを確かめる前に、`-refresh-only` で AWS の今の値を state に取り込む。
   ```
   terraform apply -refresh-only "-var-file=bootstrap.local.tfvars"
   ```
   - 承認を求められたら、表示された内容を確かめてから `yes` と答える。変わるものが `aws_ec2_managed_prefix_list.operator` の `entry`(と版)だけでないときは、`yes` と答えず、作業を止めて Claude Code の側に伝える。
   - この画面にも、自宅の IP アドレスが表示されることがある(画面の写しを取らない・貼らない)。
6. **state にエントリが入るか(要件定義書 OPEN-022。基本設計書 5.5.2)。** 次を実行し、`entry` の `cidr` に自宅の IP アドレスが表示されるかを見る。
   ```
   terraform state show aws_ec2_managed_prefix_list.operator
   ```
7. 4と6の結果は、運用者が自分で `reviews/phase0-negative-tests.md` に記録する(Claude Code はこのファイルを作成・編集しない。共通安全ルール S4)。記録するのは「表示された・表示されない」「含まれる・含まれない」だけとし、IP アドレスの値は、どこにも書かない(画面の写しも貼らない)。4で表示されたときは、5・6を行わずに、作業を止めて Claude Code の側に伝える(4の注記のとおり。値は伝えない)。4で表示されず、5・6を行って6で含まれたときも、作業を止めて Claude Code の側に伝える(6で含まれるときの扱いは、基本設計書 5.5.2 のとおり、運用者が NFR-SEC-016(2) の例外として判断し、リスクの一覧に加える)。

- 自宅の IP アドレスが変わったときは、2・3と同じ方法で、`--remove-entries "Cidr=<古いIPアドレス>/32"` と `--add-entries` で入れ替える(履歴の扱いも3と同じ)。

## 8. 2回目以降の apply

`bootstrap/` を変える PR がマージされた後は、運用者の PC で main を取り込み、次を行う(state は移行済みのため、`backend_override.tf` は作らない)。

1. `terraform init "-backend-config=backend.hcl" "-lockfile=readonly"`
2. `terraform plan "-var-file=bootstrap.local.tfvars" "-out=bootstrap.tfplan"` で、PR の説明のとおりの変更だけが出ることを確かめる(plan のファイルの名前と扱い、PowerShell での引数の書き方、sensitive の値の表示は、3章の3の注記のとおり)。
3. `terraform apply bootstrap.tfplan` の後、`bootstrap.tfplan` を消す(失敗したときも消す)。

## 9. 破棄の防止(`prevent_destroy`)と、外すときの手順

SSM の公開値と IAM Access Analyzer を除く、このモジュールのすべてのリソース(4つのバケットとその設定・ライフサイクル、アカウント単位の S3 のパブリックアクセスブロック、EBS の既定の暗号化、プレフィックスリスト)に、`prevent_destroy = true` を付けている。誤った destroy や置き換え(バケット名の接尾辞の変更等)で、state・証跡のログ・退避のデータを失うことや、守りの設定が気付かれないまま外れることを防ぐためである(`org/` と同じ考え方。`docs/detailed-design/security.md` 11.1)。

- plan がこれらの破棄や置き換えを含むと、`Instance cannot be destroyed` のエラーで止まる。このエラーが出たら apply せず、作業を止めて Claude Code の側に伝える。
- `prevent_destroy` を付けていない SSM の公開値(`aws_ssm_parameter.public`)と IAM Access Analyzer(`aws_accessanalyzer_analyzer.external_access`)は、破棄や置き換えが plan に出ても Terraform は止まらない。PR の説明にそのことが書かれていなければ apply せず、`bootstrap.tfplan` を消してから、作業を止めて Claude Code の側に伝える。
- IAM Access Analyzer は、名前が仮の間は `prevent_destroy` を付けていない(消されても同じ設定で作り直せるため。運用者の決定)。決まった名前に変えると置き換えになり、その PR の説明に置き換えを書く。
- 外すとき(名前の変更、片付け)は、次の順に行う。コードを手元だけで書き換えて apply しない。
  1. Claude Code の側が、対象の `prevent_destroy = true` の行を消す(または対象を変える)PR を作る。PR の説明に、どのリソースの守りを外すか、なぜかを書く。
  2. 運用者が PR を確かめ、承認してマージする。
  3. 運用者の PC で main を取り込み、plan で、破棄・置き換えされるものが PR の説明のとおりであることを確かめてから apply する。
  4. 守りを戻す必要があれば、`prevent_destroy = true` を戻す PR を、同じ手順で出す。
- バケットに中身があると、`prevent_destroy` を外してもバケットの削除は失敗する(`force_destroy` を付けていないため)。中身を消すときは、証跡の保存用バケットのログの削除が SCP (iv) の `DenyTrailLogDeletion` で拒否されることにも注意する(`org/README.md` 5.2)。
