terraform {
  # CON-022:1.11 以上(S3 ネイティブロックの use_lockfile を使うため)
  required_version = ">= 1.11"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      # NFR-SEC-013(6):版を固定する。org/versions.tf と同じ版にする。上げるときは Dependabot の PR で lock ファイルとあわせて変える。
      version = "6.75.0"
    }
  }

  # state は、このモジュールが作る state 用バケットの bootstrap/aws-infra-01/terraform.tfstate に置く(FR-INFRA-002、CON-022、基本設計書 5.5.1)。
  # バケット名・プロファイルは、コミットしない backend.hcl で渡す。
  # state 用バケットができる前の最初の apply は、ローカルの state で行う(手順は bootstrap/README.md)。
  backend "s3" {
    key          = "bootstrap/aws-infra-01/terraform.tfstate"
    region       = "ap-northeast-1"
    encrypt      = true
    use_lockfile = true
  }
}
