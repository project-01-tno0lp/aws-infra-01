# SCP の文(NFR-SEC-011、基本設計書 5.5.3)。予算の数値は org/terraform.tfvars から読まれる。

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

run "tc_nfr_sec_011_01_scp_region_limit" {
  command = plan

  assert {
    condition     = length(jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement) == 2
    error_message = "既定(scp_restrict_models = false)では、(i) は第1・第2の文だけにする。"
  }

  assert {
    condition = (
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[0].Sid == "DenyOutsideAllowedRegions" &&
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[0].Effect == "Deny" &&
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[0].Condition.StringNotEquals["aws:RequestedRegion"] == ["ap-northeast-1", "us-east-1"]
    )
    error_message = "第1の文は、東京と us-east-1 以外の操作を拒否する。"
  }

  assert {
    condition = alltrue([
      for action in ["iam:*", "organizations:*", "budgets:*", "sso:*", "bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"] :
      contains(jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[0].NotAction, action)
    ])
    error_message = "第1の文の NotAction に、グローバルなサービスと Bedrock の推論の操作を含める。"
  }

  assert {
    condition = (
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[1].Sid == "DenyBedrockInvokeOutsideAllowedDestinations" &&
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[1].Action == ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"] &&
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[1].Condition.StringNotEquals["aws:RequestedRegion"] == ["ap-northeast-1", "ap-northeast-3", "unspecified"]
    )
    error_message = "第2の文は、Bedrock の推論を、東京・大阪・unspecified 以外で拒否する。"
  }

  assert {
    condition     = aws_organizations_policy.guardrail["region-limit"].name == "project-01-shared-scp-region-limit"
    error_message = "SCP の名前が命名規則(CON-007)と違う。"
  }
}

run "tc_nfr_sec_011_02_scp_restrict_models_enabled" {
  command = plan

  variables {
    scp_restrict_models               = true
    scp_allowed_inference_profile_ids = ["global.example.model-a", "jp.example.model-a"]
    scp_allowed_foundation_model_ids  = ["example.model-a"]
  }

  assert {
    condition = (
      length(jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement) == 3 &&
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[2].Sid == "DenyBedrockInvokeOtherModels" &&
      jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[2].Action == ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    )
    error_message = "scp_restrict_models = true で、第3の文を加える。"
  }

  assert {
    condition = jsondecode(aws_organizations_policy.guardrail["region-limit"].content).Statement[2].NotResource == [
      "arn:aws:bedrock:*:*:inference-profile/global.example.model-a",
      "arn:aws:bedrock:*:*:inference-profile/jp.example.model-a",
      "arn:aws:bedrock:*:*:application-inference-profile/*",
      "arn:aws:bedrock:*::foundation-model/example.model-a",
    ]
    error_message = "第3の文の NotResource は、変数の推論プロファイル・アプリケーション推論プロファイル・基盤モデルの ARN にする。"
  }
}

run "tc_nfr_sec_011_03_scp_restrict_models_requires_ids" {
  command = plan

  variables {
    scp_restrict_models = true
  }

  expect_failures = [var.scp_restrict_models]
}

run "tc_nfr_sec_011_04_scp_protect_trail" {
  command = plan

  assert {
    condition = (
      length(jsondecode(aws_organizations_policy.guardrail["protect-trail"].content).Statement) == 1 &&
      jsondecode(aws_organizations_policy.guardrail["protect-trail"].content).Statement[0].Effect == "Deny" &&
      jsondecode(aws_organizations_policy.guardrail["protect-trail"].content).Statement[0].Resource == "*" &&
      jsondecode(aws_organizations_policy.guardrail["protect-trail"].content).Statement[0].Action == [
        "cloudtrail:StopLogging", "cloudtrail:DeleteTrail", "cloudtrail:UpdateTrail", "cloudtrail:PutEventSelectors",
      ]
    )
    error_message = "(ii) は、証跡の停止・削除・変更の4つの操作を、例外なしで拒否する。"
  }
}

run "tc_nfr_sec_011_05_scp_deny_leave_org" {
  command = plan

  assert {
    condition = (
      length(jsondecode(aws_organizations_policy.guardrail["deny-leave-org"].content).Statement) == 1 &&
      jsondecode(aws_organizations_policy.guardrail["deny-leave-org"].content).Statement[0].Effect == "Deny" &&
      jsondecode(aws_organizations_policy.guardrail["deny-leave-org"].content).Statement[0].Action == ["organizations:LeaveOrganization"]
    )
    error_message = "(iii) は、組織からの離脱を拒否する。"
  }
}

