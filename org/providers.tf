provider "aws" {
  # 基本設計書 1.1.2:リソースは東京に作る。Organizations・Budgets・IAM はグローバルなエンドポイントに送られる。
  region = "ap-northeast-1"

  # 管理アカウント以外のプロファイルで誤って plan・apply しないようにする。
  allowed_account_ids = [var.management_account_id]

  # 基本設計書 5.10.3・NFR-OPS-003 の必須タグ4つ
  default_tags {
    tags = local.default_tags
  }
}
