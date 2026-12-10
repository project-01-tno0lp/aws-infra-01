# 組織の証跡(FR-INFRA-001)。両方のアカウントの管理イベントを、bootstrap/ がメンバーアカウントに作る保存用バケットに記録する。
# 前提:CloudTrail の信頼されたアクセスを運用者が手で有効にしておく(README)。
# 保存用バケットは bootstrap/ の apply でできるため、その後の再 apply で create_organization_trail を true にする。

resource "aws_cloudtrail" "organization" {
  # checkov:skip=CKV_AWS_35:KMS のカスタマー管理キーは月額の費用がかかる。保存用バケットは bootstrap/ で S3 の暗号化・パブリックアクセスブロック・TLS 以外の拒否を設定する(FR-INFRA-002)。
  # checkov:skip=CKV_AWS_252:証跡の SNS 通知は設計にない。
  # checkov:skip=CKV2_AWS_10:CloudWatch Logs への送信は設計にない。CloudWatch Logs は取り込みが従量課金のため。証跡は S3 に365日保存する(基本設計書 3.2.1)。
  count = var.create_organization_trail ? 1 : 0

  name                  = "${local.name_prefix}-trail-org"
  s3_bucket_name        = var.organization_trail_bucket_name
  is_organization_trail = true

  # SCP で拒否していないリージョン(us-east-1)の操作も記録するため、すべてのリージョンの証跡にする
  is_multi_region_trail         = true
  include_global_service_events = true
  enable_log_file_validation    = true
  enable_logging                = true
}
