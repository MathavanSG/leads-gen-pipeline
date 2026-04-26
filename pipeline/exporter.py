import logging

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

logger = logging.getLogger(__name__)

_COLS = ["name", "category", "address", "city", "country", "phone", "email", "raw_website", "source", "lat", "lon"]
_HEADERS = ["Name", "Category", "Address", "City", "Country", "Phone", "Email", "Website", "Source", "Lat", "Lon"]
_HEADER_BG = "2B5CE6"
_ALT_ROW_BG = "EEF2FF"


def export_to_xlsx(leads: list[dict], output_path: str) -> None:
    if not leads:
        logger.warning("No leads to export - XLSX not written")
        return

    df = pd.DataFrame(leads)
    for col in _COLS:
        if col not in df.columns:
            df[col] = None
    df = df[_COLS].fillna("")
    df.columns = _HEADERS

    df.to_excel(output_path, index=False, sheet_name="Leads", engine="openpyxl")

    wb = load_workbook(output_path)
    ws = wb.active

    header_fill = PatternFill(start_color=_HEADER_BG, end_color=_HEADER_BG, fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 22

    ws.freeze_panes = "A2"

    alt_fill = PatternFill(start_color=_ALT_ROW_BG, end_color=_ALT_ROW_BG, fill_type="solid")
    for row_idx in range(2, ws.max_row + 1, 2):
        for col_idx in range(1, ws.max_column + 1):
            ws.cell(row=row_idx, column=col_idx).fill = alt_fill

    for col_idx, col_cells in enumerate(ws.columns, 1):
        width = max((len(str(c.value or "")) for c in col_cells), default=10)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(width + 4, 55)

    wb.save(output_path)
    logger.info("Exported %d leads -> %s", len(leads), output_path)
