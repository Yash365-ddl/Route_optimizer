"""
File parsing logic for uploaded case lists (xlsx / legacy-xls-that's-
actually-HTML / csv), carried over from the original Streamlit
prototype's load_data()/_finalize() functions.

Handles the two real-world quirks we hit building the prototype:
1. SAP/ERP exports often save as .xls but the file is actually an
   HTML table underneath.
2. Those HTML exports use <td> for header cells too (no <th>), so
   pandas can't auto-detect the header row - we scan for it.
3. Blank cells come through as &nbsp; (whitespace), not true empty
   values, which breaks numeric parsing and dropna() if not cleaned.
"""

import io
import re

import numpy as np
import pandas as pd
from django.conf import settings

KEY_COLUMNS = ["APP_LAT", "APP_LONG", "NOTIFICATION_NO", "engineer_name", "engineer"]


def read_uploaded_file(file_obj, filename: str) -> pd.DataFrame:
    """
    Takes a Django UploadedFile (or any file-like object) and the
    original filename, returns a cleaned DataFrame with real column
    names and numeric lat/long.
    """
    name = filename.lower()

    if name.endswith(".csv"):
        df = pd.read_csv(file_obj)
        return _finalize(df)

    raw_bytes = file_obj.read()

    head = raw_bytes[:2000].lower()
    if b"<html" in head or b"<table" in head:
        try:
            html_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            html_text = raw_bytes.decode("latin-1")

        tables = pd.read_html(io.StringIO(html_text), header=0)
        df = tables[0]

        if all(isinstance(c, int) for c in df.columns):
            df.columns = df.iloc[0]
            df = df[1:].reset_index(drop=True)

        return _finalize(df)

    # Real binary Excel.
    try:
        xl = pd.ExcelFile(io.BytesIO(raw_bytes), engine="openpyxl")
    except Exception:
        xl = pd.ExcelFile(io.BytesIO(raw_bytes), engine="xlrd")

    best_df = None
    best_score = -1

    for sheet_name in xl.sheet_names:
        raw = pd.read_excel(xl, sheet_name=sheet_name, header=None, nrows=15)

        header_row = None
        for i in range(len(raw)):
            row_values = [str(v).strip() for v in raw.iloc[i].tolist()]
            matches = sum(1 for k in KEY_COLUMNS if k in row_values)
            if matches >= 2:
                header_row = i
                break

        if header_row is None:
            continue

        candidate = pd.read_excel(xl, sheet_name=sheet_name, header=header_row)
        candidate.columns = [str(c).strip() for c in candidate.columns]
        score = sum(1 for k in KEY_COLUMNS if k in candidate.columns)

        if score > best_score:
            best_score = score
            best_df = candidate

    if best_df is None:
        best_df = pd.read_excel(xl, sheet_name=xl.sheet_names[0])
        best_df.columns = [str(c).strip() for c in best_df.columns]

    return _finalize(best_df)


def _finalize(df: pd.DataFrame) -> pd.DataFrame:
    df = df.replace(r"^\s*$", np.nan, regex=True)
    df.columns = [str(c).strip() for c in df.columns]
    return df.reset_index(drop=True)


def resolve_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    """Return the first matching column name from a list of candidates."""
    for c in candidates:
        if c in df.columns:
            return c
    return None


def dataframe_to_case_rows(df: pd.DataFrame) -> list[dict]:
    """
    Maps a cleaned DataFrame onto the field names used by the Case
    model, using settings.CASE_COLUMN_MAP so column-name drift in
    future exports is a one-line settings change, not a code change.
    """
    col_map = settings.CASE_COLUMN_MAP
    resolved = {field: resolve_column(df, candidates) for field, candidates in col_map.items()}

    urgent_keywords = [k.lower() for k in settings.URGENT_PRIORITY_KEYWORDS]

    rows = []
    for _, row in df.iterrows():
        def get(field, default=""):
            col = resolved.get(field)
            if col is None:
                return default
            val = row.get(col, default)
            if pd.isna(val):
                return default
            return str(val).strip()

        lat_col = resolved.get("lat")
        long_col = resolved.get("long")
        lat = pd.to_numeric(row.get(lat_col), errors="coerce") if lat_col else None
        long_ = pd.to_numeric(row.get(long_col), errors="coerce") if long_col else None
        lat = None if (lat is None or pd.isna(lat)) else float(lat)
        long_ = None if (long_ is None or pd.isna(long_)) else float(long_)

        priority = get("notif_priority_desc").lower()
        is_urgent = any(k in priority for k in urgent_keywords)

        rows.append({
            "ca_no": get("ca_no"),
            "notification_no": get("notification_no"),
            "srv_ord_no": get("srv_ord_no"),
            "installation_no": get("installation_no"),
            "gisid": get("gisid"),
            "pole": get("pole"),
            "notif_type_desc": get("notif_type_desc"),
            "notif_priority_desc": get("notif_priority_desc"),
            "zone_code": get("zone_code"),
            "vendor_name": get("vendor_name"),
            "allocation_date": get("allocation_date"),
            "allocation_time": get("allocation_time"),
            "engineer_username": get("engineer_username"),
            "engineer_name": get("engineer_name"),
            "lat": lat,
            "long": long_,
            "is_urgent": is_urgent,
        })
    return rows
