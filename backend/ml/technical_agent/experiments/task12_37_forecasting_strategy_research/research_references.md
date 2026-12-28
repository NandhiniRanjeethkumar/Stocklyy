# Task 12.37 — Research References

## 1. Statistical, Econometric & Machine-Learning Literature

1. **Box, G. E. P., & Jenkins, G. M. (1970).** *Time Series Analysis: Forecasting and Control.* Holden-Day, San Francisco. (Foundational Box-Jenkins methodology for ARIMA/SARIMA identification, estimation, and diagnostic checking.)
2. **Bollerslev, T. (1986).** "Generalized Autoregressive Conditional Heteroskedasticity." *Journal of Econometrics*, 31(3), 307–327. (Foundational GARCH conditional volatility model capturing volatility clustering in financial returns.)
3. **Hyndman, R. J., & Koehler, A. B. (2006).** "Another look at measures of forecast accuracy." *International Journal of Forecasting*, 22(4), 679–688. (Definition of Mean Absolute Scaled Error — MASE — for scale-free multi-series benchmark comparisons.)
4. **Hyndman, R. J., Koehler, A. B., Ord, J. K., & Snyder, R. D. (2008).** *Forecasting with Exponential Smoothing: The State Space Approach.* Springer-Verlag. (Unification of exponential smoothing under innovations ETS state-space models.)
5. **Koenker, R., & Bassett, G. (1978).** "Regression Quantiles." *Econometrica*, 46(1), 33–50. (Foundational conditional quantile regression via asymmetric pinball loss.)
6. **Meinshausen, N. (2006).** "Quantile Regression Forests." *Journal of Machine Learning Research*, 7, 983–999. (Non-parametric tree ensemble estimation of full conditional target distributions.)
7. **Romano, Y., Patterson, E., & Candès, E. (2019).** "Conformalized Quantile Regression." *Advances in Neural Information Processing Systems (NeurIPS)*, 32. (Combining quantile regression with split-conformal prediction for finite-sample heteroscedastic coverage guarantees.)
8. **Chen, T., & Guestrin, C. (2016).** "XGBoost: A Scalable Tree Boosting System." *Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining*, 785–794.
9. **Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q., & Liu, T.-Y. (2017).** "LightGBM: A Highly Efficient Gradient Boosting Decision Tree." *Advances in Neural Information Processing Systems (NeurIPS)*, 30.
10. **López de Prado, M. (2018).** *Advances in Financial Machine Learning.* John Wiley & Sons. (Purged & embargoed cross-validation, overlapping sample uniqueness weighting, and backtest overfitting controls.)
11. **Gu, S., Kelly, B., & Xiu, D. (2020).** "Empirical Asset Pricing via Machine Learning." *The Review of Financial Studies*, 33(5), 2223–2273. (Large-scale cross-sectional equity return prediction showing the necessity of cross-sectional breadth, regularization, and macro-economic/firm interactions.)
12. **Grinsztajn, L., Oyallon, E., & Varoquaux, G. (2022).** "Why do tree-based models still outperform deep learning on typical tabular data?" *Advances in Neural Information Processing Systems (NeurIPS)*, 35. (Empirical benchmark across 45 datasets showing tree superiority and neural sensitivity to uninformative features in ~10k tabular settings.)

---

## 2. Deep-Learning & Sequence Architecture Literature

