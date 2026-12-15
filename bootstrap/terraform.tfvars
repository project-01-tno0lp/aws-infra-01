# 運用者が決めた数値(要件定義書付録A)。値は config/operator-values.yaml と CI で照合する(CON-021)。
# 値を変えるときは、先に要件定義書を改版する(基本設計書 7.7.5)。check_operator_values.py は1行の形だけを読む。
# アカウント固有の値は、ここに書かず、コミットしない *.local.tfvars で渡す。

tfplan_plans_expiration_days = 7
