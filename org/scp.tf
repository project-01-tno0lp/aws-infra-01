# メンバーアカウントに付ける SCP(NFR-SEC-011、基本設計書 5.5.3、ADR-0036)。
# (i)〜(iv) を別々のポリシーにし、メンバーアカウントに直接付ける。分け方と付け先の理由、数の上限は
# docs/detailed-design/security.md に書く。AWS が作った DenyLeaveAndCloseAccount は管理しない(ADR-0036)。

locals {
  # 1つの対象に直接付けられる SCP の数と、1つの SCP の文字数の上限
  scp_max_per_target = 10
  scp_max_characters = 10240


  # ---- (i) リージョンの制限と Bedrock の推論の例外 ----
  bedrock_invoke_actions = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]

  scp_region_base_statements = [
    {
      Sid    = "DenyOutsideAllowedRegions"
      Effect = "Deny"
      NotAction = concat([
        "iam:*", "organizations:*", "account:*", "sts:*",
        "route53:*", "route53domains:*", "cloudfront:*",
        "budgets:*", "ce:*", "cur:*", "billing:*", "pricing:*",
        "support:*", "health:*", "trustedadvisor:*",
        "sso:*", "identitystore:*", "access-analyzer:*",
      ], local.bedrock_invoke_actions)
      Resource = "*"
      Condition = {
        StringNotEquals = { "aws:RequestedRegion" = ["ap-northeast-1", "us-east-1"] }
      }
    },
    {
      Sid      = "DenyBedrockInvokeOutsideAllowedDestinations"
      Effect   = "Deny"
      Action   = local.bedrock_invoke_actions
      Resource = "*"
      Condition = {
        # unspecified は Global 推論、ap-northeast-3 は jp. の推論プロファイルの送信先(基本設計書 5.5.3)
        StringNotEquals = { "aws:RequestedRegion" = ["ap-northeast-1", "ap-northeast-3", "unspecified"] }
      }
    },
  ]

  # 第3の文は、モデルIDを一次情報で確かめた後(手順8b)にだけ付ける。仮の ID で付けると、正しい呼び出しまで拒否されるため。
  scp_region_model_statement = {
    Sid    = "DenyBedrockInvokeOtherModels"
    Effect = "Deny"
    Action = local.bedrock_invoke_actions
    NotResource = concat(
      [for id in var.scp_allowed_inference_profile_ids : "arn:aws:bedrock:*:*:inference-profile/${id}"],
      # アプリケーション推論プロファイルの ARN の末尾は作成時に決まる識別子のため、ワイルドカードにする(基本設計書 5.5.3)
      ["arn:aws:bedrock:*:*:application-inference-profile/*"],
      [for id in var.scp_allowed_foundation_model_ids : "arn:aws:bedrock:*::foundation-model/${id}"],
    )
  }

  scp_region_statements = concat(
    local.scp_region_base_statements,
    var.scp_restrict_models ? [local.scp_region_model_statement] : [],
  )

  # ---- (ii) 証跡の保護 ----
  scp_protect_trail_statements = [
    {
      Sid      = "DenyCloudTrailChanges"
      Effect   = "Deny"
      Action   = ["cloudtrail:StopLogging", "cloudtrail:DeleteTrail", "cloudtrail:UpdateTrail", "cloudtrail:PutEventSelectors"]
      Resource = "*"
    },
  ]

  # ---- (iii) 組織からの離脱の禁止(AWS が作った DenyLeaveAndCloseAccount と重なるが、自前にも書く。ADR-0036) ----
  scp_deny_leave_org_statements = [
    {
      Sid      = "DenyLeaveOrganization"
      Effect   = "Deny"
      Action   = ["organizations:LeaveOrganization"]
      Resource = "*"
    },
  ]

  # ---- (iv) bootstrap/ の保護(基本設計書 5.4.4 の一覧) ----
  # 例外は運用者の許可セットのロールだけ(証跡のログの削除の拒否は、例外なし)。パスの書き方は基本設計書 5.5.3 のとおり。
  operator_role_arn_pattern = "arn:aws:iam::*:role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_${var.operator_permission_set_name}_*"
  scp_operator_exception = {
    ArnNotLike = { "aws:PrincipalArn" = [local.operator_role_arn_pattern] }
  }

  # IAM のロール・ポリシーはパスを決めていないため、名前の前に * を置き、どのパスでも当たるようにする。
  scp_protect_bootstrap_fixed_statements = [
    {
      Sid    = "ProtectBootstrapRoles"
      Effect = "Deny"
      Action = [
        "iam:AttachRolePolicy", "iam:DetachRolePolicy",
        "iam:PutRolePolicy", "iam:DeleteRolePolicy",
        "iam:PutRolePermissionsBoundary", "iam:DeleteRolePermissionsBoundary",
        "iam:UpdateAssumeRolePolicy", "iam:UpdateRole", "iam:UpdateRoleDescription",
        "iam:TagRole", "iam:UntagRole", "iam:DeleteRole",
      ]
      Resource = [
        "arn:aws:iam::*:role/*${local.name_prefix}-role-gha-*",
        "arn:aws:iam::*:role/*${local.name_prefix}-role-claude-readonly",
      ]
      Condition = local.scp_operator_exception
    },
    {
      Sid    = "ProtectBootstrapPolicies"
      Effect = "Deny"
      Action = [
        "iam:CreatePolicyVersion", "iam:DeletePolicyVersion", "iam:SetDefaultPolicyVersion",
        "iam:TagPolicy", "iam:UntagPolicy", "iam:DeletePolicy",
      ]
      Resource = [
        "arn:aws:iam::*:policy/*${local.name_prefix}-policy-app-boundary",
        "arn:aws:iam::*:policy/*${local.name_prefix}-policy-deny-data-read",
      ]
      Condition = local.scp_operator_exception
    },
    {
      Sid    = "ProtectGitHubOidcProvider"
      Effect = "Deny"
      Action = [
        "iam:AddClientIDToOpenIDConnectProvider", "iam:RemoveClientIDFromOpenIDConnectProvider",
        "iam:UpdateOpenIDConnectProviderThumbprint",
        "iam:TagOpenIDConnectProvider", "iam:UntagOpenIDConnectProvider",
        "iam:DeleteOpenIDConnectProvider",
      ]
      Resource  = ["arn:aws:iam::*:oidc-provider/token.actions.githubusercontent.com"]
      Condition = local.scp_operator_exception
    },
    {
      Sid    = "ProtectEnvLockTable"
      Effect = "Deny"
      # 項目の読み書きは apply 用 Role に許すため、テーブルの設定の変更と削除だけを拒否する(基本設計書 5.4.4)
      Action = [
        "dynamodb:UpdateTable", "dynamodb:UpdateTimeToLive", "dynamodb:UpdateContinuousBackups",
        "dynamodb:UpdateContributorInsights", "dynamodb:UpdateTableReplicaAutoScaling",
        "dynamodb:EnableKinesisStreamingDestination", "dynamodb:DisableKinesisStreamingDestination",
        "dynamodb:PutResourcePolicy", "dynamodb:DeleteResourcePolicy",
        "dynamodb:TagResource", "dynamodb:UntagResource", "dynamodb:DeleteTable",
      ]
      Resource  = ["arn:aws:dynamodb:*:*:table/${local.name_prefix}-ddb-envlock"]
      Condition = local.scp_operator_exception
    },
    {
      Sid    = "ProtectChangeNotifyTopic"
      Effect = "Deny"
      # 購読の解除と購読の属性の変更は、購読の ARN(トピックの ARN の後ろに :<識別子>)が対象になる。
      # 通知の発行(sns:Publish)は拒否しない(管理外の変更の通知を送る仕組みが使うため)。
      Action = [
        "sns:SetTopicAttributes", "sns:AddPermission", "sns:RemovePermission",
        "sns:PutDataProtectionPolicy", "sns:Subscribe", "sns:Unsubscribe", "sns:SetSubscriptionAttributes",
        "sns:TagResource", "sns:UntagResource", "sns:DeleteTopic",
      ]
      Resource = [
        "arn:aws:sns:*:*:${local.name_prefix}-sns-change-notify",
        "arn:aws:sns:*:*:${local.name_prefix}-sns-change-notify:*",
      ]
      Condition = local.scp_operator_exception
    },
  ]

  # バケット名とプレフィックスリストのIDはコミットしないため、bootstrap/ の apply の後に変数で渡したときだけ文を作る。
  scp_protect_bootstrap_bucket_statements = length(var.bootstrap_bucket_names) == 0 ? [] : [
    {
      Sid    = "ProtectBootstrapBuckets"
      Effect = "Deny"
      # s3:PutBucket* に当たらない、バケットの設定の操作も並べる(サービス認可リファレンスの名前)
      Action = [
        "s3:PutBucket*", "s3:DeleteBucket*",
        "s3:PutEncryptionConfiguration", "s3:PutLifecycleConfiguration", "s3:PutReplicationConfiguration",
        "s3:PutInventoryConfiguration", "s3:PutAnalyticsConfiguration", "s3:PutMetricsConfiguration",
        "s3:PutAccelerateConfiguration", "s3:PutIntelligentTieringConfiguration",
      ]
      Resource  = [for name in var.bootstrap_bucket_names : "arn:aws:s3:::${name}"]
      Condition = local.scp_operator_exception
    },
  ]

  scp_protect_bootstrap_prefix_list_statements = var.operator_prefix_list_id == "" ? [] : [
    {
      Sid    = "ProtectOperatorPrefixList"
      Effect = "Deny"
      Action = [
        "ec2:CreateManagedPrefixList", "ec2:ModifyManagedPrefixList",
        "ec2:DeleteManagedPrefixList", "ec2:RestoreManagedPrefixListVersion",
      ]
      Resource  = ["arn:aws:ec2:*:*:prefix-list/${var.operator_prefix_list_id}"]
      Condition = local.scp_operator_exception
    },
  ]

  # 証跡のログの削除の拒否(運用者の決定。2026-12-11)。保存用バケットは証跡だけの専用のバケットのため、オブジェクト全体を対象にする。
  # CloudTrail の書き込みはサービス自身が行い、365日のライフサイクルによる削除は S3 自身が行うため、どちらも SCP では止まらない。
  # 運用者も消せないよう、例外(運用者の許可セット)は付けない。消す必要があるときは、この文を外す PR を出す。
  scp_protect_bootstrap_trail_log_statements = var.organization_trail_bucket_name == "" ? [] : [
    {
      Sid      = "DenyTrailLogDeletion"
      Effect   = "Deny"
      Action   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
      Resource = ["arn:aws:s3:::${var.organization_trail_bucket_name}/*"]
    },
  ]

  scp_protect_bootstrap_statements = concat(
    local.scp_protect_bootstrap_fixed_statements,
    local.scp_protect_bootstrap_bucket_statements,
    local.scp_protect_bootstrap_prefix_list_statements,
    local.scp_protect_bootstrap_trail_log_statements,
  )

  # メンバーアカウントに付けるガードレールの SCP(キーは名前の <説明> の部分)
  guardrail_scps = {
    "region-limit" = {
      description = "NFR-SEC-011 (i): restrict regions, with Bedrock inference exceptions"
      content     = jsonencode({ Version = "2012-10-17", Statement = local.scp_region_statements })
    }
    "protect-trail" = {
      description = "NFR-SEC-011 (ii): deny stopping or changing CloudTrail trails"
      content     = jsonencode({ Version = "2012-10-17", Statement = local.scp_protect_trail_statements })
    }
    "deny-leave-org" = {
      description = "NFR-SEC-011 (iii): deny leaving the organization"
      content     = jsonencode({ Version = "2012-10-17", Statement = local.scp_deny_leave_org_statements })
    }
    "protect-bootstrap" = {
      description = "NFR-SEC-011 (iv): protect bootstrap resources except for the operator permission set, and deny deleting trail logs with no exception"
      content     = jsonencode({ Version = "2012-10-17", Statement = local.scp_protect_bootstrap_statements })
    }
  }

  # ---- Budget Action で付ける SCP(NFR-COST-002、基本設計書 4.1.3) ----
  scp_deny_bedrock_content = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "DenyBedrockInvocation"
        Effect = "Deny"
        # InvokeModel* は、ストリーミングに加えて、将来の呼び出し方(双方向のストリーム等)も止める(運用者の決定。2026-12-11)
        Action   = ["bedrock:InvokeModel*", "bedrock:ApplyGuardrail"]
        Resource = "*"
      },
    ]
  })
}

