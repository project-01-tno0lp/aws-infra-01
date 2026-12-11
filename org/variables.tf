# アカウント固有の値(アカウントID・メールアドレス・バケット名・ID)は、コミットしない *.local.tfvars で渡す。
# 雛形は example.local.tfvars.example。予算の数値は、コミットする terraform.tfvars に置く(config/operator-values.yaml で照合する)。

# ---------------------------------------------------------------------------
# アカウントと組織
# ---------------------------------------------------------------------------

variable "management_account_id" {
  description = "管理アカウントのアカウントID。provider の allowed_account_ids に使う。"
  type        = string
  # plan の表示やエラーに値を出さない(運用者の決定。2026-12-11)
  sensitive = true

  validation {
    condition     = can(regex("^[0-9]{12}$", var.management_account_id))
    error_message = "management_account_id は12桁の数字にする。"
  }
}

variable "member_account_id" {
  description = "メンバーアカウント(project-01-workload)のアカウントID。SCP の付け先、予算の絞り込み、Budget Action の対象に使う。"
  type        = string
  # plan の表示やエラーに値を出さない(運用者の決定。2026-12-11)
  sensitive = true

  validation {
    condition     = can(regex("^[0-9]{12}$", var.member_account_id))
    error_message = "member_account_id は12桁の数字にする。"
  }

  # 取り違えると、SCP・予算の絞り込み・Budget Action が管理アカウントを指してしまう
  validation {
    condition     = var.member_account_id != var.management_account_id
    error_message = "member_account_id と management_account_id が同じ。メンバーアカウントのIDを渡す。"
  }
}

variable "operator_permission_set_name" {
  description = "運用者の IAM Identity Center の許可セットの名前。SCP (iv) の例外に使う(基本設計書 5.5.3)。"
  type        = string

  validation {
    # 許可セットの名前に使える文字と長さ(1〜32文字)。ARN のパターンに `*` 等が入らないようにする。
    # `_` も認めない。パターンは AWSReservedSSO_<名前>_* のため、名前に `_` があると、
    # `<名前>_` で始まる別の許可セットのロールにも例外が広がるため。
    condition     = can(regex("^[A-Za-z0-9+=,.@-]{1,32}$", var.operator_permission_set_name))
    error_message = "operator_permission_set_name は、英数字と +=,.@- の1〜32文字にする(_ は使えない)。"
  }
}

# ---------------------------------------------------------------------------
# SCP (i) の第3の文(基本設計書 5.5.1 の手順8b)
# ---------------------------------------------------------------------------

variable "scp_restrict_models" {
  description = "SCP (i) の第3の文 DenyBedrockInvokeOtherModels を付けるか。モデルIDを一次情報で確かめた後(手順8b)に true にする。"
  type        = bool
  default     = false

  validation {
    condition = !var.scp_restrict_models || (
      length(var.scp_allowed_inference_profile_ids) > 0 &&
      length(var.scp_allowed_foundation_model_ids) > 0
    )
    error_message = "scp_restrict_models を true にするときは、scp_allowed_inference_profile_ids と scp_allowed_foundation_model_ids を空にしない(空のまま付けると、すべてのモデルの呼び出しが拒否される)。"
  }
}

variable "scp_allowed_inference_profile_ids" {
  description = "第3の文で許可するシステム定義の推論プロファイルのID(例:global.・jp. で始まるもの)。ADR-0036 に記録した、確かめた値だけを書く。"
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for id in var.scp_allowed_inference_profile_ids : can(regex("^[a-z0-9][a-z0-9.:-]*$", id))])
    error_message = "推論プロファイルのIDは、英小文字・数字・.・:・- だけにする(ARN のワイルドカードを含めない)。"
  }
}

variable "scp_allowed_foundation_model_ids" {
  description = "第3の文で許可する基盤モデルのID。ADR-0036 に記録した、確かめた値だけを書く。"
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for id in var.scp_allowed_foundation_model_ids : can(regex("^[a-z0-9][a-z0-9.:-]*$", id))])
    error_message = "基盤モデルのIDは、英小文字・数字・.・:・- だけにする(ARN のワイルドカードを含めない)。"
  }
}

