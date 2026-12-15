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

    def textbox(self, name, x, y, w, h, text, size=18, bold=True, color="#1F2937"):
        self.add(name, x, y, w, h, {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [{
                "value": text,
                "textStyle": {"fontWeight": "bold" if bold else "normal", "fontSize": f"{size}pt",
                              "fontFamily": "Segoe UI Semibold" if bold else "Segoe UI", "color": color},
            }]}]}}]},
            "drillFilterOtherVisuals": True,
        })

    def card(self, name, x, y, w, h, m: dict, label: str | None = None, objects: dict | None = None,
             container: dict | None = None):
        visual = {
            "visualType": "card",
            "query": {"queryState": {"Values": {"projections": [projection(m, label)]}}},
            "drillFilterOtherVisuals": True,
        }
        if objects:
            visual["objects"] = objects
        if container:
            visual["visualContainerObjects"] = container
        self.add(name, x, y, w, h, visual)

    def chart(self, name, x, y, w, h, vtype, title, roles: dict[str, list], sort: dict | None = None,
              descending=True, objects: dict | None = None):
        visual = {
            "visualType": vtype,
            "query": {"queryState": {role: {"projections": [projection(*f) if isinstance(f, tuple) else projection(f)
                                                            for f in fields]}
                                     for role, fields in roles.items()}},
            "visualContainerObjects": title_objects(title),
            "drillFilterOtherVisuals": True,
        }
        if objects:
            visual["objects"] = objects
        if sort:
            s = projection(sort)["field"]
            visual["query"]["sortDefinition"] = {
                "sort": [{"field": s, "direction": "Descending" if descending else "Ascending"}],
                "isDefaultSort": False,
            }
        self.add(name, x, y, w, h, visual)

    def slicer(self, name, x, y, w, h, f: dict, title: str):
        """A dropdown slicer, so every value is reachable however small the box is."""
        self.add(name, x, y, w, h, {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [projection(f)]}}},
            "objects": {
                "data": [{"properties": {"mode": lit("Dropdown")}}],
                "header": [{"properties": {"show": lit(True), "text": lit(title)}}],
            },
            "visualContainerObjects": {"title": [{"properties": {"show": lit(False)}}]},
            "drillFilterOtherVisuals": True,
        })


# ---------- layout grid (1280 x 720 page) ----------
M = 24                      # outer margin
GAP = 16                    # space between visuals
KPI_Y, KPI_H = 80, 96       # KPI card row
BODY_Y = KPI_Y + KPI_H + GAP  # 192: first row under the KPI cards
BOTTOM = H - M              # 696: last pixel of content
KPI_W = (W - 2 * M - 4 * GAP) // 5  # 233
CONTINUOUS = {"categoryAxis": [{"properties": {"axisType": lit("Scalar")}}]}


def header(p: Page, title: str):
    p.textbox("pageTitle", M, 18, 840, 40, title, size=18)
    # Small, quiet note on the right that the numbers are invented and how current they are.
    p.card("dataThrough", 896, 24, W - M - 896, 32, measure("Data Through Label"),
           objects={
               "labels": [{"properties": {"fontSize": lit(10), "color": {"solid": {"color": lit("#6B7280")}},
                                          "fontFamily": lit("Segoe UI")}}],
               "categoryLabels": [{"properties": {"show": lit(False)}}],
               "wordWrap": [{"properties": {"show": lit(True)}}],
           },
           container={
               "background": [{"properties": {"show": lit(False)}}],
               "border": [{"properties": {"show": lit(False)}}],
               "padding": [{"properties": {"top": lit(0), "bottom": lit(0), "left": lit(0), "right": lit(0)}}],
           })


def kpi_row(p: Page, cards: list[tuple[str, str, str]]):
    for i, (name, m, label) in enumerate(cards):
        p.card(name, M + i * (KPI_W + GAP), KPI_Y, KPI_W, KPI_H, measure(m), label)


