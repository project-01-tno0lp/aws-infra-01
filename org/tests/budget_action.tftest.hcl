# Budget Action・deny-bedrock の SCP・実行ロール(NFR-COST-002、基本設計書 4.1.3)。
#
# run の順序の依存:同じファイルの run は state を引き継ぐ。
# - 02・04 は apply で、予算の通知用のトピックを state に作る。
# - 06(通知先の違い)は、トピックの ARN が決まっている必要があるため、04 より後に置く(実際の再 apply と同じく、
#   トピックが既にある状態の plan で確かめる)。05・07 は金額・しきい値だけで止まり、順序に依存しない。
# run を並べ替えるときは、この依存を崩さない。番号と並びはそろえる。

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

run "tc_nfr_cost_002_01_deny_bedrock_scp" {
  command = plan

  assert {
    condition = (
      aws_organizations_policy.deny_bedrock.name == "project-01-shared-scp-deny-bedrock" &&
      aws_organizations_policy.deny_bedrock.type == "SERVICE_CONTROL_POLICY" &&
      length(jsondecode(aws_organizations_policy.deny_bedrock.content).Statement) == 1 &&
      jsondecode(aws_organizations_policy.deny_bedrock.content).Statement[0].Effect == "Deny" &&
      jsondecode(aws_organizations_policy.deny_bedrock.content).Statement[0].Resource == "*" &&
      jsondecode(aws_organizations_policy.deny_bedrock.content).Statement[0].Action == [
        "bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream", "bedrock:ApplyGuardrail",
      ]
    )
    error_message = "deny-bedrock は、InvokeModel・InvokeModelWithResponseStream・ApplyGuardrail を拒否する。"
  }

  assert {
    condition     = !contains(keys(aws_organizations_policy_attachment.guardrail), "deny-bedrock")
    error_message = "deny-bedrock は Terraform で付けない(Budget Action だけが付ける)。"
  }
}

run "tc_nfr_cost_002_02_budget_action_role_scope" {
  command = apply

  assert {
    condition = (
      aws_iam_role.budget_action.name == "project-01-shared-role-budget-action" &&
      length(jsondecode(aws_iam_role.budget_action.assume_role_policy).Statement) == 1 &&
      jsondecode(aws_iam_role.budget_action.assume_role_policy).Statement[0].Principal.Service == "budgets.amazonaws.com" &&
      jsondecode(aws_iam_role.budget_action.assume_role_policy).Statement[0].Action == "sts:AssumeRole" &&
      jsondecode(aws_iam_role.budget_action.assume_role_policy).Statement[0].Condition.StringEquals["aws:SourceAccount"] == var.management_account_id &&
      jsondecode(aws_iam_role.budget_action.assume_role_policy).Statement[0].Condition.ArnLike["aws:SourceArn"] ==
      "arn:aws:budgets::${var.management_account_id}:budget/project-01-shared-budget-monthly-bedrock/action/*"
    )
    error_message = "実行ロールは、この管理アカウントの Bedrock の予算の Budget Action だけが引き受けられる。"
  }

  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.budget_action.policy).Statement) == 1 &&
      jsondecode(aws_iam_role_policy.budget_action.policy).Statement[0].Effect == "Allow" &&
      jsondecode(aws_iam_role_policy.budget_action.policy).Statement[0].Action == ["organizations:AttachPolicy", "organizations:DetachPolicy"]
    )
    error_message = "実行ロールの操作は、SCP の付け外しだけにする。"
  }

  assert {
    condition = jsondecode(aws_iam_role_policy.budget_action.policy).Statement[0].Resource == [
      "arn:aws:organizations::mgmt-account:policy/o-example/service_control_policy/p-examplepolicy",
      "arn:aws:organizations::mgmt-account:account/o-example/${var.member_account_id}",
    ]
    error_message = "実行ロールの対象は、deny-bedrock の SCP とメンバーアカウントだけにする。"
  }
}

run "tc_nfr_cost_002_03_budget_action_disabled_by_default" {
  command = plan

  assert {
    condition = (
      length(aws_budgets_budget_action.deny_bedrock) == 0 &&
      length(data.aws_budgets_budget.monthly_bedrock) == 0
    )
    error_message = "既定では、Bedrock の予算を読まず、Budget Action を作らない。"
  }
}

