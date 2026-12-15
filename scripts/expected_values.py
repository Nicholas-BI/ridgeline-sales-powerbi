"""Compute the headline numbers independently of Power BI, straight from the CSVs.

After Refresh in Power BI Desktop, the report's cards should match these. If one doesn't,
either the DAX or this script has a bug, and the difference tells you where to look.
    python scripts/expected_values.py [preview-data.json]   -> docs/expected-values.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"


def main() -> None:
    con = duckdb.connect()
    for t in ["Invoice Lines", "Sales Orders", "Customer", "Product", "Sales Rep", "Date"]:
        con.execute(f"""CREATE VIEW "{t}" AS SELECT * FROM read_csv('{D / (t + '.csv')}', header=true)""")
    q = lambda sql: con.execute(sql).fetchone()
    last = q('SELECT max("Invoice Date") FROM "Invoice Lines"')[0]
    first = q('SELECT min("Invoice Date") FROM "Invoice Lines"')[0]
    rev = lambda where: q(f'SELECT coalesce(sum("Invoice Amount"),0), coalesce(sum("Invoice Amount"-"Invoice Cost"),0) FROM "Invoice Lines" i WHERE {where}')
    y = last.year
    ytd = rev(f"\"Invoice Date\" BETWEEN DATE '{y}-01-01' AND DATE '{last}'")
    pytd = rev(f"\"Invoice Date\" BETWEEN DATE '{y-1}-01-01' AND DATE '{last}' - INTERVAL 1 YEAR")
    r12 = rev(f"\"Invoice Date\" > DATE '{last}' - INTERVAL 12 MONTH AND \"Invoice Date\" <= DATE '{last}'")
    full_prev = rev(f"year(\"Invoice Date\") = {y-1}")
    at_risk = q(f"""
        SELECT count(*) FROM (
          SELECT DISTINCT "Customer Key" FROM "Invoice Lines" WHERE "Invoice Type"='INV'
            AND "Invoice Date" > DATE '{last}' - INTERVAL 12 MONTH AND "Invoice Date" <= DATE '{last}'
          EXCEPT
          SELECT DISTINCT "Customer Key" FROM "Invoice Lines" WHERE "Invoice Type"='INV'
            AND "Invoice Date" > DATE '{last}' - INTERVAL 90 DAY AND "Invoice Date" <= DATE '{last}')""")[0]
    comm = lambda where: q(f"""SELECT coalesce(sum(("Invoice Amount"-"Invoice Cost") * r."Commission Rate"),0)
        FROM "Invoice Lines" i JOIN "Sales Rep" r USING ("Rep Code") WHERE {where}""")[0]
    comm_ytd = comm(f"year(\"Invoice Date\") = {y}")
    comm_all = comm("true")
    hold_all = comm('NOT r."In CRM Roster"')
    claw_all = comm("i.\"Invoice Type\"='CM'")
    active_all = q("""SELECT count(DISTINCT "Customer Key") FROM "Invoice Lines" WHERE "Invoice Type"='INV'""")[0]
    rev_all = rev("true")
    top10 = q("""SELECT sum(r) FROM (SELECT sum("Invoice Amount") r FROM "Invoice Lines" GROUP BY "Customer Key" ORDER BY r DESC LIMIT 10)""")[0]
    aov = q("""SELECT sum("Order Amount")/count(DISTINCT "Order Number") FROM "Sales Orders" WHERE "Order Status"<>'Cancelled'""")[0]

    # Trends page matrix: the latest month against the same month a year earlier.
    lm = rev(f"year(\"Invoice Date\") = {y} AND month(\"Invoice Date\") = {last.month}")
    lm_py = rev(f"year(\"Invoice Date\") = {y-1} AND month(\"Invoice Date\") = {last.month}")
    lm_name = last.strftime('%b %Y')

    rows = [
        ("Last Sale Date", "all", str(last)),
        ("Revenue YTD", f"{y} (no year picked, or {y})", f"${ytd[0]:,.0f}"),
        ("Revenue PYTD", f"Jan 1 to {last.strftime('%b %d')}, {y-1}", f"${pytd[0]:,.0f}"),
        ("Revenue YTD YoY %", f"{y}", f"{(ytd[0]-pytd[0])/pytd[0]:+.1%}"),
        ("Revenue", f"{y-1}", f"${full_prev[0]:,.0f}"),
        ("Revenue PY", f"{lm_name} row of the Trends matrix", f"${lm_py[0]:,.0f}"),
        ("Revenue YoY %", f"{lm_name} row of the Trends matrix", f"{(lm[0]-lm_py[0])/lm_py[0]:+.1%}"),
        ("Revenue PY, Revenue YoY %", "Total row of the Trends matrix", "blank (no full prior year to compare)"),
        ("Gross Profit Rolling 12M", f"12 months to {last}", f"${r12[1]:,.0f}"),
        ("Revenue Rolling 12M", f"12 months to {last}", f"${r12[0]:,.0f}"),
        ("GP % Rolling 12M", f"12 months to {last}", f"{r12[1]/r12[0]:.1%}"),
        ("Customers at Risk", f"as of {last}", f"{at_risk}"),
        ("Active Customers", "all dates", f"{active_all}"),
        ("Revenue per Customer", "all dates", f"${rev_all[0]/active_all:,.0f}"),
        ("Top 10 Customer Share", "all dates", f"{top10/rev_all[0]:.1%}"),
        ("Avg Order Value", "all dates", f"${aov:,.0f}"),
        ("Commission YTD", f"{y}", f"${comm_ytd:,.0f}"),
        ("Commission", "all dates", f"${comm_all:,.0f}"),
        ("Commission on Hold", "all dates", f"${hold_all:,.0f}"),
        ("Commission Clawback", "all dates", f"-${-claw_all:,.0f}" if claw_all < 0 else f"${claw_all:,.0f}"),
    ]
    md = ["# Expected values", "",
          "Computed from the CSVs with DuckDB by `scripts/expected_values.py`, without Power BI.",
          "After **Refresh** in Power BI Desktop, the cards with no slicer selection should show these.", "",
          "| Measure | Filter context | Expected |", "|---|---|---|"]
    md += [f"| {m} | {c} | {v} |" for m, c, v in rows]
    (ROOT / "docs" / "expected-values.md").write_text("\n".join(md) + "\n")
    for r in rows:
        print(f"  {r[0]:<26} {r[1]:<34} {r[2]}")

    # Small monthly cubes for the web preview of the report (not used by Power BI).
    cube = con.execute("""
        SELECT strftime(i."Invoice Date", '%Y-%m') ym, p."Product Group" pg, c."Region" rg,
               round(sum(i."Invoice Amount"),2) rev, round(sum(i."Invoice Amount"-i."Invoice Cost"),2) gp,
               round(sum(CASE WHEN i."Invoice Type"='CM' THEN i."Invoice Amount"-i."Invoice Cost" ELSE 0 END),2) cmgp,
               round(sum(CASE WHEN i."Invoice Type"='INV' THEN i."Ship Qty"*p."List Price" ELSE 0 END),2) list,
               round(sum(CASE WHEN i."Invoice Type"='INV' THEN i."Invoice Amount" ELSE 0 END),2) gross
        FROM "Invoice Lines" i JOIN "Product" p USING ("Part Number") JOIN "Customer" c USING ("Customer Key")
        GROUP BY ALL ORDER BY ALL""").fetchall()
    rep_cube = con.execute("""
        SELECT strftime("Invoice Date", '%Y-%m') ym, "Rep Code" rep, round(sum("Invoice Amount"),2) rev,
               round(sum("Invoice Amount"-"Invoice Cost"),2) gp,
               round(sum(CASE WHEN "Invoice Type"='CM' THEN "Invoice Amount"-"Invoice Cost" ELSE 0 END),2) cmgp
        FROM "Invoice Lines" GROUP BY ALL ORDER BY ALL""").fetchall()
    booked = con.execute("""
        SELECT strftime(o."Order Date", '%Y-%m') ym, c."Region" rg, o."Rep Code" rep,
               round(sum(o."Order Amount"),2) booked, count(DISTINCT o."Order Number") orders
        FROM "Sales Orders" o JOIN "Product" p USING ("Part Number") JOIN "Customer" c USING ("Customer Key")
        WHERE o."Order Status" <> 'Cancelled' GROUP BY ALL ORDER BY ALL""").fetchall()
    customers = con.execute(f"""
        SELECT c."Customer", c."Region", c."State",
               round(sum(i."Invoice Amount"),2) rev,
               round(sum(CASE WHEN year(i."Invoice Date")={y} THEN i."Invoice Amount" ELSE 0 END),2) ytd,
               round(sum(CASE WHEN i."Invoice Date" BETWEEN DATE '{y-1}-01-01' AND DATE '{last}' - INTERVAL 1 YEAR THEN i."Invoice Amount" ELSE 0 END),2) pytd,
               round(sum(i."Invoice Amount"-i."Invoice Cost"),2) gp,
               round(sum(CASE WHEN i."Invoice Type"='INV' THEN i."Invoice Amount" ELSE 0 END)
                     / nullif(sum(CASE WHEN i."Invoice Type"='INV' THEN i."Ship Qty"*p."List Price" ELSE 0 END),0),4) pr,
               DATE '{last}' - max(CASE WHEN i."Invoice Type"='INV' THEN i."Invoice Date" END) AS days_since
        FROM "Invoice Lines" i JOIN "Customer" c USING ("Customer Key") JOIN "Product" p USING ("Part Number")
        GROUP BY ALL ORDER BY rev DESC""").fetchall()
    reps = con.execute('SELECT "Rep Code","Rep Name","Rep Region","Commission Rate","In CRM Roster" FROM "Sales Rep"').fetchall()
    preview = {
        "lastSale": str(last), "firstSale": str(first),
        "cube": [dict(zip(["ym", "pg", "rg", "rev", "gp", "cmgp", "list", "gross"], map(_num, r))) for r in cube],
        "repCube": [dict(zip(["ym", "rep", "rev", "gp", "cmgp"], map(_num, r))) for r in rep_cube],
        "booked": [dict(zip(["ym", "rg", "rep", "booked", "orders"], map(_num, r))) for r in booked],
        "customers": [dict(zip(["name", "rg", "st", "rev", "ytd", "pytd", "gp", "pr", "days"], map(_num, r))) for r in customers],
        "reps": [dict(zip(["code", "name", "region", "rate", "inCrm"], map(_num, r))) for r in reps],
        "kpi": {"atRisk": at_risk, "activeAll": active_all, "top10Share": top10 / rev_all[0], "aov": aov},
    }
    if len(sys.argv) > 1:   # optional: where to write the preview data
        Path(sys.argv[1]).write_text(json.dumps(preview, separators=(",", ":")))


def _num(v):
    from decimal import Decimal
    return float(v) if isinstance(v, Decimal) else v


if __name__ == "__main__":
    main()
