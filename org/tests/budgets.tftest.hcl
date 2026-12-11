# 予算と予算の通知(NFR-COST-001、基本設計書 4.1.2)。金額としきい値は org/terraform.tfvars(付録Aの値)から読まれる。

mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  # 架空のアカウントID。12桁の数字をファイルに書くと gitleaks のルールに当たるため、関数で作る。
  management_account_id        = format("%012d", 1)
  member_account_id            = format("%012d", 2)
  operator_permission_set_name = "ExampleOperator"
  budget_alert_email           = "budget-alerts@example.com"
}

run "tc_nfr_cost_001_01_monthly_total_budget" {
  command = apply

  assert {
    condition = (
      aws_budgets_budget.monthly_total.name == "project-01-shared-budget-monthly-total" &&
      aws_budgets_budget.monthly_total.budget_type == "COST" &&
      aws_budgets_budget.monthly_total.time_unit == "MONTHLY" &&
      aws_budgets_budget.monthly_total.limit_amount == "35" &&
      aws_budgets_budget.monthly_total.limit_unit == "USD"
    )
    error_message = "月額予算(全体)は、35 USD の月額のコストの予算にする。"
  }

  assert {
    condition = toset([for n in aws_budgets_budget.monthly_total.notification : "${n.notification_type}:${n.threshold}"]) == toset([
      "ACTUAL:50", "ACTUAL:80", "ACTUAL:100", "FORECASTED:100",
    ])
    error_message = "月額予算(全体)のアラートは、実績50%・80%・100%と予測100%にする。"
  }

  assert {
    condition = alltrue([
      for n in aws_budgets_budget.monthly_total.notification :
      n.comparison_operator == "GREATER_THAN" && n.threshold_type == "PERCENTAGE" &&
      n.subscriber_sns_topic_arns == toset([aws_sns_topic.budget_alerts.arn]) &&
      try(length(n.subscriber_email_addresses), 0) == 0
    ])
    error_message = "アラートは、割合のしきい値で、予算の通知用のトピックだけに送る。"
  }

  assert {
    condition = (
      length(aws_budgets_budget.monthly_total.filter_expression[0].and) == 3 &&
      aws_budgets_budget.monthly_total.filter_expression[0].and[0].dimensions[0].key == "LINKED_ACCOUNT" &&
      aws_budgets_budget.monthly_total.filter_expression[0].and[0].dimensions[0].values == tolist([var.member_account_id]) &&
      aws_budgets_budget.monthly_total.filter_expression[0].and[2].not[0].dimensions[0].key == "SERVICE" &&
      aws_budgets_budget.monthly_total.filter_expression[0].and[2].not[0].dimensions[0].values == tolist(["Amazon Registrar"])
    )
    error_message = "月額予算(全体)は、メンバーアカウントだけを数え、Amazon Registrar を除外する(ADR-0050)。"
  }
}

run "tc_nfr_cost_001_02_monthly_total_final_check_month" {
  command = plan

  variables {
    budget_monthly_total_final_check_enabled = true
  }

  assert {
    condition     = aws_budgets_budget.monthly_total.limit_amount == "55"
    error_message = "最終確認の月の切り替えで、月額予算(全体)を55 USD にする。"
  }
}

run "tc_nfr_cost_001_03_monthly_total_without_exclusion" {
  command = plan

  variables {
    budget_monthly_total_excluded_services = []
  }

  assert {
    condition = (
      length(aws_budgets_budget.monthly_total.filter_expression[0].and) == 2 &&
      aws_budgets_budget.monthly_total.filter_expression[0].and[0].dimensions[0].key == "LINKED_ACCOUNT" &&
      aws_budgets_budget.monthly_total.filter_expression[0].and[0].dimensions[0].values == tolist([var.member_account_id]) &&
      aws_budgets_budget.monthly_total.filter_expression[0].and[1].not[0].dimensions[0].key == "RECORD_TYPE" &&
      alltrue([for e in aws_budgets_budget.monthly_total.filter_expression[0].and : length(e.not) == 0 || e.not[0].dimensions[0].key != "SERVICE"])
    )
    error_message = "除外するサービスが空でも、メンバーアカウントだけで絞り、クレジットと返金を除く(サービスの除外はしない)。"
  }
}

