import re
from pathlib import Path
from typing import Any, Optional
import pdfplumber
from sqlalchemy.orm import Session

from backend.app.db.models import (
    AcademicRegulation,
    CurriculumCourse,
    ImportBatch,
    new_uuid,
)


ROMAN_TO_SEM = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
}


def _to_int_or_zero(val: Any) -> int:
    if val is None:
        return 0
    s = str(val).strip()
    if not s or s == "-":
        return 0
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else 0


def _to_int_or_none(val: Any) -> Optional[int]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s == "-":
        return None
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else None


def extract_aus24_curriculum(
    pdf_path: str | Path,
    max_syllabus_pages: int = 200,
) -> dict[str, Any]:
    """
    Extracts structured curriculum records from AUS24 curriculum.PDF:
    - Suggestive semester-wise course tables (Semester I-VIII, code, title, category, level, L, T, P, C, total hours)
    - Category / minor stream / prerequisite metadata
    - Syllabus details (outcomes, units, textbooks) where matched by course code
    Returns extracted course records with source_page and extraction_confidence.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"Curriculum PDF not found at {path}")

    extracted: dict[tuple[str, Optional[int]], dict[str, Any]] = {}
    prereq_map: dict[str, tuple[str, Optional[str]]] = {}  # code -> (prerequisites, minor_stream)
    syllabus_map: dict[str, dict[str, Any]] = {}

    with pdfplumber.open(str(path)) as pdf:
        total_pages = len(pdf.pages)

        # 1. Scan first 35 pages for summary & semester-wise tables
        for idx in range(min(35, total_pages)):
            page = pdf.pages[idx]
            page_no = idx + 1
            text = page.extract_text() or ""

            # Detect semester headers in order on the page
            sem_matches = re.findall(r"\b(VIII|VII|VI|V|IV|III|II|I)\s+SEMESTER\b", text)
            tables = page.extract_tables() or []

            # Check if this page contains Suggestive Semester-wise Curriculum tables
            if sem_matches and any(t and any("Course" in str(c) for c in (t[0] or [])) for t in tables):
                for t_idx, tbl in enumerate(tables):
                    sem_num = ROMAN_TO_SEM.get(sem_matches[t_idx]) if t_idx < len(sem_matches) else None
                    for row in tbl:
                        if not row or len(row) < 9:
                            continue
                        code = str(row[0] or "").strip()
                        title = str(row[1] or "").replace("\n", " ").strip()
                        if not title or code.lower().startswith("course") or code.lower() == "total":
                            continue
                        # Allow placeholder '-' elective slots or actual course codes like 241AI005
                        if code == "-":
                            norm_code = f"ELEC-S{sem_num}-{re.sub(r'[^A-Za-z0-9]+', '', title)[:12].upper()}"
                        elif not re.match(r"^[0-9A-Za-z]{5,12}$", code):
                            continue
                        else:
                            norm_code = code

                        cat = str(row[2] or "").replace("\n", " ").strip() or None
                        lvl = str(row[3] or "").replace("\n", " ").strip() or None
                        l_val = _to_int_or_zero(row[4])
                        t_val = _to_int_or_zero(row[5])
                        p_val = _to_int_or_zero(row[6])
                        c_val = _to_int_or_zero(row[7])
                        tot_hrs = _to_int_or_none(row[8])

                        extracted[(norm_code, sem_num)] = {
                            "program_code": "B.Tech-AIML",
                            "semester_number": sem_num,
                            "course_code": norm_code,
                            "course_title": title,
                            "category": cat,
                            "level": lvl,
                            "l": l_val,
                            "t": t_val,
                            "p": p_val,
                            "c": c_val,
                            "declared_total_hours": tot_hrs,
                            "prerequisites": None,
                            "minor_stream": None,
                            "description": None,
                            "outcomes_json": None,
                            "units_json": None,
                            "textbooks_json": None,
                            "references_json": None,
                            "source_pdf": path.name,
                            "source_page": page_no,
                            "extraction_confidence": 0.96 if code != "-" else 0.85,
                        }

            # Also capture prerequisites & minor streams from pages 5-17
            if 5 <= page_no <= 28:
                minor_match = re.search(r"Minor\s+(?:Stream|Degree)\s*[:\-]\s*([^\n]+)", text)
                minor_name = minor_match.group(1).strip() if minor_match else None
                for tbl in tables:
                    for row in tbl:
                        if not row or len(row) < 3:
                            continue
                        c_code = str(row[0] or "").strip()
                        if re.match(r"^24[0-9A-Za-z]{4,10}$", c_code):
                            prereq = str(row[-1] or "").replace("\n", " ").strip()
                            if prereq in ("-", "None", ""):
                                prereq = ""
                            prereq_map[c_code] = (prereq, minor_name)

        # 2. Scan syllabus pages (bounded for speed, starting after page 28) for course outcomes, units & textbooks
        scan_end = min(total_pages, 28 + max_syllabus_pages)
        for idx in range(28, scan_end):
            txt = pdf.pages[idx].extract_text() or ""
            code_m = re.search(r"\b(24[0-9][A-Z]{2}[0-9]{3})\b", txt[:400])
            if not code_m:
                continue
            code = code_m.group(1)
            entry = syllabus_map.setdefault(code, {"outcomes": [], "units": [], "textbooks": [], "description": None})
            for line in txt.splitlines():
                ls = line.strip()
                if re.match(r"^CO\s*\d+\s*[:\-]", ls, re.IGNORECASE):
                    entry["outcomes"].append(ls)
                elif re.match(r"^UNIT\s*[-–]?\s*(I|II|III|IV|V|\d+)\b", ls, re.IGNORECASE):
                    entry["units"].append(ls)
            tb_m = re.search(r"TEXT\s*BOOKS?\s*[:\-]?\s*(.+?)(?:REFERENCE|$)", txt, re.IGNORECASE | re.DOTALL)
            if tb_m and not entry["textbooks"]:
                tbs = [x.strip() for x in tb_m.group(1).splitlines() if len(x.strip()) > 8][:5]
                entry["textbooks"] = tbs

    # Merge prerequisites and syllabus details
    courses = list(extracted.values())
    for c in courses:
        code = c["course_code"]
        if code in prereq_map:
            prereq, minor = prereq_map[code]
            c["prerequisites"] = prereq or None
            c["minor_stream"] = minor
        if code in syllabus_map:
            syn = syllabus_map[code]
            c["outcomes_json"] = syn["outcomes"] or None
            c["units_json"] = syn["units"] or None
            c["textbooks_json"] = syn["textbooks"] or None

    return {
        "source_pdf": path.name,
        "total_pages": total_pages,
        "extracted_count": len(courses),
        "courses": courses,
    }


def import_curriculum_from_pdf(
    db: Session,
    pdf_path: str | Path,
    regulation_code: str = "AUS24",
    commit: bool = True,
) -> dict[str, Any]:
    result = extract_aus24_curriculum(pdf_path)
    reg = db.query(AcademicRegulation).filter_by(code=regulation_code).first()
    if not reg and commit:
        reg = AcademicRegulation(code=regulation_code, name=f"{regulation_code} Curriculum Regulation")
        db.add(reg)
        db.flush()

    inserted = 0
    updated = 0
    created_ids: list[str] = []

    if commit and reg:
        for c in result["courses"]:
            existing = (
                db.query(CurriculumCourse)
                .filter_by(
                    regulation_id=reg.id,
                    course_code=c["course_code"],
                    semester_number=c["semester_number"],
                )
                .first()
            )
            if existing:
                for k, v in c.items():
                    if v is not None:
                        setattr(existing, k, v)
                updated += 1
            else:
                cid = new_uuid()
                db.add(CurriculumCourse(id=cid, regulation_id=reg.id, is_verified=False, **c))
                created_ids.append(cid)
                inserted += 1

        db.add(
            ImportBatch(
                id=new_uuid(),
                import_type="CURRICULUM_PDF",
                filename=result["source_pdf"],
                source_path=str(pdf_path),
                status="COMPLETED",
                summary_json={"extracted": result["extracted_count"], "inserted": inserted, "updated": updated},
                created_records_json={"CURRICULUM_PDF": created_ids},
            )
        )
        db.commit()

    return {
        "source_pdf": result["source_pdf"],
        "total_pages": result["total_pages"],
        "extracted_count": result["extracted_count"],
        "inserted": inserted,
        "updated": updated,
        "sample_courses": result["courses"][:20],
    }