# ---------- pages ----------
def overview() -> Page:
    p = Page("overview", "Executive overview")
    header(p, "Ridgeline Industrial Supply: sales overview")
    kpi_row(p, [("kpiRevenueYtd", "Revenue YTD", "Revenue, year to date"),
                ("kpiRevenueYtdYoy", "Revenue YTD YoY %", "Year to date vs last year"),
                ("kpiGp12", "Gross Profit Rolling 12M", "Gross profit, last 12 months"),
                ("kpiGpPct12", "GP % Rolling 12M", "Gross margin, last 12 months"),
                ("kpiAtRisk", "Customers at Risk", "Customers at risk")])
    left_w = 800
    right_x, right_w = M + left_w + GAP, W - 2 * M - left_w - GAP
    top_h = 250
    p.chart("revenueByMonth", M, BODY_Y, left_w, top_h, "lineChart", "Revenue by month, this year vs last",
            {"Category": [column("Date", "Month")], "Y": [measure("Revenue")], "Series": [column("Date", "Year")]},
            sort=column("Date", "Month"), descending=False)
    p.slicer("yearSlicer", right_x, BODY_Y, right_w, 64, column("Date", "Year"), "Year")
    p.chart("revenueByGroup", right_x, BODY_Y + 64 + GAP, right_w, top_h - 64 - GAP, "clusteredBarChart",
            "Revenue by product group",
            {"Category": [column("Product", "Product Group")], "Y": [measure("Revenue")]},
            sort=measure("Revenue"))
    row2_y = BODY_Y + top_h + GAP
    half = (W - 2 * M - GAP) // 2
    p.chart("ytdByRegion", M, row2_y, half, BOTTOM - row2_y, "clusteredColumnChart",
            "Revenue year to date vs same days last year, by region",
            {"Category": [column("Customer", "Region")],
             "Y": [(measure("Revenue YTD"), "This year"), (measure("Revenue PYTD"), "Last year")]},
            sort=measure("Revenue YTD"))
    p.chart("ordersVsInvoices", M + half + GAP, row2_y, half, BOTTOM - row2_y, "clusteredColumnChart",
            "Booked vs invoiced by quarter",
            {"Category": [column("Date", "Year Quarter")],
             "Y": [(measure("Booked Amount"), "Booked"), (measure("Revenue"), "Invoiced")]},
            sort=column("Date", "Year Quarter"), descending=False)
    return p


def trends() -> Page:
    p = Page("trends", "Trends and margin")
    header(p, "Rolling 12 months and year over year")
    top_y, top_h = 80, 290
    left_w = 750
    p.chart("rolling12", M, top_y, left_w, top_h, "lineChart", "Rolling 12-month revenue and gross profit",
            {"Category": [column("Date", "Month Start")],
             "Y": [(measure("Revenue Rolling 12M"), "Revenue, rolling 12M"),
                   (measure("Gross Profit Rolling 12M"), "Gross profit, rolling 12M")]},
            sort=column("Date", "Month Start"), descending=False, objects=CONTINUOUS)
    p.chart("marginTrend", M + left_w + GAP, top_y, W - 2 * M - left_w - GAP, top_h, "lineChart",
            "Gross margin: each month vs rolling 12",
            {"Category": [column("Date", "Month Start")],
             "Y": [(measure("GP %"), "Month"), (measure("GP % Rolling 12M"), "Rolling 12M")]},
            sort=column("Date", "Month Start"), descending=False, objects=CONTINUOUS)
    m_y = top_y + top_h + GAP
    p.chart("monthlyMatrix", M, m_y, W - 2 * M, BOTTOM - m_y, "pivotTable", "Month by month",
            {"Rows": [(column("Date", "Year Month"), "Month")],
             "Values": [measure("Revenue"), (measure("Revenue PY"), "Revenue last year"),
                        (measure("Revenue YoY %"), "Revenue vs last year"),
                        measure("Gross Profit"), (measure("GP %"), "Gross margin"),
                        (measure("GP % Change (pts)"), "Margin change (pts)"),
                        (measure("Booked Amount"), "Booked"), measure("Book to Bill"),
                        (measure("Revenue 3M Avg"), "Revenue, 3-month avg")]})
    return p


