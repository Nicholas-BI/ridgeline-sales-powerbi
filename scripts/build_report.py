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

# ---------- palette ----------
# Deep navy carries the structure (header band, hero card, table headers), teal is the one
# accent for "this period" and good news, amber and coral are kept for watch and risk,
# and slate is the quiet color for last year so the current year always reads first.
NAVY = "#0F2742"
NAVY_SOFT = "#1D3A5F"
BLUE = "#2D5B94"
TEAL = "#0E9F8E"
TEAL_DARK = "#0B7F72"
TEAL_TINT = "#E3F4F1"
AMBER = "#F2A93B"
CORAL = "#E0584C"
SLATE = "#A7B4C6"
INK = "#1E293B"
MUTED = "#64748B"
LINE = "#E2E8F0"
PAGE_BG = "#EDF1F6"
WHITE = "#FFFFFF"
ON_NAVY = "#C9D5E4"


# ---------- field references ----------
def measure(name: str, table: str = "_Measures") -> dict:
    return {"kind": "Measure", "table": table, "name": name}


def column(table: str, name: str) -> dict:
    return {"kind": "Column", "table": table, "name": name}


def field_expr(f: dict) -> dict:
    return {f["kind"]: {"Expression": {"SourceRef": {"Entity": f["table"]}}, "Property": f["name"]}}


def query_ref(f: dict) -> str:
    return f"{f['table']}.{f['name']}"


def projection(f: dict, display: str | None = None) -> dict:
    p = {"field": field_expr(f), "queryRef": query_ref(f), "nativeQueryRef": f["name"]}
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


def color(hex_: str) -> dict:
    return {"solid": {"color": lit(hex_)}}


def measure_color(name: str) -> dict:
    """A color taken from a measure that returns a hex string (field value formatting)."""
    return {"solid": {"color": {"expr": field_expr(measure(name))}}}


def series(f: dict) -> dict:
    """Selector for one measure used as a series."""
    return {"metadata": query_ref(f)}


def year_series(year: int) -> dict:
    """Selector for one value of Date[Year] used as the legend."""
    return {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0,
        "Left": field_expr(column("Date", "Year")),
        "Right": {"Literal": {"Value": f"{year}L"}},
    }}}]}


