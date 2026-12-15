# S3 バケット4つ(FR-INFRA-002。AC-FR-INFRA-002-01)とライフサイクル(基本設計書 3.2.1・2.7.3。AC-NFR-DATA-004-01)。
# planファイルの保存期間は bootstrap/terraform.tfvars(付録Aの値)から読まれる。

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

run "tc_fr_infra_002_01_bucket_names" {
  command = plan

  assert {
    condition = (
      length(aws_s3_bucket.this) == 4 &&
      aws_s3_bucket.this["tfstate"].bucket == "project-01-shared-s3-tfstate-${var.bucket_name_suffix}" &&
      aws_s3_bucket.this["tfplan"].bucket == "project-01-shared-s3-tfplan-${var.bucket_name_suffix}" &&
      aws_s3_bucket.this["appdata"].bucket == "project-01-shared-s3-appdata-${var.bucket_name_suffix}" &&
      aws_s3_bucket.this["trail"].bucket == "project-01-shared-s3-trail-${var.bucket_name_suffix}"
    )
    error_message = "バケットは4つで、名前は project-01-shared-s3-<用途>-<ランダム8文字> にする(CON-007)。"
  }

  assert {
    condition     = alltrue([for bucket in aws_s3_bucket.this : coalesce(bucket.force_destroy, false) == false])
    error_message = "バケットに force_destroy を付けない(中身があるバケットを消せないようにする)。"
  }
}

run "tc_fr_infra_002_02_bucket_baseline_settings" {
  command = plan

  assert {
    condition = (
      length(aws_s3_bucket_versioning.this) == 4 &&
      alltrue([for v in aws_s3_bucket_versioning.this : v.versioning_configuration[0].status == "Enabled"])
    )
    error_message = "4つのバケットのバージョニングを有効にする。"
  }

  assert {
    condition = (
      length(aws_s3_bucket_server_side_encryption_configuration.this) == 4 &&
      alltrue(flatten([
        for c in aws_s3_bucket_server_side_encryption_configuration.this : [
          for r in c.rule : [for d in r.apply_server_side_encryption_by_default : d.sse_algorithm == "AES256"]
        ]
      ]))
    )
    error_message = "4つのバケットの暗号化を SSE-S3(AES256)にする(基本設計書 5.4.2)。"
  }

  assert {
    condition = (
      length(aws_s3_bucket_public_access_block.this) == 4 &&
      alltrue([for p in aws_s3_bucket_public_access_block.this : p.block_public_acls && p.block_public_policy && p.ignore_public_acls && p.restrict_public_buckets])
    )
    error_message = "4つのバケットのパブリックアクセスブロックを、4つの設定とも true にする。"
  }

  assert {
    condition = (
      length(aws_s3_bucket_ownership_controls.this) == 4 &&
      alltrue([for o in aws_s3_bucket_ownership_controls.this : o.rule[0].object_ownership == "BucketOwnerEnforced"])
    )
    error_message = "4つのバケットの所有者を強制(BucketOwnerEnforced)にする。"
  }

  assert {
    condition = alltrue([
      for purpose, bucket in aws_s3_bucket.this : (
        aws_s3_bucket_versioning.this[purpose].bucket == bucket.bucket &&
        aws_s3_bucket_server_side_encryption_configuration.this[purpose].bucket == bucket.bucket &&
        aws_s3_bucket_public_access_block.this[purpose].bucket == bucket.bucket &&
        aws_s3_bucket_ownership_controls.this[purpose].bucket == bucket.bucket &&
        aws_s3_bucket_policy.this[purpose].bucket == bucket.bucket
      )
    ])
    error_message = "各設定は、同じ用途のバケットに付ける。"
  }
}

run "tc_fr_infra_002_03_deny_insecure_transport" {
  command = plan

  assert {
    condition = alltrue([
      for purpose, policy in aws_s3_bucket_policy.this : anytrue([
        for s in jsondecode(policy.policy).Statement : (
          s.Sid == "DenyInsecureTransport" &&
          s.Effect == "Deny" &&
          s.Principal == "*" &&
          s.Action == "s3:*" &&
          toset(s.Resource) == toset([
            "arn:aws:s3:::${aws_s3_bucket.this[purpose].bucket}",
            "arn:aws:s3:::${aws_s3_bucket.this[purpose].bucket}/*",
          ]) &&
          s.Condition == { Bool = { "aws:SecureTransport" = "false" } }
        )
      ])
    ])
    error_message = "4つのバケットのポリシーで、バケットとオブジェクトへの TLS 以外の接続(aws:SecureTransport が false)を拒否する。"
  }

  assert {
    condition = alltrue([
      for purpose in ["tfstate", "tfplan", "appdata"] : length(jsondecode(aws_s3_bucket_policy.this[purpose].policy).Statement) == 1
    ])
    error_message = "証跡の保存用以外の3つのバケットのポリシーは、TLS 以外の拒否の文だけにする(許可の文を置かない)。"
  }
}

