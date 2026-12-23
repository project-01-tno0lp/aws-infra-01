# org/(管理アカウントの構成)

管理アカウントの SCP・予算・Budget Action・予算の通知用のトピック・組織の証跡を管理するルートモジュールである(要件定義書 FR-INFRA-001、基本設計書 5.5)。運用者が自分の PC から plan・apply する。CI は `org/` を plan・apply しない(`terraform-check` の検査だけを行う)。設計は `docs/detailed-design/security.md`(1章「`org/` の方針」から10章まで)による。

このファイルにアカウント固有の値(アカウントID・ARN・メールアドレス・バケット名・組織ID)を書かない。手順の中では `<管理アカウントID>` のような置き換え用の表記にする。plan の全文・出力の値・state の中身を PR・Issue に貼らない(共通安全ルール S2)。

## 1. 管理するものと、管理しないもの

| 管理する(Terraform) | 管理しない |
|---|---|
| ガードレールの SCP 4つ(`project-01-shared-scp-region-limit`・`-protect-trail`・`-deny-leave-org`・`-protect-bootstrap`)と、メンバーアカウントへの付け先 | 組織そのもの、メンバーアカウント、IAM Identity Center のユーザー・許可セット(運用者の決定。組織はデータソースで読むだけ。メンバーアカウントのIDと運用者の許可セット名は変数で受け取る) |
| Budget Action で付ける SCP `project-01-shared-scp-deny-bedrock`(`bedrock:InvokeModel*`・`bedrock:ApplyGuardrail` を拒否する。Terraform では付けない) | AWS が作成した SCP `DenyLeaveAndCloseAccount`(ADR-0036。7章) |
| 予算 `project-01-shared-budget-monthly-total`・`project-01-shared-budget-daily-total` | 予算 `project-01-shared-budget-monthly-bedrock`(AWS CLI で作成する。4章) |
| 予算の通知用のトピック `project-01-shared-sns-budget-alerts` とメールの購読 | CloudTrail の信頼されたアクセスの有効化(運用者が手で行う。2.3) |
| Budget Action と、その実行ロール `project-01-shared-role-budget-action` | |
| 組織の証跡 `project-01-shared-trail-org`(変数で作成するかを切り替える) | |

## 2. 準備

### 2.1 使うもの
- Terraform(`versions.tf` の `required_version` を満たす版)と AWS CLI v2(4章で Bedrock の予算を作成できることは、2.44.0 以上で確認済み。4章の冒頭の注記)。
- 管理アカウントの運用者の許可セットの AWS CLI のプロファイル(以下 `<管理アカウントのプロファイル>`)。provider はこのプロファイルで動かす(`export AWS_PROFILE=<管理アカウントのプロファイル>`)。
- state の移行後(5章)は、メンバーアカウントの運用者の許可セットのプロファイル(以下 `<メンバーアカウントのプロファイル>`)も使う。state 用バケットはメンバーアカウントにあるため、backend はこのプロファイルで読み書きする(基本設計書 5.5.1)。

### 2.2 変数のファイル
1. `org/example.local.tfvars.example` を `org/org.local.tfvars` にコピーし、`<...>` を実際の値に置き換える。`*.local.tfvars` は `.gitignore` 済みで、コミットされない。
2. 予算の金額としきい値は `org/terraform.tfvars`(コミット済み。要件定義書付録Aの値)にあり、自動で読まれる。ここは変更しない(変更する場合は、先に要件定義書を改版する。CON-021)。
3. `org.local.tfvars` に予算の金額・しきい値を書かない。書くと `terraform.tfvars` の付録Aの値を上書きし、CI の照合(`config/operator-values.yaml`)では見つけられない。

### 2.3 管理アカウントでの事前の確認と設定
次は、最初の apply の前に一度だけ行う。

1. **SCP が有効か。** 次の出力の `PolicyTypes` に、`SERVICE_CONTROL_POLICY` が `ENABLED` で含まれることを確認する。
   ```
   aws organizations list-roots --profile <管理アカウントのプロファイル>
   ```
