# 出力は運用者の PC でだけ見る(Bedrock の予算を CLI で作るときの通知先等)。PR・Issue に貼らない(共通安全ルール S2)。

output "budget_alerts_topic_arn" {
  description = "予算の通知用のトピックの ARN(Bedrock の予算の通知先に使う)。"
  value       = aws_sns_topic.budget_alerts.arn
}

output "deny_bedrock_policy_id" {
  description = "Budget Action で付ける SCP の ID(否定テスト 0-12 で手動で付け外しするときに使う)。"
  value       = aws_organizations_policy.deny_bedrock.id
}

output "guardrail_policy_ids" {
  description = "メンバーアカウントに付けたガードレールの SCP の ID。"
  value       = { for key, policy in aws_organizations_policy.guardrail : key => policy.id }
}

output "organization_trail_arn" {
  description = "組織の証跡の ARN(bootstrap/ の保存用バケットのポリシーの条件に使う)。作らないときは null。"
  value       = one(aws_cloudtrail.organization[*].arn)
}
