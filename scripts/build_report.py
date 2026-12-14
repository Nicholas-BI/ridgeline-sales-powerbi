"""Write the report definition (PBIR, the folder format Power BI Desktop saves in a .pbip).

The JSON is generated so page layouts stay consistent and easy to change in one place.
Run from the repo root:  python scripts/build_report.py
Then validate:           python scripts/validate.py
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "RidgelineSales.Report"
DEF = REPORT / "definition"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VISUAL_SCHEMA = f"{SCHEMA}/visualContainer/2.4.0/schema.json"
PAGE_SCHEMA = f"{SCHEMA}/page/2.0.0/schema.json"
W, H = 1280, 720
THEME_FILE = "RidgelineTheme.json"


# ---------- field references ----------
def measure(name: str, table: str = "_Measures") -> dict:
    return {"kind": "Measure", "table": table, "name": name}


def column(table: str, name: str) -> dict:
    return {"kind": "Column", "table": table, "name": name}


def projection(f: dict, display: str | None = None) -> dict:
    p = {
        "field": {f["kind"]: {"Expression": {"SourceRef": {"Entity": f["table"]}}, "Property": f["name"]}},
        "queryRef": f"{f['table']}.{f['name']}",
        "nativeQueryRef": f["name"],
    }
    if display:
        p["displayName"] = display
    return p


def lit(value) -> dict:
    """A literal formatting value as PBIR stores it."""
    if isinstance(value, bool):
        v = "true" if value else "false"
    elif isinstance(value, (int, float)):
        v = f"{value}D"
    else:
        v = "'" + str(value).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": v}}}


def title_objects(text: str) -> dict:
    return {"title": [{"properties": {"show": lit(True), "text": lit(text)}}]}


# ---------- visuals ----------
class Page:
    def __init__(self, name: str, display: str):
        self.name, self.display, self.visuals = name, display, []

    def add(self, name: str, x, y, w, h, visual: dict):
        self.visuals.append({
            "$schema": VISUAL_SCHEMA,
            "name": name,
            "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "width": w, "height": h,
                         "tabOrder": len(self.visuals) * 1000},
            "visual": visual,
        })

    def textbox(self, name, x, y, w, h, text, size=20, bold=True):
        self.add(name, x, y, w, h, {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [{
                "value": text,
                "textStyle": {"fontWeight": "bold" if bold else "normal", "fontSize": f"{size}pt"},
            }]}]}}]},
            "drillFilterOtherVisuals": True,
        })

    def card(self, name, x, y, w, h, m: dict, show_label: bool = True):
        visual = {
            "visualType": "card",
            "query": {"queryState": {"Values": {"projections": [projection(m)]}}},
            "drillFilterOtherVisuals": True,
        }
        if not show_label:
            visual["objects"] = {"categoryLabels": [{"properties": {"show": lit(False)}}]}
        self.add(name, x, y, w, h, visual)

    def chart(self, name, x, y, w, h, vtype, title, roles: dict[str, list], sort: dict | None = None,
              descending=True):
        visual = {
            "visualType": vtype,
            "query": {"queryState": {role: {"projections": [projection(*f) if isinstance(f, tuple) else projection(f)
                                                            for f in fields]}
                                     for role, fields in roles.items()}},
            "visualContainerObjects": title_objects(title),
            "drillFilterOtherVisuals": True,
        }
        if sort:
            s = projection(sort)["field"]
            visual["query"]["sortDefinition"] = {
                "sort": [{"field": s, "direction": "Descending" if descending else "Ascending"}],
                "isDefaultSort": False,
            }
        self.add(name, x, y, w, h, visual)

    def slicer(self, name, x, y, w, h, f: dict, title: str):
        self.add(name, x, y, w, h, {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [projection(f)]}}},
            "visualContainerObjects": title_objects(title),
            "drillFilterOtherVisuals": True,
        })


def header(p: Page, title: str):
    p.textbox("pageTitle", 24, 12, 760, 44, title, size=20)
    p.card("dataThrough", 820, 12, 436, 44, measure("Data Through Label"), show_label=False)


# ---------- pages ----------
def overview() -> Page:
    p = Page("overview", "Executive overview")
    header(p, "Ridgeline Industrial Supply: sales overview")
    kpis = [("kpiRevenueYtd", "Revenue YTD"), ("kpiRevenueYtdYoy", "Revenue YTD YoY %"),
            ("kpiGp12", "Gross Profit Rolling 12M"), ("kpiGpPct12", "GP % Rolling 12M"),
            ("kpiAtRisk", "Customers at Risk")]
    for i, (name, m) in enumerate(kpis):
        p.card(name, 24 + i * 248, 68, 236, 100, measure(m))
    p.chart("revenueByMonth", 24, 180, 760, 260, "lineChart", "Revenue by month, this year vs last",
            {"Category": [column("Date", "Month")], "Y": [measure("Revenue")], "Series": [column("Date", "Year")]})
    p.slicer("yearSlicer", 800, 180, 456, 70, column("Date", "Year"), "Year")
    p.chart("revenueByGroup", 800, 262, 456, 178, "clusteredBarChart", "Revenue by product group",
            {"Category": [column("Product", "Product Group")], "Y": [measure("Revenue")]},
            sort=measure("Revenue"))
    p.chart("ytdByRegion", 24, 452, 610, 250, "clusteredColumnChart", "Revenue YTD vs same days last year, by region",
            {"Category": [column("Customer", "Region")], "Y": [measure("Revenue YTD"), measure("Revenue PYTD")]},
            sort=measure("Revenue YTD"))
    p.chart("ordersVsInvoices", 646, 452, 610, 250, "clusteredColumnChart", "Booked vs invoiced by quarter",
            {"Category": [column("Date", "Year Quarter")], "Y": [measure("Booked Amount"), measure("Revenue")]},
            sort=column("Date", "Year Quarter"), descending=False)
    return p


def trends() -> Page:
    p = Page("trends", "Trends and margin")
    header(p, "Rolling 12 months and year over year")
    p.chart("rolling12", 24, 68, 760, 300, "lineChart", "Rolling 12-month revenue and gross profit",
            {"Category": [column("Date", "Year Month")],
             "Y": [measure("Revenue Rolling 12M"), measure("Gross Profit Rolling 12M")]},
            sort=column("Date", "Year Month"), descending=False)
    p.chart("marginTrend", 800, 68, 456, 300, "lineChart", "Gross margin: month vs rolling 12",
            {"Category": [column("Date", "Year Month")], "Y": [measure("GP %"), measure("GP % Rolling 12M")]},
            sort=column("Date", "Year Month"), descending=False)
    p.chart("monthlyMatrix", 24, 380, 1232, 322, "pivotTable", "Month by month",
            {"Rows": [column("Date", "Year Month")],
             "Values": [measure("Revenue"), measure("Revenue PY"), measure("Revenue YoY %"),
                        measure("Gross Profit"), measure("GP %"), measure("GP % Change (pts)"),
                        measure("Booked Amount"), measure("Book to Bill"), measure("Revenue 3M Avg")]})
    return p


def customers() -> Page:
    p = Page("customers", "Customers")
    header(p, "Customers: who buys, who has gone quiet")
    kpis = [("kpiActive", "Active Customers"), ("kpiPerCustomer", "Revenue per Customer"),
            ("kpiTop10", "Top 10 Customer Share"), ("kpiAov", "Avg Order Value"), ("kpiRisk", "Customers at Risk")]
    for i, (name, m) in enumerate(kpis):
        p.card(name, 24 + i * 248, 68, 236, 100, measure(m))
    p.slicer("regionSlicer", 24, 180, 300, 120, column("Customer", "Region"), "Region")
    p.chart("revenueByState", 24, 312, 300, 390, "clusteredBarChart", "Revenue by state",
            {"Category": [column("Customer", "State")], "Y": [measure("Revenue")]}, sort=measure("Revenue"))
    p.chart("customerTable", 340, 180, 916, 522, "tableEx", "Customer list",
            {"Values": [column("Customer", "Customer"), column("Customer", "Region"),
                        measure("Customer Revenue Rank"), measure("Revenue"), measure("Revenue YTD"), measure("Revenue YTD YoY %"),
                        measure("GP %"), measure("Price Realization %"), measure("Days Since Last Purchase")]},
            sort=measure("Revenue"))
    return p


def commission() -> Page:
    p = Page("commission", "Rep commission")
    header(p, "Sales rep performance and commission")
    kpis = [("kpiCommissionYtd", "Commission YTD"), ("kpiReady", "Commission Ready"),
            ("kpiHold", "Commission on Hold"), ("kpiClawback", "Commission Clawback"),
            ("kpiCommissionPct", "Commission % of Revenue")]
    for i, (name, m) in enumerate(kpis):
        p.card(name, 24 + i * 248, 68, 236, 100, measure(m))
    p.slicer("yearSlicer", 24, 180, 300, 90, column("Date", "Year"), "Year")
    p.chart("commissionByRep", 24, 282, 300, 420, "clusteredBarChart", "Commission by rep",
            {"Category": [column("Sales Rep", "Rep Name")], "Y": [measure("Commission")]},
            sort=measure("Commission"))
    p.chart("repMatrix", 340, 180, 916, 280, "pivotTable", "Rep scorecard",
            {"Rows": [column("Sales Rep", "Rep Name")],
             "Values": [measure("Revenue"), measure("Rep Revenue Share"), measure("Gross Profit"), measure("GP %"),
                        measure("Commission"), measure("Commission Clawback"), measure("Booked Amount")]})
    p.chart("commissionTrend", 340, 472, 916, 230, "clusteredColumnChart", "Commission by month",
            {"Category": [column("Date", "Year Month")], "Y": [measure("Commission")]},
            sort=column("Date", "Year Month"), descending=False)
    return p


THEME = {
    "name": "Ridgeline",
    "dataColors": ["#1F4E79", "#E07B39", "#4C9F70", "#8E6BB8", "#C44E52", "#3A9AB8", "#B8860B", "#7F7F7F"],
    "foreground": "#252423",
    "background": "#FFFFFF",
    "tableAccent": "#1F4E79",
    "good": "#4C9F70",
    "bad": "#C44E52",
    "neutral": "#B8860B",
}


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    if DEF.exists():
        shutil.rmtree(DEF)
    write(REPORT / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": "../RidgelineSales.SemanticModel"}},
    })
    write(DEF / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write(DEF / "report.json", {
        "$schema": f"{SCHEMA}/report/3.0.0/schema.json",
        "themeCollection": {"customTheme": {
            "name": THEME_FILE,
            "reportVersionAtImport": {"visual": "2.4.0", "page": "2.0.0", "report": "3.0.0"},
            "type": "RegisteredResources",
        }},
        "resourcePackages": [{
            "name": "RegisteredResources", "type": "RegisteredResources",
            "items": [{"name": THEME_FILE, "path": THEME_FILE, "type": "CustomTheme"}],
        }],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True},
    })
    write(REPORT / "StaticResources" / "RegisteredResources" / THEME_FILE, THEME)
    pages = [overview(), trends(), customers(), commission()]
    write(DEF / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.name for p in pages],
        "activePageName": pages[0].name,
    })
    for p in pages:
        write(DEF / "pages" / p.name / "page.json", {
            "$schema": PAGE_SCHEMA, "name": p.name, "displayName": p.display,
            "displayOption": "FitToPage", "height": H, "width": W,
        })
        for v in p.visuals:
            write(DEF / "pages" / p.name / "visuals" / v["name"] / "visual.json", v)
    print(f"wrote {len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals")


if __name__ == "__main__":
    main()