2. **既存の予算と名前がぶつからないか。** 管理アカウントに手で作成した予算があれば、名前を一覧にする。
   ```
   aws budgets describe-budgets --account-id <管理アカウントID> --query "Budgets[].BudgetName" --profile <管理アカウントのプロファイル>
   ```
   `project-01-shared-budget-monthly-total`・`project-01-shared-budget-daily-total`・`project-01-shared-budget-monthly-bedrock` のいずれかと同じ名前があれば、apply せずに作業を停止し、扱い(手で作成した予算を削除するか、名前を変更するか)を決める。`import` はしない。名前の違う手作りの予算は、そのまま残してよい(同じ費用で別のアラートが届くことになる)。
3. **CloudTrail の信頼されたアクセスの有効化**(運用者の決定。組織の証跡を作成する前に要る)。
   ```
   aws organizations enable-aws-service-access --service-principal cloudtrail.amazonaws.com --profile <管理アカウントのプロファイル>
   ```
   成功しても何も出力されない。有効になったことは、次の出力に `cloudtrail.amazonaws.com` が含まれることで確認する。
   ```
   aws organizations list-aws-service-access-for-organization --profile <管理アカウントのプロファイル>
   ```
4. **SCP (iv) の例外のパターンが、運用者のロールに当たるか。** (iv) は、`arn:aws:iam::*:role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_<運用者の許可セット名>_*` に当たるロール以外による `bootstrap/` の変更を拒否する。このパターンは、`sso.amazonaws.com/` の後にもう1つの階層(リージョン等)があることを前提にしている。IAM Identity Center のホームリージョンによっては、この階層がない。
   1. メンバーアカウントで、運用者の許可セットのロールのパスを見る。
      ```
      aws iam list-roles --path-prefix /aws-reserved/sso.amazonaws.com/ --query "Roles[].Path" --profile <メンバーアカウントのプロファイル>
      ```
   2. 運用者の許可セットのロールのパスが `/aws-reserved/sso.amazonaws.com/<1つの階層>/` の形であれば、パターンに当たる。`/aws-reserved/sso.amazonaws.com/` の直下(階層がない)であれば当たらない。当たらない場合は apply せず、作業を停止して Claude Code の側に伝える(パターンを修正する PR を作成する)。当たらないまま付けると、運用者の `bootstrap/` の apply も拒否される。
   3. 付けた後に当たらないと分かった場合は、管理アカウントで (iv) の SCP をメンバーアカウントから外し(`aws organizations detach-policy --policy-id <protect-bootstrap の SCP の ID> --target-id <メンバーアカウントID> --profile <管理アカウントのプロファイル>`。ID は `terraform output guardrail_policy_ids` で確認する)、パターンを修正する PR を待つ。管理アカウントには SCP が効かないため、外す操作は拒否されない。外した後の `org/` の plan には付け直しが出るので、修正するまで apply しない。
   - あわせて、運用者の許可セットの名前の後ろに `_` を続けた名前(`<運用者の許可セット名>_...`)の、別の許可セットを作成しない。パターンの末尾の `_*` に当たり、その許可セットにも例外が広がるためである(許可セット名自体の `_` は、変数の検査で停止する)。

## 3. 最初の apply(基本設計書 5.5.1 の手順6の前半)

state 用バケットはまだないため、最初は state をローカルに置く。`versions.tf` の backend は S3 のため、ローカルの backend に置き換える上書きのファイルを、コミットしない形で作成する。

1. `org/backend_override.tf` を次の内容で作成する(`*_override.tf` は `.gitignore` 済み)。
   ```hcl
   terraform {
     backend "local" {}
   }
   ```
2. 初期化する。`.terraform.lock.hcl` のハッシュと合わないプロバイダーは入らない。
   ```
   cd org
   terraform init "-lockfile=readonly"
   ```