def customers() -> Page:
    p = Page("customers", "Customers")
    header(p, "Customers: who buys, who has gone quiet")
    kpi_row(p, [("kpiActive", "Active Customers", "Active customers"),
                ("kpiPerCustomer", "Revenue per Customer", "Revenue per customer"),
                ("kpiTop10", "Top 10 Customer Share", "Top 10 customers' share"),
                ("kpiAov", "Avg Order Value", "Average order value"),
                ("kpiRisk", "Customers at Risk", "Customers at risk")])
    side_w = 320
    p.slicer("regionSlicer", M, BODY_Y, side_w, 64, column("Customer", "Region"), "Region")
    state_y = BODY_Y + 64 + GAP
    p.chart("revenueByState", M, state_y, side_w, BOTTOM - state_y, "clusteredBarChart", "Revenue by state",
            {"Category": [column("Customer", "State")], "Y": [measure("Revenue")]}, sort=measure("Revenue"))
    p.chart("customerTable", M + side_w + GAP, BODY_Y, W - 2 * M - side_w - GAP, BOTTOM - BODY_Y, "tableEx",
            "Customer list",
            {"Values": [column("Customer", "Customer"), column("Customer", "Region"),
                        (measure("Customer Revenue Rank"), "Rank"), measure("Revenue"),
                        (measure("Revenue YTD"), "Revenue YTD"), (measure("Revenue YTD YoY %"), "YTD vs last year"),
                        (measure("GP %"), "Gross margin"), (measure("Price Realization %"), "Price realization"),
                        (measure("Days Since Last Purchase"), "Days since last order")]},
            sort=measure("Revenue"))
    return p


def commission() -> Page:
    p = Page("commission", "Rep commission")
    header(p, "Sales rep performance and commission")
    kpi_row(p, [("kpiCommissionYtd", "Commission YTD", "Commission, year to date"),
                ("kpiReady", "Commission Ready", "Ready to pay"),
                ("kpiHold", "Commission on Hold", "On hold"),
                ("kpiClawback", "Commission Clawback", "Clawed back"),
                ("kpiCommissionPct", "Commission % of Revenue", "Commission as % of revenue")])
    side_w = 320
    p.slicer("yearSlicer", M, BODY_Y, side_w, 64, column("Date", "Year"), "Year")
    rep_y = BODY_Y + 64 + GAP
    p.chart("commissionByRep", M, rep_y, side_w, BOTTOM - rep_y, "clusteredBarChart", "Commission by rep",
            {"Category": [column("Sales Rep", "Rep Name")], "Y": [measure("Commission")]},
            sort=measure("Commission"))
    main_x = M + side_w + GAP
    main_w = W - M - main_x
    matrix_h = 262
    p.chart("repMatrix", main_x, BODY_Y, main_w, matrix_h, "pivotTable", "Rep scorecard",
            {"Rows": [(column("Sales Rep", "Rep Name"), "Rep")],
             "Values": [measure("Revenue"), (measure("Rep Revenue Share"), "Share of revenue"),
                        measure("Gross Profit"), (measure("GP %"), "Gross margin"),
                        measure("Commission"), (measure("Commission Clawback"), "Clawed back"),
                        (measure("Booked Amount"), "Booked")]})
    trend_y = BODY_Y + matrix_h + GAP
    p.chart("commissionTrend", main_x, trend_y, main_w, BOTTOM - trend_y, "clusteredColumnChart",
            "Commission by month",
            {"Category": [(column("Date", "Year Month"), "Month")], "Y": [measure("Commission")]},
            sort=column("Date", "Year Month"), descending=False)
    return p


INK, MUTED, LINE, PAGE_BG = "#1F2937", "#6B7280", "#E5E7EB", "#F3F4F6"


def solid(color: str) -> dict:
    return {"solid": {"color": color}}


