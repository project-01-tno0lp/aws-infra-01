# メンバーアカウントの残す層(FR-INFRA-002、NFR-SEC-012(1)、基本設計書 5.5.1・5.5.2)。
# この PR の範囲は、S3 バケット4つ、アカウント単位の設定、IAM Access Analyzer、プレフィックスリスト、SSM の公開値3つ。
# IAM・SNS・DynamoDB・シークレット・DNS は後の PR で加える(docs/detailed-design/security.md 11章)。

locals {
  name_prefix = "project-01-shared"

  # NFR-OPS-003 の必須タグ4つ(基本設計書 5.10.3)
  default_tags = {
    Project     = "project-01"
    Environment = "shared"
    ManagedBy   = "terraform"
    Repository  = "aws-infra-01"
  }

  # 用途ごとのバケット名(CON-007。ランダムな8文字は運用者がコミットしない bootstrap.local.tfvars で渡す)
  bucket_purposes = ["tfstate", "tfplan", "appdata", "trail"]
  bucket_names    = { for purpose in local.bucket_purposes : purpose => "${local.name_prefix}-s3-${purpose}-${var.bucket_name_suffix}" }
}