3. plan を作成し、内容を確認する。plan のファイル `org.tfplan` は `.gitignore`(`*.tfplan`)済みで、コミットしない。
   ```
   terraform plan "-var-file=org.local.tfvars" "-out=org.tfplan"
   ```
   注記:
   - plan のファイルは、拡張子 `.tfplan` の名前(`org.tfplan`)にする。Claude Code の読み取りの拒否(`.claude/settings.json` の `Read(**/*.tfplan)`)は拡張子 `.tfplan` に当たり、拡張子のない名前には当たらない。
   - plan のファイルには、sensitive の変数(`budget_alert_email`・`management_account_id`・`member_account_id`)の値と state の複製が平文で入る。画面の `(sensitive value)` は表示を隠すだけである。
   - 拒否で停止するのは、Claude Code の Read 等のツールと、`terraform show` 等の読み出しである。Bash のほかのコマンドやスクリプトでの読み取りは停止しない(`docs/detailed-design/cicd.md` 8.3 の限界)。そのため、plan のファイルを作成してから削除するまでは、Claude Code を動かさない(自動モードに限らない)。万一この間に Claude Code から plan のファイルを読む操作の確認が出たら、運用者は断る。
   - plan のファイルは `org.tfplan` 以外の名前にしない。`terraform show -json` 等で JSON に書き出さない(書き出したファイルは読み取りの拒否に当たらない)。拡張子のない `tfplan` などの plan のファイルが `org/` に残っていれば削除する(`.gitignore` 済みだが、残さない)。
   - この手順書のコマンドの例は、`-xxx=…` の形の引数を引用符で囲んで書いている(例:`terraform plan "-var-file=org.local.tfvars" "-out=org.tfplan"`)。PowerShell では、囲まないと「Too many command line arguments」になるため、引用符を外さない。この書き方は bash でもそのまま動く。
   - sensitive の変数を含む属性は、plan で `(sensitive value)` と表示される。予算の通知用のトピックのポリシー、Budget Action の実行ロールの信頼ポリシー(`org/budget_action.tf`)、予算の絞り込みの値(`org/budgets.tf`)、Budget Action の対象(`target_ids`)、SCP の付け先(`target_id`。`org/scp.tf`)が当たる。これらの中身は PR の差分(`org/` の `.tf`)で確認する。`(sensitive value)` の項目に変更のフラグ(`~`)が出た場合は、PR の差分にその変更があることを確認する。差分にない場合は apply せず、`org.tfplan` を削除してから、作業を停止して Claude Code の側に伝える。

   確認すること:
   - 作成されるもの:SCP 5つ(ガードレール4つと deny-bedrock)、メンバーアカウントへの付け先4つ、予算2つ、トピックとそのポリシーとメールの購読、実行ロールとそのポリシー。組織の証跡と Budget Action は作成されない。付け先の ID は plan に表示されないため、PR の差分(`org/scp.tf`)で確認する。
   - `region-limit` の文が2つ(第3の文 `DenyBedrockInvokeOtherModels` がない)。手順8bまで付けない(基本設計書 5.5.1)。
   - `protect-bootstrap` の文が、固定の5つ(`ProtectBootstrapRoles`・`ProtectBootstrapPolicies`・`ProtectGitHubOidcProvider`・`ProtectEnvLockTable`・`ProtectChangeNotifyTopic`)だけである。バケットとプレフィックスリストの文、証跡のログの削除を拒否する文 `DenyTrailLogDeletion` がない(5.2 で加える)。
   - 予算の金額(35・4 USD)、しきい値、絞り込み(メンバーアカウントだけ。2つとも料金の種類 `RECORD_TYPE` の `Credit`・`Refund` を除外。月額予算(全体)は、あわせて `Amazon Registrar` を除外)。絞り込みのうちメンバーアカウントの ID を含む値は plan に表示されないため、PR の差分(`org/budgets.tf`)と、apply の後の予算の画面(6)で確認する。
   - 削除されるもの・置き換えられるものがない(`prevent_destroy` を付けていない対象の扱いは10章)。

   この一覧と食い違うときは、apply せず、`org.tfplan` を削除してから、作業を停止して Claude Code の側に伝える(再作成する場合は、この3の plan から再実行する)。
4. apply する。保存した plan の apply は確認を求めずに適用されるため、3の確認が済んでから行う。
   ```
   terraform apply org.tfplan
   ```
   apply の後、`org.tfplan` を削除する。apply が失敗したときも削除する(再作成する場合は、3の plan から再実行する)。