run "tc_nfr_sec_011_06_scp_protect_bootstrap" {
  command = plan

  assert {
    condition = [for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement : s.Sid] == [
      "ProtectBootstrapRoles", "ProtectBootstrapPolicies", "ProtectGitHubOidcProvider", "ProtectEnvLockTable", "ProtectChangeNotifyTopic",
    ]
    error_message = "既定(バケット名・プレフィックスリストのIDなし)では、名前の決まったリソースの5つの文だけにする。"
  }

  assert {
    condition = alltrue([
      for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement :
      s.Effect == "Deny" && s.Condition.ArnNotLike["aws:PrincipalArn"] == [
        "arn:aws:iam::*:role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_ExampleOperator_*",
      ]
    ])
    error_message = "(iv) のすべての文で、運用者の許可セットのロールだけを例外にする。"
  }

  assert {
    condition = (
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[0].Resource == [
        "arn:aws:iam::*:role/*project-01-shared-role-gha-*",
        "arn:aws:iam::*:role/*project-01-shared-role-claude-readonly",
      ] &&
      contains(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[0].Action, "iam:UpdateAssumeRolePolicy") &&
      contains(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[0].Action, "iam:DeleteRolePermissionsBoundary")
    )
    error_message = "(iv) は、GitHub Actions 用の Role と Claude 確認用 Role の変更・削除・ポリシーの付け外しを拒否する。"
  }

  assert {
    condition = (
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[1].Resource == [
        "arn:aws:iam::*:policy/*project-01-shared-policy-app-boundary",
        "arn:aws:iam::*:policy/*project-01-shared-policy-deny-data-read",
      ] &&
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[2].Resource == [
        "arn:aws:iam::*:oidc-provider/token.actions.githubusercontent.com",
      ] &&
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[3].Resource == [
        "arn:aws:dynamodb:*:*:table/project-01-shared-ddb-envlock",
      ] &&
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[4].Resource == [
        "arn:aws:sns:*:*:project-01-shared-sns-change-notify",
        "arn:aws:sns:*:*:project-01-shared-sns-change-notify:*",
      ]
    )
    error_message = "(iv) の対象は、boundary・共通の deny・OIDC プロバイダ・環境ロックのテーブル・管理外の変更の通知用のトピックにする。"
  }

  assert {
    condition = alltrue([
      for action in ["sns:Subscribe", "sns:Unsubscribe", "sns:SetSubscriptionAttributes", "sns:SetTopicAttributes", "sns:DeleteTopic"] :
      contains(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[4].Action, action)
    ]) && !contains(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[4].Action, "sns:Publish")
    error_message = "管理外の変更の通知用のトピックは、購読の追加・解除・属性の変更を含めて拒否し、通知の発行は拒否しない。"
  }

  assert {
    condition = alltrue([
      for action in [
        "dynamodb:UpdateTable", "dynamodb:UpdateContributorInsights", "dynamodb:UpdateTableReplicaAutoScaling",
        "dynamodb:EnableKinesisStreamingDestination", "dynamodb:DisableKinesisStreamingDestination", "dynamodb:DeleteTable",
      ] :
      contains(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[3].Action, action)
    ])
    error_message = "環境ロックのテーブルの設定の変更と削除を拒否する。"
  }

  assert {
    condition = alltrue([
      for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement :
      !contains(s.Action, "dynamodb:PutItem") && !contains(s.Action, "dynamodb:DeleteItem")
    ])
    error_message = "環境ロックのテーブルの項目の書き込みは拒否しない(基本設計書 5.4.4)。"
  }
}