def every_row(f: dict) -> dict:
    """Selector for one table column, every row: how Desktop stores conditional formatting."""
    return {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": query_ref(f)}


def fill(hex_: str, selector: dict | None = None) -> dict:
    o = {"properties": {"fill": color(hex_)}}
    if selector:
        o["selector"] = selector
    return o


def font_rule(value: dict, color_measure: str) -> dict:
    return {"properties": {"fontColor": measure_color(color_measure)}, "selector": every_row(value)}


def data_bars(value: dict, hex_: str) -> dict:
    """A columnFormatting entry: bars behind the numbers in one column."""
    return {"properties": {"dataBars": {
        "positiveColor": color(hex_), "negativeColor": color(CORAL), "axisColor": color(MUTED),
        "reverseDirection": lit(False), "hideText": lit(False),
    }}, "selector": {"metadata": query_ref(value)}}


def widths(*cols: tuple[dict, int]) -> list[dict]:
    """Fixed column widths, chosen so each table fills its card without a horizontal scroll bar."""
    return [{"properties": {"value": lit(px)}, "selector": {"metadata": query_ref(f)}} for f, px in cols]


def container(title: str | None = None, subtitle: str | None = None, **extra) -> dict:
    c = {}
    if title is not None:
        c["title"] = [{"properties": {"show": lit(True), "text": lit(title)}}]
    if subtitle:
        c["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitle)}}]
    c.update(extra)
    return c


def plain_box(bg: str | None, radius: int = 0, padding=(0, 0, 0, 0)) -> dict:
    """Container settings for a decorative shape: flat fill or none, no border, no shadow."""
    t, r, b, l = padding
    out = {
        "border": [{"properties": {"show": lit(bg is not None and radius > 0),
                                   **({"color": color(bg), "radius": lit(radius)} if bg and radius else {})}}],
        "dropShadow": [{"properties": {"show": lit(False)}}],
        "padding": [{"properties": {"top": lit(t), "bottom": lit(b), "left": lit(l), "right": lit(r)}}],
        "title": [{"properties": {"show": lit(False)}}],
    }
    out["background"] = [{"properties": ({"show": lit(True), "color": color(bg), "transparency": lit(0)}
                                         if bg else {"show": lit(False)})}]
    return out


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

    def textbox(self, name, x, y, w, h, paragraphs: list[list[dict]], box: dict):
        """paragraphs: a list of paragraphs, each a list of (text, size, color, bold) runs."""
        self.add(name, x, y, w, h, {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [
                {"textRuns": [{"value": r["text"], "textStyle": {
                    "fontWeight": "bold" if r.get("bold") else "normal",
                    "fontSize": f"{r['size']}pt",
                    "fontFamily": r.get("font", "Segoe UI Semibold" if r.get("bold") else "Segoe UI"),
                    "color": r["color"]}}]}
                for para in paragraphs for r in para]}}]},
            "visualContainerObjects": box,
            "drillFilterOtherVisuals": True,
        })

    def shape(self, name, x, y, w, h, bg: str, radius: int = 0):
        """A flat colored block (an empty textbox with a fill), used for bands and accent bars."""
        self.textbox(name, x, y, w, h, [[{"text": " ", "size": 1, "color": bg}]], plain_box(bg, radius))

    def card(self, name, x, y, w, h, m: dict, label: str | None = None, objects: dict | None = None,
             box: dict | None = None):
        visual = {
            "visualType": "card",
            "query": {"queryState": {"Values": {"projections": [projection(m, label)]}}},
            "drillFilterOtherVisuals": True,
        }
        if objects:
            visual["objects"] = objects
        if box:
            visual["visualContainerObjects"] = box
        self.add(name, x, y, w, h, visual)

    def chart(self, name, x, y, w, h, vtype, title, roles: dict[str, list], sort: dict | None = None,
              descending=True, objects: dict | None = None, subtitle: str | None = None):
        visual = {
            "visualType": vtype,
            "query": {"queryState": {role: {"projections": [projection(*f) if isinstance(f, tuple) else projection(f)
                                                            for f in fields]}
                                     for role, fields in roles.items()}},
            "visualContainerObjects": container(title, subtitle),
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

    def header_slicer(self, name, x, y, w, h, f: dict, title: str):
        """A dropdown slicer that sits on the navy header band: light label, white box."""
        self.add(name, x, y, w, h, {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [projection(f)]}}},
            "objects": {
                "data": [{"properties": {"mode": lit("Dropdown")}}],
                "header": [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(ON_NAVY),
                                           "textSize": lit(9), "fontFamily": lit("Segoe UI Semibold")}}],
                "items": [{"properties": {"fontColor": color(INK), "background": color(WHITE),
                                          "textSize": lit(10)}}],
            },
            "visualContainerObjects": plain_box(None),
            "drillFilterOtherVisuals": True,
        })


# ---------- layout grid (1280 x 720 page) ----------
M = 24                      # outer margin
GAP = 16                    # space between visuals
BAND_H = 76                 # navy header band
KPI_Y, KPI_H = BAND_H + GAP, 96   # KPI card row
BODY_Y = KPI_Y + KPI_H + GAP      # 204: first row under the KPI cards
BOTTOM = H - M              # 696: last pixel of content
KPI_W = (W - 2 * M - 4 * GAP) // 5  # 233
CONTINUOUS = {"categoryAxis": [{"properties": {"axisType": lit("Scalar")}}]}
SLICER_W, PILL_W, PILL_H = 176, 252, 30

# KPI tones: the color of the accent bar on each card.
TONE = {"good": TEAL, "info": BLUE, "watch": AMBER, "risk": CORAL}