run "tc_nfr_cost_001_04_daily_total_budget" {
  command = apply

  assert {
    condition = (
      aws_budgets_budget.daily_total.name == "project-01-shared-budget-daily-total" &&
      aws_budgets_budget.daily_total.budget_type == "COST" &&
      aws_budgets_budget.daily_total.time_unit == "DAILY" &&
      aws_budgets_budget.daily_total.limit_amount == "4" &&
      aws_budgets_budget.daily_total.limit_unit == "USD"
    )
    error_message = "日額予算(全体)は、4 USD の日額のコストの予算にする。"
  }

  assert {
    condition = (
      toset([for n in aws_budgets_budget.daily_total.notification : "${n.notification_type}:${n.threshold}"]) == toset(["ACTUAL:100"]) &&
      alltrue([for n in aws_budgets_budget.daily_total.notification : n.subscriber_sns_topic_arns == toset([aws_sns_topic.budget_alerts.arn])])
    )
    error_message = "日額予算(全体)のアラートは、実績100%を予算の通知用のトピックに送る。"
  }

  assert {
    condition = (
      length(aws_budgets_budget.daily_total.filter_expression[0].and) == 2 &&
      aws_budgets_budget.daily_total.filter_expression[0].and[0].dimensions[0].key == "LINKED_ACCOUNT" &&
      aws_budgets_budget.daily_total.filter_expression[0].and[0].dimensions[0].values == tolist([var.member_account_id]) &&
      aws_budgets_budget.daily_total.filter_expression[0].and[1].not[0].dimensions[0].key == "RECORD_TYPE"
    )
    error_message = "日額予算(全体)は、メンバーアカウントだけで絞り、クレジットと返金を除き、サービスを除外しない。"
  }
}

run "tc_nfr_cost_001_09_budgets_exclude_credits_and_refunds" {
  command = plan

  # クレジットで費用が相殺されると、実績が小さく出て通知が届かない(運用者の決定。2026-12-11)
  assert {
    condition = alltrue([
      for b in [aws_budgets_budget.monthly_total, aws_budgets_budget.daily_total] :
      b.filter_expression[0].and[1].not[0].dimensions[0].key == "RECORD_TYPE" &&
      b.filter_expression[0].and[1].not[0].dimensions[0].values == tolist(["Credit", "Refund"]) &&
      length(b.filter_expression[0].and[1].dimensions) == 0
    ])
    error_message = "月額予算(全体)と日額予算(全体)は、料金の種類 RECORD_TYPE の Credit と Refund を not で除外する。"
  }

  assert {
    condition = alltrue([
      for b in [aws_budgets_budget.monthly_total, aws_budgets_budget.daily_total] :
      length(b.filter_expression[0].dimensions) == 0 && length(b.filter_expression[0].not) == 0 &&
      length(b.filter_expression[0].or) == 0 && b.metrics == tolist(["UnblendedCost"])
    ])
    error_message = "絞り込みは and だけでつなぎ(最上位に dimensions・not・or を置かない)、集計の方法は UnblendedCost にする。"
  }
}

run "tc_nfr_cost_001_05_budget_alert_topic" {
  command = apply

  assert {
    condition     = aws_sns_topic.budget_alerts.name == "project-01-shared-sns-budget-alerts"
    error_message = "予算の通知用のトピックの名前が基本設計書 4.1.2 と違う。"
  }

  assert {
    condition = (
      aws_sns_topic_subscription.budget_alerts_email.protocol == "email" &&
      aws_sns_topic_subscription.budget_alerts_email.topic_arn == aws_sns_topic.budget_alerts.arn
    )
    error_message = "予算の通知用のトピックに、メールの購読を作る。"
  }

  assert {
    condition = (
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[0].Principal.Service == "budgets.amazonaws.com" &&
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[0].Action == "sns:Publish" &&
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[0].Condition.StringEquals["aws:SourceAccount"] == var.management_account_id &&
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[0].Condition.ArnLike["aws:SourceArn"] == "arn:aws:budgets::${var.management_account_id}:*" &&
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[0].Resource == aws_sns_topic.budget_alerts.arn &&
      length(jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement) == 2
    )
    error_message = "トピックのポリシーは、この管理アカウントの予算からの、このトピックへの発行だけを許す。"
  }

  assert {
    condition = (
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[1].Effect == "Deny" &&
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[1].Principal == "*" &&
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[1].Resource == aws_sns_topic.budget_alerts.arn &&
      jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[1].Condition.Bool["aws:SecureTransport"] == "false"
    )
    error_message = "トピックのポリシーは、TLS を使わない要求を拒否する。"
  }

  assert {
    condition = (
      length(jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[1].Action) == 8 &&
      toset(jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[1].Action) == toset([
        "sns:Publish",
        "sns:Subscribe",
        "sns:GetTopicAttributes",
        "sns:SetTopicAttributes",
        "sns:AddPermission",
        "sns:RemovePermission",
        "sns:DeleteTopic",
        "sns:ListSubscriptionsByTopic",
      ]) &&
      !contains(jsondecode(aws_sns_topic_policy.budget_alerts.policy).Statement[1].Action, "sns:*")
    )
    error_message = "TLS 以外を拒否する文の操作は、トピックのポリシーに書ける8つの操作(AWS の既定のポリシーと同じ)とし、sns:* を使わない。"
  }
}