run "tc_nfr_sec_011_07_scp_protect_bootstrap_buckets_and_prefix_list" {
  command = plan

  variables {
    bootstrap_bucket_names = [
      "project-01-shared-s3-tfstate-example", "project-01-shared-s3-tfplan-example",
      "project-01-shared-s3-appdata-example", "project-01-shared-s3-trail-example",
    ]
    operator_prefix_list_id = "pl-0123456789abcdef0"
  }

  assert {
    condition = (
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[5].Sid == "ProtectBootstrapBuckets" &&
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[5].Resource == [
        "arn:aws:s3:::project-01-shared-s3-tfstate-example",
        "arn:aws:s3:::project-01-shared-s3-tfplan-example",
        "arn:aws:s3:::project-01-shared-s3-appdata-example",
        "arn:aws:s3:::project-01-shared-s3-trail-example",
      ] &&
      alltrue([
        for action in [
          "s3:PutBucket*", "s3:DeleteBucket*", "s3:PutEncryptionConfiguration", "s3:PutLifecycleConfiguration",
          "s3:PutInventoryConfiguration", "s3:PutAnalyticsConfiguration", "s3:PutMetricsConfiguration",
          "s3:PutAccelerateConfiguration", "s3:PutIntelligentTieringConfiguration",
        ] :
        contains(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[5].Action, action)
      ]) &&
      !contains(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[5].Action, "s3:PutObject")
    )
    error_message = "バケット名を渡すと、バケットのポリシー・設定の変更と削除を拒否する文を加える(オブジェクトの書き込みは拒否しない)。"
  }

  assert {
    condition = (
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[6].Sid == "ProtectOperatorPrefixList" &&
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[6].Resource == [
        "arn:aws:ec2:*:*:prefix-list/pl-0123456789abcdef0",
      ] &&
      jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement[6].Action == [
        "ec2:CreateManagedPrefixList", "ec2:ModifyManagedPrefixList",
        "ec2:DeleteManagedPrefixList", "ec2:RestoreManagedPrefixListVersion",
      ]
    )
    error_message = "プレフィックスリストのIDを渡すと、基本設計書 5.4.4 の4つの操作を拒否する文を加える。"
  }

  assert {
    condition = alltrue([
      for s in slice(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement, 5, 7) :
      s.Effect == "Deny" && s.Condition.ArnNotLike["aws:PrincipalArn"] == [
        "arn:aws:iam::*:role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_ExampleOperator_*",
      ]
    ])
    error_message = "バケットとプレフィックスリストの文も、運用者の許可セットのロールだけを例外にする。"
  }
}

run "tc_nfr_sec_011_08_scp_count_size_and_target" {
  command = plan

  # 文字数がいちばん大きくなる形(第3の文、バケット4つ、プレフィックスリストあり)で確かめる
  variables {
    scp_restrict_models               = true
    scp_allowed_inference_profile_ids = ["global.example.model-a-v1:0", "global.example.model-b-v1:0", "jp.example.model-a-v1:0"]
    scp_allowed_foundation_model_ids  = ["example.model-a-v1:0", "example.model-b-v1:0"]
    # 実際の名前の接尾辞はランダム8文字。gitleaks のルールに当たらないよう、同じ長さを区切りを入れた形で作る。
    bootstrap_bucket_names = [
      "project-01-shared-s3-tfstate-abc-efgh", "project-01-shared-s3-tfplan-abc-efgh",
      "project-01-shared-s3-appdata-abc-efgh", "project-01-shared-s3-trail-abc-efgh",
    ]
    operator_prefix_list_id        = "pl-0123456789abcdef0"
    operator_permission_set_name   = "ExampleOperatorPermissionSet0001"
    organization_trail_bucket_name = "project-01-shared-s3-trail-abc-efgh"
  }

  assert {
    condition     = length(jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement) == 8
    error_message = "最大の形では、(iv) は8つの文(固定の5つ、バケット、プレフィックスリスト、証跡のログの削除)にする。"
  }

  assert {
    condition     = keys(aws_organizations_policy_attachment.guardrail) == ["deny-leave-org", "protect-bootstrap", "protect-trail", "region-limit"]
    error_message = "メンバーアカウントに直接付ける自前の SCP は (i)〜(iv) の4つにする(deny-bedrock は Terraform で付けない)。"
  }

  assert {
    condition     = alltrue([for a in aws_organizations_policy_attachment.guardrail : a.target_id == var.member_account_id])
    error_message = "ガードレールの SCP は、メンバーアカウントに直接付ける。"
  }

  assert {
    condition     = length(aws_organizations_policy_attachment.guardrail) + 2 <= 10
    error_message = "FullAWSAccess と deny-bedrock を含めて、メンバーアカウントに直接付く SCP を10個以内にする。"
  }

  assert {
    condition = alltrue(concat(
      [for p in aws_organizations_policy.guardrail : length(p.content) <= 10240],
      [length(aws_organizations_policy.deny_bedrock.content) <= 10240],
    ))
    error_message = "1つの SCP は10,240文字以内にする。"
  }

  assert {
    condition     = alltrue([for p in aws_organizations_policy.guardrail : p.type == "SERVICE_CONTROL_POLICY"])
    error_message = "ガードレールは SCP として作る。"
  }
}

run "tc_nfr_sec_011_09_scp_permission_set_name_validation" {
  command = plan

  variables {
    operator_permission_set_name = "Operator*"
  }

  expect_failures = [var.operator_permission_set_name]
}

