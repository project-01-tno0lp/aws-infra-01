# 運用者が決めた数値(要件定義書付録A)。値は config/operator-values.yaml と CI で照合する(CON-021)。
# 値を変えるときは、先に要件定義書を改版する(基本設計書 7.7.5)。check_operator_values.py は1行の形だけを読む。
# アカウント固有の値は、ここに書かず、コミットしない *.local.tfvars で渡す。

budget_monthly_total_usd                 = 35
budget_monthly_total_final_check_usd     = 55
budget_monthly_total_actual_thresholds   = [50, 80, 100]
budget_monthly_total_forecast_thresholds = [100]

budget_daily_total_usd               = 4
budget_daily_total_actual_thresholds = [100]

budget_monthly_bedrock_usd               = 15
budget_monthly_bedrock_actual_thresholds = [80, 100]
budget_action_threshold_percent          = 100