def header(p: Page, title: str, slicer: tuple[dict, str] | None = None):
    """Navy band across the top: company line, page title, data-through pill and an optional slicer."""
    p.shape("headerBand", 0, 0, W, BAND_H, NAVY)
    p.textbox("pageTitle", M, 12, 760, BAND_H - 16, [
        [{"text": "RIDGELINE INDUSTRIAL SUPPLY", "size": 8, "color": AMBER, "bold": True}],
        [{"text": title, "size": 18, "color": WHITE, "bold": True}],
    ], plain_box(None))
    right = W - M
    if slicer:
        f, label = slicer
        p.header_slicer("headerSlicer", right - SLICER_W, 10, SLICER_W, BAND_H - 20, f, label)
        right -= SLICER_W + GAP
    # The numbers are invented: say so, and how current they are, in a quiet pill.
    p.card("dataThrough", right - PILL_W, (BAND_H - PILL_H) // 2 + (6 if slicer else 0), PILL_W, PILL_H,
           measure("Data Through Label"),
           objects={
               "labels": [{"properties": {"fontSize": lit(9), "color": color(ON_NAVY),
                                          "fontFamily": lit("Segoe UI")}}],
               "categoryLabels": [{"properties": {"show": lit(False)}}],
               "wordWrap": [{"properties": {"show": lit(False)}}],
           },
           box=plain_box(NAVY_SOFT, radius=15))


def kpi_row(p: Page, cards: list[dict]):
    """Five cards. The first is the hero: filled navy so the page's headline number reads first."""
    for i, c in enumerate(cards):
        x = M + i * (KPI_W + GAP)
        hero = i == 0
        labels = {"fontSize": lit(26), "fontFamily": lit("Segoe UI Semibold"),
                  "color": color(WHITE if hero else c.get("value_color", INK))}
        if "units" in c:
            labels["labelDisplayUnits"] = lit(c["units"])
            labels["labelPrecision"] = lit(c.get("precision", 0))
        objects = {
            "labels": [{"properties": labels}],
            "categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(10),
                                               "color": color(ON_NAVY if hero else MUTED)}}],
        }
        box = None
        if hero:
            box = {"background": [{"properties": {"show": lit(True), "color": color(NAVY), "transparency": lit(0)}}],
                   "border": [{"properties": {"show": lit(True), "color": color(NAVY), "radius": lit(10)}}]}
        p.card(c["name"], x, KPI_Y, KPI_W, KPI_H, measure(c["m"]), c["label"], objects=objects, box=box)
        # Accent bar on the card's left edge, inset so it clears the rounded corners.
        p.shape(c["name"] + "Accent", x + 12, KPI_Y + 22, 5, KPI_H - 44, TONE[c.get("tone", "good")], radius=3)


# ---------- chart formatting ----------
def bar_style(hex_: str, label_share: int = 35) -> dict:
    """Single-series bar chart: one fill, room for long category names, values at the bar ends."""
    return {
        "dataPoint": [fill(hex_)],
        "categoryAxis": [{"properties": {"maxMarginFactor": lit(label_share), "innerPadding": lit(28)}}],
    }


def two_series(a: tuple[dict, str], b: tuple[dict, str]) -> dict:
    return {"dataPoint": [fill(a[1], series(a[0])), fill(b[1], series(b[0]))]}


