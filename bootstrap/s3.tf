# S3 バケット4つ(FR-INFRA-002。AC-FR-INFRA-002-01)。4つに共通の設定は for_each でそろえ、ライフサイクルだけを用途ごとに書く。
# 暗号化は SSE-S3 とする(基本設計書 5.4.2:deny-data-read の kms:Decrypt の拒否が state・plan のファイルの読み取りを妨げないため。
# ほかの2つも、カスタマー管理キーの月額の費用を避けて同じにする)。

locals {
  # 基本設計書 3.2.1 の保持期間(要件定義書付録Aの値ではない)
  tfstate_noncurrent_versions_to_keep = 30
  trail_expiration_days               = 365

  # 基本設計書 2.7.3(付録B)。削除・上書きされた退避ファイルの過去のバージョンを消すまでの日数。
  # 現行の退避ファイルの10世代は、退避のタスクが件数で残すため、ここでは設定しない。
  appdata_noncurrent_days = 30

  # 組織の証跡(org/cloudtrail.tf)は、管理アカウントの東京リージョンに、この名前で作られる
  organization_trail_arn = "arn:aws:cloudtrail:ap-northeast-1:${var.management_account_id}:trail/${local.name_prefix}-trail-org"
}

resource "aws_s3_bucket" "this" {
  # checkov:skip=CKV_AWS_144:クロスリージョンレプリケーションは設計にない。複製先のバケットと転送の費用がかかる。リージョンは東京に限る(基本設計書 1.1.2)。
  # checkov:skip=CKV_AWS_145:カスタマー管理キーは月額の費用がかかる。state 用・planファイル用は SSE-S3 と決めている(基本設計書 5.4.2)。ほかの2つも SSE-S3 にそろえる。
  # checkov:skip=CKV_AWS_18:サーバーアクセスログは設計にない。ログの置き場所のバケットと保存の費用がかかる。バケットの設定の変更は組織の証跡の管理イベントに記録される。
  # checkov:skip=CKV2_AWS_62:イベントの通知は設計にない。
  # checkov:skip=CKV2_AWS_61:4つとも下でライフサイクルを設定している。Checkov が for_each のバケットとライフサイクルの設定を結び付けられず失敗するため、対象外にする(terraform test の TC-FR-INFRA-002-05〜07・TC-NFR-DATA-004-01 で確かめる)。
  for_each = local.bucket_names

  bucket = each.value

  lifecycle {
    # 誤った destroy・置き換え(接尾辞の変更等)で、state・証跡のログ・退避のデータを失わないようにする。
    # 外すときは、先にこの行を消す PR を出す(bootstrap/README.md 9章)
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.bucket

  versioning_configuration {
    status = "Enabled"
  }

  lifecycle {
    # 破棄するとバージョニングが停止され、上書き・削除の前の版が残らなくなる(bootstrap/README.md 9章)
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.bucket

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.bucket

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_ownership_controls" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.bucket

  rule {
    object_ownership = "BucketOwnerEnforced"
  }

  lifecycle {
    prevent_destroy = true
  }
}

# ---------------------------------------------------------------------------
# バケットポリシー:4つとも TLS 以外の接続を拒否し、証跡の保存用バケットだけ組織の証跡からの書き込みを許し、それ以外の書き込みを拒否する
# ---------------------------------------------------------------------------

locals {
  bucket_arns = { for purpose, bucket in aws_s3_bucket.this : purpose => "arn:aws:s3:::${bucket.bucket}" }

  deny_insecure_transport_statements = {
    for purpose, arn in local.bucket_arns : purpose => {
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [arn, "${arn}/*"]
      Condition = {
        Bool = { "aws:SecureTransport" = "false" }
      }
    }
  }

  # AWS の文書(CloudTrail の組織の証跡の Amazon S3 バケットポリシー)の形。aws:SourceArn で、組織の証跡からの要求だけに限る(混乱した代理の防止)。
  # 書き込み先は、管理アカウント自身のログ(AWSLogs/<管理アカウントID>/)と、組織のログ(AWSLogs/<組織ID>/)の2つ。
  trail_bucket_statements = [
    {
      Sid       = "AWSCloudTrailAclCheck"
      Effect    = "Allow"
      Principal = { Service = "cloudtrail.amazonaws.com" }
      Action    = "s3:GetBucketAcl"
      Resource  = local.bucket_arns["trail"]
      Condition = {
        StringEquals = { "aws:SourceArn" = local.organization_trail_arn }
      }
    },
    {
      Sid       = "AWSCloudTrailWrite"
      Effect    = "Allow"
      Principal = { Service = "cloudtrail.amazonaws.com" }
      Action    = "s3:PutObject"
      Resource  = "${local.bucket_arns["trail"]}/AWSLogs/${var.management_account_id}/*"
      Condition = {
        StringEquals = {
          "s3:x-amz-acl"  = "bucket-owner-full-control"
          "aws:SourceArn" = local.organization_trail_arn
        }
      }
    },
    {
      Sid       = "AWSCloudTrailOrganizationWrite"
      Effect    = "Allow"
      Principal = { Service = "cloudtrail.amazonaws.com" }
      Action    = "s3:PutObject"
      Resource  = "${local.bucket_arns["trail"]}/AWSLogs/${var.organization_id}/*"
      Condition = {
        StringEquals = {
          "s3:x-amz-acl"  = "bucket-owner-full-control"
          "aws:SourceArn" = local.organization_trail_arn
        }
      }
    },
    # 正本にない追加(docs/detailed-design/security.md 11.2)。同じキーへの上書きでログが過去のバージョンになり、ライフサイクルで消えるため、
    # 上書きで SCP (iv) の DenyTrailLogDeletion を回り込めないよう、組織の証跡以外からの書き込みを、すべての主体に拒否する。
    # StringNotEquals は、要求に aws:SourceArn がないときも一致するため、キーのない要求(人間・ロールの書き込み)も拒否される。
    {
      Sid       = "DenyPutObjectExceptOrganizationTrail"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:PutObject"
      Resource  = "${local.bucket_arns["trail"]}/*"
      Condition = {
        StringNotEquals = { "aws:SourceArn" = local.organization_trail_arn }
      }
    },
  ]

  # 文ごとに形(Principal・Condition)が違い、条件式の両辺の型をそろえられないため、for の if で証跡の保存用バケットだけに加える
  bucket_policy_statements = {
    for purpose in local.bucket_purposes : purpose => concat(
      [local.deny_insecure_transport_statements[purpose]],
      [for s in local.trail_bucket_statements : s if purpose == "trail"],
    )
  }
}

resource "aws_s3_bucket_policy" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.bucket
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = local.bucket_policy_statements[each.key]
  })

  # パブリックアクセスブロックを先に設定してから、ポリシーを置く
  depends_on = [aws_s3_bucket_public_access_block.this]

  lifecycle {
    # 破棄すると、TLS 以外の拒否と、組織の証跡の書き込みの許可が、気付かれないまま外れる(bootstrap/README.md 9章)
    prevent_destroy = true
  }
}

