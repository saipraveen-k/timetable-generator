import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from typing import Any, Optional
import openpyxl
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Faculty,
    FacultyAvailability,
    ImportBatch,
    Room,
    Section,
    SectionSubjectAssignment,
    Subject,
    new_uuid,
)


DEFAULT_MAPPING_PROFILES: dict[str, dict[str, list[str]]] = {
    "FACULTY": {
        "name": ["name", "faculty_name", "instructor", "faculty"],
        "email": ["email", "mail", "email_id"],
        "department": ["department", "dept"],
        "max_weekly_hours": ["max_weekly_hours", "max_hours", "weekly_cap"],
        "max_consecutive_periods": ["max_consecutive_periods", "max_consecutive"],
        "designation": ["designation", "role", "title"],
    },
    "SECTIONS": {
        "name": ["name", "section", "section_name", "class"],
        "category": ["category", "track", "type"],
        "is_six_day": ["is_six_day", "six_day", "6_day"],
        "periods_per_day": ["periods_per_day", "periods"],
        "semester_number": ["semester_number", "semester", "sem"],
        "student_strength": ["student_strength", "strength", "capacity", "students"],
        "group_code": ["group_code", "group", "batch"],
    },
    "SUBJECTS": {
        "code": ["code", "course_code", "subject_code"],
        "name": ["name", "title", "course_title", "subject_name"],
        "lecture_credits": ["l", "lecture", "lecture_credits"],
        "tutorial_credits": ["t", "tutorial", "tutorial_credits"],
        "practical_credits": ["p", "practical", "practical_credits"],
        "total_credits": ["c", "credits", "total_credits"],
        "semester_number": ["semester", "semester_number", "sem"],
        "course_category": ["category", "course_category"],
        "time_preference": ["time_preference", "preference", "session_pref"],
        "requires_lab": ["requires_lab", "is_lab", "lab"],
    },
    "ROOMS": {
        "code": ["code", "room_code", "room_no", "room"],
        "name": ["name", "room_name"],
        "room_type": ["room_type", "type"],
        "capacity": ["capacity", "seats", "strength"],
        "building": ["building", "block"],
    },
    "ASSIGNMENTS": {
        "section_name": ["section", "section_name", "class"],
        "subject_code": ["subject_code", "course_code", "code"],
        "faculty_email": ["faculty_email", "email", "faculty"],
        "weekly_hours": ["weekly_hours", "hours", "periods"],
        "allow_consecutive_double": ["allow_consecutive_double", "consecutive", "double_period"],
    },
}


def _read_xlsx_sheet_matrix(file_bytes: bytes, sheet_name: Optional[str] = None) -> tuple[list[str], str, list[list[Any]]]:
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    sheets = wb.sheetnames
    target_sheet = sheet_name if (sheet_name and sheet_name in sheets) else sheets[0]
    ws = wb[target_sheet]

    # Build dense grid and resolve merged cells cleanly without assuming fixed coordinates
    max_r = ws.max_row or 0
    max_c = ws.max_column or 0
    grid: list[list[Any]] = [[ws.cell(r, c).value for c in range(1, max_c + 1)] for r in range(1, max_r + 1)]

    for m_range in ws.merged_cells.ranges:
        top_val = ws.cell(m_range.min_row, m_range.min_col).value
        for r in range(m_range.min_row - 1, m_range.max_row):
            for c in range(m_range.min_col - 1, m_range.max_col):
                if r < len(grid) and c < len(grid[r]) and grid[r][c] is None:
                    grid[r][c] = top_val

    return sheets, target_sheet, grid


def _read_csv_matrix(file_bytes: bytes) -> tuple[list[str], str, list[list[Any]]]:
    text = file_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    grid = [list(row) for row in reader]
    return ["CSV"], "CSV", grid


def _detect_header_row(grid: list[list[Any]]) -> int:
    """Finds the best candidate header row index based on distinct non-numeric column labels."""
    best_idx = 0
    best_score = -1
    for i, row in enumerate(grid[:25]):
        non_empty = [str(c).strip() for c in row if c is not None and str(c).strip() != ""]
        # Header rows have multiple distinct non-numeric labels (avoids merged banner rows)
        distinct_labels = {x.lower() for x in non_empty if not x.replace(".", "").isdigit()}
        score = len(distinct_labels) * 3 + len(set(non_empty))
        if score > best_score and len(distinct_labels) >= 2:
            best_score = score
            best_idx = i
    return best_idx


