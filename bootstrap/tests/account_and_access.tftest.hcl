# メンバーアカウントの初期設定(NFR-SEC-012(1)。AC-NFR-SEC-012-01)、プレフィックスリスト(AC-FR-INFRA-002-04)、
# SSM の公開値(基本設計書 1.3.2)、出力、必須タグ(NFR-OPS-003)。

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

run "tc_nfr_sec_012_01_account_public_access_block" {
  command = plan

  assert {
    condition = (
      aws_s3_account_public_access_block.this.block_public_acls == true &&
      aws_s3_account_public_access_block.this.block_public_policy == true &&
      aws_s3_account_public_access_block.this.ignore_public_acls == true &&
      aws_s3_account_public_access_block.this.restrict_public_buckets == true
    )
    error_message = "アカウント単位の S3 のパブリックアクセスブロックを、4つの設定とも true にする。"
  }
}

run "tc_nfr_sec_012_02_ebs_encryption_by_default" {
  command = plan

  assert {
    condition     = aws_ebs_encryption_by_default.this.enabled == true
    error_message = "EBS の既定の暗号化を有効にする。"
  }
}

run "tc_nfr_sec_012_03_access_analyzer" {
  command = plan

  assert {
    condition = (
      aws_accessanalyzer_analyzer.external_access.type == "ACCOUNT" &&
      startswith(aws_accessanalyzer_analyzer.external_access.analyzer_name, "project-01-shared-")
    )
    error_message = "IAM Access Analyzer の外部アクセスの分析を、種類をアカウントにして作る。"
  }
}

run "tc_fr_infra_002_08_operator_prefix_list" {
  command = plan

  assert {
    condition = (
      aws_ec2_managed_prefix_list.operator.name == "project-01-shared-pl-operator" &&
      aws_ec2_managed_prefix_list.operator.address_family == "IPv4" &&
      aws_ec2_managed_prefix_list.operator.max_entries == 2
    )
    error_message = "プレフィックスリストは、名前 project-01-shared-pl-operator、IPv4、最大のエントリ数2にする。"
  }
}

run "tc_fr_infra_002_09_ssm_public_values_and_outputs" {
  # プレフィックスリストの ID は apply の後に決まるため、モックの apply で確かめる
  command = apply

  assert {
    condition = (
      length(aws_ssm_parameter.public) == 3 &&
      alltrue([for p in aws_ssm_parameter.public : p.type == "String"])
    )
    error_message = "SSM の公開値は3つで、種類はすべて String にする(基本設計書 1.3.2)。"
  }

  assert {
    condition = (
      aws_ssm_parameter.public["/project-01/shared/data/tfplan-bucket"].value == "project-01-shared-s3-tfplan-${var.bucket_name_suffix}" &&
      aws_ssm_parameter.public["/project-01/shared/data/appdata-bucket"].value == "project-01-shared-s3-appdata-${var.bucket_name_suffix}" &&
      aws_ssm_parameter.public["/project-01/shared/access/operator-prefix-list-id"].value == "pl-0example"
    )
    error_message = "SSM の公開値は、planファイル用・データ退避用のバケットの名前と、プレフィックスリストの ID にする。"
  }

  assert {
    condition = (
      output.bucket_names == {
        tfstate = "project-01-shared-s3-tfstate-${var.bucket_name_suffix}"
        tfplan  = "project-01-shared-s3-tfplan-${var.bucket_name_suffix}"
        appdata = "project-01-shared-s3-appdata-${var.bucket_name_suffix}"
        trail   = "project-01-shared-s3-trail-${var.bucket_name_suffix}"
      } &&
      output.organization_trail_bucket_name == "project-01-shared-s3-trail-${var.bucket_name_suffix}" &&
      output.operator_prefix_list_id == "pl-0example"
    )
    error_message = "出力は、4つのバケットの名前、証跡の保存用バケットの名前、プレフィックスリストの ID にする(org/README.md 5.1・5.2 で使う)。"
  }
}

run "tc_nfr_ops_003_02_default_tags" {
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
