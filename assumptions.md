# Assumptions and conventions
- Valuation label 21 December 2026 carried from CREDIX. Month 1 is one model month after settlement; no holiday/calendar adjustment. Monetary data INR million, never rupees. Probabilities/rates stored decimal, coupons annual nominal /12, asset coupon effective monthly (1+rate)^(1/12)-1. Rates and recoveries capped only under named stress transforms; reject invalid direct inputs.
- 300 selected synthetic loans, 285 unique borrowers; no real institution or market prices.
- Fixed six-month delay; no recovery cost other than LGD; no further default of recovery receivable, guarantee, FX, taxes or legal costs.
- Scheduled payments before default then prepay; no interest on reserve or overdue coupon, recovery or unpaid fees. Fee and interest arrears carried, not forgiven until terminal disclosure.
- Simulation physical one-year, frozen original balance, Gaussian one-factor correlation (baseline 18%), not rating agency model, not multi-period simulated waterfall.
- Equity holder funds OC and reserve; reserve release included in equity cashflows. No third-party cash contributions after inception.
- Trigger switches monthly, not latched; target reserve fixed original pool fraction until run-off. No reinvestment or revolving purchases.
- Spreadsheet live waterfall uses generated monthly collateral inputs; model edits to original loan assumptions require Python regeneration. Loan Example demonstrates editable first loan math; full loan monthly calculation delivered in CSV/Python. Scenario outputs are snapshots.
- Missing numeric value blank: undefined ratios, WAL or IRR; no zero substitution. Tolerance INR M 1e-8 on arithmetic reconciliation, 1e-12 rate conversions. Application outputs pending.