# ---------------------------------------------------------------------------
# SCP (iv) で守る bootstrap/ のリソースのうち、名前・ID がコミットできないもの
# bootstrap/ の apply の後の再 apply で渡す(それまでは、その文を作らない)。
# ---------------------------------------------------------------------------

variable "bootstrap_bucket_names" {
  description = "bootstrap/ の4つのバケット(state 用・planファイル用・データ退避用・証跡の保存用)の名前。空なら、S3 の文を作らない。"
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for name in var.bootstrap_bucket_names : can(regex("^project-01-shared-s3-[a-z0-9-]+$", name))])
    error_message = "bootstrap_bucket_names は、project-01-shared-s3- で始まるバケット名にする(CON-007)。"
  }

  # 一部だけを渡すと、残りのバケットが守られないまま気付かれないため、全部か無しかにする
  validation {
    condition     = length(var.bootstrap_bucket_names) == 0 || length(distinct(var.bootstrap_bucket_names)) == 4
    error_message = "bootstrap_bucket_names は、空か、重ならない4つのバケット名(state 用・planファイル用・データ退避用・証跡の保存用)にする。"
  }
}

variable "scp_other_attachments_on_member" {
  description = "メンバーアカウントに直接付く、Terraform のガードレール以外の SCP の数(AWS 管理の FullAWSAccess と、Budget Action が付ける deny-bedrock の2つ)。手で別の SCP を付けたときは増やす。"
  type        = number
  default     = 2

  validation {
    condition     = var.scp_other_attachments_on_member >= 2
    error_message = "scp_other_attachments_on_member は、FullAWSAccess と deny-bedrock の分の2以上にする。"
  }
}

variable "operator_prefix_list_id" {
  description = "運用者の自宅IPのプレフィックスリスト(project-01-shared-pl-operator)のID。空なら、プレフィックスリストの文を作らない。"
  type        = string
  default     = ""

  validation {
    condition     = var.operator_prefix_list_id == "" || can(regex("^pl-[0-9a-f]+$", var.operator_prefix_list_id))
    error_message = "operator_prefix_list_id は pl- で始まるIDにする。"
  }
}

# ---------------------------------------------------------------------------
# 予算(NFR-COST-001。金額としきい値は要件定義書付録Aの値を terraform.tfvars に置く)
# ---------------------------------------------------------------------------

variable "budget_alert_email" {
  description = "予算の通知を受け取る、運用者が普段見ているメールアドレス。コミットしない。"
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+$", var.budget_alert_email))
    error_message = "budget_alert_email はメールアドレスの形にする。"
  }
}

variable "budget_monthly_total_usd" {
  description = "月額予算(全体)の金額(USD)。"
  type        = number

  validation {
    condition     = var.budget_monthly_total_usd > 0
    error_message = "予算の金額は0より大きくする。"
  }
}

variable "budget_monthly_total_final_check_usd" {
  description = "フェーズ6の最終確認の月の、月額予算(全体)の金額(USD)。"
  type        = number

  validation {
    condition     = var.budget_monthly_total_final_check_usd > 0
    error_message = "予算の金額は0より大きくする。"
  }
}

variable "budget_monthly_total_final_check_enabled" {
  description = "true の間、月額予算(全体)を最終確認の月の金額にする(フェーズ6。月末までに false に戻す)。"
  type        = bool
  default     = false
}

variable "budget_monthly_total_actual_thresholds" {
  description = "月額予算(全体)の実績のアラートのしきい値(%)。"
  type        = list(number)

  validation {
    condition     = length(var.budget_monthly_total_actual_thresholds) > 0 && alltrue([for t in var.budget_monthly_total_actual_thresholds : t > 0])
    error_message = "しきい値の一覧は空にせず、各値を0より大きくする。"
  }
}

