# 組織の証跡の切り替え(FR-INFRA-001)と必須タグ(NFR-OPS-003、基本設計書 5.10.3)。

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

run "tc_fr_infra_001_01_trail_disabled_by_default" {
  command = plan

  assert {
    condition     = length(aws_cloudtrail.organization) == 0
    error_message = "既定(bootstrap/ の apply の前)では、組織の証跡を作らない。"
  }
}

run "tc_fr_infra_001_02_trail_enabled" {
  command = plan

  variables {
    create_organization_trail      = true
    organization_trail_bucket_name = "project-01-shared-s3-trail-example"
  }

  assert {
    condition = (
      length(aws_cloudtrail.organization) == 1 &&
      aws_cloudtrail.organization[0].name == "project-01-shared-trail-org" &&
      aws_cloudtrail.organization[0].s3_bucket_name == "project-01-shared-s3-trail-example" &&
      aws_cloudtrail.organization[0].is_organization_trail == true
    )
    error_message = "組織の証跡を、bootstrap/ の保存用バケットに記録する形で作る。"
  }

  assert {
    condition = (
      aws_cloudtrail.organization[0].is_multi_region_trail == true &&
      aws_cloudtrail.organization[0].include_global_service_events == true &&
      aws_cloudtrail.organization[0].enable_log_file_validation == true &&
      aws_cloudtrail.organization[0].enable_logging == true
    )
    error_message = "組織の証跡は、すべてのリージョンとグローバルなサービスの管理イベントを、検証できる形で記録する。"
  }
}

run "tc_fr_infra_001_03_trail_requires_bucket" {
  command = plan

  variables {
    create_organization_trail = true
  }

  expect_failures = [var.create_organization_trail]
}

run "tc_nfr_ops_003_01_default_tags" {
  command = plan

  assert {
    condition = local.default_tags == {
      Project     = "project-01"
      Environment = "shared"
      ManagedBy   = "terraform"
      Repository  = "aws-infra-01"
    }
    error_message = "provider の default_tags は、必須タグ4つにする。"
  }
}
