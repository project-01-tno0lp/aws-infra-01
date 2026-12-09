# ADR-0002: IaC を Terraform に統一する(CDK・SAM を使わない)

- 日付:2026-12-10(フェーズ0)
- 置き場所:aws-infra-01(両リポジトリに関わる判断。基本設計書 7.7.1)

## 状態
採用

## 背景
- aws-infra-01(プラットフォーム)と aws-app-01(アプリケーション)は、どちらも AWS のリソースを作る(キックオフ文§5.6。所有区分は基本設計書 5.7)。
- アプリのリソース(ECS のサービス、Lambda、Step Functions 等)は、AWS CDK や AWS SAM でも作れる。
- 2つのリポジトリで IaC の道具が違うと、命名規則・タグ・検査(Checkov・Infracost)をそろえて適用しにくい。

## 選択肢
- A(採用):両リポジトリとも Terraform にする。aws-app-01 の Terraform は `infra/` に置く。
- B:aws-infra-01 は Terraform、aws-app-01 は CDK または SAM にする。
- C:両リポジトリとも CDK にする。

## 決定
- 両リポジトリの IaC を Terraform に統一し、CDK・SAM は使わない(基本設計書 1.1.1)。
- Terraform は 1.11 以上を `required_version` で固定し、state のロックは S3 のネイティブのロック(`use_lockfile = true`)とする(CON-022)。
- aws-app-01 は、aws-infra-01 が作ったリソースの情報を SSM からだけ受け取り、remote state を直接参照しない(CON-005。基本設計書 1.3)。

## 理由
- IaC の道具を1つにすると、命名規則(CON-007)・タグ・Checkov と Infracost による検査を、両リポジトリに同じように適用できる。
- plan の要約、ドリフトの検知(`terraform plan -refresh-only`)、`terraform test` 等の仕組みを、両リポジトリで共通にできる。
- B は、上の共通化ができなくなる。C は、基本設計書の state の分け方(CON-022)と、Terraform を前提にした検査(tflint・Checkov・`terraform test`)を作り直すことになる。

## 影響
- aws-app-01 にも Terraform の state(`aws-app-01/<env>/terraform.tfstate`、`aws-app-01/shared/terraform.tfstate`)と、その apply 用の Role が要る(CON-022、基本設計書 5.3)。
- アプリのデプロイ(イメージの更新)と、インフラの変更(Terraform)の境界を、aws-app-01 の詳細設計で決める。

## 関係する要件ID
CON-001、CON-022、CON-005、CON-007