# ---------- pages ----------
def overview() -> Page:
    p = Page("overview", "Executive overview")
    header(p, "Sales overview", slicer=(column("Date", "Year"), "Year"))
    kpi_row(p, [
        {"name": "kpiRevenueYtd", "m": "Revenue YTD", "label": "Revenue, year to date",
         "units": 1000000, "precision": 1},
        {"name": "kpiRevenueYtdYoy", "m": "Revenue YTD YoY %", "label": "Year to date vs last year",
         "value_color": TEAL_DARK},
        {"name": "kpiGp12", "m": "Gross Profit Rolling 12M", "label": "Gross profit, last 12 months",
         "units": 1000, "tone": "info"},
        {"name": "kpiGpPct12", "m": "GP % Rolling 12M", "label": "Gross margin, last 12 months", "tone": "info"},
        {"name": "kpiAtRisk", "m": "Customers at Risk", "label": "Customers at risk",
         "tone": "risk", "value_color": CORAL},
    ])
    left_w = 800
    right_x, right_w = M + left_w + GAP, W - 2 * M - left_w - GAP
    top_h = 236
    p.chart("revenueByMonth", M, BODY_Y, left_w, top_h, "lineChart", "Revenue by month",
            {"Category": [column("Date", "Month")], "Y": [measure("Revenue")], "Series": [column("Date", "Year")]},
            sort=column("Date", "Month"), descending=False,
            subtitle="This year in teal against last year in gray",
            objects={"dataPoint": [fill(SLATE, year_series(2025)), fill(TEAL, year_series(2026))]})
    p.chart("revenueByGroup", right_x, BODY_Y, right_w, top_h, "clusteredBarChart", "Revenue by product group",
            {"Category": [column("Product", "Product Group")], "Y": [measure("Revenue")]},
            sort=measure("Revenue"), subtitle="Fasteners carry the business", objects=bar_style(BLUE, 30))
    row2_y = BODY_Y + top_h + GAP
    half = (W - 2 * M - GAP) // 2
    ytd, pytd = measure("Revenue YTD"), measure("Revenue PYTD")
    p.chart("ytdByRegion", M, row2_y, half, BOTTOM - row2_y, "clusteredColumnChart",
            "Year to date by region",
            {"Category": [column("Customer", "Region")], "Y": [(ytd, "This year"), (pytd, "Last year")]},
            sort=ytd, subtitle="Against the same days last year",
            objects=two_series((ytd, TEAL), (pytd, SLATE)))
    booked, revenue = measure("Booked Amount"), measure("Revenue")
    p.chart("ordersVsInvoices", M + half + GAP, row2_y, half, BOTTOM - row2_y, "clusteredColumnChart",
            "Booked vs invoiced by quarter",
            {"Category": [column("Date", "Year Quarter")], "Y": [(booked, "Booked"), (revenue, "Invoiced")]},
            sort=column("Date", "Year Quarter"), descending=False, subtitle="Orders taken against revenue billed",
            objects=two_series((booked, NAVY_SOFT), (revenue, TEAL)))
    return p


def trends() -> Page:
    p = Page("trends", "Trends and margin")
    header(p, "Rolling 12 months and year over year")
    top_y, top_h = KPI_Y, 290
    left_w = 750
    rev12, gp12 = measure("Revenue Rolling 12M"), measure("Gross Profit Rolling 12M")
    p.chart("rolling12", M, top_y, left_w, top_h, "areaChart", "Rolling 12-month revenue and gross profit",
            {"Category": [column("Date", "Month Start")],
             "Y": [(rev12, "Revenue, rolling 12M"), (gp12, "Gross profit, rolling 12M")]},
            sort=column("Date", "Month Start"), descending=False, subtitle="Each point sums the 12 months before it",
            objects={**CONTINUOUS, **two_series((rev12, BLUE), (gp12, TEAL)),
                     "valueAxis": [{"properties": {"start": lit(0)}}]})
    gp, gp12pct = measure("GP %"), measure("GP % Rolling 12M")
    p.chart("marginTrend", M + left_w + GAP, top_y, W - 2 * M - left_w - GAP, top_h, "lineChart",
            "Gross margin", {"Category": [column("Date", "Month Start")],
                             "Y": [(gp, "Month"), (gp12pct, "Rolling 12M")]},
            sort=column("Date", "Month Start"), descending=False, subtitle="Each month against the rolling 12",
            objects={**CONTINUOUS, **two_series((gp, SLATE), (gp12pct, TEAL))})
    m_y = top_y + top_h + GAP
    yoy, change = measure("Revenue YoY %"), measure("GP % Change (pts)")
    month = column("Date", "Year Month")
    values = [measure("Revenue"), (measure("Revenue PY"), "Revenue last year"), (yoy, "Revenue vs last year"),
              measure("Gross Profit"), (measure("GP %"), "Gross margin"), (change, "Margin change (pts)"),
              (measure("Booked Amount"), "Booked"), measure("Book to Bill"),
              (measure("Revenue 3M Avg"), "Revenue, 3-month avg")]
    # Newest month first, so the months with a year-over-year comparison are the ones in view.
    p.chart("monthlyMatrix", M, m_y, W - 2 * M, BOTTOM - m_y, "pivotTable", "Month by month",
            {"Rows": [(month, "Month")], "Values": values}, sort=month, descending=True,
            objects={"values": [font_rule(yoy, "Revenue YoY Color"), font_rule(change, "GP Change Color")],
                     "columnWidth": widths((month, 96),
                                           *[(v[0] if isinstance(v, tuple) else v, 121) for v in values])})
    return p


