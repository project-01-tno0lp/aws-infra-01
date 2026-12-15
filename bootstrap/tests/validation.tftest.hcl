# 変数の検査:バケット名の接尾辞(CON-007)、アカウントID と組織ID(FR-INFRA-002)、planファイルの保存期間(付録A)。
# 境界の内側の値(組織ID の10文字・32文字)は、expect_failures を置かず、plan が通ることを確かめる。
# planファイルの保存期間の既定は bootstrap/terraform.tfvars(付録Aの値)から読まれ、各 run で1つの値だけを壊す。

mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  # 架空のアカウントID と組織ID。gitleaks のルール(12桁の数字、組織ID の形)に当たらないよう、関数で作る。
  member_account_id     = format("%012d", 2)
  management_account_id = format("%012d", 1)
  organization_id       = join("", ["o-", "exampleorg01"])
  bucket_name_suffix    = "test0001"
}

run "tc_con_007_01_bucket_name_suffix_length" {
  command = plan

  variables {
    bucket_name_suffix = "test001"
  }

  expect_failures = [var.bucket_name_suffix]
}

run "tc_con_007_02_bucket_name_suffix_too_long" {
  command = plan

  variables {
    bucket_name_suffix = "test00001"
  }

  expect_failures = [var.bucket_name_suffix]
}

run "tc_con_007_03_bucket_name_suffix_uppercase" {
  command = plan

  variables {
    bucket_name_suffix = "Test0001"
  }

  expect_failures = [var.bucket_name_suffix]
}

run "tc_con_007_04_bucket_name_suffix_symbol" {
  command = plan

  variables {
    bucket_name_suffix = "test-001"
  }

  expect_failures = [var.bucket_name_suffix]
}

run "tc_con_007_05_bucket_name_suffix_empty" {
  command = plan

  variables {
    bucket_name_suffix = ""
  }

  expect_failures = [var.bucket_name_suffix]
}

run "tc_fr_infra_002_10_member_account_id_digits" {
  command = plan

  variables {
    member_account_id = format("%011d", 2)
  }

  expect_failures = [var.member_account_id]
}

run "tc_fr_infra_002_11_management_account_id_digits" {
  command = plan

  variables {
    management_account_id = format("%013d", 1)
  }

  expect_failures = [var.management_account_id]
}

run "tc_fr_infra_002_12_management_differs_from_member" {
  command = plan

  variables {
    management_account_id = format("%012d", 2)
  }

  expect_failures = [var.management_account_id]
}

run "tc_fr_infra_002_13_organization_id_format" {
  command = plan

  variables {
    organization_id = "org-example"
  }

  expect_failures = [var.organization_id]
}

run "tc_fr_infra_002_14_plans_expiration_days_positive" {
  command = plan

  variables {
    tfplan_plans_expiration_days = 0
  }

  expect_failures = [var.tfplan_plans_expiration_days]
}

run "tc_fr_infra_002_16_plans_expiration_days_integer" {
  command = plan

  variables {
    tfplan_plans_expiration_days = 7.5
  }

  expect_failures = [var.tfplan_plans_expiration_days]
}

# 組織ID の長さの境界(o- の後の10〜32文字)。gitleaks のルールに当たらないよう、関数で作る。
run "tc_fr_infra_002_17_organization_id_length_min" {
  command = plan

  variables {
    organization_id = join("", ["o-", format("%010d", 0)])
  }
}

run "tc_fr_infra_002_18_organization_id_too_short" {
  command = plan

  variables {
    organization_id = join("", ["o-", format("%09d", 0)])
  }

  expect_failures = [var.organization_id]
}

run "tc_fr_infra_002_19_organization_id_length_max" {
  command = plan

  variables {
    organization_id = join("", ["o-", format("%032d", 0)])
  }
}

run "tc_fr_infra_002_20_organization_id_too_long" {
  command = plan

  variables {
    organization_id = join("", ["o-", format("%033d", 0)])
  }

  expect_failures = [var.organization_id]
}
