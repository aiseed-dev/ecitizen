"""人口ページの表を xlsx にする (officework を使う。旧サイトの xls の代わり)。"""
from pathlib import Path

from officework.sheet import Alignment, Book, Border, Font, PatternFill, Side

HEAD = PatternFill("solid", fgColor="DDE7F0")
LINE = Border(bottom=Side(style="thin", color="999999"))


def write_tables(path: Path, title: str, tables: list) -> None:
    """tables: [{"sheet", "caption", "years", "rows": [(見出し, 値の一覧, 小数か)], "note"}]。

    1つの表を1枚のシートにする。1行目が題、3行目が年、その下がデータ。値の無い所は空のまま。
    """
    book = Book()
    for i, t in enumerate(tables):
        ws = book.active if i == 0 else book.create_sheet(t["sheet"])
        ws.title = t["sheet"]
        ws["A1"] = f"{title} {t['caption']}"
        ws["A1"].font = Font(bold=True, size=14)
        ws.append([])
        for c, v in enumerate(["年"] + [f"{y}年" for y in t["years"]], 1):
            cell = ws.cell(3, c, v)
            cell.font, cell.fill, cell.border = Font(bold=True), HEAD, LINE
            cell.alignment = Alignment(horizontal="left" if c == 1 else "right")
        for r, (label, values, decimal) in enumerate(t["rows"], 4):
            ws.cell(r, 1, label)
            for c, v in enumerate(values, 2):
                if v is not None:
                    cell = ws.cell(r, c, v)
                    cell.number_format = "0.0" if decimal else "#,##0"
        ws.cell(len(t["rows"]) + 5, 1, t["note"])
        ws.column_dimensions["A"].width = 22
        for c in range(len(t["years"])):
            ws.column_dimensions[chr(ord("B") + c)].width = 13
        ws.freeze_panes = "B4"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(str(path))