def customers() -> Page:
    p = Page("customers", "Customers")
    header(p, "Customers: who buys, who has gone quiet", slicer=(column("Customer", "Region"), "Region"))
    kpi_row(p, [
        {"name": "kpiActive", "m": "Active Customers", "label": "Active customers"},
        {"name": "kpiPerCustomer", "m": "Revenue per Customer", "label": "Revenue per customer",
         "units": 1000, "tone": "info"},
        {"name": "kpiTop10", "m": "Top 10 Customer Share", "label": "Top 10 customers' share", "tone": "watch"},
        {"name": "kpiAov", "m": "Avg Order Value", "label": "Average order value", "tone": "info"},
        {"name": "kpiRisk", "m": "Customers at Risk", "label": "Customers at risk",
         "tone": "risk", "value_color": CORAL},
    ])
    side_w = 300
    p.chart("revenueByState", M, BODY_Y, side_w, BOTTOM - BODY_Y, "clusteredBarChart", "Revenue by state",
            {"Category": [column("Customer", "State")], "Y": [measure("Revenue")]}, sort=measure("Revenue"),
            subtitle="Ohio is home turf", objects=bar_style(BLUE, 20))
    revenue, ytd_yoy, days = measure("Revenue"), measure("Revenue YTD YoY %"), measure("Days Since Last Purchase")
    cust, region, rank = column("Customer", "Customer"), column("Customer", "Region"), measure("Customer Revenue Rank")
    ytd, gp, price = measure("Revenue YTD"), measure("GP %"), measure("Price Realization %")
    p.chart("customerTable", M + side_w + GAP, BODY_Y, W - 2 * M - side_w - GAP, BOTTOM - BODY_Y, "tableEx",
            "Customer list",
            {"Values": [cust, region, (rank, "Rank"), revenue, (ytd, "Revenue YTD"), (ytd_yoy, "YTD vs last year"),
                        (gp, "Gross margin"), (price, "Price realization"), (days, "Days since last order")]},
            sort=revenue, subtitle="Rank is within the region. Red days: no order in 90 days or more",
            objects={"values": [font_rule(ytd_yoy, "Revenue YTD YoY Color"), font_rule(days, "Recency Color")],
                     "columnFormatting": [data_bars(revenue, "#BFE6E0")],
                     "columnWidth": widths((cust, 200), (region, 92), (rank, 52), (revenue, 100), (ytd, 96),
                                           (ytd_yoy, 92), (gp, 80), (price, 82), (days, 78))})
    return p


