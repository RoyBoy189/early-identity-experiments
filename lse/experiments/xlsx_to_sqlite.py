"""
Import observation records from an .xlsx workbook into SQLite.

No external dependencies are required; this reads sheet XML directly.
"""

import argparse
import os
import re
import sqlite3
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta


def xml_to_text(xml_text):
    text = re.sub(r"<[^>]+>", "", xml_text or "")
    return (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .strip()
    )


def excel_serial_to_date(value):
    try:
        serial = float(value)
    except Exception:
        return str(value or "").strip()
    base = datetime(1899, 12, 30)
    try:
        dt = base + timedelta(days=serial)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return str(value or "").strip()


def date_text_to_iso(value):
    raw = (value or "").strip()
    if not raw:
        return ""
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%m-%d-%y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return raw


def load_rows_from_xlsx(path):
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        if "xl/worksheets/sheet1.xml" not in names:
            return []

        shared = []
        if "xl/sharedStrings.xml" in names:
            shared_xml = zf.read("xl/sharedStrings.xml").decode("utf-8", errors="replace")
            shared = [
                xml_to_text(x)
                for x in re.findall(r"<si[^>]*>(.*?)</si>", shared_xml, flags=re.S)
            ]

        sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8", errors="replace")
        row_cells = []
        for m in re.finditer(r"<c([^>]*)>(.*?)</c>", sheet_xml, flags=re.S):
            attrs, body = m.group(1), m.group(2)
            rc = re.search(r'r="([A-Z]+)(\d+)"', attrs)
            if not rc:
                continue
            col, row = rc.group(1), int(rc.group(2))
            t_match = re.search(r't="([^"]+)"', attrs)
            ctype = t_match.group(1) if t_match else ""

            value = ""
            v_match = re.search(r"<v>(.*?)</v>", body, flags=re.S)
            if v_match:
                value = xml_to_text(v_match.group(1)).strip()
                if ctype == "s":
                    try:
                        idx = int(value)
                        value = shared[idx] if 0 <= idx < len(shared) else value
                    except Exception:
                        pass
            else:
                is_match = re.search(r"<is>(.*?)</is>", body, flags=re.S)
                if is_match:
                    value = xml_to_text(is_match.group(1)).strip()

            row_cells.append((row, col, value))

    by_row = defaultdict(dict)
    for row, col, value in row_cells:
        by_row[row][col] = value
    return [(r, d) for r, d in sorted(by_row.items()) if any((v or "").strip() for v in d.values())]


def find_header_row(rows):
    expected = {
        "date": "date",
        "time": "time",
        "class or video": "class_or_video",
        "campus": "campus",
        "district": "district",
        "grade level": "grade_level",
        "content teacher": "content_teacher",
        "best practices": "best_practices",
        "written reflection": "written_reflection",
    }
    optional = {
        "name": "name",
        "observer": "name",
        "observer name": "name",
        "candidate": "name",
        "candidate name": "name",
    }

    for r, d in rows:
        normalized = {c: (v or "").strip().lower() for c, v in d.items()}
        hits = 0
        header_map = {}
        for col, text in normalized.items():
            key = expected.get(text)
            if key:
                hits += 1
                header_map[key] = col
            elif text in optional:
                header_map[optional[text]] = col
        if hits >= 5:
            return r, header_map
    return None, {}