5. 届いたメールで、予算の通知用のトピックの購読を承認する。
6. 管理アカウントの予算の画面(AWS Billing and Cost Management の「予算」)で、`project-01-shared-budget-monthly-total` と `project-01-shared-budget-daily-total` を開き、絞り込みの除外に、料金の種類の `Credit` と `Refund` が出ていることを確認する(月額予算(全体)は、`Amazon Registrar` の除外も出ていること)。出ていない場合は、作業を停止して Claude Code の側に伝える(クレジットで費用が相殺されると、実績が小さく出て通知が届かないため)。

## 4. Bedrock の予算を AWS CLI で作成する

Bedrock の予算は、プロダクト属性 `provider = Anthropic` で絞る(基本設計書 4.2.1)。この絞り込みを Terraform の AWS プロバイダーでは設定できない(0.3 の U-03。確認した版と根拠は `docs/detailed-design/security.md` 4.1)ため、運用者が AWS CLI で作成する。3章の apply の後に行う(通知先のトピックが必要なため)。

この予算は、運用者がこの章の手順で作成済みである(2026-12-15)。この章は、再作成する場合の手順として残す。

- AWS CLI の版:2.44.0 以上で確認済みである(運用者の報告。2026-12-15。2.35.6 では、`FilterExpression` の `ProductAttributes` が CLI のローカルの検査(ParamValidation)で拒否され、2.44.0 に上げると通った)。`aws --version` で版を確認する。2.44.0 より前の版は、ParamValidation で拒否されたら 2.44.0 以上に上げる。
- この章のコマンドの例は、カンマを含む引数(`--resource-tags` の `Key=…,Value=…` と、`--notification` の `NotificationType=…,…`)を引用符(`"…"`)で囲んで書いている。PowerShell ではカンマが配列の区切りとして扱われるため、引用符を外さない(3章の3の注記の引用符と同じ考え方)。この書き方は bash でもそのまま動く。

1. 予算の通知用のトピックの ARN を、自分の画面で確認する(PR・Issue に貼らない)。
   ```
   terraform output -raw budget_alerts_topic_arn
   ```
2. リポジトリの外の作業用のディレクトリに、次の2つのファイルを作成する。`<予算の通知用トピックの ARN>` を、1の値に置き換える。リポジトリの中に置かない(ARN にアカウントIDが含まれるため)。

   `bedrock-budget.json`
   ```json
   {
     "BudgetName": "project-01-shared-budget-monthly-bedrock",
     "BudgetLimit": { "Amount": "15", "Unit": "USD" },
     "TimeUnit": "MONTHLY",
     "BudgetType": "COST",
     "Metrics": ["UnblendedCost"],
     "FilterExpression": {
       "And": [
         { "ProductAttributes": { "Key": "provider", "Values": ["Anthropic"], "MatchOptions": ["EQUALS"] } },
         { "Not": { "Dimensions": { "Key": "RECORD_TYPE", "Values": ["Credit", "Refund"] } } }
       ]
     }
   }
   ```
   料金の種類 `RECORD_TYPE` の `Credit`・`Refund` の除外は、Terraform で作成する2つの予算と同じである(`org/budgets.tf` の `budget_excluded_record_types`)。`CostTypes` は使わない(`FilterExpression` と `Metrics` の組と同時に使えないため)。

   `bedrock-notifications.json`
   ```json
   [
     {
       "Notification": { "NotificationType": "ACTUAL", "ComparisonOperator": "GREATER_THAN", "Threshold": 80, "ThresholdType": "PERCENTAGE" },
       "Subscribers": [{ "SubscriptionType": "SNS", "Address": "<予算の通知用トピックの ARN>" }]
     },
     {
       "Notification": { "NotificationType": "ACTUAL", "ComparisonOperator": "GREATER_THAN", "Threshold": 100, "ThresholdType": "PERCENTAGE" },
       "Subscribers": [{ "SubscriptionType": "SNS", "Address": "<予算の通知用トピックの ARN>" }]
     }
   ]
   ```
   金額(15 USD)としきい値(実績80%・100%)は、要件定義書付録Aの値である。作成する前に `org/terraform.tfvars` の `budget_monthly_bedrock_usd`・`budget_monthly_bedrock_actual_thresholds` を見て、上の JSON をその値に合わせる(違うと、5.2 の Budget Action の plan が失敗する)。