# The look lives in the theme, so every visual picks it up and the pages stay consistent.
THEME = {
    "name": "Ridgeline",
    "dataColors": ["#1D3557", "#2A9D8F", "#F4A261", "#457B9D", "#E76F51", "#6D597A", "#8AB17D", "#9CA3AF"],
    "foreground": INK,
    "background": "#FFFFFF",
    "secondaryBackground": PAGE_BG,
    "tableAccent": "#1D3557",
    "good": "#2A9D8F",
    "neutral": "#F4A261",
    "bad": "#E76F51",
    "textClasses": {
        "callout": {"fontSize": 24, "fontFace": "Segoe UI Semibold", "color": INK},
        "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": INK},
        "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": INK},
        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": MUTED},
    },
    "visualStyles": {
        "page": {"*": {
            "background": [{"color": solid(PAGE_BG), "transparency": 0}],
            "outspace": [{"color": solid(PAGE_BG), "transparency": 0}],
        }},
        "*": {"*": {
            "title": [{"show": True, "fontSize": 11, "fontFamily": "Segoe UI Semibold",
                       "fontColor": solid(INK), "alignment": "left", "titleWrap": True}],
            "background": [{"show": True, "color": solid("#FFFFFF"), "transparency": 0}],
            "border": [{"show": True, "color": solid(LINE), "radius": 8, "width": 1}],
            "dropShadow": [{"show": False}],
            "padding": [{"top": 10, "bottom": 10, "left": 14, "right": 14}],
            "categoryAxis": [{"fontSize": 9, "labelColor": solid(MUTED), "showAxisTitle": False, "gridlineShow": False}],
            "valueAxis": [{"fontSize": 9, "labelColor": solid(MUTED), "showAxisTitle": False,
                           "gridlineShow": True, "gridlineColor": solid(LINE), "gridlineStyle": "dotted"}],
            "legend": [{"show": True, "position": "Top", "fontSize": 9, "labelColor": solid(MUTED), "showTitle": False}],
        }},
        "card": {"*": {
            "title": [{"show": False}],
            "labels": [{"fontSize": 24, "fontFamily": "Segoe UI Semibold", "color": solid(INK)}],
            "categoryLabels": [{"show": True, "fontSize": 10, "fontFamily": "Segoe UI", "color": solid(MUTED)}],
            "wordWrap": [{"show": True}],
        }},
        "textbox": {"*": {
            "title": [{"show": False}],
            "background": [{"show": False}],
            "border": [{"show": False}],
            "padding": [{"top": 0, "bottom": 0, "left": 0, "right": 0}],
        }},
        "slicer": {"*": {
            "title": [{"show": False}],
            "header": [{"show": True, "fontColor": solid(MUTED), "textSize": 9, "fontFamily": "Segoe UI Semibold"}],
            "items": [{"textSize": 10, "fontColor": solid(INK)}],
        }},
        "lineChart": {"*": {
            "lineStyles": [{"strokeWidth": 2, "showMarker": True, "markerSize": 3}],
        }},
        "clusteredBarChart": {"*": {
            "labels": [{"show": True, "fontSize": 9, "color": solid(MUTED)}],
            "categoryAxis": [{"fontSize": 9, "labelColor": solid(INK), "showAxisTitle": False}],
            "valueAxis": [{"show": False}],
        }},
        "tableEx": {"*": {
            "columnHeaders": [{"fontSize": 9, "bold": True, "fontColor": solid(MUTED), "backColor": solid("#FFFFFF"), "wordWrap": True}],
            "values": [{"fontSize": 9, "fontColorPrimary": solid(INK), "backColorPrimary": solid("#FFFFFF"),
                        "fontColorSecondary": solid(INK), "backColorSecondary": solid("#F9FAFB")}],
            "grid": [{"gridHorizontal": True, "gridHorizontalColor": solid(LINE), "gridVertical": False, "rowPadding": 4}],
            "total": [{"bold": True, "backColor": solid("#F3F4F6")}],
        }},
        "pivotTable": {"*": {
            "columnHeaders": [{"fontSize": 9, "bold": True, "fontColor": solid(MUTED), "backColor": solid("#FFFFFF"), "wordWrap": True}],
            "rowHeaders": [{"fontSize": 9, "fontColor": solid(INK)}],
            "values": [{"fontSize": 9, "fontColorPrimary": solid(INK), "backColorPrimary": solid("#FFFFFF"),
                        "fontColorSecondary": solid(INK), "backColorSecondary": solid("#F9FAFB")}],
            "grid": [{"gridHorizontal": True, "gridHorizontalColor": solid(LINE), "gridVertical": False, "rowPadding": 4}],
            "total": [{"bold": True, "backColor": solid("#F3F4F6")}],
        }},
    },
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