variable "budget_monthly_total_forecast_thresholds" {
  description = "月額予算(全体)の予測のアラートのしきい値(%)。"
  type        = list(number)

  validation {
    condition     = length(var.budget_monthly_total_forecast_thresholds) > 0 && alltrue([for t in var.budget_monthly_total_forecast_thresholds : t > 0])
    error_message = "しきい値の一覧は空にせず、各値を0より大きくする。"
  }
}

variable "budget_monthly_total_excluded_services" {
  description = "月額予算(全体)から除外するサービス名(Cost Explorer の SERVICE の値。ADR-0050)。"
  type        = list(string)
  default     = ["Amazon Registrar"]
}

variable "budget_daily_total_usd" {
  description = "日額予算(全体)の金額(USD/日)。"
  type        = number

  validation {
    condition     = var.budget_daily_total_usd > 0
    error_message = "予算の金額は0より大きくする。"
  }
}

variable "budget_daily_total_actual_thresholds" {
  description = "日額予算(全体)の実績のアラートのしきい値(%)。"
  type        = list(number)

  validation {
    condition     = length(var.budget_daily_total_actual_thresholds) > 0 && alltrue([for t in var.budget_daily_total_actual_thresholds : t > 0])
    error_message = "しきい値の一覧は空にせず、各値を0より大きくする。"
  }
}

variable "budget_monthly_bedrock_usd" {
  description = "月額予算(Bedrock のみ)の金額(USD)。予算は AWS CLI で作り(README)、Budget Action を作るときに、この値と一致することを確かめる。"
  type        = number

  validation {
    condition     = var.budget_monthly_bedrock_usd > 0
    error_message = "予算の金額は0より大きくする。"
  }
}

variable "budget_monthly_bedrock_actual_thresholds" {
  description = "月額予算(Bedrock のみ)の実績のアラートのしきい値(%)。Budget Action を作るときに、CLI で作った予算と一致することを確かめる。"
  type        = list(number)

  validation {
    condition     = length(var.budget_monthly_bedrock_actual_thresholds) > 0 && alltrue([for t in var.budget_monthly_bedrock_actual_thresholds : t > 0])
    error_message = "しきい値の一覧は空にせず、各値を0より大きくする。"
  }
}

# ---------------------------------------------------------------------------
# Budget Action(NFR-COST-002)
# ---------------------------------------------------------------------------

variable "create_bedrock_budget_action" {
  description = "Bedrock の予算の Budget Action を作るか。予算を AWS CLI で作った後に true にする(予算がないと plan が失敗するため)。"
  type        = bool
  default     = false
}

variable "budget_action_threshold_percent" {
  description = "Budget Action を実行する、Bedrock の予算の実績のしきい値(%)。"
  type        = number

  validation {
    condition     = var.budget_action_threshold_percent > 0
    error_message = "しきい値は0より大きくする。"
  }
}

# ---------------------------------------------------------------------------
# 組織の証跡(FR-INFRA-001)
# ---------------------------------------------------------------------------

variable "create_organization_trail" {
  description = "組織の証跡を作るか。保存用バケットを bootstrap/ で作った後の再 apply で true にする。"
  type        = bool
  default     = false

  validation {
    condition     = !var.create_organization_trail || var.organization_trail_bucket_name != ""
    error_message = "create_organization_trail を true にするときは、organization_trail_bucket_name を渡す。"
  }
}

variable "organization_trail_bucket_name" {
  description = "組織の証跡の保存用バケット(bootstrap/ がメンバーアカウントに作る)の名前。"
  type        = string
  default     = ""

  validation {
    condition     = var.organization_trail_bucket_name == "" || can(regex("^project-01-shared-s3-[a-z0-9-]+$", var.organization_trail_bucket_name))
    error_message = "organization_trail_bucket_name は、project-01-shared-s3- で始まるバケット名にする(CON-007)。"
  }
}
