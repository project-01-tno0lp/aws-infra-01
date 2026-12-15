provider "aws" {
  # 基本設計書 1.1.2:リソースは東京に作る。EBS の既定の暗号化もこのリージョンの設定である(基本設計書 5.5.1)。
  region = "ap-northeast-1"

  # メンバーアカウント以外のプロファイル(管理アカウント等)で誤って plan・apply しないようにする。
  allowed_account_ids = [var.member_account_id]

  # 基本設計書 5.10.3・NFR-OPS-003 の必須タグ4つ
  default_tags {
    tags = local.default_tags
  }
}
