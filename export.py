"""Excel files for the download buttons."""
from io import BytesIO

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def workbook(sheets: dict[str, pd.DataFrame]) -> bytes:
    """Each table becomes a sheet with a styled, frozen and filterable header."""
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl", datetime_format="yyyy-mm-dd") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "A2"
            if len(table):
                sheet.auto_filter.ref = sheet.dimensions
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="0F1C2C")
                cell.alignment = Alignment(horizontal="left")
            for number, column in enumerate(sheet.iter_cols(min_row=2), 1):
                longest = len(str(sheet.cell(1, number).value)) + 3
                for cell in column:
                    if isinstance(cell.value, str):
                        cell.data_type = "s"  # downloaded text is never a formula
                        longest = max(longest, len(cell.value) + 2)
                    elif isinstance(cell.value, float):
                        cell.number_format = "#,##0.00"
                        longest = max(longest, len(f"{cell.value:,.2f}") + 2)
                    elif cell.is_date:
                        longest = max(longest, 12)
                sheet.column_dimensions[get_column_letter(number)].width = min(longest, 50)
    return buffer.getvalue()


def limits_table(checks: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{"Area": c["area"], "Check": c["short"], "Rule": c["rule"]} for c in checks])