run "tc_fr_infra_002_04_trail_bucket_policy" {
  command = plan

  assert {
    condition     = length(jsondecode(aws_s3_bucket_policy.this["trail"].policy).Statement) == 5
    error_message = "証跡の保存用バケットのポリシーは、TLS 以外の拒否、組織の証跡の3つの許可、組織の証跡以外の書き込みの拒否の文にする。"
  }

  assert {
    condition = anytrue([
      for s in jsondecode(aws_s3_bucket_policy.this["trail"].policy).Statement : (
        s.Sid == "AWSCloudTrailAclCheck" &&
        s.Effect == "Allow" &&
        s.Principal == { Service = "cloudtrail.amazonaws.com" } &&
        s.Action == "s3:GetBucketAcl" &&
        s.Resource == "arn:aws:s3:::project-01-shared-s3-trail-${var.bucket_name_suffix}" &&
        s.Condition == { StringEquals = { "aws:SourceArn" = "arn:aws:cloudtrail:ap-northeast-1:${var.management_account_id}:trail/project-01-shared-trail-org" } }
      )
    ])
    error_message = "CloudTrail の s3:GetBucketAcl を、組織の証跡の ARN(aws:SourceArn)に限って許す。"
  }

  assert {
    condition = length([
      for s in jsondecode(aws_s3_bucket_policy.this["trail"].policy).Statement : s
      if s.Effect == "Allow" && s.Action == "s3:PutObject" &&
      s.Principal == { Service = "cloudtrail.amazonaws.com" } &&
      contains([
        "arn:aws:s3:::project-01-shared-s3-trail-${var.bucket_name_suffix}/AWSLogs/${var.management_account_id}/*",
        "arn:aws:s3:::project-01-shared-s3-trail-${var.bucket_name_suffix}/AWSLogs/${var.organization_id}/*",
      ], s.Resource) &&
      s.Condition == {
        StringEquals = {
          "s3:x-amz-acl"  = "bucket-owner-full-control"
          "aws:SourceArn" = "arn:aws:cloudtrail:ap-northeast-1:${var.management_account_id}:trail/project-01-shared-trail-org"
        }
      }
    ]) == 2
    error_message = "CloudTrail の s3:PutObject を、AWSLogs/<管理アカウントID>/ と AWSLogs/<組織ID>/ の2つに、組織の証跡の ARN と bucket-owner-full-control の条件で許す。"
  }
}

run "tc_fr_infra_002_15_trail_bucket_deny_other_put" {
  command = plan

  assert {
    condition = length([
      for s in jsondecode(aws_s3_bucket_policy.this["trail"].policy).Statement : s
      if s.Sid == "DenyPutObjectExceptOrganizationTrail" &&
      s.Effect == "Deny" &&
      s.Principal == "*" &&
      s.Action == "s3:PutObject" &&
      s.Resource == "arn:aws:s3:::project-01-shared-s3-trail-${var.bucket_name_suffix}/*" &&
      s.Condition == {
        StringNotEquals = { "aws:SourceArn" = "arn:aws:cloudtrail:ap-northeast-1:${var.management_account_id}:trail/project-01-shared-trail-org" }
      }
    ]) == 1
    error_message = "証跡の保存用バケットのポリシーで、aws:SourceArn が組織の証跡の ARN と一致しない s3:PutObject を、オブジェクト全体について、すべての主体に拒否する(StringNotEquals。キーのない要求も拒否される)。"
  }

  assert {
    # 拒否の文の条件と、許可の文の aws:SourceArn がずれると、組織の証跡の書き込みも止まる
    condition = alltrue([
      for s in jsondecode(aws_s3_bucket_policy.this["trail"].policy).Statement :
      s.Condition.StringEquals["aws:SourceArn"] == "arn:aws:cloudtrail:ap-northeast-1:${var.management_account_id}:trail/project-01-shared-trail-org"
      if s.Effect == "Allow"
    ])
    error_message = "許可の文の aws:SourceArn は、拒否の文の条件と同じ組織の証跡の ARN にする。"
  }
}

run "tc_fr_infra_002_05_tfstate_lifecycle" {
  command = plan

  assert {
    condition = (
      aws_s3_bucket_lifecycle_configuration.tfstate.bucket == aws_s3_bucket.this["tfstate"].bucket &&
      length(aws_s3_bucket_lifecycle_configuration.tfstate.rule) == 1
    )
    error_message = "state 用バケットのライフサイクルは、規則1つにする。"
  }

  assert {
    condition = (
      aws_s3_bucket_lifecycle_configuration.tfstate.rule[0].status == "Enabled" &&
      aws_s3_bucket_lifecycle_configuration.tfstate.rule[0].noncurrent_version_expiration[0].newer_noncurrent_versions == 30 &&
      aws_s3_bucket_lifecycle_configuration.tfstate.rule[0].noncurrent_version_expiration[0].noncurrent_days == 1 &&
      length(aws_s3_bucket_lifecycle_configuration.tfstate.rule[0].expiration) == 0
    )
    error_message = "state 用バケットは、過去のバージョンを新しいものから30世代残し、現行のバージョンは期限切れにしない(基本設計書 3.2.1)。"
  }
}

