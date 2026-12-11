# 予算の通知用のトピック(基本設計書 4.1.2・5.4.2)。メールの購読は、運用者の PC の変数から作る(5.10.3)。

resource "aws_sns_topic" "budget_alerts" {
  # checkov:skip=CKV_AWS_26:AWS Budgets から KMS で暗号化したトピックに送るには、Budgets に使わせるカスタマー管理キー(月額の費用)が要る。通知の中身は予算の名前と金額だけで、秘密を含まない。
  name = "${local.name_prefix}-sns-budget-alerts"
}

locals {
  # "sns:*" ではトピックのポリシーの作成が失敗した。AWS の文書でトピックのポリシーに書ける11個のうち、AWS の既定のポリシーにある8つを選んだ(このトピックで使う操作を含む)。
  # 残る GetDataProtectionPolicy・PutDataProtectionPolicy・ListTagsForResource は、文書には載っているが apply で受け付けられるかは確かめておらず、
  # apply をもう一度失敗させないために入れない。この3つは TLS 以外でも拒否されない。
  budget_alerts_deny_insecure_actions = [
    "sns:Publish",
    "sns:Subscribe",
    "sns:GetTopicAttributes",
    "sns:SetTopicAttributes",
    "sns:AddPermission",
    "sns:RemovePermission",
    "sns:DeleteTopic",
    "sns:ListSubscriptionsByTopic",
  ]
}

resource "aws_sns_topic_policy" "budget_alerts" {
  arn = aws_sns_topic.budget_alerts.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowBudgetsPublish"
        Effect    = "Allow"
        Principal = { Service = "budgets.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.budget_alerts.arn
        # この管理アカウントの予算からの発行だけを許す(混乱した代理の防止)。
        # 管理アカウントのIDは、provider の allowed_account_ids で実際の接続先と一致することが保証される。
        Condition = {
          StringEquals = { "aws:SourceAccount" = var.management_account_id }
          ArnLike      = { "aws:SourceArn" = "arn:aws:budgets::${var.management_account_id}:*" }
        }
      },
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = local.budget_alerts_deny_insecure_actions
        Resource  = aws_sns_topic.budget_alerts.arn
        Condition = {
          Bool = { "aws:SecureTransport" = "false" }
        }
      },
    ]
  })
}

resource "aws_sns_topic_subscription" "budget_alerts_email" {
  topic_arn = aws_sns_topic.budget_alerts.arn
  protocol  = "email"
  endpoint  = var.budget_alert_email
}