def commission() -> Page:
    p = Page("commission", "Rep commission")
    header(p, "Sales rep performance and commission", slicer=(column("Date", "Year"), "Year"))
    kpi_row(p, [
        {"name": "kpiCommissionYtd", "m": "Commission YTD", "label": "Commission, year to date", "units": 1000},
        {"name": "kpiReady", "m": "Commission Ready", "label": "Ready to pay", "units": 1000},
        {"name": "kpiHold", "m": "Commission on Hold", "label": "On hold", "tone": "watch"},
        {"name": "kpiClawback", "m": "Commission Clawback", "label": "Clawed back", "tone": "risk",
         "value_color": CORAL},
        {"name": "kpiCommissionPct", "m": "Commission % of Revenue", "label": "Commission as % of revenue",
         "tone": "info"},
    ])
    side_w = 340
    commission_m = measure("Commission")
    p.chart("commissionByRep", M, BODY_Y, side_w, BOTTOM - BODY_Y, "clusteredBarChart", "Commission by rep",
            {"Category": [column("Sales Rep", "Rep Name")], "Y": [commission_m]},
            sort=commission_m, subtitle="All eight reps, highest first", objects=bar_style(TEAL, 45))
    main_x = M + side_w + GAP
    main_w = W - M - main_x
    matrix_h = 326   # wrapped header, eight reps and the total, with no scroll bar
    share, rep = measure("Rep Revenue Share"), column("Sales Rep", "Rep Name")
    rep_values = [measure("Revenue"), share, measure("Gross Profit"), measure("GP %"), commission_m,
                  measure("Commission Clawback"), measure("Booked Amount")]
    labels = [None, "Share of revenue", None, "Gross margin", None, "Clawed back", "Booked"]
    p.chart("repMatrix", main_x, BODY_Y, main_w, matrix_h, "pivotTable", "Rep scorecard",
            {"Rows": [(rep, "Rep")], "Values": [(v, l) if l else v for v, l in zip(rep_values, labels)]},
            sort=commission_m,
            objects={"columnFormatting": [data_bars(share, "#BFE6E0")],
                     "columnWidth": widths((rep, 140), *[(v, 90) for v in rep_values])})
    trend_y = BODY_Y + matrix_h + GAP
    p.chart("commissionTrend", main_x, trend_y, main_w, BOTTOM - trend_y, "clusteredColumnChart",
            "Commission by month",
            {"Category": [column("Date", "Month Start")], "Y": [commission_m]},
            sort=column("Date", "Month Start"), descending=False,
            objects={**CONTINUOUS, "dataPoint": [fill(NAVY_SOFT)]})
    return p


# The look lives in the theme, so every visual picks it up and the pages stay consistent.
def solid(c: str) -> dict:
    return {"solid": {"color": c}}


SHADOW = [{"show": True, "color": solid("#0F172A"), "position": "Outer", "preset": "Custom",
           "shadowSpread": 0, "shadowBlur": 14, "angle": 90, "shadowDistance": 3, "transparency": 90}]

TABLE_STYLE = {
    "columnHeaders": [{"fontSize": 9, "bold": True, "fontColor": solid(WHITE), "backColor": solid(NAVY),
                       "wordWrap": True}],
    "values": [{"fontSize": 9, "fontColorPrimary": solid(INK), "backColorPrimary": solid(WHITE),
                "fontColorSecondary": solid(INK), "backColorSecondary": solid("#F6F8FB")}],
    "grid": [{"gridHorizontal": True, "gridHorizontalColor": solid(LINE), "gridVertical": False, "rowPadding": 4,
              "outlineColor": solid(NAVY)}],
    "total": [{"bold": True, "fontColor": solid(NAVY), "backColor": solid(TEAL_TINT)}],
}