resource "aws_organizations_policy" "guardrail" {
  for_each = local.guardrail_scps

  name        = "${local.name_prefix}-scp-${each.key}"
  description = each.value.description
  type        = "SERVICE_CONTROL_POLICY"
  content     = each.value.content

  lifecycle {
    # 誤った destroy・置き換えでガードレールが外れないようにする。外すときは、先にこの行を消す PR を出す(org/README.md 10章)
    prevent_destroy = true

    precondition {
      condition     = length(each.value.content) <= local.scp_max_characters
      error_message = "SCP の文字数が上限(10,240文字)を超える。"
    }
  }
}

resource "aws_organizations_policy_attachment" "guardrail" {
  for_each = local.guardrail_scps

  policy_id = aws_organizations_policy.guardrail[each.key].id
  target_id = var.member_account_id

  lifecycle {
    # 付け先が外れると、SCP があってもガードレールが効かない。外すときは、先にこの行を消す PR を出す(org/README.md 10章)
    prevent_destroy = true

    precondition {
      condition     = length(local.guardrail_scps) + var.scp_other_attachments_on_member <= local.scp_max_per_target
      error_message = "メンバーアカウントに直接付く SCP の数が上限(10個)を超える。"
    }
  }
}

# Budget Action の実行時にだけ付く。Terraform では付けない(付けると、Budget Action の付け外しと食い違う)。
resource "aws_organizations_policy" "deny_bedrock" {
  name        = "${local.name_prefix}-scp-deny-bedrock"
  description = "NFR-COST-002: attached by the Budget Action when the Bedrock budget reaches 100 percent"
  type        = "SERVICE_CONTROL_POLICY"
  content     = local.scp_deny_bedrock_content
}