def _auto_map_columns(headers: list[str], import_type: str) -> dict[str, str]:
    profile = DEFAULT_MAPPING_PROFILES.get(import_type, {})
    norm_headers = {str(h).strip().lower().replace(" ", "_"): str(h).strip() for h in headers if h}
    mapping: dict[str, str] = {}
    for target_field, aliases in profile.items():
        for alias in aliases:
            if alias in norm_headers:
                mapping[target_field] = norm_headers[alias]
                break
    return mapping


def inspect_spreadsheet(file_bytes: bytes, filename: str, sheet_name: Optional[str] = None, import_type: str = "FACULTY") -> dict[str, Any]:
    is_csv = filename.lower().endswith(".csv")
    sheets, selected_sheet, grid = _read_csv_matrix(file_bytes) if is_csv else _read_xlsx_sheet_matrix(file_bytes, sheet_name)
    header_row_idx = _detect_header_row(grid) if grid else 0
    raw_headers = grid[header_row_idx] if header_row_idx < len(grid) else []
    headers = [str(h).strip() if h is not None and str(h).strip() else f"Column_{idx + 1}" for idx, h in enumerate(raw_headers)]

    sample_rows = []
    for row in grid[header_row_idx + 1 : header_row_idx + 11]:
        if any(c is not None and str(c).strip() != "" for c in row):
            sample_rows.append({headers[i]: (row[i] if i < len(row) else None) for i in range(len(headers))})

    return {
        "filename": filename,
        "sheets": sheets,
        "selected_sheet": selected_sheet,
        "detected_header_row": header_row_idx,
        "headers": headers,
        "suggested_mapping": _auto_map_columns(headers, import_type),
        "total_rows": max(0, len(grid) - header_row_idx - 1),
        "sample_rows": sample_rows,
    }


def _to_bool(val: Any, default: bool = False) -> bool:
    if val is None or str(val).strip() == "":
        return default
    s = str(val).strip().lower()
    return s in ("1", "true", "yes", "y", "6", "six")


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or str(val).strip() == "":
        return default
    try:
        return int(float(str(val).strip()))
    except ValueError:
        return default


