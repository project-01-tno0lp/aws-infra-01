# 変数の検査:アカウントID(FR-INFRA-001)と予算の値(NFR-COST-001)。
# 予算の値の既定は org/terraform.tfvars(付録Aの値)から読まれ、各 run で1つの値だけを壊す。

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

run "tc_fr_infra_001_04_management_account_id_digits" {
  command = plan

  variables {
    management_account_id = format("%011d", 1)
  }

  expect_failures = [var.management_account_id]
}

run "tc_fr_infra_001_05_member_account_id_digits" {
  command = plan

  variables {
    member_account_id = format("%013d", 2)
  }

  expect_failures = [var.member_account_id]
}

run "tc_fr_infra_001_06_member_differs_from_management" {
  command = plan

  variables {
    member_account_id = format("%012d", 1)
  }

  expect_failures = [var.member_account_id]
}

run "tc_nfr_cost_001_06_budget_amounts_positive" {
  command = plan

  variables {
    budget_monthly_total_usd             = 0
    budget_monthly_total_final_check_usd = -1
    budget_daily_total_usd               = 0
    budget_monthly_bedrock_usd           = 0
    budget_action_threshold_percent      = 0
  }

  expect_failures = [
    var.budget_monthly_total_usd,
    var.budget_monthly_total_final_check_usd,
    var.budget_daily_total_usd,
    var.budget_monthly_bedrock_usd,
    var.budget_action_threshold_percent,
  ]
}

run "tc_nfr_cost_001_07_budget_thresholds_not_empty" {
  command = plan

  variables {
    budget_monthly_total_actual_thresholds   = []
    budget_monthly_total_forecast_thresholds = []
    budget_daily_total_actual_thresholds     = []
    budget_monthly_bedrock_actual_thresholds = []
  }

  expect_failures = [
    var.budget_monthly_total_actual_thresholds,
    var.budget_monthly_total_forecast_thresholds,
    var.budget_daily_total_actual_thresholds,
    var.budget_monthly_bedrock_actual_thresholds,
  ]
}

run "tc_nfr_cost_001_08_budget_thresholds_positive" {
  command = plan

  variables {
    budget_monthly_total_actual_thresholds   = [50, 0, 100]
    budget_monthly_total_forecast_thresholds = [-100]
    budget_daily_total_actual_thresholds     = [0]
    budget_monthly_bedrock_actual_thresholds = [80, 0]
  }

  expect_failures = [
    var.budget_monthly_total_actual_thresholds,
    var.budget_monthly_total_forecast_thresholds,
    var.budget_daily_total_actual_thresholds,
    var.budget_monthly_bedrock_actual_thresholds,
  ]
}
