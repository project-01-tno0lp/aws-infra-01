# SSM の公開値(経路 R1。基本設計書 1.3.2)。公開値はすべて String とする(秘密の値は SSM に置かない)。
# 値は名前と ID だけで、作り直しても同じ値になるため、prevent_destroy を付けない(docs/detailed-design/security.md 11.1)。

locals {
  ssm_parameters = {
    "/project-01/shared/data/tfplan-bucket" = {
      description = "planファイル用バケットの名前"
      value       = aws_s3_bucket.this["tfplan"].bucket
    }
    "/project-01/shared/data/appdata-bucket" = {
      description = "データ退避用バケットの名前"
      value       = aws_s3_bucket.this["appdata"].bucket
    }
    "/project-01/shared/access/operator-prefix-list-id" = {
      description = "運用者の自宅IPのプレフィックスリストの ID"
      value       = aws_ec2_managed_prefix_list.operator.id
    }
  }
}

resource "aws_ssm_parameter" "public" {
  # checkov:skip=CKV2_AWS_34:基本設計書 1.3.2 で、公開値はすべて String と決めている。値は名前と ID だけで、秘密を含まない。
  for_each = local.ssm_parameters

  name        = each.key
  description = each.value.description
  type        = "String"
  value       = each.value.value
}
