terraform {
  # CON-022:1.11 以上(S3 ネイティブロックの use_lockfile を使うため)
  required_version = ">= 1.11"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      # NFR-SEC-013(6):版を固定する。上げるときは Dependabot の PR で lock ファイルとあわせて変える。
      version = "6.74.0"
    }
  }

  # state はメンバーアカウントの state 用バケットの bootstrap/org/terraform.tfstate に置く(CON-022、基本設計書 5.5.1)。
  # バケット名・プロファイルは、コミットしない backend.hcl で渡す。
  # state 用バケットができる前の最初の apply は、ローカルの state で行う(手順は org/README.md)。
  backend "s3" {
    key          = "bootstrap/org/terraform.tfstate"
    region       = "ap-northeast-1"
    encrypt      = true
    use_lockfile = true
  }
}