run "tc_nfr_cost_002_04_budget_action_enabled" {
  command = apply

  variables {
    create_bedrock_budget_action = true
  }

  override_data {
    target = data.aws_budgets_budget.monthly_bedrock[0]
    values = {
      name         = "project-01-shared-budget-monthly-bedrock"
      budget_type  = "COST"
      time_unit    = "MONTHLY"
      budget_limit = [{ amount = "15.0", unit = "USD" }]
      notification = [
        {
          comparison_operator        = "GREATER_THAN"
          notification_type          = "ACTUAL"
          threshold                  = 80
          threshold_type             = "PERCENTAGE"
          subscriber_email_addresses = []
          subscriber_sns_topic_arns  = ["arn:aws:sns:ap-northeast-1:aws:project-01-shared-sns-budget-alerts"]
        },
        {
          comparison_operator        = "GREATER_THAN"
          notification_type          = "ACTUAL"
          threshold                  = 100
          threshold_type             = "PERCENTAGE"
          subscriber_email_addresses = []
          subscriber_sns_topic_arns  = ["arn:aws:sns:ap-northeast-1:aws:project-01-shared-sns-budget-alerts"]
        },
      ]
    }
  }

  assert {
    condition = (
      length(aws_budgets_budget_action.deny_bedrock) == 1 &&
      aws_budgets_budget_action.deny_bedrock[0].budget_name == "project-01-shared-budget-monthly-bedrock" &&
      aws_budgets_budget_action.deny_bedrock[0].action_type == "APPLY_SCP_POLICY" &&
      aws_budgets_budget_action.deny_bedrock[0].approval_model == "AUTOMATIC" &&
      aws_budgets_budget_action.deny_bedrock[0].notification_type == "ACTUAL"
    )
    error_message = "Budget Action は、Bedrock の予算の実績で、承認を待たずに SCP を付ける。"
  }

  assert {
    condition = (
      aws_budgets_budget_action.deny_bedrock[0].action_threshold[0].action_threshold_type == "PERCENTAGE" &&
      aws_budgets_budget_action.deny_bedrock[0].action_threshold[0].action_threshold_value == 100
    )
    error_message = "Budget Action のしきい値は、実績100%にする。"
  }

  assert {
    condition = (
      aws_budgets_budget_action.deny_bedrock[0].definition[0].scp_action_definition[0].policy_id == aws_organizations_policy.deny_bedrock.id &&
      aws_budgets_budget_action.deny_bedrock[0].definition[0].scp_action_definition[0].target_ids == toset([var.member_account_id]) &&
      aws_budgets_budget_action.deny_bedrock[0].execution_role_arn == aws_iam_role.budget_action.arn
    )
    error_message = "Budget Action は、deny-bedrock をメンバーアカウントだけに、実行ロールで付ける。"
  }

  assert {
    condition = aws_budgets_budget_action.deny_bedrock[0].subscriber == toset([{
      address           = aws_sns_topic.budget_alerts.arn
      subscription_type = "SNS"
    }])
    error_message = "Budget Action の通知は、予算の通知用のトピックに送る。"
  }
}

run "tc_nfr_cost_002_05_bedrock_budget_amount_mismatch" {
  command = plan

  variables {
    create_bedrock_budget_action = true
  }

  override_data {
    target = data.aws_budgets_budget.monthly_bedrock[0]
    values = {
      name         = "project-01-shared-budget-monthly-bedrock"
      budget_type  = "COST"
      time_unit    = "MONTHLY"
      budget_limit = [{ amount = "20.0", unit = "USD" }]
      notification = [
        {
          comparison_operator        = "GREATER_THAN"
          notification_type          = "ACTUAL"
          threshold                  = 80
          threshold_type             = "PERCENTAGE"
          subscriber_email_addresses = []
          subscriber_sns_topic_arns  = ["arn:aws:sns:ap-northeast-1:aws:project-01-shared-sns-budget-alerts"]
        },
        {
          comparison_operator        = "GREATER_THAN"
          notification_type          = "ACTUAL"
          threshold                  = 100
          threshold_type             = "PERCENTAGE"
          subscriber_email_addresses = []
          subscriber_sns_topic_arns  = ["arn:aws:sns:ap-northeast-1:aws:project-01-shared-sns-budget-alerts"]
        },
      ]
    }
  }

  expect_failures = [data.aws_budgets_budget.monthly_bedrock]
}

run "tc_nfr_cost_002_06_bedrock_budget_topic_mismatch" {
  # 04 の apply でトピックが state にあるため、plan の時点で通知先まで確かめられる(先頭のコメント)
  command = plan

  variables {
    create_bedrock_budget_action = true
  }

  override_data {
    target = data.aws_budgets_budget.monthly_bedrock[0]
    values = {
      name         = "project-01-shared-budget-monthly-bedrock"
      budget_type  = "COST"
      time_unit    = "MONTHLY"
      budget_limit = [{ amount = "15.0", unit = "USD" }]
      notification = [
        {
          comparison_operator        = "GREATER_THAN"
          notification_type          = "ACTUAL"
          threshold                  = 80
          threshold_type             = "PERCENTAGE"
          subscriber_email_addresses = []
          subscriber_sns_topic_arns  = ["arn:aws:sns:ap-northeast-1:aws:another-topic"]
        },
        {
          comparison_operator        = "GREATER_THAN"
          notification_type          = "ACTUAL"
          threshold                  = 100
          threshold_type             = "PERCENTAGE"
          subscriber_email_addresses = []
          subscriber_sns_topic_arns  = ["arn:aws:sns:ap-northeast-1:aws:another-topic"]
        },
      ]
    }
  }

  expect_failures = [data.aws_budgets_budget.monthly_bedrock]
}

run "tc_nfr_cost_002_07_bedrock_budget_threshold_mismatch" {
  command = plan

  variables {
    create_bedrock_budget_action = true
  }

  override_data {
    target = data.aws_budgets_budget.monthly_bedrock[0]
    values = {
      name         = "project-01-shared-budget-monthly-bedrock"
      budget_type  = "COST"
      time_unit    = "MONTHLY"
      budget_limit = [{ amount = "15.0", unit = "USD" }]
      notification = [
        {
          comparison_operator        = "GREATER_THAN"
          notification_type          = "ACTUAL"
          threshold                  = 100
          threshold_type             = "PERCENTAGE"
          subscriber_email_addresses = []
          subscriber_sns_topic_arns  = ["arn:aws:sns:ap-northeast-1:aws:project-01-shared-sns-budget-alerts"]
        },
      ]
    }
  }

  expect_failures = [data.aws_budgets_budget.monthly_bedrock]
}
