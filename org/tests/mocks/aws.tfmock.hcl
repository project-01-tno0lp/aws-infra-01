# terraform test のモックの値(AWS に接続しない。cicd.md 11.1)。
# アカウントID・組織ID・ARN は、gitleaks のルール(12桁の数字、アカウントIDを含む ARN、組織ID の形)に当たらない架空の値にする。
# provider が ARN の形を検査する引数に渡るもの(トピック・ロールの ARN)は、アカウントの欄に、検査が認める語 aws を置く。

mock_data "aws_organizations_organization" {
  defaults = {
    id                = "o-example"
    master_account_id = "mgmt-account"
  }
}

mock_resource "aws_organizations_policy" {
  defaults = {
    id  = "p-examplepolicy"
    arn = "arn:aws:organizations::mgmt-account:policy/o-example/service_control_policy/p-examplepolicy"
  }
}

mock_resource "aws_sns_topic" {
  defaults = {
    arn = "arn:aws:sns:ap-northeast-1:aws:project-01-shared-sns-budget-alerts"
  }
}

mock_resource "aws_iam_role" {
  defaults = {
    arn = "arn:aws:iam::aws:role/project-01-shared-role-budget-action"
  }
}