# ---------------------------------------------------------------------------
# ライフサイクル(基本設計書 3.2.1・2.7.3)。planファイル用バケットの drift/・costs/ は v1.3 で決めるため設定しない(Issue #10 の No.42)。
# ---------------------------------------------------------------------------

resource "aws_s3_bucket_lifecycle_configuration" "tfstate" {
  # checkov:skip=CKV_AWS_300:未完了のマルチパートアップロードの中止の期間は、基本設計書 3.2.1・2.7.3 にない設定のため加えない(運用者の決定。docs/detailed-design/security.md 11.3)。
  bucket = aws_s3_bucket.this["tfstate"].bucket

  rule {
    id     = "keep-noncurrent-versions"
    status = "Enabled"

    filter {}

    # 過去のバージョンを、新しいものから30世代残し、それより古いものを過去のバージョンになった翌日に消す
    noncurrent_version_expiration {
      newer_noncurrent_versions = local.tfstate_noncurrent_versions_to_keep
      noncurrent_days           = 1
    }
  }

  # 先にバージョニングを有効にする(バージョンの設定がないと、過去のバージョンの規則が働かない)
  depends_on = [aws_s3_bucket_versioning.this]

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "tfplan" {
  # checkov:skip=CKV_AWS_300:未完了のマルチパートアップロードの中止の期間は、基本設計書 3.2.1・2.7.3 にない設定のため加えない(運用者の決定。docs/detailed-design/security.md 11.3)。
  bucket = aws_s3_bucket.this["tfplan"].bucket

  # バージョニングがあるため、現行のバージョンの期限切れだけでは、削除マーカーが置かれて元のデータは過去のバージョンとして残る。
  # plan のファイルは sensitive の値を平文で含むため、過去のバージョンと、残った削除マーカーも消す(docs/detailed-design/security.md 11.3)。
  rule {
    id     = "expire-plans"
    status = "Enabled"

    filter {
      prefix = "plans/"
    }

    expiration {
      days = var.tfplan_plans_expiration_days
    }

    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }

  # 期限切れの削除マーカー(過去のバージョンがすべて消えた後に残る削除マーカー)を消す。
  # expired_object_delete_marker は days と同じ expiration に書けないため、規則を分ける。
  rule {
    id     = "remove-plans-delete-markers"
    status = "Enabled"

    filter {
      prefix = "plans/"
    }

    expiration {
      expired_object_delete_marker = true
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "appdata" {
  # checkov:skip=CKV_AWS_300:未完了のマルチパートアップロードの中止の期間は、基本設計書 3.2.1・2.7.3 にない設定のため加えない(運用者の決定。docs/detailed-design/security.md 11.3)。
  bucket = aws_s3_bucket.this["appdata"].bucket

  # 基本設計書 2.7.3 の決定は過去のバージョンの30日だけであり、現行のバージョンの期限切れと削除マーカーの規則は置かない
  # (経過日数で現行の退避ファイルを消すと、dev を長く作らなかったときに唯一の退避ファイルまで消えるため)。
  rule {
    id     = "expire-noncurrent-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = local.appdata_noncurrent_days
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "trail" {
  # checkov:skip=CKV_AWS_300:未完了のマルチパートアップロードの中止の期間は、基本設計書 3.2.1・2.7.3 にない設定のため加えない(運用者の決定。docs/detailed-design/security.md 11.3)。
  bucket = aws_s3_bucket.this["trail"].bucket

  # planファイル用と同じく、バージョニングがあるため、過去のバージョンと残った削除マーカーも消し、365日で実際に消えるようにする
  rule {
    id     = "expire-trail-logs"
    status = "Enabled"

    filter {}

    expiration {
      days = local.trail_expiration_days
    }

    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }

  rule {
    id     = "remove-trail-delete-markers"
    status = "Enabled"

    filter {}

    expiration {
      expired_object_delete_marker = true
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]

  lifecycle {
    prevent_destroy = true
  }
}
