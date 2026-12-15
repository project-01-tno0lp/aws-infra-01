# アカウント固有の値(アカウントID・組織ID・バケット名の接尾辞)は、コミットしない *.local.tfvars で渡す。
# 雛形は example.local.tfvars.example。要件定義書付録Aの数値は、コミットする terraform.tfvars に置く(config/operator-values.yaml で照合する)。

# ---------------------------------------------------------------------------
# アカウントと組織
# ---------------------------------------------------------------------------

variable "member_account_id" {
  description = "メンバーアカウント(project-01-workload)のアカウントID。provider の allowed_account_ids に使う。"
  type        = string
  # plan の表示やエラーに値を出さない(org/ と同じ。運用者の決定。2026-12-11)
  sensitive = true

  validation {
    condition     = can(regex("^[0-9]{12}$", var.member_account_id))
    error_message = "member_account_id は12桁の数字にする。"
  }
}

variable "management_account_id" {
  description = "管理アカウントのアカウントID。証跡の保存用バケットのポリシー(組織の証跡の ARN と書き込み先)に使う。"
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[0-9]{12}$", var.management_account_id))
    error_message = "management_account_id は12桁の数字にする。"
  }

  # 取り違えると、証跡の保存用バケットのポリシーが、組織の証跡を指さなくなる
  validation {
    condition     = var.management_account_id != var.member_account_id
    error_message = "management_account_id と member_account_id が同じ。管理アカウントのIDを渡す。"
  }
}

variable "organization_id" {
  description = "組織ID。証跡の保存用バケットのポリシー(組織のログの書き込み先 AWSLogs/<組織ID>/)に使う。"
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^o-[a-z0-9]{10,32}$", var.organization_id))
    error_message = "organization_id は o- で始まる組織IDの形(o- と英小文字・数字の10〜32文字)にする。"
  }
}

# ---------------------------------------------------------------------------
# バケット名(CON-007)
# ---------------------------------------------------------------------------

variable "bucket_name_suffix" {
  description = "4つのバケット名の末尾のランダムな8文字(project-01-shared-s3-<用途>-<この値>)。運用者が決め、コミットしない。"
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{8}$", var.bucket_name_suffix))
    error_message = "bucket_name_suffix は英小文字と数字の8文字にする。"
  }
}

# ---------------------------------------------------------------------------
# ライフサイクル(要件定義書付録Aの値は terraform.tfvars に置く)
# ---------------------------------------------------------------------------

variable "tfplan_plans_expiration_days" {
  description = "planファイル用バケットの plans/ を削除するまでの日数(要件定義書付録A「planファイルの保存期間」。FR-OPS-002)。"
  type        = number

  validation {
    condition     = var.tfplan_plans_expiration_days >= 1 && floor(var.tfplan_plans_expiration_days) == var.tfplan_plans_expiration_days
    error_message = "tfplan_plans_expiration_days は1以上の整数にする。"
  }
}