3. 予算を作成する。Terraform の外で作成するため、タグ `ManagedBy` は `manual` にする(基本設計書 5.10.3)。
   ```
   aws budgets create-budget --account-id <管理アカウントID> --budget file://bedrock-budget.json --notifications-with-subscribers file://bedrock-notifications.json --resource-tags "Key=Project,Value=project-01" "Key=Environment,Value=shared" "Key=ManagedBy,Value=manual" "Key=Repository,Value=aws-infra-01" --profile <管理アカウントのプロファイル>
   ```
4. 作成した予算を確認する。
   ```
   aws budgets describe-budget --account-id <管理アカウントID> --budget-name project-01-shared-budget-monthly-bedrock --profile <管理アカウントのプロファイル>
   aws budgets describe-notifications-for-budget --account-id <管理アカウントID> --budget-name project-01-shared-budget-monthly-bedrock --profile <管理アカウントのプロファイル>
   aws budgets describe-subscribers-for-notification --account-id <管理アカウントID> --budget-name project-01-shared-budget-monthly-bedrock --notification "NotificationType=ACTUAL,ComparisonOperator=GREATER_THAN,Threshold=80,ThresholdType=PERCENTAGE" --profile <管理アカウントのプロファイル>
   aws budgets describe-subscribers-for-notification --account-id <管理アカウントID> --budget-name project-01-shared-budget-monthly-bedrock --notification "NotificationType=ACTUAL,ComparisonOperator=GREATER_THAN,Threshold=100,ThresholdType=PERCENTAGE" --profile <管理アカウントのプロファイル>
   ```
   期待する値:

   | 項目 | 期待する値 |
   |---|---|
   | `BudgetLimit` | 金額 15(`15.0` 等の表記でよい)、単位 `USD` |
   | `TimeUnit`・`BudgetType` | `MONTHLY`・`COST` |
   | `Metrics` | `["UnblendedCost"]` |
   | `FilterExpression` | `And` の中に次の2つだけがある。他の絞り込みがない |
   | `FilterExpression.And` の1つ目 | `ProductAttributes` の `Key` が `provider`、`Values` が `["Anthropic"]`、`MatchOptions` が `["EQUALS"]` |
   | `FilterExpression.And` の2つ目 | `Not` の `Dimensions` の `Key` が `RECORD_TYPE`、`Values` が `["Credit", "Refund"]` |
   | 予算の画面 | 管理アカウントの予算の画面で、この予算の絞り込みの除外に、料金の種類の `Credit` と `Refund` が出ている |
   | 通知 | `describe-notifications-for-budget` で2件。どちらも `ACTUAL`・`GREATER_THAN` で、しきい値が 80 と 100。割合(`PERCENTAGE`)であることは、下の注記のとおり、通知先の行の確認方法と予算の画面で確認する |
   | 通知先 | `describe-subscribers-for-notification`(`ThresholdType=PERCENTAGE` を指定)で、各通知に、予算の通知用のトピック(1の ARN)の `SNS` の購読者が1つだけ見つかる(上のコマンドの例の `Threshold=80` と `Threshold=100` の2行で確認する) |
   | 予算の画面のアラート | 実績の 80% と 100% の2つ(割合で表示される) |

   タグは手順4では確認しない。

   注記:割合のしきい値の通知は、`describe-notifications-for-budget` の応答に `ThresholdType` が含まれない(Terraform で作成した月額予算(全体)も同じ。運用者の確認。2026-12-15)。そのため、応答に `ThresholdType` がないことは誤りではない。割合かどうかは、`describe-subscribers-for-notification` に `ThresholdType=PERCENTAGE` を指定して購読者が見つかることと、予算の画面のアラートの表示で確認する。

   違うときは、予算を削除して(`aws budgets delete-budget --account-id <管理アカウントID> --budget-name project-01-shared-budget-monthly-bedrock --profile <管理アカウントのプロファイル>`)、2から再作成する。
5. 作業用のディレクトリの2つのファイルを削除する。