def infer_date_col(rows, header_row_num, header_map):
    if "date" in header_map:
        return header_map["date"]
    # Heuristic: prefer column B if it contains Excel serial-like numbers after header.
    sample = []
    for r, d in rows:
        if r <= header_row_num:
            continue
        val = (d.get("B", "") or "").strip()
        if val:
            sample.append(val)
        if len(sample) >= 8:
            break
    if not sample:
        return ""
    numeric_hits = 0
    for v in sample:
        try:
            fv = float(v)
            if 30000 <= fv <= 70000:
                numeric_hits += 1
        except Exception:
            continue
    return "B" if numeric_hits >= max(2, len(sample) // 2) else ""


def parse_records(rows):
    header_row_num, header_map = find_header_row(rows)
    if header_row_num is None:
        return []

    date_col = infer_date_col(rows, header_row_num, header_map)
    obs_col = "A"
    current = None
    records = []

    for r, d in rows:
        if r <= header_row_num:
            continue

        name_val = (d.get(header_map.get("name", ""), "") or "").strip()
        date_raw = (d.get(date_col, "") or "").strip() if date_col else ""
        time_val = (d.get(header_map.get("time", ""), "") or "").strip()
        class_val = (d.get(header_map.get("class_or_video", ""), "") or "").strip()
        campus_val = (d.get(header_map.get("campus", ""), "") or "").strip()
        district_val = (d.get(header_map.get("district", ""), "") or "").strip()
        grade_val = (d.get(header_map.get("grade_level", ""), "") or "").strip()
        teacher_val = (d.get(header_map.get("content_teacher", ""), "") or "").strip()
        best_val = (d.get(header_map.get("best_practices", ""), "") or "").strip()
        reflection_val = (d.get(header_map.get("written_reflection", ""), "") or "").strip()
        obs_val = (d.get(obs_col, "") or "").strip()

        row_has_anchor = bool(time_val or class_val or campus_val or district_val or teacher_val)
        if row_has_anchor:
            current = {
                "source_row": r,
                "observation_no": obs_val,
                "name": name_val,
                "date_raw": date_raw,
                "date_iso": excel_serial_to_date(date_raw) if date_raw else "",
                "time_range": time_val,
                "class_or_video": class_val,
                "campus": campus_val,
                "district": district_val,
                "grade_level": grade_val,
                "content_teacher": teacher_val,
                "best_practices": best_val,
                "written_reflection": reflection_val,
            }
            records.append(current)
            continue

        # Continuation row: append text fragments where present.
        if current is None:
            continue
        if teacher_val:
            anchor_teacher = (current.get("content_teacher") or "").strip().lower()
            has_title = bool(re.search(r"\b(mr|mrs|ms|dr)\.?\b", teacher_val, flags=re.I))
            looks_name = bool(re.search(r"[A-Za-z]", teacher_val)) and (" " in teacher_val or has_title)
            if looks_name and anchor_teacher in {"", "math", "science", "ela", "english", "social studies"}:
                current["content_teacher"] = teacher_val
        if best_val:
            current["best_practices"] = (
                (current.get("best_practices", "") + " " + best_val).strip()
            )
        if reflection_val:
            current["written_reflection"] = (
                (current.get("written_reflection", "") + " " + reflection_val).strip()
            )

    # Cleanup
    cleaned = []
    for rec in records:
        for k, v in list(rec.items()):
            rec[k] = re.sub(r"\s+", " ", str(v or "")).strip()
        if not any(
            rec.get(k, "")
            for k in (
                "time_range",
                "class_or_video",
                "campus",
                "district",
                "content_teacher",
                "best_practices",
            )
        ):
            continue
        cleaned.append(rec)
    return cleaned


def parse_records_from_tab_text(path):
    records = []
    current = None

    def split_row(line):
        if "\t" in line:
            return [c.strip() for c in line.split("\t")]
        # Fallback for pasted sheets that lost tabs.
        return [c.strip() for c in re.split(r"\s{2,}", line.strip())]

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = [ln.rstrip("\n\r") for ln in f if ln.strip()]
    if len(lines) < 2:
        return records

    for ln in lines[1:]:
        cols = split_row(ln)
        if len(cols) < 2:
            continue
        obs = cols[0].strip()
        # Anchor rows begin with numeric observation id.
        if re.fullmatch(r"\d+(?:\.\d+)?", obs):
            date_raw = cols[1] if len(cols) > 1 else ""
            current = {
                "source_row": len(records) + 2,
                "observation_no": obs,
                "name": "",
                "date_raw": date_raw,
                "date_iso": date_text_to_iso(date_raw),
                "time_range": cols[2] if len(cols) > 2 else "",
                "class_or_video": cols[3] if len(cols) > 3 else "",
                "campus": cols[4] if len(cols) > 4 else "",
                "district": cols[5] if len(cols) > 5 else "",
                "grade_level": cols[6] if len(cols) > 6 else "",
                "content_teacher": cols[7] if len(cols) > 7 else "",
                "best_practices": cols[8] if len(cols) > 8 else "",
                "written_reflection": "",
            }
            records.append(current)
            continue

        # Continuation rows often carry teacher name + practice label.
        if current is None:
            continue
        teacher_val = cols[7] if len(cols) > 7 else ""
        best_val = cols[8] if len(cols) > 8 else ""
        if teacher_val:
            current["content_teacher"] = teacher_val
        if best_val:
            current["best_practices"] = (
                (current.get("best_practices", "") + " " + best_val).strip()
            )

    # Cleanup
    cleaned = []
    for rec in records:
        for k, v in list(rec.items()):
            rec[k] = re.sub(r"\s+", " ", str(v or "")).strip()
        if not any(
            rec.get(k, "")
            for k in ("date_raw", "time_range", "class_or_video", "campus", "content_teacher")
        ):
            continue
        cleaned.append(rec)
    return cleaned


def ensure_schema(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_file TEXT NOT NULL,
            source_row INTEGER,
            observation_no TEXT,
            name TEXT,
            date_raw TEXT,
            date_iso TEXT,
            time_range TEXT,
            class_or_video TEXT,
            campus TEXT,
            district TEXT,
            grade_level TEXT,
            content_teacher TEXT,
            best_practices TEXT,
            written_reflection TEXT,
            inserted_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_obs_source ON observations(source_file);
        CREATE INDEX IF NOT EXISTS idx_obs_date ON observations(date_iso);
        """
    )


def import_records_to_db(source_path, db_path):
    source_file = os.path.abspath(source_path)
    ext = os.path.splitext(source_file)[1].lower()
    if ext == ".xlsx":
        rows = load_rows_from_xlsx(source_file)
        records = parse_records(rows)
    else:
        records = parse_records_from_tab_text(source_file)

    conn = sqlite3.connect(db_path)
    try:
        ensure_schema(conn)
        conn.execute("DELETE FROM observations WHERE source_file = ?", (source_file,))
        conn.executemany(
            """
            INSERT INTO observations (
                source_file, source_row, observation_no, name, date_raw, date_iso, time_range,
                class_or_video, campus, district, grade_level, content_teacher, best_practices, written_reflection
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    source_file,
                    r["source_row"],
                    r["observation_no"],
                    r["name"],
                    r["date_raw"],
                    r["date_iso"],
                    r["time_range"],
                    r["class_or_video"],
                    r["campus"],
                    r["district"],
                    r["grade_level"],
                    r["content_teacher"],
                    r["best_practices"],
                    r["written_reflection"],
                )
                for r in records
            ],
        )
        conn.commit()
    finally:
        conn.close()

    return records


def main():
    parser = argparse.ArgumentParser(description="Import observation sheet (.xlsx or tab-delimited .txt) into SQLite.")
    parser.add_argument(
        "--source",
        required=True,
        help="Path to source file (.xlsx or tab-delimited .txt)",
    )
    parser.add_argument(
        "--db",
        default=r"E:\LSE\experiments\observations.db",
        help="Output SQLite DB path (default: E:\\LSE\\experiments\\observations.db)",
    )
    args = parser.parse_args()

    recs = import_records_to_db(args.source, args.db)
    print(f"Imported {len(recs)} records into: {os.path.abspath(args.db)}")
    for i, rec in enumerate(recs[:5], start=1):
        print(
            f"{i}. obs={rec.get('observation_no') or '-'} "
            f"date={rec.get('date_iso') or rec.get('date_raw') or '-'} "
            f"time={rec.get('time_range') or '-'} "
            f"class={rec.get('class_or_video') or '-'} "
            f"teacher={rec.get('content_teacher') or '-'} "
            f"best={rec.get('best_practices') or '-'}"
        )


if __name__ == "__main__":
    main()

