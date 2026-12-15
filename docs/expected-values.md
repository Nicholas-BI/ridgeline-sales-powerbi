# Expected values

Computed from the CSVs with DuckDB by `scripts/expected_values.py`, without Power BI.
After **Refresh** in Power BI Desktop, the cards with no slicer selection should show these.

| Measure | Filter context | Expected |
|---|---|---|
| Last Sale Date | all | 2026-11-30 |
| Revenue YTD | 2026 (no year picked, or 2026) | $2,687,958 |
| Revenue PYTD | Jan 1 to Nov 30, 2025 | $2,405,249 |
| Revenue YTD YoY % | 2026 | +11.8% |
| Revenue | 2025 | $2,556,026 |
| Revenue PY | Nov 2026 row of the Trends matrix | $182,340 |
| Revenue YoY % | Nov 2026 row of the Trends matrix | -1.3% |
| Revenue PY, Revenue YoY % | Total row of the Trends matrix | blank (no full prior year to compare) |
| Gross Profit Rolling 12M | 12 months to 2026-11-30 | $959,163 |
| Revenue Rolling 12M | 12 months to 2026-11-30 | $2,838,734 |
| GP % Rolling 12M | 12 months to 2026-11-30 | 33.8% |
| Customers at Risk | as of 2026-11-30 | 16 |
| Active Customers | all dates | 137 |
| Revenue per Customer | all dates | $38,277 |
| Top 10 Customer Share | all dates | 30.7% |
| Avg Order Value | all dates | $2,016 |
| Commission YTD | 2026 | $89,942 |
| Commission | all dates | $174,130 |
| Commission on Hold | all dates | $2,542 |
| Commission Clawback | all dates | -$352 |