- 再作成するときに、CLI が `FilterExpression` の `And` の中に `ProductAttributes` と `Not` の `Dimensions` を並べた形を受け付けない場合は(作成済みの予算では、この形が受け付けられたことを確認済み)、作業を停止して Claude Code の側に伝える(クレジットと返金を除く別の方法を決める)。`RECORD_TYPE` の除外を外して作成しない。
- 再作成するときに CLI が `FilterExpression` の `ProductAttributes` を受け付けない場合(CLI のローカルの検査(ParamValidation)で拒否された場合は、先にこの章の冒頭の注記のとおり CLI の版を上げて試す)、または(再作成するかどうかにかかわらず)5.2 で Budget Action を作成できない場合は、作業を停止する。基本設計書 4.2.1 の代わりの方式(モデルごとのサービス名の列挙)に切り替えるかを決め、ADR-0035 に記録する。
- 費用がこの予算の実績に計上されるか(基本設計書 4.2.1 の確認3)は、各モデルを一度呼び出した翌日以降に、Cost Explorer と照らして確認する。

## 5. state の移行と再 apply(手順6の後半)

### 5.1 state の移行(`bootstrap/` の apply の後)
`bootstrap/` の apply で state 用バケットができたら、`org/` の state を `bootstrap/org/terraform.tfstate` に移す(基本設計書 5.5.1、CON-022)。

1. `org/backend.hcl` を次の内容で作成する(`.gitignore` 済み。コミットしない)。
   ```hcl
   bucket  = "<state 用バケット名>"
   profile = "<メンバーアカウントのプロファイル>"
   ```
   キー・リージョン・ロックの方式は `versions.tf` にある。state 用バケット名は、`bootstrap/` の出力 `bucket_names` の `tfstate` の値である(`bootstrap/README.md` 6章。自分の画面で確認し、PR・Issue に貼らない)。
2. `org/backend_override.tf` を削除する。
3. state を移す。確認を求められたら `yes` と答える。
   ```
   terraform init -migrate-state "-backend-config=backend.hcl" "-lockfile=readonly"
   ```
4. 次の plan で「変更なし」となることを確認する。
   ```
   terraform plan "-var-file=org.local.tfvars"
   ```
5. 移した後、`org/` に残ったローカルの `terraform.tfstate` と `terraform.tfstate.backup` を削除する(`.gitignore` 済みだが、残さない)。

### 5.2 組織の証跡・bootstrap/ の保護・Budget Action を加える再 apply
`bootstrap/` の apply の後で、4章の Bedrock の予算を作成した後に行う(まだなら、Budget Action を除いて行ってよい)。

- バケット名とプレフィックスリストの ID を渡す再 apply は、基本設計書 5.5.1 の手順7(GitHub の Secrets の登録)より前に行う。Secrets を登録すると CI の Role が動き始めるため、それより前に、これらのリソースを SCP (iv) で守っておく。Bedrock の予算(4章)がまだなら、Budget Action だけを後の再 apply に回す(`create_bedrock_budget_action` を `false` のままにし、4章の後に `true` にして、再度この節の2・3を行う)。

1. `org.local.tfvars` の次の行の `#` を外し、値を入れる(`example.local.tfvars.example` のとおり)。
   - 組織の証跡:`create_organization_trail = true`、`organization_trail_bucket_name`(`bootstrap/` が作成した証跡の保存用バケット)。
   - `bootstrap/` の保護(SCP (iv) の残り):`bootstrap_bucket_names`(4つのバケット)、`operator_prefix_list_id`。
   - Budget Action:`create_bedrock_budget_action = true`。
   - バケット名とプレフィックスリストの ID は、`bootstrap/` の出力(`bucket_names`・`organization_trail_bucket_name`・`operator_prefix_list_id`)を自分の画面で見て写す(対応は `bootstrap/README.md` 6章。PR・Issue に貼らない)。
