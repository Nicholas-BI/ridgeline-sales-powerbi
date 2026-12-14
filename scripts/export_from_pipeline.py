"""Export the star-schema CSVs this Power BI model reads.

The data is made up. It comes from the clean layer of the companion project,
erp-crm-reconciliation-pipeline (a DuckDB pipeline over a fictional distributor,
Ridgeline Industrial Supply). Run that pipeline first, then:

    python scripts/export_from_pipeline.py path/to/warehouse.duckdb

Writes one CSV per table into ./data. Column headers are the model's column names,
so the Power Query steps stay short and the mapping is one to one.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb

OUT = Path(__file__).resolve().parent.parent / "data"

REGION_BY_STATE = {  # made-up sales regions
    "OH": "Ohio", "MI": "Great Lakes", "IN": "Great Lakes", "IL": "Great Lakes",
    "WI": "Great Lakes", "PA": "East", "NY": "East", "KY": "Ohio",
}
REP_REGION = {"R01": "Ohio", "R02": "Ohio", "R03": "Great Lakes", "R04": "Ohio",
              "R05": "Great Lakes", "R06": "East", "R07": "East", "HOUSE": "House"}

QUERIES = {
    "Customer": """
        SELECT c.cust_num AS "Customer Key", c.cust_id AS "Customer ID", c.name AS "Customer",
               c.city AS "City", c.state AS "State", r.region AS "Region",
               c.terms_code AS "Terms", c.rep_code AS "Assigned Rep Code",
               c.created_date AS "Customer Since"
        FROM int_customers c LEFT JOIN regions r ON r.state = c.state
        ORDER BY 1""",
    "Product": """
        SELECT part_num AS "Part Number", description AS "Description", prod_group AS "Product Group",
               unit_cost AS "Standard Cost", list_price AS "List Price", uom AS "Unit of Measure"
        FROM int_parts ORDER BY 1""",
    "Sales Rep": """
        SELECT d.rep_code AS "Rep Code", d.rep_name AS "Rep Name",
               coalesce(o.email, lower(d.rep_code) || '@ridgelinesupply.example') AS "Rep Email",
               rr.region AS "Rep Region", d.commission_rate AS "Commission Rate",
               d.in_crm_roster AS "In CRM Roster"
        FROM dim_reps d
        LEFT JOIN int_crm_owners o ON o.erp_rep_code = d.rep_code
        LEFT JOIN rep_regions rr ON rr.rep_code = d.rep_code
        ORDER BY 1""",
    "Sales Orders": """
        SELECT o.order_num AS "Order Number", l.order_line AS "Order Line", o.order_date AS "Order Date",
               o.cust_num AS "Customer Key", l.part_num AS "Part Number", o.rep_code AS "Rep Code",
               o.po_num AS "PO Number", o.status AS "Order Status",
               l.order_qty AS "Order Qty", l.unit_price AS "Unit Price", l.ext_price AS "Order Amount"
        FROM int_orders o JOIN int_order_lines l USING (order_num)
        ORDER BY 1, 2""",
    "Invoice Lines": """
        SELECT invoice_num AS "Invoice Number", invoice_line AS "Invoice Line",
               invoice_date AS "Invoice Date", invoice_type AS "Invoice Type",
               order_num AS "Order Number", cust_num AS "Customer Key", part_num AS "Part Number",
               order_rep_code AS "Rep Code", ship_qty AS "Ship Qty",
               ext_price AS "Invoice Amount", ext_cost AS "Invoice Cost"
        FROM fct_invoice_lines
        ORDER BY 1, 2""",
}


def main(warehouse: str) -> None:
    con = duckdb.connect(warehouse, read_only=True)
    con.execute("CREATE TEMP TABLE regions(state VARCHAR, region VARCHAR)")
    con.executemany("INSERT INTO regions VALUES (?, ?)", list(REGION_BY_STATE.items()))
    con.execute("CREATE TEMP TABLE rep_regions(rep_code VARCHAR, region VARCHAR)")
    con.executemany("INSERT INTO rep_regions VALUES (?, ?)", list(REP_REGION.items()))
    OUT.mkdir(exist_ok=True)
    for name, sql in QUERIES.items():
        path = OUT / f"{name}.csv"
        con.execute(f"COPY ({sql}) TO '{path}' (HEADER, DELIMITER ',')")
        print(f"{path.name:<20} {con.execute(f'SELECT count(*) FROM ({sql})').fetchone()[0]:>6} rows")

    # Calendar: whole years, so time intelligence has clean year boundaries.
    lo, hi = con.execute("SELECT min(d), max(d) FROM (SELECT order_date d FROM int_orders "
                         "UNION ALL SELECT invoice_date FROM fct_invoice_lines)").fetchone()
    last_sale = con.execute("SELECT max(invoice_date) FROM fct_invoice_lines").fetchone()[0]
    cal = f"""
        SELECT d::DATE AS "Date", year(d) AS "Year", 'Q' || quarter(d) AS "Quarter",
               year(d) || ' Q' || quarter(d) AS "Year Quarter",
               month(d) AS "Month Number", strftime(d, '%b') AS "Month",
               strftime(d, '%Y-%m') AS "Year Month", year(d) * 100 + month(d) AS "Year Month Number",
               date_trunc('month', d)::DATE AS "Month Start",
               isodow(d) AS "Weekday Number", strftime(d, '%a') AS "Weekday",
               isodow(d) <= 5 AS "Is Workday",
               d <= DATE '{last_sale}' AS "Is Through Last Sale"
        FROM range(DATE '{lo.year}-01-01', DATE '{hi.year}-12-31' + INTERVAL 1 DAY, INTERVAL 1 DAY) t(d)
        ORDER BY 1"""
    con.execute(f"COPY ({cal}) TO '{OUT / 'Date.csv'}' (HEADER, DELIMITER ',')")
    print(f"{'Date.csv':<20} {con.execute(f'SELECT count(*) FROM ({cal})').fetchone()[0]:>6} rows")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../erp-crm-reconciliation-pipeline/data/warehouse.duckdb")
