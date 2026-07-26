#!/usr/bin/env python3
"""
report_generator.py
====================
Reads sales data from a CSV file, analyzes it with pandas, and produces a
formatted, multi-page PDF report (charts + tables + KPIs) using ReportLab.

Usage:
    python3 report_generator.py [input_csv] [output_pdf]

    Defaults:
        input_csv  = sales_data.csv
        output_pdf = sales_report.pdf

Expected CSV columns:
    Date, Product, Category, Region, Salesperson, Quantity, Unit_Price, Revenue
"""

import sys
import os
from datetime import datetime

import pandas as pd
import matplotlib
matplotlib.use("Agg")  # no display needed, just render to file
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image, PageBreak, HRFlowable, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

# ----------------------------------------------------------------------------
# CONFIG
# ----------------------------------------------------------------------------
DATE_COL = "Date"
PRODUCT_COL = "Product"
CATEGORY_COL = "Category"
REGION_COL = "Region"
PERSON_COL = "Salesperson"
QTY_COL = "Quantity"
REVENUE_COL = "Revenue"

CHART_DIR = "charts"
ACCENT = colors.HexColor("#2C5F8A")   # primary brand color used throughout
ACCENT_LIGHT = colors.HexColor("#E8F0F7")
GREY = colors.HexColor("#666666")

# ----------------------------------------------------------------------------
# DATA LOADING + ANALYSIS
# ----------------------------------------------------------------------------

def load_data(path: str) -> pd.DataFrame:
    """Read the CSV and do basic cleaning/typing."""
    df = pd.read_csv(path)
    df[DATE_COL] = pd.to_datetime(df[DATE_COL])
    for col in (QTY_COL, REVENUE_COL):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=[REVENUE_COL])
    return df


def analyze(df: pd.DataFrame) -> dict:
    """Compute every figure the report needs and return it as one dict."""
    results = {}

    # --- top-line KPIs ---
    results["total_revenue"] = df[REVENUE_COL].sum()
    results["total_orders"] = len(df)
    results["total_units"] = df[QTY_COL].sum()
    results["avg_order_value"] = df[REVENUE_COL].mean()
    results["date_min"] = df[DATE_COL].min()
    results["date_max"] = df[DATE_COL].max()

    # --- revenue by category ---
    by_cat = (df.groupby(CATEGORY_COL)[REVENUE_COL]
                .sum().sort_values(ascending=False))
    results["by_category"] = by_cat

    # --- revenue by region ---
    by_region = (df.groupby(REGION_COL)[REVENUE_COL]
                   .sum().sort_values(ascending=False))
    results["by_region"] = by_region

    # --- monthly revenue trend ---
    monthly = (df.set_index(DATE_COL)
                 .resample("ME")[REVENUE_COL]
                 .sum())
    results["monthly"] = monthly

    # --- top products ---
    top_products = (df.groupby(PRODUCT_COL)
                       .agg(Revenue=(REVENUE_COL, "sum"),
                            Units=(QTY_COL, "sum"),
                            Orders=(REVENUE_COL, "count"))
                       .sort_values("Revenue", ascending=False)
                       .head(10))
    results["top_products"] = top_products

    # --- salesperson leaderboard ---
    leaderboard = (df.groupby(PERSON_COL)[REVENUE_COL]
                     .sum().sort_values(ascending=False))
    results["leaderboard"] = leaderboard

    # --- best / worst month for the highlights box ---
    results["best_month"] = monthly.idxmax()
    results["best_month_value"] = monthly.max()

    return results


# ----------------------------------------------------------------------------
# CHART GENERATION (matplotlib -> PNG files, later embedded in the PDF)
# ----------------------------------------------------------------------------

