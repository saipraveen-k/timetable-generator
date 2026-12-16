import json
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.roles import require_permission
from backend.app.db.models import ImportBatch, new_uuid
from backend.app.db.session import get_db
from backend.app.services.importers.excel_importer import (
    inspect_spreadsheet,
    preview_or_commit_import,
    rollback_import_batch,
)
from backend.app.services.importers.pdf_curriculum import import_curriculum_from_pdf

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/inspect", dependencies=[Depends(require_permission("import_data"))])
async def inspect_upload(
    file: UploadFile = File(...),
    sheet_name: Optional[str] = Form(default=None),
    import_type: str = Form(default="FACULTY"),
):
    content = await file.read()
    filename = file.filename or "upload.xlsx"
    if filename.lower().endswith(".pdf"):
        return {
            "filename": filename,
            "sheets": ["PDF"],
            "selected_sheet": "PDF",
            "detected_header_row": 0,
            "headers": ["course_code", "course_title", "category", "level", "l", "t", "p", "c", "declared_total_hours"],
            "suggested_mapping": {},
            "total_rows": 0,
            "sample_rows": [],
            "is_pdf": True,
        }
    return inspect_spreadsheet(content, filename, sheet_name=sheet_name, import_type=import_type)


@router.post("/preview", dependencies=[Depends(require_permission("import_data"))])
async def preview_upload(
    file: UploadFile = File(...),
    import_type: str = Form(default="FACULTY"),
    mapping_json: str = Form(default="{}"),
    sheet_name: Optional[str] = Form(default=None),
    header_row_index: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
):
    content = await file.read()
    filename = file.filename or "upload.xlsx"
    if filename.lower().endswith(".pdf"):
        tmp_path = settings.upload_dir / f"{new_uuid()}_{filename}"
        tmp_path.write_bytes(content)
        res = import_curriculum_from_pdf(db, tmp_path, commit=False)
        return {
            "batch_id": None,
            "committed": False,
            "summary": {"valid_count": res["extracted_count"], "error_count": 0, "duplicate_count": 0},
            "preview_rows": res["sample_courses"],
            "errors": [],
            "duplicates": [],
        }

    mapping = json.loads(mapping_json) if mapping_json else {}
    return preview_or_commit_import(
        db=db,
        file_bytes=content,
        filename=filename,
        import_type=import_type,
        mapping=mapping,
        sheet_name=sheet_name,
        header_row_index=header_row_index,
        commit=False,
    )


@router.post("/commit", dependencies=[Depends(require_permission("import_data"))])
async def commit_upload(
    file: UploadFile = File(...),
    import_type: str = Form(default="FACULTY"),
    mapping_json: str = Form(default="{}"),
    sheet_name: Optional[str] = Form(default=None),
    header_row_index: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
):
    content = await file.read()
    filename = file.filename or "upload.xlsx"
    saved_path = settings.upload_dir / f"{new_uuid()}_{filename}"
    saved_path.write_bytes(content)

    if filename.lower().endswith(".pdf"):
        return import_curriculum_from_pdf(db, saved_path, commit=True)

    mapping = json.loads(mapping_json) if mapping_json else {}
    return preview_or_commit_import(
        db=db,
        file_bytes=content,
        filename=filename,
        import_type=import_type,
        mapping=mapping,
        sheet_name=sheet_name,
        header_row_index=header_row_index,
        commit=True,
        saved_path=str(saved_path),
    )


@router.get("/history")
def list_import_history(db: Session = Depends(get_db)):
    return db.query(ImportBatch).order_by(ImportBatch.created_at.desc()).all()


@router.post("/{batch_id}/rollback", dependencies=[Depends(require_permission("import_data"))])
def rollback_batch(batch_id: str, db: Session = Depends(get_db)):
    try:
        return rollback_import_batch(db, batch_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
