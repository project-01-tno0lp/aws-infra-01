# Budget Action(NFR-COST-002、基本設計書 4.1.3):Bedrock の予算の実績100%で、
# メンバーアカウントに deny-bedrock の SCP を、承認を待たずに付ける。
# 予算は AWS CLI で作るため(README)、予算を作った後の再 apply で create_bedrock_budget_action を true にする。

locals {
  budget_monthly_bedrock_name = "${local.name_prefix}-budget-monthly-bedrock"
}

data "aws_budgets_budget" "monthly_bedrock" {
  count = var.create_bedrock_budget_action ? 1 : 0

  name = local.budget_monthly_bedrock_name

  # CLI で作った予算が、付録Aの金額・しきい値と通知先のとおりかを、Budget Action を作る前に確かめる。
  # 絞り込みの条件(provider = Anthropic)は、このデータソースで読めないため、運用者が管理アカウントで確かめる(D8)。
  lifecycle {
    postcondition {
      condition     = self.budget_type == "COST" && self.time_unit == "MONTHLY"
      error_message = "Bedrock の予算が、月額のコストの予算になっていない。"
    }
    postcondition {
      condition = (
        length(self.budget_limit) == 1 &&
        self.budget_limit[0].unit == "USD" &&
        tonumber(self.budget_limit[0].amount) == var.budget_monthly_bedrock_usd
      )
      error_message = "Bedrock の予算の金額が、budget_monthly_bedrock_usd と一致しない。"
    }
    postcondition {
      condition = (
        toset([for n in self.notification : n.threshold if n.notification_type == "ACTUAL" && n.threshold_type == "PERCENTAGE"]) ==
        toset(var.budget_monthly_bedrock_actual_thresholds) &&
        length(self.notification) == length(var.budget_monthly_bedrock_actual_thresholds)
      )
      error_message = "Bedrock の予算のアラートが、budget_monthly_bedrock_actual_thresholds の実績のしきい値と一致しない。"
    }
    postcondition {
      condition     = alltrue([for n in self.notification : contains(tolist(n.subscriber_sns_topic_arns), aws_sns_topic.budget_alerts.arn)])
      error_message = "Bedrock の予算のアラートの通知先が、予算の通知用のトピックになっていない。"
    }
  }
}

# Budget Action の実行ロール。権限は deny-bedrock の SCP をメンバーアカウントに付け外しすることだけ(基本設計書 4.1.3)。
# Budget Action の有無にかかわらず作る(データソースに依存しないため、plan が失敗しない)。
resource "aws_iam_role" "budget_action" {
  name = "${local.name_prefix}-role-budget-action"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowBudgetsAssumeRole"
        Effect    = "Allow"
        Principal = { Service = "budgets.amazonaws.com" }
        Action    = "sts:AssumeRole"
        # この管理アカウントの、Bedrock の予算の Budget Action からだけ引き受けられるようにする(混乱した代理の防止)
        Condition = {
          StringEquals = { "aws:SourceAccount" = var.management_account_id }
          ArnLike      = { "aws:SourceArn" = "arn:aws:budgets::${var.management_account_id}:budget/${local.budget_monthly_bedrock_name}/action/*" }
        }
      },
    ]
  })
}

resource "aws_iam_role_policy" "budget_action" {
  name = "${local.name_prefix}-policy-budget-action-scp"
  role = aws_iam_role.budget_action.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "AttachDetachDenyBedrockScpOnMemberAccount"
        Effect   = "Allow"
        Action   = ["organizations:AttachPolicy", "organizations:DetachPolicy"]
        Resource = [aws_organizations_policy.deny_bedrock.arn, local.member_account_arn]
      },
    ]
  })
}

resource "aws_budgets_budget_action" "deny_bedrock" {
  count = var.create_bedrock_budget_action ? 1 : 0

  budget_name        = data.aws_budgets_budget.monthly_bedrock[0].name
  action_type        = "APPLY_SCP_POLICY"
  approval_model     = "AUTOMATIC"
  notification_type  = "ACTUAL"
  execution_role_arn = aws_iam_role.budget_action.arn

  action_threshold {
    action_threshold_type  = "PERCENTAGE"
    action_threshold_value = var.budget_action_threshold_percent
  }

  definition {
    scp_action_definition {
      policy_id  = aws_organizations_policy.deny_bedrock.id
      target_ids = [var.member_account_id]
    }
  }

  subscriber {
    address           = aws_sns_topic.budget_alerts.arn
    subscription_type = "SNS"
  }

  depends_on = [aws_iam_role_policy.budget_action]
}