run "tc_fr_infra_002_06_tfplan_lifecycle" {
  # expired_object_delete_marker は provider が値を決める属性で、plan では値が分からない。
  # モックの apply では、設定に書かないと false になるため、日数の規則に true を書いていないことを apply で確かめる。
  command = apply

  assert {
    condition = (
      aws_s3_bucket_lifecycle_configuration.tfplan.bucket == aws_s3_bucket.this["tfplan"].bucket &&
      length(aws_s3_bucket_lifecycle_configuration.tfplan.rule) == 2 &&
      alltrue([for r in aws_s3_bucket_lifecycle_configuration.tfplan.rule : r.status == "Enabled" && r.filter[0].prefix == "plans/"])
    )
    error_message = "planファイル用バケットのライフサイクルは、plans/ だけを対象にする(drift/・costs/ は v1.3 で決める)。"
  }

  assert {
    condition = anytrue([
      for r in aws_s3_bucket_lifecycle_configuration.tfplan.rule : (
        length(r.expiration) == 1 && r.expiration[0].days == 7 &&
        r.expiration[0].expired_object_delete_marker == false &&
        length(r.noncurrent_version_expiration) == 1 && r.noncurrent_version_expiration[0].noncurrent_days == 1
      )
    ])
    error_message = "plans/ の現行のバージョンを7日(付録A)で期限切れにし、過去のバージョンになった翌日に消す。削除マーカーの設定は、日数と同じ規則に置かない。"
  }

  assert {
    condition = anytrue([
      for r in aws_s3_bucket_lifecycle_configuration.tfplan.rule : length(r.expiration) == 1 && r.expiration[0].expired_object_delete_marker == true
    ])
    error_message = "plans/ の期限切れの削除マーカーを消す。"
  }
}

run "tc_fr_infra_002_07_trail_lifecycle" {
  # expired_object_delete_marker は provider が値を決める属性で、plan では値が分からない。
  # モックの apply では、設定に書かないと false になるため、日数の規則に true を書いていないことを apply で確かめる。
  command = apply

  assert {
    condition = (
      aws_s3_bucket_lifecycle_configuration.trail.bucket == aws_s3_bucket.this["trail"].bucket &&
      length(aws_s3_bucket_lifecycle_configuration.trail.rule) == 2 &&
      alltrue([for r in aws_s3_bucket_lifecycle_configuration.trail.rule : r.status == "Enabled"])
    )
    error_message = "証跡の保存用バケットのライフサイクルは、規則2つにする。"
  }

  assert {
    condition = anytrue([
      for r in aws_s3_bucket_lifecycle_configuration.trail.rule : (
        length(r.expiration) == 1 && r.expiration[0].days == 365 &&
        r.expiration[0].expired_object_delete_marker == false &&
        length(r.noncurrent_version_expiration) == 1 && r.noncurrent_version_expiration[0].noncurrent_days == 1
      )
    ])
    error_message = "証跡のログを365日で期限切れにし、過去のバージョンになった翌日に消す(基本設計書 3.2.1)。削除マーカーの設定は、日数と同じ規則に置かない。"
  }

  assert {
    condition = anytrue([
      for r in aws_s3_bucket_lifecycle_configuration.trail.rule : length(r.expiration) == 1 && r.expiration[0].expired_object_delete_marker == true
    ])
    error_message = "証跡の保存用バケットの期限切れの削除マーカーを消す。"
  }
}

run "tc_nfr_data_004_01_appdata_lifecycle" {
  command = plan

  assert {
    condition = (
      aws_s3_bucket_lifecycle_configuration.appdata.bucket == aws_s3_bucket.this["appdata"].bucket &&
      length(aws_s3_bucket_lifecycle_configuration.appdata.rule) == 1
    )
    error_message = "データ退避用バケットのライフサイクルは、規則1つにする。"
  }

  assert {
    condition = (
      aws_s3_bucket_lifecycle_configuration.appdata.rule[0].status == "Enabled" &&
      length(aws_s3_bucket_lifecycle_configuration.appdata.rule[0].noncurrent_version_expiration) == 1 &&
      aws_s3_bucket_lifecycle_configuration.appdata.rule[0].noncurrent_version_expiration[0].noncurrent_days == 30 &&
      aws_s3_bucket_lifecycle_configuration.appdata.rule[0].noncurrent_version_expiration[0].newer_noncurrent_versions == null &&
      length(aws_s3_bucket_lifecycle_configuration.appdata.rule[0].expiration) == 0
    )
    error_message = "データ退避用バケットは、削除・上書きされた過去のバージョンを30日後に消し、現行のバージョンは期限切れにしない(現行の10世代は退避のタスクが残す。基本設計書 2.7.3)。"
  }
}