run "tc_nfr_sec_011_10_scp_permission_set_name_rejects_underscore" {
  command = plan

  # AWSReservedSSO_Example_* は、Example_Admin のような別の許可セットのロールにも当たってしまう
  variables {
    operator_permission_set_name = "Example_Operator"
  }

  expect_failures = [var.operator_permission_set_name]
}

run "tc_nfr_sec_011_11_scp_restrict_models_requires_foundation_ids" {
  command = plan

  variables {
    scp_restrict_models               = true
    scp_allowed_inference_profile_ids = ["global.example.model-a"]
  }

  expect_failures = [var.scp_restrict_models]
}

run "tc_nfr_sec_011_12_scp_restrict_models_requires_profile_ids" {
  command = plan

  variables {
    scp_restrict_models              = true
    scp_allowed_foundation_model_ids = ["example.model-a"]
  }

  expect_failures = [var.scp_restrict_models]
}

run "tc_nfr_sec_011_13_scp_model_ids_reject_wildcard" {
  command = plan

  variables {
    scp_allowed_inference_profile_ids = ["global.*"]
    scp_allowed_foundation_model_ids  = ["*"]
  }

  expect_failures = [var.scp_allowed_inference_profile_ids, var.scp_allowed_foundation_model_ids]
}

run "tc_nfr_sec_011_14_scp_bucket_names_prefix" {
  command = plan

  variables {
    bootstrap_bucket_names = [
      "project-01-shared-s3-tfstate-example", "project-01-shared-s3-tfplan-example",
      "project-01-shared-s3-appdata-example", "other-bucket-example",
    ]
  }

  expect_failures = [var.bootstrap_bucket_names]
}

run "tc_nfr_sec_011_15_scp_bucket_names_count" {
  command = plan

  variables {
    bootstrap_bucket_names = ["project-01-shared-s3-tfstate-example", "project-01-shared-s3-trail-example"]
  }

  expect_failures = [var.bootstrap_bucket_names]
}

run "tc_nfr_sec_011_16_scp_prefix_list_id_format" {
  command = plan

  variables {
    operator_prefix_list_id = "project-01-shared-pl-operator"
  }

  expect_failures = [var.operator_prefix_list_id]
}

run "tc_nfr_sec_011_17_scp_count_limit_precondition" {
  command = plan

  # 手で SCP を付けて、直接付く数が上限を超える場合を作る(4 + 7 = 11)
  variables {
    scp_other_attachments_on_member = 7
  }

  expect_failures = [aws_organizations_policy_attachment.guardrail]
}

run "tc_nfr_sec_011_18_scp_size_limit_precondition" {
  command = plan

  # 許可する ID を多く並べ、(i) の SCP を10,240文字より長くする
  variables {
    scp_restrict_models               = true
    scp_allowed_inference_profile_ids = [for i in range(200) : format("global.example.model-%03d-v1:0", i)]
    scp_allowed_foundation_model_ids  = ["example.model-a"]
  }

  expect_failures = [aws_organizations_policy.guardrail]
}

run "tc_nfr_sec_011_19_scp_deny_trail_log_deletion" {
  command = plan

  variables {
    organization_trail_bucket_name = "project-01-shared-s3-trail-example"
  }

  assert {
    condition = (
      one([
        for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement : s
        if s.Sid == "DenyTrailLogDeletion"
      ]).Effect == "Deny" &&
      one([
        for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement : s
        if s.Sid == "DenyTrailLogDeletion"
      ]).Resource == ["arn:aws:s3:::project-01-shared-s3-trail-example/*"] &&
      one([
        for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement : s
        if s.Sid == "DenyTrailLogDeletion"
      ]).Action == ["s3:DeleteObject", "s3:DeleteObjectVersion"]
    )
    error_message = "証跡の保存用バケットの名前を渡すと、そのバケットのオブジェクト全体の削除(DeleteObject・DeleteObjectVersion)を拒否する文を加える。"
  }

  assert {
    condition = !can(one([
      for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement : s
      if s.Sid == "DenyTrailLogDeletion"
    ]).Condition)
    error_message = "証跡のログの削除の拒否には、運用者の許可セットを含めて例外(Condition)を付けない。"
  }
}

run "tc_nfr_sec_011_20_scp_no_trail_log_statement_without_bucket" {
  command = plan

  assert {
    condition = !contains(
      [for s in jsondecode(aws_organizations_policy.guardrail["protect-bootstrap"].content).Statement : s.Sid],
      "DenyTrailLogDeletion",
    )
    error_message = "証跡の保存用バケットの名前が空の間は、証跡のログの削除を拒否する文を作らない。"
  }
}
