from app.fundamental_analysis_agent import run_fundamental_analysis
import json

ticker = "AAPL"

result = run_fundamental_analysis(ticker)

company = result["company"]

print("\n========== FUNDAMENTAL ANALYSIS ==========")

print("\nCOMPANY:", company["company_name"])

print("\nFINANCIAL RATIOS:")
print(json.dumps(company["metrics"], indent=4))

print("\nREVENUE HISTORY:")
print(json.dumps(company["revenue_history"], indent=4))

print("\nNET INCOME HISTORY:")
print(json.dumps(company["net_income_history"], indent=4))

print("\nGROWTH:")
print(json.dumps(company["growth"], indent=4))

print("\nWARNINGS:")
print(json.dumps(result["data_quality_issues"], indent=4))