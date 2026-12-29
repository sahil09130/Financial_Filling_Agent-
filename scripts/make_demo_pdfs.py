"""Write three SYNTHETIC annual reports for a fictional company into data/demo/.

Every figure is invented. They exist to develop and test the pipeline without the
real filings, and no score measured on them says anything about real reports.
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parents[1] / "data" / "demo"
COMPANY = "Zentara Demo Systems Limited"
STAMP = "SYNTHETIC DEMO DATA - fictional company, invented figures"

# Keyed by the calendar year in which the financial year ends. All money in INR crore.
CONSOLIDATED = {
    2023: dict(revenue=4120, other=96, staff=2266, expenses=988, tax=242, equity=2510, cash=812),
    2024: dict(revenue=4635, other=118, staff=2572, expenses=1090, tax=274, equity=2895, cash=946),
    2025: dict(revenue=5080, other=131, staff=2870, expenses=1176, tax=291, equity=3240, cash=1105),
    2026: dict(revenue=5842, other=149, staff=3214, expenses=1338, tax=362, equity=3792, cash=1388),
}
STANDALONE = {
    2023: dict(revenue=3302, other=110, staff=1815, expenses=776, tax=206),
    2024: dict(revenue=3698, other=127, staff=2040, expenses=861, tax=231),
    2025: dict(revenue=4011, other=145, staff=2258, expenses=915, tax=247),
    2026: dict(revenue=4570, other=160, staff=2517, expenses=1032, tax=297),
}
EMPLOYEES = {2024: 21450, 2025: 23180, 2026: 26040}
DIVIDEND = {2024: 18, 2025: 21, 2026: 26}
DRIVERS = {
    2024: "new cloud migration contracts with banking clients in Europe",
    2025: "steady renewals, partly offset by delayed spending from retail clients",
    2026: "three large data engineering deals and higher demand from manufacturing clients",
}

STYLES = getSampleStyleSheet()


def fy(end: int) -> str:
    return f"FY{end - 1}-{end % 100:02d}"


def profit(figures: dict[str, int]) -> tuple[int, int, int]:
    """Total income, profit before tax and profit for the year."""
    income = figures["revenue"] + figures["other"]
    before_tax = income - figures["staff"] - figures["expenses"]
    return income, before_tax, before_tax - figures["tax"]


def table(rows: list[list[str]]) -> Table:
    result = Table(rows, colWidths=[240, 100, 100])
    result.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ]
        )
    )
    return result


def statement(title: str, data: dict[int, dict[str, int]], end: int) -> list:
    now, before = data[end], data[end - 1]
    rows = [["Particulars (INR crore)", fy(end), fy(end - 1)]]
    for label, key in (("Revenue from operations", "revenue"), ("Other income", "other")):
        rows.append([label, f"{now[key]:,}", f"{before[key]:,}"])
    rows.append(["Total income", f"{profit(now)[0]:,}", f"{profit(before)[0]:,}"])
    for label, key in (("Employee benefit expenses", "staff"), ("Other expenses", "expenses")):
        rows.append([label, f"{now[key]:,}", f"{before[key]:,}"])
    rows.append(["Profit before tax", f"{profit(now)[1]:,}", f"{profit(before)[1]:,}"])
    rows.append(["Tax expense", f"{now['tax']:,}", f"{before['tax']:,}"])
    rows.append(["Profit for the year", f"{profit(now)[2]:,}", f"{profit(before)[2]:,}"])
    return [
        Paragraph(title, STYLES["Heading1"]),
        Paragraph(
            f"For the year ended 31 March {end}. All amounts in INR crore.", STYLES["Normal"]
        ),
        Spacer(1, 12),
        table(rows),
    ]


def story(end: int) -> list:
    text = STYLES["Normal"]
    now, before = CONSOLIDATED[end], CONSOLIDATED[end - 1]
    balance = [["Particulars (INR crore)", f"31 March {end}", f"31 March {end - 1}"]]
    for label, key in (("Total equity", "equity"), ("Cash and cash equivalents", "cash")):
        balance.append([label, f"{now[key]:,}", f"{before[key]:,}"])
    pages = [
        [
            Paragraph(f"{COMPANY}: Annual Report {fy(end)}", STYLES["Title"]),
            Paragraph(f"{STAMP}. This company does not exist.", text),
        ],
        [
            Paragraph("Management discussion and analysis", STYLES["Heading1"]),
            Paragraph(
                f"In {fy(end)}, consolidated revenue from operations was INR "
                f"{now['revenue']:,} crore, against INR {before['revenue']:,} crore in "
                f"{fy(end - 1)}. The change came mainly from {DRIVERS[end]}.",
                text,
            ),
            Spacer(1, 8),
            Paragraph(
                "The company continued to invest in employee training and in its delivery "
                "centres during the year.",
                text,
            ),
        ],
        statement("Consolidated statement of profit and loss", CONSOLIDATED, end),
        [
            Paragraph("Consolidated balance sheet (extract)", STYLES["Heading1"]),
            Paragraph("All amounts in INR crore.", text),
            Spacer(1, 12),
            table(balance),
        ],
        statement("Standalone statement of profit and loss", STANDALONE, end),
        [
            Paragraph("Our people and dividend", STYLES["Heading1"]),
            Paragraph(
                f"The group had {EMPLOYEES[end]:,} employees on 31 March {end}. The board "
                f"recommended a total dividend of INR {DIVIDEND[end]} per equity share for "
                f"{fy(end)}.",
                text,
            ),
        ],
    ]
    return [part for page in pages for part in [*page, PageBreak()]][:-1]


def stamp(canvas: Canvas, doc: SimpleDocTemplate) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica-Bold", 9)
    canvas.setFillColor(colors.red)
    canvas.drawString(72, A4[1] - 40, STAMP)
    canvas.setFillColor(colors.black)
    canvas.drawCentredString(A4[0] / 2, 30, str(doc.page))
    canvas.restoreState()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for end in (2024, 2025, 2026):
        path = OUT / f"zentara_fy{end}.pdf"
        # invariant=1 keeps the bytes identical between runs, so the parse cache holds.
        doc = SimpleDocTemplate(str(path), pagesize=A4, invariant=1, title=STAMP)
        doc.build(story(end), onFirstPage=stamp, onLaterPages=stamp)
        print(path)


if __name__ == "__main__":
    main()