13. **Hochreiter, S., & Schmidhuber, J. (1997).** "Long Short-Term Memory." *Neural Computation*, 9(8), 1735–1780. (LSTM gated recurrent architecture.)
14. **Cho, K., van Merriënboer, B., Gulcehre, C., Bahdanau, D., Bougares, F., Schwenk, H., & Bengio, Y. (2014).** "Learning Phrase Representations using RNN Encoder–Decoder for Statistical Machine Translation." *EMNLP 2014*. (Introduction of Gated Recurrent Unit — GRU.)
15. **Fischer, T., & Krauss, C. (2018).** "Deep learning with long short-term memory networks for financial market predictions." *European Journal of Operational Research*, 270(2), 654–669. (Empirical S&P 500 study 1992–2015 demonstrating high sample requirements and post-2010 alpha decay.)
16. **Bai, S., Kolter, J. Z., & Koltun, V. (2018).** "An Empirical Evaluation of Generic Convolutional and Recurrent Networks for Sequence Modeling." *arXiv:1803.01271*. (Temporal Convolutional Networks — TCNs — using causal dilated convolutions.)
17. **Oreshkin, B. N., Carpov, D., Chapados, N., & Bengio, Y. (2020).** "N-BEATS: Neural basis expansion analysis for interpretable time series forecasting." *International Conference on Learning Representations (ICLR)*.
18. **Lim, B., Arık, S. Ö., Loeff, N., & Pfister, T. (2021).** "Temporal Fusion Transformers for Interpretable Multi-horizon Time Series Forecasting." *International Journal of Forecasting*, 37(4), 1748–1764.
19. **Nie, Y., Nguyen, N. H., Sinthong, P., & Kalagnanam, J. (2023).** "A Time Series is Worth 64 Words: Long-term Forecasting with Transformers." *International Conference on Learning Representations (ICLR)*. (PatchTST.)
20. **Zeng, A., Chen, M., Zhang, L., & Xu, Q. (2023).** "Are Transformers Effective for Time Series Forecasting?" *Proceedings of the AAAI Conference on Artificial Intelligence (AAAI)*, 37(9), 11121–11128. (Demonstrating simple regularised linear models `DLinear`/`NLinear` frequently outperform deep Transformers on standard time-series benchmarks.)

---

## 3. Financial Market Data Provider & Exchange Sources

21. **National Stock Exchange of India (`nseindia.com` / `nsearchives.nseindia.com`) & NSE Data & Analytics Ltd.** Official CM-UDiFF Common Bhavcopy / `sec_bhavdata_full` archives, NSE Data Redistribution Licensing Policies, and `niftyindices.com` historical sectoral index repository (`NIFTY 50`, `INDIA VIX`, `NIFTY BANK`, `NIFTY IT`, `NIFTY PHARMA`).
22. **Yahoo Finance / `yfinance` Open-Source Library.** Apache-2.0 library wrapper (`pypi.org/project/yfinance`) vs Yahoo Finance Terms of Service prohibiting automated commercial scraping/redistribution.
23. **Alpha Vantage (`alphavantage.co`).** Global & Indian (`NSE:<SYMBOL>`, `BSE:<CODE>`) historical equities endpoints; free tier (25 req/day, 5 req/min) & paid Starter (~$49.99/mo).
24. **Twelve Data (`twelvedata.com`).** International time-series, corporate actions, and fundamentals APIs; free developer tier (800 req/day, 8 req/min, primarily US testing) & commercial Business plans (~$149+/mo).
25. **EODHD — EOD Historical Data (`eodhd.com`).** Global EOD pricing (`<TICKER>.NSE`, `<CODE>.BSE`), pre-adjusted close, and splits/dividends APIs; free 1-year cap (20 calls/day) & paid EOD/All-Access plans (~$19.99+/mo).
26. **TrueData (`truedata.in`).** Authorized NSE/BSE/MCX market-data vendor providing clean corporate-action-adjusted EOD, 1-minute, and tick feeds (~₹2,599/mo historical / ~₹3,999/mo RT+historical retail tiers).
27. **Global Datafeeds (`globaldatafeeds.in`).** Officially authorized NSE/BSE/MCX real-time and historical API/plugin vendor (custom enterprise/segment pricing).
28. **Zerodha Kite Connect (`kite.trade`) & Upstox Developer API v3 (`upstox.com`).** Personal retail trading & historical candle APIs (₹500/mo Connect tier on Zerodha; brokerage-backed free v3 API up to 50 req/sec on Upstox; personal non-redistribution terms).
29. **Financial Modeling Prep (`financialmodelingprep.com`) & Tiingo (`tiingo.com`).** Global fundamental/US-equity APIs noted for limited NSE corporate-action/intraday completeness (FMP) or minimal Indian equity focus (Tiingo).

---

## 4. Stockly Internal Research & Protocol Artifacts

30. **Task 12.8 Data Acquisition & Integrity Audit:** [audit_split_boundaries.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_split_boundaries.csv), [acquisition_log.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/raw/acquisition_log.json).
31. **Task 12.13 Protocol Lock:** [final_walk_forward_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_walk_forward_protocol.csv).
32. **Task 12.36 Advanced ML Research:** [error_analysis_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/error_analysis_report.md), [feature_research_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/feature_research_report.md), [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/model_comparison.csv).
