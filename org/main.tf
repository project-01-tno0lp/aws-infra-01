# 組織そのものと IAM Identity Center は Terraform で管理せず、参照だけする(運用者の決定。2026-12-08)。
# return_organization_only で DescribeOrganization だけを呼び、アカウントの一覧(メールアドレスを含む)を state に入れない。
data "aws_organizations_organization" "this" {
  return_organization_only = true
}

locals {
  name_prefix = "project-01-shared"

  # NFR-OPS-003 の必須タグ4つ(基本設計書 5.10.3)
  default_tags = {
    Project     = "project-01"
    Environment = "shared"
    ManagedBy   = "terraform"
    Repository  = "aws-infra-01"
  }

  # Budget Action の実行ロールの権限を、このアカウントへの付け外しに限るために使う。
  member_account_arn = "arn:aws:organizations::${data.aws_organizations_organization.this.master_account_id}:account/${data.aws_organizations_organization.this.id}/${var.member_account_id}"
}
