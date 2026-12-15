# 運用者の自宅IPのプレフィックスリスト(FR-INFRA-002。AC-FR-INFRA-002-04)。
# 入れ物だけを Terraform で作り、エントリ(自宅の IP アドレス)は運用者が登録する(bootstrap/README.md 7章)。
# エントリの値が state に入るか(要件定義書 OPEN-022)は未確認であり、基本設計書 5.5.2 のとおり、入るものとして扱う。

locals {
  # 最大のエントリ数(運用者の決定。要件定義書付録Aの値ではない)。小さくして、誤って広い範囲を多く登録できないようにする。
  operator_prefix_list_max_entries = 2
}

resource "aws_ec2_managed_prefix_list" "operator" {
  name           = "${local.name_prefix}-pl-operator"
  address_family = "IPv4"
  max_entries    = local.operator_prefix_list_max_entries

  lifecycle {
    # 運用者が登録したエントリを、Terraform が消したり戻したりしないようにする
    ignore_changes = [entry]

    # 置き換えで ID が変わると、SCP (iv) と SSM の公開値が古い ID を指し、新しいプレフィックスリストが守られない(bootstrap/README.md 9章)
    prevent_destroy = true
  }
}