def style_axes(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CCCCCC")
    ax.spines["bottom"].set_color("#CCCCCC")
    ax.tick_params(colors="#444444", labelsize=9)


def make_charts(results: dict, outdir: str) -> dict:
    os.makedirs(outdir, exist_ok=True)
    paths = {}
    plt.rcParams["font.family"] = "DejaVu Sans"

    # 1. Monthly revenue trend (line chart)
    fig, ax = plt.subplots(figsize=(6.8, 2.8), dpi=200)
    monthly = results["monthly"]
    ax.plot(monthly.index, monthly.values, color=str(ACCENT.hexval())[2:] if False else "#2C5F8A",
            marker="o", linewidth=2, markersize=4)
    ax.fill_between(monthly.index, monthly.values, color="#2C5F8A", alpha=0.08)
    ax.set_title("Monthly Revenue Trend", fontsize=11, fontweight="bold", color="#222222", loc="left")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:,.0f}"))
    fig.autofmt_xdate(rotation=30)
    style_axes(ax)
    fig.tight_layout()
    p = os.path.join(outdir, "monthly_trend.png")
    fig.savefig(p, transparent=True)
    plt.close(fig)
    paths["monthly_trend"] = p

    # 2. Revenue by category (horizontal bar chart)
    fig, ax = plt.subplots(figsize=(6.8, 2.8), dpi=200)
    by_cat = results["by_category"].sort_values()
    bars = ax.barh(by_cat.index, by_cat.values, color="#2C5F8A", height=0.55)
    ax.set_title("Revenue by Category", fontsize=11, fontweight="bold", color="#222222", loc="left")
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:,.0f}"))
    for b in bars:
        w = b.get_width()
        ax.text(w * 1.01, b.get_y() + b.get_height() / 2, f"${w:,.0f}",
                va="center", fontsize=8.5, color="#333333")
    style_axes(ax)
    fig.tight_layout()
    p = os.path.join(outdir, "by_category.png")
    fig.savefig(p, transparent=True)
    plt.close(fig)
    paths["by_category"] = p

    # 3. Revenue by region (donut chart)
    fig, ax = plt.subplots(figsize=(3.3, 3.0), dpi=200)
    by_region = results["by_region"]
    palette = ["#2C5F8A", "#4F8FBF", "#7FB2D9", "#A9CCE3", "#D2E3F0", "#E8F0F7"]
    wedges, _ = ax.pie(by_region.values, colors=palette[:len(by_region)],
                        startangle=90, wedgeprops=dict(width=0.42, edgecolor="white"))
    ax.set_title("Revenue by Region", fontsize=11, fontweight="bold", color="#222222")
    ax.legend(wedges, [f"{i} ({v/by_region.sum():.0%})" for i, v in by_region.items()],
              loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize=8.5, frameon=False)
    fig.tight_layout()
    p = os.path.join(outdir, "by_region.png")
    fig.savefig(p, transparent=True, bbox_inches="tight")
    plt.close(fig)
    paths["by_region"] = p

    return paths


# ----------------------------------------------------------------------------
# PDF BUILDING (ReportLab Platypus)
# ----------------------------------------------------------------------------

def build_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportTitle", fontSize=24, leading=28, fontName="Helvetica-Bold",
        textColor=colors.HexColor("#1A1A1A"), spaceAfter=4))
    styles.add(ParagraphStyle(
        name="ReportSubtitle", fontSize=11, leading=14, fontName="Helvetica",
        textColor=GREY, spaceAfter=18))
    styles.add(ParagraphStyle(
        name="SectionHeading", fontSize=14, leading=18, fontName="Helvetica-Bold",
        textColor=ACCENT, spaceBefore=18, spaceAfter=8))
    styles.add(ParagraphStyle(
        name="BodyText2", fontSize=9.5, leading=14, fontName="Helvetica",
        textColor=colors.HexColor("#333333")))
    styles.add(ParagraphStyle(
        name="KPILabel", fontSize=8.5, fontName="Helvetica", textColor=GREY,
        alignment=TA_CENTER))
    styles.add(ParagraphStyle(
        name="KPIValue", fontSize=16, fontName="Helvetica-Bold",
        textColor=colors.HexColor("#1A1A1A"), alignment=TA_CENTER, spaceBefore=2))
    return styles


def kpi_box(value: str, label: str, styles) -> Table:
    t = Table([[Paragraph(value, styles["KPIValue"])],
               [Paragraph(label, styles["KPILabel"])]], colWidths=[1.55 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), ACCENT_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCDCEA")),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
        ("TOPPADDING", (0, 1), (-1, 1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
    ]))
    return t


def df_to_table(df: pd.DataFrame, col_widths, header_bg=ACCENT, money_cols=None,
                 percent_cols=None) -> Table:
    """Turn a small pandas DataFrame into a styled ReportLab Table."""
    money_cols = money_cols or []
    data = [list(df.columns)]
    for _, row in df.iterrows():
        formatted = []
        for col in df.columns:
            val = row[col]
            if col in money_cols:
                formatted.append(f"${val:,.2f}")
            elif col in (percent_cols or []):
                formatted.append(f"{val:.1%}")
            elif isinstance(val, float):
                formatted.append(f"{val:,.0f}")
            else:
                formatted.append(str(val))
        data.append(formatted)

    t = Table(data, colWidths=col_widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F8FB")]),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, header_bg),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#E0E0E0")),
    ]
    t.setStyle(TableStyle(style))
    return t


def add_page_decorations(canvas, doc):
    """Header rule + footer with page number, drawn on every page."""
    canvas.saveState()
    width, height = letter

    # footer
    canvas.setStrokeColor(colors.HexColor("#DDDDDD"))
    canvas.setLineWidth(0.5)
    canvas.line(0.75 * inch, 0.65 * inch, width - 0.75 * inch, 0.65 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GREY)
    canvas.drawString(0.75 * inch, 0.5 * inch, "Sales Performance Report")
    canvas.drawRightString(width - 0.75 * inch, 0.5 * inch, f"Page {doc.page}")

    canvas.restoreState()