2. plan を作成し、内容を確認する。
   ```
   terraform plan "-var-file=org.local.tfvars" "-out=org.tfplan"
   ```
   plan のファイルの名前と扱い、PowerShell での引数の書き方、sensitive の値の表示は、3章の3の注記のとおりである。
   - Bedrock の予算(4章)が金額・しきい値・通知先のとおりでないと、ここで失敗する(データソースの事後条件)。失敗したら、4章の予算を修正する。ただし、事後条件のアラートの一致(「アラートが…一致しない」)で失敗し、4章の4の describe が期待どおりなら、予算を作り直さず、作業を停止して Claude Code の側に伝える(`docs/detailed-design/security.md` 9章)。
   - 組織の証跡は、すべてのリージョンの、組織の証跡として作成される。
   - Budget Action は、種類が SCP の付与、承認が自動、しきい値が実績100%、対象がメンバーアカウントで、付ける SCP が `project-01-shared-scp-deny-bedrock` である。対象(`target_ids`)の値は plan に表示されないため、PR の差分(`org/budget_action.tf`)と、apply の後の予算の画面の Budget Action で確認する。
   - `protect-bootstrap` の SCP に、バケットとプレフィックスリストの文と、証跡のログの削除を拒否する文 `DenyTrailLogDeletion` が加わる(更新だけで、置き換えではない)。`DenyTrailLogDeletion` は、`organization_trail_bucket_name` のバケットのオブジェクト全体(`arn:aws:s3:::<証跡の保存用バケット名>/*`)の `s3:DeleteObject`・`s3:DeleteObjectVersion` を、例外なしで拒否する。運用者の許可セットでも、証跡のログを消せなくなる(削除する必要がある場合は、この文を外す PR を出す)。CloudTrail の書き込みと、365日のライフサイクルによる削除は停止しない。
   - 削除されるもの・置き換えられるものがない。特に、`prevent_destroy` を付けていない対象(Budget Action・組織の証跡等)の破棄や置き換えが plan に出たら、apply しない(10章)。

   この一覧と食い違うときは、apply せず、`org.tfplan` を削除してから、作業を停止して Claude Code の側に伝える(再作成する場合は、この2の plan から再実行する)。
3. apply する。保存した plan の apply は確認を求めずに適用されるため、2の確認が済んでから行う。
   ```
   terraform apply org.tfplan
   ```
   apply の後、`org.tfplan` を削除する(3章の4と同じ)。apply が失敗したときも削除する(再作成する場合は、2の plan から再実行する。ただし、次の例外の場合を除く)。
   - 例外:組織の証跡の作成が、証跡の保存用バケットのポリシー(特に `DenyPutObjectExceptOrganizationTrail`)のために失敗したとき(バケットへの書き込みやバケットのポリシーに関わるエラー。これに当たるか判断に迷うときも同じ扱いにする)は、2の plan からやり直さず、apply も再実行しない。`org.tfplan` を削除してから、作業を停止して Claude Code の側に伝える。伝えるのはエラーの種類だけとし、ARN 等の値は貼らない。
4. 証跡の保存用バケットに、両方のアカウントのログが届くことを確認する(AC-FR-INFRA-001-02)。
   - 証跡の保存用バケットのポリシーには、`aws:SourceArn` が組織の証跡の ARN と一致しない `s3:PutObject` を、すべての主体に拒否する文 `DenyPutObjectExceptOrganizationTrail` がある(`bootstrap/s3.tf`。`docs/detailed-design/security.md` 11.2)。この文の条件を誤ると、組織の証跡の書き込みも停止する。この文があっても両方のアカウントのログが届くことを、必ず確認する。届かない場合は、作業を停止して Claude Code の側に伝える(`bootstrap/README.md` 6章)。

- 組織の証跡の作成には、2.3 の3(信頼されたアクセス)と、`bootstrap/` の証跡の保存用バケットのポリシー(この証跡からの書き込みの許可)が必要である。

## 6. 手順8b:SCP の第3の文を加える
Bedrock の利用開始の手続きと初回の呼び出し(手順8)の後に、モデルIDと推論プロファイルIDを一次情報で確認し、ADR-0036 に記録してから行う(基本設計書 5.5.1・5.5.3)。

1. `org.local.tfvars` で `scp_restrict_models = true` にし、`scp_allowed_inference_profile_ids` と `scp_allowed_foundation_model_ids` に、ADR-0036 に記録した ID を書く。どちらかが空なら、plan が変数の検査で停止する。
2. plan で、`region-limit` に `DenyBedrockInvokeOtherModels` が加わり、`NotResource` が記録した ID の ARN と `application-inference-profile/*` になっていることを確認して、apply する。plan のファイルを作成する場合は、3章の3の注記のとおりにする(`-out=org.tfplan`、終わったら削除する)。
3. 否定テスト 0-11 を行う。

