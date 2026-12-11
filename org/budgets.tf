# AWS Budgets(NFR-COST-001、基本設計書 4.1.2)。
# 月額予算(Bedrock のみ)はプロダクト属性で絞るが、この provider では設定できない(基本設計書 0.3 の U-03)ため、
# 運用者が AWS CLI で作る(org/README.md)。Budget Action は budget_action.tf。

locals {
  budget_monthly_total_amount = var.budget_monthly_total_final_check_enabled ? var.budget_monthly_total_final_check_usd : var.budget_monthly_total_usd
  budget_excludes_services    = length(var.budget_monthly_total_excluded_services) > 0

  # filter_expression を使う予算には集計の方法の指定が要る。絞り込みのない予算の既定(非ブレンドのコスト)に合わせる。
  budget_metrics = ["UnblendedCost"]
}

resource "aws_budgets_budget" "monthly_total" {
  name         = "${local.name_prefix}-budget-monthly-total"
  budget_type  = "COST"
  limit_amount = tostring(local.budget_monthly_total_amount)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  metrics      = local.budget_metrics

  lifecycle {
    # 誤った destroy・置き換えで予算の通知が止まらないようにする。外すときは、先にこの行を消す PR を出す(org/README.md 10章)
    prevent_destroy = true
  }

  # メンバーアカウントだけを数え、ドメインの登録・更新料のサービスを除く(ADR-0050)
  filter_expression {
    dynamic "dimensions" {
      for_each = local.budget_excludes_services ? [] : [1]
      content {
        key    = "LINKED_ACCOUNT"
        values = [var.member_account_id]
      }
    }

    dynamic "and" {
      for_each = local.budget_excludes_services ? [1] : []
      content {
        dimensions {
          key    = "LINKED_ACCOUNT"
          values = [var.member_account_id]
        }
      }
    }

    dynamic "and" {
      for_each = local.budget_excludes_services ? [1] : []
      content {
        not {
          dimensions {
            key    = "SERVICE"
            values = var.budget_monthly_total_excluded_services
          }
        }
      }
    }
  }

  dynamic "notification" {
    for_each = toset(var.budget_monthly_total_actual_thresholds)
    content {
      notification_type         = "ACTUAL"
      comparison_operator       = "GREATER_THAN"
      threshold                 = notification.value
      threshold_type            = "PERCENTAGE"
      subscriber_sns_topic_arns = [aws_sns_topic.budget_alerts.arn]
    }
  }

  dynamic "notification" {
    for_each = toset(var.budget_monthly_total_forecast_thresholds)
    content {
      notification_type         = "FORECASTED"
      comparison_operator       = "GREATER_THAN"
      threshold                 = notification.value
      threshold_type            = "PERCENTAGE"
      subscriber_sns_topic_arns = [aws_sns_topic.budget_alerts.arn]
    }
  }

  # Budgets が発行できるトピックのポリシーを、通知を作る前に置く
  depends_on = [aws_sns_topic_policy.budget_alerts]
}

resource "aws_budgets_budget" "daily_total" {
  name         = "${local.name_prefix}-budget-daily-total"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_daily_total_usd)
  limit_unit   = "USD"
  time_unit    = "DAILY"
  metrics      = local.budget_metrics

  lifecycle {
    # 誤った destroy・置き換えで予算の通知が止まらないようにする。外すときは、先にこの行を消す PR を出す(org/README.md 10章)
    prevent_destroy = true
  }

  filter_expression {
    dimensions {
      key    = "LINKED_ACCOUNT"
      values = [var.member_account_id]
    }
  }

  dynamic "notification" {
    for_each = toset(var.budget_daily_total_actual_thresholds)
    content {
      notification_type         = "ACTUAL"
      comparison_operator       = "GREATER_THAN"
      threshold                 = notification.value
      threshold_type            = "PERCENTAGE"
      subscriber_sns_topic_arns = [aws_sns_topic.budget_alerts.arn]
    }
  }

  depends_on = [aws_sns_topic_policy.budget_alerts]
}