def build_pdf(results: dict, chart_paths: dict, output_path: str):
    styles = build_styles()
    doc = SimpleDocTemplate(
        output_path, pagesize=letter,
        topMargin=0.75 * inch, bottomMargin=0.9 * inch,
        leftMargin=0.75 * inch, rightMargin=0.75 * inch,
    )
    story = []

    # ---- Header / title ----
    generated = datetime.now().strftime("%B %d, %Y")
    period = f"{results['date_min'].strftime('%b %d, %Y')} – {results['date_max'].strftime('%b %d, %Y')}"
    story.append(Paragraph("Sales Performance Report", styles["ReportTitle"]))
    story.append(Paragraph(f"Period covered: {period} &nbsp;|&nbsp; Generated {generated}",
                            styles["ReportSubtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.2, color=ACCENT, spaceAfter=16))

    # ---- KPI row ----
    story.append(Paragraph("Executive Summary", styles["SectionHeading"]))
    kpis = [
        (f"${results['total_revenue']:,.0f}", "Total Revenue"),
        (f"{results['total_orders']:,}", "Total Orders"),
        (f"{int(results['total_units']):,}", "Units Sold"),
        (f"${results['avg_order_value']:,.2f}", "Avg Order Value"),
    ]
    kpi_row = Table([[kpi_box(v, l, styles) for v, l in kpis]],
                     colWidths=[1.7 * inch] * 4)
    kpi_row.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(kpi_row)

    best_month_str = results["best_month"].strftime("%B %Y")
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        f"The strongest month was <b>{best_month_str}</b>, generating "
        f"<b>${results['best_month_value']:,.0f}</b> in revenue. Below, revenue trends, "
        f"category mix, and regional performance are broken down in detail, followed by "
        f"the top-performing products and salespeople for the period.",
        styles["BodyText2"]))

    # ---- Trend chart ----
    story.append(KeepTogether([
        Paragraph("Revenue Trend", styles["SectionHeading"]),
        Image(chart_paths["monthly_trend"], width=6.3 * inch, height=2.6 * inch),
    ]))

    # ---- Category + region charts side by side ----
    side_by_side = Table(
        [[Image(chart_paths["by_category"], width=3.6 * inch, height=2.4 * inch),
          Image(chart_paths["by_region"], width=2.7 * inch, height=2.4 * inch)]],
        colWidths=[3.7 * inch, 2.7 * inch],
    )
    side_by_side.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(KeepTogether([
        Paragraph("Category &amp; Regional Breakdown", styles["SectionHeading"]),
        side_by_side,
    ]))

    story.append(PageBreak())

    # ---- Top products table ----
    top_products = results["top_products"].reset_index()
    story.append(KeepTogether([
        Paragraph("Top 10 Products by Revenue", styles["SectionHeading"]),
        df_to_table(top_products,
                     col_widths=[2.6 * inch, 1.4 * inch, 1.1 * inch, 1.1 * inch],
                     money_cols=["Revenue"]),
    ]))

    story.append(Spacer(1, 18))

    # ---- Salesperson leaderboard ----
    leaderboard_df = results["leaderboard"].reset_index()
    leaderboard_df.columns = ["Salesperson", "Revenue"]
    leaderboard_df["Share"] = leaderboard_df["Revenue"] / leaderboard_df["Revenue"].sum()
    story.append(KeepTogether([
        Paragraph("Salesperson Leaderboard", styles["SectionHeading"]),
        df_to_table(leaderboard_df, col_widths=[2.8 * inch, 1.8 * inch, 1.6 * inch],
                     money_cols=["Revenue"], percent_cols=["Share"]),
    ]))

    story.append(Spacer(1, 18))

    # ---- Category table ----
    cat_df = results["by_category"].reset_index()
    cat_df.columns = ["Category", "Revenue"]
    cat_df["Share"] = cat_df["Revenue"] / cat_df["Revenue"].sum()
    story.append(KeepTogether([
        Paragraph("Revenue by Category", styles["SectionHeading"]),
        df_to_table(cat_df, col_widths=[2.8 * inch, 1.8 * inch, 1.6 * inch],
                     money_cols=["Revenue"], percent_cols=["Share"]),
    ]))

    doc.build(story, onFirstPage=add_page_decorations, onLaterPages=add_page_decorations)


# ----------------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------------

def main():
    input_csv = sys.argv[1] if len(sys.argv) > 1 else "sales_data.csv"
    output_pdf = sys.argv[2] if len(sys.argv) > 2 else "sales_report.pdf"

    print(f"Reading data from {input_csv} ...")
    df = load_data(input_csv)
    print(f"  -> {len(df):,} rows loaded")

    print("Analyzing data ...")
    results = analyze(df)

    print("Building charts ...")
    chart_paths = make_charts(results, CHART_DIR)

    print(f"Writing PDF report to {output_pdf} ...")
    build_pdf(results, chart_paths, output_pdf)

    print("Done.")


if __name__ == "__main__":
    main()