- 使うモデルを変更する場合は、先にこの変数を変更して apply し、その後に aws-app-01 のモデルの変更をマージする(基本設計書 5.5.3)。

## 7. AWS が作成した SCP `DenyLeaveAndCloseAccount`
組織を作成したときに AWS が作成した SCP `DenyLeaveAndCloseAccount` は、Terraform で管理せず、そのまま残す(ADR-0036)。`import` も削除もしない。`org/` の plan には現れない。組織からの離脱の禁止は、自前の SCP(`project-01-shared-scp-deny-leave-org`)にも書いてあり、重なっても害はない。アカウントの閉鎖の拒否は、この AWS が作成した SCP に任せる。付け先と内容は、運用者が管理アカウントで確認する(D8)。

## 8. フェーズ6の最終確認の月(月額予算(全体)55 USD)
最終確認の月だけ、`org.local.tfvars` に `budget_monthly_total_final_check_enabled = true` を置いて apply し、月末までに `false`(または行を削除する)に戻して apply する(要件定義書4.2の6-3、AC-NFR-COST-001-03)。plan のファイルを作成する場合は、3章の3の注記のとおりにする(`-out=org.tfplan`、終わったら削除する)。金額の55 USD は `org/terraform.tfvars` にあり、変更しない。

## 9. 否定テスト 0-12(deny-bedrock の手動の付け外し)
基本設計書 4.1.3 の確認では、deny-bedrock を運用者が手動でメンバーアカウントに付け、確認した後に外す。ID は `terraform output -raw deny_bedrock_policy_id` で確認する。
```
aws organizations attach-policy --policy-id <deny-bedrock の SCP の ID> --target-id <メンバーアカウントID> --profile <管理アカウントのプロファイル>
aws organizations detach-policy --policy-id <deny-bedrock の SCP の ID> --target-id <メンバーアカウントID> --profile <管理アカウントのプロファイル>
```
Terraform はこの付け先を管理しないため、付けている間に apply しても外れない。確認した後は必ず外す。

## 10. 破棄の防止(`prevent_destroy`)と、外すときの手順
ガードレールの SCP 4つ(`region-limit`・`protect-trail`・`deny-leave-org`・`protect-bootstrap`)、そのメンバーアカウントへの付け先4つ、Terraform で作成する予算2つ(`monthly-total`・`daily-total`)には、`prevent_destroy = true` を付けている(運用者の決定。2026-12-11)。誤った destroy や置き換えで、ガードレールや予算の通知が気付かれないまま停止することを防ぐためである。

- plan がこれらの破棄や置き換えを含むと、`Instance cannot be destroyed` のエラーで停止する。このエラーが出たら apply せず、作業を停止して Claude Code の側に伝える。
- `prevent_destroy` を付けていない対象(deny-bedrock の SCP `project-01-shared-scp-deny-bedrock`、Budget Action `aws_budgets_budget_action`、組織の証跡 `aws_cloudtrail`、予算の通知用のトピック `project-01-shared-sns-budget-alerts`)は、破棄や置き換えが plan に出ても Terraform は停止しない。どの apply でも(3章・5.2・6章・8章を含む)、これらの破棄(destroy)や置き換えが plan に出たら apply せず、`org.tfplan` を削除してから、作業を停止して Claude Code の側に伝える(Budget Action の制御機構、証跡の記録、予算の通知が途切れるため)。意図して削除する場合は、下の外すときと同じく、PR の説明にそのことを書き、マージ後に plan を確認してから apply する。
- 外すとき(名前の変更、SCP の組み替え、片付け)は、次の順に行う。コードをローカル環境だけで書き換えて apply しない。
  1. Claude Code の側が、対象の `prevent_destroy = true` の行を削除する(または対象を変更する)PR を作成する。PR の説明に、どのリソースの守りを外すか、なぜかを書く。
  2. 運用者が PR を確認し、承認してマージする。
  3. 運用者の PC で main を取り込み、plan で、破棄・置き換えされるものが PR の説明のとおりであることを確認してから apply する。
  4. 守りを戻す必要があれば、`prevent_destroy = true` を戻す PR を、同じ手順で出す。
