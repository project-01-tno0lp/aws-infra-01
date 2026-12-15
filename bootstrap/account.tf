# メンバーアカウントの初期設定(NFR-SEC-012(1)、基本設計書 5.5.1 の表。AC-NFR-SEC-012-01)。
# 代替連絡先は個人情報を含むため Terraform で持たず、運用者が画面で設定する(基本設計書 5.5.1)。

resource "aws_s3_account_public_access_block" "this" {
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true

  lifecycle {
    # 破棄すると、アカウント単位のパブリックアクセスブロックが、気付かれないまま外れる(bootstrap/README.md 9章)
    prevent_destroy = true
  }
}

resource "aws_ebs_encryption_by_default" "this" {
  # provider の region(東京)の設定である
  enabled = true

  lifecycle {
    # 破棄すると、EBS の既定の暗号化が無効になる(bootstrap/README.md 9章)
    prevent_destroy = true
  }
}

locals {
  # 仮の名前。Access Analyzer の略語は基本設計書 5.10.2 になく、v1.3 で決める(Issue #10 の No.39)。
  # 決まった名前に変えると置き換えになる。
  access_analyzer_name = "${local.name_prefix}-analyzer-external-access"
}

resource "aws_accessanalyzer_analyzer" "external_access" {
  # 外部アクセスの分析(種類はアカウント)。検出結果は経路 R8 で app 側が読む(基本設計書 1.3.1)。
  # 名前が仮の間は prevent_destroy を付けない(運用者の決定)。消されても同じ設定で作り直せ、決まった名前への置き換えで守りを外す PR を要らなくするため。
  # 破棄や置き換えが plan に出たときの扱いは bootstrap/README.md 9章。
  analyzer_name = local.access_analyzer_name
  type          = "ACCOUNT"
}