def preview_or_commit_import(
    db: Session,
    file_bytes: bytes,
    filename: str,
    import_type: str,
    mapping: dict[str, str],
    sheet_name: Optional[str] = None,
    header_row_index: Optional[int] = None,
    commit: bool = False,
    saved_path: Optional[str] = None,
) -> dict[str, Any]:
    is_csv = filename.lower().endswith(".csv")
    _, selected_sheet, grid = _read_csv_matrix(file_bytes) if is_csv else _read_xlsx_sheet_matrix(file_bytes, sheet_name)
    hdr_idx = header_row_index if header_row_index is not None else _detect_header_row(grid)
    raw_headers = grid[hdr_idx] if hdr_idx < len(grid) else []
    headers = [str(h).strip() if h is not None and str(h).strip() else f"Column_{idx + 1}" for idx, h in enumerate(raw_headers)]
    hdr_pos = {h: idx for idx, h in enumerate(headers)}

    def get_val(row: list[Any], field: str) -> Any:
        col_name = mapping.get(field)
        if not col_name or col_name not in hdr_pos:
            return None
        pos = hdr_pos[col_name]
        return row[pos] if pos < len(row) else None

    normalized_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    created_ids: dict[str, list[str]] = {import_type: []}

    seen_keys: set[str] = set()
    for r_num, row in enumerate(grid[hdr_idx + 1 :], start=hdr_idx + 2):
        if not any(c is not None and str(c).strip() != "" for c in row):
            continue

        if import_type == "FACULTY":
            name = str(get_val(row, "name") or "").strip()
            email = str(get_val(row, "email") or "").strip().lower()
            dept = str(get_val(row, "department") or "AIML").strip()
            if not name or not email:
                errors.append({"row": r_num, "message": "Missing required faculty name or email."})
                continue
            if email in seen_keys or db.query(Faculty).filter_by(email=email).first():
                duplicates.append({"row": r_num, "key": email, "message": f"Duplicate faculty email '{email}'."})
                continue
            seen_keys.add(email)
            item = {
                "name": name,
                "email": email,
                "department": dept,
                "max_weekly_hours": _to_int(get_val(row, "max_weekly_hours"), 24),
                "max_consecutive_periods": _to_int(get_val(row, "max_consecutive_periods"), 3),
                "designation": str(get_val(row, "designation") or "").strip() or None,
            }
            normalized_rows.append(item)
            if commit:
                fid = new_uuid()
                mat = [[True] * 7 for _ in range(6)]
                fac = Faculty(id=fid, availability_matrix=mat, **item)
                db.add(fac)
                for d in range(6):
                    for p in range(7):
                        db.add(FacultyAvailability(faculty_id=fid, day=d, period=p, is_available=True))
                created_ids[import_type].append(fid)

        elif import_type == "SECTIONS":
            name = str(get_val(row, "name") or "").strip()
            if not name:
                errors.append({"row": r_num, "message": "Missing required section name."})
                continue
            if name in seen_keys or db.query(Section).filter_by(name=name).first():
                duplicates.append({"row": r_num, "key": name, "message": f"Duplicate section '{name}'."})
                continue
            seen_keys.add(name)
            six_day = _to_bool(get_val(row, "is_six_day"), False)
            item = {
                "name": name,
                "category": str(get_val(row, "category") or "NORMAL").strip(),
                "is_six_day": six_day,
                "working_days": [0, 1, 2, 3, 4, 5] if six_day else [0, 1, 2, 3, 4],
                "periods_per_day": _to_int(get_val(row, "periods_per_day"), 7),
                "semester_number": _to_int(get_val(row, "semester_number"), 0) or None,
                "student_strength": _to_int(get_val(row, "student_strength"), 60),
                "group_code": str(get_val(row, "group_code") or "").strip() or None,
            }
            normalized_rows.append(item)
            if commit:
                sid = new_uuid()
                db.add(Section(id=sid, **item))
                created_ids[import_type].append(sid)

        elif import_type == "SUBJECTS":
            code = str(get_val(row, "code") or "").strip()
            name = str(get_val(row, "name") or "").strip()
            if not code or not name:
                errors.append({"row": r_num, "message": "Missing required subject code or name."})
                continue
            if code in seen_keys or db.query(Subject).filter_by(code=code).first():
                duplicates.append({"row": r_num, "key": code, "message": f"Duplicate subject code '{code}'."})
                continue
            seen_keys.add(code)
            l_val = _to_int(get_val(row, "lecture_credits"), 3)
            t_val = _to_int(get_val(row, "tutorial_credits"), 0)
            p_val = _to_int(get_val(row, "practical_credits"), 0)
            c_val = _to_int(get_val(row, "total_credits"), l_val + t_val + p_val)
            req_lab = _to_bool(get_val(row, "requires_lab"), p_val > 0)
            item = {
                "code": code,
                "name": name,
                "lecture_credits": l_val,
                "tutorial_credits": t_val,
                "practical_credits": p_val,
                "total_credits": c_val,
                "semester_number": _to_int(get_val(row, "semester_number"), 0) or None,
                "course_category": str(get_val(row, "course_category") or "").strip() or None,
                "time_preference": str(get_val(row, "time_preference") or "NONE").strip().upper(),
                "requires_lab": req_lab,
                "requires_supporting_faculty": req_lab,
            }
            normalized_rows.append(item)
            if commit:
                sub_id = new_uuid()
                db.add(Subject(id=sub_id, **item))
                created_ids[import_type].append(sub_id)

        elif import_type == "ROOMS":
            code = str(get_val(row, "code") or "").strip()
            name = str(get_val(row, "name") or code).strip()
            if not code:
                errors.append({"row": r_num, "message": "Missing required room code."})
                continue
            if code in seen_keys or db.query(Room).filter_by(code=code).first():
                duplicates.append({"row": r_num, "key": code, "message": f"Duplicate room code '{code}'."})
                continue
            seen_keys.add(code)
            rtype = str(get_val(row, "room_type") or "CLASSROOM").strip().upper()
            if rtype not in ("CLASSROOM", "LABORATORY", "SEMINAR"):
                rtype = "LABORATORY" if "LAB" in rtype else "CLASSROOM"
            item = {
                "code": code,
                "name": name,
                "room_type": rtype,
                "capacity": _to_int(get_val(row, "capacity"), 70),
                "building": str(get_val(row, "building") or "").strip() or None,
            }
            normalized_rows.append(item)
            if commit:
                rid = new_uuid()
                db.add(Room(id=rid, **item))
                created_ids[import_type].append(rid)

        elif import_type == "ASSIGNMENTS":
            sec_name = str(get_val(row, "section_name") or "").strip()
            sub_code = str(get_val(row, "subject_code") or "").strip()
            fac_key = str(get_val(row, "faculty_email") or "").strip()
            sec = db.query(Section).filter_by(name=sec_name).first()
            sub = db.query(Subject).filter_by(code=sub_code).first()
            fac = db.query(Faculty).filter((Faculty.email == fac_key.lower()) | (Faculty.name == fac_key)).first()
            if not sec or not sub or not fac:
                errors.append({"row": r_num, "message": f"Could not resolve section='{sec_name}', subject='{sub_code}', faculty='{fac_key}'."})
                continue
            key = f"{sec.id}:{sub.id}"
            if key in seen_keys or db.query(SectionSubjectAssignment).filter_by(section_id=sec.id, subject_id=sub.id).first():
                duplicates.append({"row": r_num, "key": f"{sec_name}/{sub_code}", "message": f"Duplicate assignment {sec_name}/{sub_code}."})
                continue
            seen_keys.add(key)
            item = {
                "section_id": sec.id,
                "subject_id": sub.id,
                "faculty_id": fac.id,
                "section_name": sec.name,
                "subject_code": sub.code,
                "faculty_name": fac.name,
                "weekly_hours": _to_int(get_val(row, "weekly_hours"), 4),
                "allow_consecutive_double": _to_bool(get_val(row, "allow_consecutive_double"), False),
            }
            normalized_rows.append(item)
            if commit:
                aid = new_uuid()
                db.add(
                    SectionSubjectAssignment(
                        id=aid,
                        section_id=sec.id,
                        subject_id=sub.id,
                        faculty_id=fac.id,
                        weekly_hours=item["weekly_hours"],
                        allow_consecutive_double=item["allow_consecutive_double"],
                    )
                )
                created_ids[import_type].append(aid)

    summary = {
        "selected_sheet": selected_sheet,
        "valid_count": len(normalized_rows),
        "error_count": len(errors),
        "duplicate_count": len(duplicates),
    }

    batch_id = None
    if commit:
        batch = ImportBatch(
            id=new_uuid(),
            import_type=import_type,
            filename=filename,
            source_path=saved_path,
            status="COMPLETED",
            mapping_profile_json=mapping,
            summary_json=summary,
            created_records_json=created_ids,
        )
        db.add(batch)
        db.commit()
        batch_id = batch.id

    return {
        "batch_id": batch_id,
        "committed": commit,
        "summary": summary,
        "preview_rows": normalized_rows[:100],
        "errors": errors,
        "duplicates": duplicates,
    }


def rollback_import_batch(db: Session, batch_id: str) -> dict[str, Any]:
    batch = db.query(ImportBatch).filter_by(id=batch_id).first()
    if not batch:
        raise ValueError("Import batch not found.")
    if batch.status == "ROLLED_BACK":
        raise ValueError("Import batch has already been rolled back.")

    created = batch.created_records_json or {}
    deleted = 0
    model_map = {
        "FACULTY": Faculty,
        "SECTIONS": Section,
        "SUBJECTS": Subject,
        "ROOMS": Room,
        "ASSIGNMENTS": SectionSubjectAssignment,
    }
    for kind, id_list in created.items():
        cls = model_map.get(kind)
        if cls and id_list:
            deleted += db.query(cls).filter(cls.id.in_(id_list)).delete(synchronize_session=False)

    batch.status = "ROLLED_BACK"
    batch.rolled_back_at = datetime.now(timezone.utc)
    db.commit()
    return {"batch_id": batch_id, "deleted_count": deleted, "status": batch.status}
