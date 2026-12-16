# Ridgeline Sales: a Power BI sales and commission report

**Power BI · DAX · PBIP/TMDL** · [Project write-up](https://nicholas-bi.github.io/portfolio-site/projects/powerbi-report.html) · Part of [Nicholas Kimber's portfolio](https://nicholas-bi.github.io/portfolio-site/)

A complete Power BI project for a made-up industrial distributor, saved in Power BI's text-based **PBIP** format so every part of it can be read and reviewed in Git: the star-schema semantic model (TMDL), 52 documented DAX measures, row-level security, and a four-page report (PBIR).

All of the data is made up. Ridgeline Supply, its customers, parts and reps don't exist.

![Executive overview page of the Power BI report](docs/images/powerbi-overview.png)

*Executive overview page. All data is made up.*

## What it shows

| Page | What a sales manager gets from it |
|---|---|
| Executive overview | Revenue year to date against the same days last year, rolling 12-month gross profit and margin, customers at risk, revenue by month, product group and region, booked against invoiced by quarter |
| Trends and margin | Rolling 12-month revenue and gross profit, monthly margin against the rolling margin, a month-by-month matrix with prior year, change, book-to-bill and a 3-month average |
| Customers | Active customers, revenue per customer, top-10 concentration, revenue by state, and a ranked customer table with YTD change, margin, price realization and days since the last order |
| Rep commission | Commission year to date, commission ready to pay against commission on hold (reps missing from the CRM roster), clawback from credit memos, and a rep scorecard |

| Trends and margin | Customers | Rep commission |
|---|---|---|
| ![Trends and margin page](docs/images/powerbi-trends.png) | ![Customers page](docs/images/powerbi-customers.png) | ![Rep commission page](docs/images/powerbi-commission.png) |

## The model

A star schema with two fact tables at different grains sharing four conformed dimensions:

```
                 Date ─────────────┐
                  │                │
 Customer ── Invoice Lines      Sales Orders ── Customer
 Product  ──      │                │        ── Product
 Sales Rep ─      └── (measures) ──┘        ── Sales Rep
```

| Table | Rows | Grain |
|---|---|---|
| Invoice Lines | 9,077 | one invoice or credit memo line (net revenue, cost, list value) |
| Sales Orders | 9,312 | one order line, with status (open, shipped, cancelled) |
| Customer | 140 | customer, with state and sales region |
| Product | 85 | part number, with product group, standard cost and list price |
| Sales Rep | 8 | rep, region, commission rate and whether the rep is on the CRM roster |
| Date | 730 | calendar 2025 to 2026, marked as the date table, with a Year > Quarter > Month > Date hierarchy |

All eight relationships are single-direction, many-to-one. Keys, raw amounts and helper columns are hidden, implicit measures are turned off, and every measure has a description and a display folder, so the field list reads like a product, not a database.

## DAX highlights

The measures live in one `_Measures` table, in seven folders: Revenue and Margin, Orders, Time Intelligence, Customers, Commission, Product Mix and Report Labels.

- **Honest year-over-year.** The data stops on Nov 30, 2026, so "last year to date" stops on Nov 30, 2025, not Dec 31. Otherwise every YTD comparison late in the year looks like a decline.

  ```dax
  Revenue PYTD =
  VAR LastSale = [Last Sale Date]
  VAR LastSalePriorYear = EDATE ( LastSale, -12 )
  RETURN
      CALCULATE (
          [Revenue],
          DATESYTD ( SAMEPERIODLASTYEAR ( 'Date'[Date] ) ),
          'Date'[Date] <= LastSalePriorYear
      )
  ```

- **Prior-year figures that only compare like with like.** `Revenue PY`, `Gross Profit PY` and `GP % PY` return blank unless the whole prior period is inside the sales history, and they stop on the same day last year. So the matrix total shows no year-over-year change instead of comparing two years of sales with one, and a part-finished year is measured against the same part of last year.
- **Rolling 12 months that never show a partial year.** `Revenue Rolling 12M` and `Gross Profit Rolling 12M` end at the last sale, not at the end of the calendar, and return blank until a full 12 months exist.
- **Customers at risk.** Customers who bought in the 12 months before the period end but not in the last 90 days, using set logic:

  ```dax
  Customers at Risk =
  VAR PeriodEnd = MIN ( MAX ( 'Date'[Date] ), [Last Sale Date] )
  VAR Buyers12M = CALCULATETABLE ( VALUES ( 'Invoice Lines'[Customer Key] ),
      DATESINPERIOD ( 'Date'[Date], PeriodEnd, -12, MONTH ), 'Invoice Lines'[Invoice Type] = "INV" )
  VAR Buyers90D = CALCULATETABLE ( VALUES ( 'Invoice Lines'[Customer Key] ),
      DATESINPERIOD ( 'Date'[Date], PeriodEnd, -90, DAY ), 'Invoice Lines'[Invoice Type] = "INV" )
  RETURN COUNTROWS ( EXCEPT ( Buyers12M, Buyers90D ) )
  ```

- **Commission at the right grain.** Each rep has their own rate, so commission is summed rep by rep instead of multiplying a total by an average rate. Credit memos reduce gross profit, and `Commission Clawback` shows how much they took back. `Commission Ready` and `Commission on Hold` split it by whether the rep matches the CRM roster, the kind of check a payroll team asks for.
- **Also included:** margin and margin change in points, price realization against list, book-to-bill, cancel rate, open order value, QTD and MTD, a 3-month moving average, a dense customer rank, top-10 share, and product mix shares.

## Row-level security

Two example roles, which you can try with **Modeling > View as**:

- **Sales Rep (own data):** `'Sales Rep'[Rep Email] = USERPRINCIPALNAME()`. Each rep sees only their own sales and orders.
- **Great Lakes Region:** `'Sales Rep'[Rep Region] = "Great Lakes"`. A regional manager's view.

## Report design

Every page sits on the same grid, built by `scripts/build_report.py`: a deep navy header band with the page title, a "made-up data through" pill and the page's filter, then a row of five KPI cards, then the charts on 24 px margins with 16 px gaps. The first KPI card on each page is filled navy so the headline number reads first; the others carry a colored accent bar that says what kind of number it is (teal for results, blue for context, amber to watch, coral for risk). Color has one job per role: teal is this period, slate gray is last year, and green and red font in the tables mark changes up and down (from small color measures in the `8. Report Formatting` folder). Tables have navy header rows, tinted total rows and data bars for share and revenue, with column widths set so nothing scrolls sideways. The look lives in one theme file (`RidgelineTheme.json`): white cards with rounded corners and a soft shadow on a cool gray page. Filters are dropdowns so every year and region stays reachable, and the trend charts use a continuous month axis so the full history shows without scrolling.

## How to open it

You need Power BI Desktop on Windows. If your version still lists them under **File > Options and settings > Options > Preview features**, turn on "Power BI Project (.pbip) save option" and "Store reports using enhanced metadata format (PBIR)".

1. Clone or download the repo.
2. Point the model at the `data` folder. Either run `.\scripts\Set-DataFolder.ps1` in PowerShell with Power BI Desktop closed, or open the project and set the folder under **Transform data > Edit parameters**. It must end in a backslash.
3. Open `RidgelineSales.pbip` and press **Refresh**.
4. Compare the cards with [docs/expected-values.md](docs/expected-values.md), which were worked out from the CSVs with DuckDB, independently of the DAX.

## What was checked, and how

- `python scripts/validate.py` parses every JSON file, validates the report files against Microsoft's published PBIR JSON schemas, validates the theme against Microsoft's report theme schema, checks that every table, column and measure a visual uses exists in the model, and checks that every measure has a description and a display folder.
- `dotnet run --project tools/TmdlCheck -- RidgelineSales.SemanticModel/definition` loads the model with Microsoft's own TMDL reader (Microsoft.AnalysisServices), lists tables, relationships and roles, and runs the model's own validation. It also round-trips the model back to TMDL.
- `python scripts/expected_values.py` recomputes the headline numbers from the CSVs, including the latest month's prior-year figures in the Trends matrix.

These checks don't run DAX or Power Query, so the final proof is a Refresh in Power BI Desktop.

## Where the data came from

`scripts/export_from_pipeline.py` exports the CSVs from the warehouse built by the companion [ERP and CRM reconciliation pipeline](https://github.com/Nicholas-BI/erp-crm-reconciliation-pipeline) (made-up ERP and CRM extracts loaded into DuckDB). `scripts/build_report.py` writes the report pages, so the layout is code too and can be regenerated.

## Repo layout

```
RidgelineSales.pbip                  open this in Power BI Desktop
RidgelineSales.SemanticModel/        the model in TMDL: tables, measures, relationships, roles
RidgelineSales.Report/               the report in PBIR: pages, visuals, theme
data/                                the made-up CSVs
docs/expected-values.md              numbers to check the report against
docs/images/                         report screenshots
scripts/                             export, report builder, validation, Set-DataFolder.ps1
tools/TmdlCheck/                     small .NET tool that loads the model with Microsoft's TMDL reader
```

---

Part of the portfolio of Nicholas Kimber, systems analyst and Power BI developer: [project write-up](https://nicholas-bi.github.io/portfolio-site/projects/powerbi-report.html) · [portfolio site](https://nicholas-bi.github.io/portfolio-site/).

## License

MIT. See [LICENSE](LICENSE).

## Author

Built by Nicholas Kimber, systems analyst and Power BI developer. More projects and my resume are on my [portfolio site](https://nicholas-bi.github.io/portfolio-site/), and I'm on [LinkedIn](https://www.linkedin.com/in/nicholas-kimber-12b73a276).
