# terraform test のモックの値(AWS に接続しない。cicd.md 11.1)。
# ID・ARN は、gitleaks のルール(12桁の数字、アカウントIDを含む ARN、組織ID の形、接尾辞付きのバケット名)に当たらない架空の値にする。
# provider が ARN の形を検査する引数に渡るものは、アカウントの欄に、検査が認める語 aws を置く。

mock_resource "aws_ec2_managed_prefix_list" {
  defaults = {
    id  = "pl-0example"
    arn = "arn:aws:ec2:ap-northeast-1:aws:prefix-list/pl-0example"
  }
}

mock_resource "aws_accessanalyzer_analyzer" {
  defaults = {
    arn = "arn:aws:access-analyzer:ap-northeast-1:aws:analyzer/project-01-shared-analyzer-external-access"
  }
}

mock_resource "aws_s3_bucket" {
  defaults = {
    arn = "arn:aws:s3:::project-01-shared-s3-example"
  }
}