THEME = {
    "name": "Ridgeline",
    "dataColors": [TEAL, BLUE, AMBER, CORAL, NAVY_SOFT, SLATE, "#6F63C9", "#4FA3C7"],
    "foreground": INK,
    "background": WHITE,
    "secondaryBackground": PAGE_BG,
    "tableAccent": TEAL,
    "good": TEAL_DARK,
    "neutral": AMBER,
    "bad": CORAL,
    "maximum": TEAL_DARK,
    "center": AMBER,
    "minimum": CORAL,
    "textClasses": {
        "callout": {"fontSize": 26, "fontFace": "Segoe UI Semibold", "color": INK},
        "title": {"fontSize": 12, "fontFace": "Segoe UI Semibold", "color": INK},
        "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": INK},
        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": MUTED},
    },
    "visualStyles": {
        "page": {"*": {
            "background": [{"color": solid(PAGE_BG), "transparency": 0}],
            "outspace": [{"color": solid(PAGE_BG), "transparency": 0}],
        }},
        "*": {"*": {
            "title": [{"show": True, "fontSize": 12, "fontFamily": "Segoe UI Semibold",
                       "fontColor": solid(INK), "alignment": "left", "titleWrap": True}],
            "subTitle": [{"fontSize": 9, "fontFamily": "Segoe UI", "fontColor": solid(MUTED), "alignment": "left"}],
            "background": [{"show": True, "color": solid(WHITE), "transparency": 0}],
            "border": [{"show": True, "color": solid("#E4E9F0"), "radius": 10, "width": 1}],
            "dropShadow": SHADOW,
            "padding": [{"top": 12, "bottom": 10, "left": 16, "right": 16}],
            "categoryAxis": [{"fontSize": 9, "labelColor": solid(MUTED), "showAxisTitle": False, "gridlineShow": False}],
            "valueAxis": [{"fontSize": 9, "labelColor": solid(MUTED), "showAxisTitle": False,
                           "gridlineShow": True, "gridlineColor": solid(LINE), "gridlineStyle": "dotted"}],
            "legend": [{"show": True, "position": "TopRight", "fontSize": 9, "labelColor": solid(MUTED),
                        "showTitle": False}],
        }},
        "card": {"*": {
            "title": [{"show": False}],
            "labels": [{"fontSize": 26, "fontFamily": "Segoe UI Semibold", "color": solid(INK)}],
            "categoryLabels": [{"show": True, "fontSize": 10, "fontFamily": "Segoe UI", "color": solid(MUTED)}],
            "wordWrap": [{"show": True}],
        }},
        "textbox": {"*": {
            "title": [{"show": False}],
            "background": [{"show": False}],
            "border": [{"show": False}],
            "dropShadow": [{"show": False}],
            "padding": [{"top": 0, "bottom": 0, "left": 0, "right": 0}],
        }},
        "slicer": {"*": {
            "title": [{"show": False}],
            "header": [{"show": True, "fontColor": solid(MUTED), "textSize": 9, "fontFamily": "Segoe UI Semibold"}],
            "items": [{"textSize": 10, "fontColor": solid(INK)}],
        }},
        "lineChart": {"*": {
            "lineStyles": [{"strokeWidth": 3, "showMarker": True, "markerSize": 4}],
        }},
        "areaChart": {"*": {
            "lineStyles": [{"strokeWidth": 3, "showMarker": False}],
        }},
        "clusteredColumnChart": {"*": {
            "categoryAxis": [{"innerPadding": 30}],
        }},
        "clusteredBarChart": {"*": {
            "labels": [{"show": True, "fontSize": 9, "color": solid(INK)}],
            "categoryAxis": [{"fontSize": 9, "labelColor": solid(INK), "showAxisTitle": False}],
            "valueAxis": [{"show": False}],
        }},
        "tableEx": {"*": TABLE_STYLE},
        "pivotTable": {"*": {**TABLE_STYLE,
                             "rowHeaders": [{"fontSize": 9, "fontColor": solid(INK), "bold": True}],
                             "rowTotal": [{"bold": True, "fontColor": solid(NAVY), "backColor": solid(TEAL_TINT),
                                           "applyToHeaders": True}],
                             "columnTotal": [{"bold": True, "fontColor": solid(NAVY), "backColor": solid(TEAL_TINT),
                                              "applyToHeaders": True}]}},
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
