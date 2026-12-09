# tflint の設定(基本設計書 5.2.2)。scripts/ci/terraform_check.sh が、ルートモジュールごとにこの設定で動かす。
# プラグインの版を上げるときは、docs/detailed-design/cicd.md 4.1 の手順に従う(Dependabot はプラグインを見張らない)。
config {
  call_module_type = "local"
}

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

# 署名は、tflint に組み込まれた terraform-linters の鍵で確かめられる。
plugin "aws" {
  enabled = true
  version = "0.50.0"
  source  = "github.com/terraform-linters/tflint-ruleset-aws"
}
