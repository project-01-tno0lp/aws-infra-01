# 出力は運用者の PC でだけ見る(backend.hcl と org/ の再 apply の変数に使う)。PR・Issue に貼らない(共通安全ルール S2)。

output "bucket_names" {
  description = "4つのバケットの名前(用途 tfstate・tfplan・appdata・trail ごと)。tfstate は backend.hcl に、4つは org/ の bootstrap_bucket_names に使う。"
  value       = { for purpose, bucket in aws_s3_bucket.this : purpose => bucket.bucket }
}

output "organization_trail_bucket_name" {
  description = "証跡の保存用バケットの名前(org/ の organization_trail_bucket_name に使う)。"
  value       = aws_s3_bucket.this["trail"].bucket
}

output "operator_prefix_list_id" {
  description = "運用者の自宅IPのプレフィックスリストの ID(org/ の operator_prefix_list_id に使う)。"
  value       = aws_ec2_managed_prefix_list.operator.id
}
