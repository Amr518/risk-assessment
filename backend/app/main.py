from pathlib import Path
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

from app.database import (
    init_db,
    list_zones,
    list_workers,
    list_all_permits,
    list_audit_logs,
    create_manual_permit,
)
from app.engine import (
    load_questions,
    load_permits,
    evaluate_assessment,
    register_loto_lock,
    close_permit,
)
from app.pdf_generator import generate_pdf_report

app = FastAPI(
    title="PRJ-29 Enterprise RA & PTW System (AEC Cooling)",
    description="Enterprise-Grade Risk Assessment, Permit-to-Work (PTW), LOTO Interlocks, Worker Competency & Cross-Zone SIMOPS.",
    version="3.0.0-enterprise",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()


class AnswerItem(BaseModel):
    question_id: str
    status: str = Field(..., description="safe | hazard | na")
    action: Optional[str] = None
    priority: Optional[str] = None
    question_text: Optional[str] = None
    module_name: Optional[str] = None
    category: Optional[str] = None


class AssessmentPayload(BaseModel):
    ra_id: Optional[str] = None
    zone_code: str = "ROOF-CHILLER-01"
    contractor_name: str = "AEC Cooling"
    client_company_name: str = "الشركة المستضيفة / العميل"
    client_rep_name: Optional[str] = "مسؤول الموقع / العميل"
    site_name: str = "سطح المبنى عند الشيلرات"
    inspector_name: str = "مفتش السلامة (AEC Cooling)"
    task_description: str = "فحص سلامة المهمة الميدانية"
    worker_badge: Optional[str] = None
    required_cert: Optional[str] = None
    selected_modules: List[str] = []
    answers: List[AnswerItem]
    permit_checklists: List[Dict[str, Any]] = []
    permit_duration_hours: int = 8
    offline_created_at: Optional[str] = None
    contractor_signature: Optional[str] = None
    client_signature: Optional[str] = None
    persist: bool = True


class LotoLockPayload(BaseModel):
    permit_id: str
    equipment_tag: str
    padlock_serial_no: str
    isolation_type: str = "ELECTRICAL"
    locked_by: str = "AEC Cooling Technician"


class ClosePermitPayload(BaseModel):
    closed_by: str = "HSE Supervisor"
    unlock_all_loto: bool = False


class CreatePermitPayload(BaseModel):
    permit_type: str
    zone_code: str = "ROOF-CHILLER-01"
    permit_number: Optional[str] = None
    validity_hours: int = 8
    issuer_name: str = "AEC Cooling Supervisor"


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "PRJ-29-enterprise-ra-ptw", "version": "3.0.0-enterprise"}


@app.get("/api/questions")
def get_questions():
    return load_questions()


@app.get("/api/permits")
def get_permits():
    return load_permits()


@app.get("/api/enterprise/zones")
def get_zones():
    init_db()
    return {"zones": list_zones()}


@app.get("/api/enterprise/workers")
def get_workers():
    init_db()
    return {"workers": list_workers()}


@app.get("/api/enterprise/permits")
def get_db_permits():
    init_db()
    return {"permits": list_all_permits()}


@app.post("/api/enterprise/permits/create")
def api_create_manual_permit(payload: CreatePermitPayload):
    try:
        return create_manual_permit(
            permit_type=payload.permit_type,
            zone_code=payload.zone_code,
            permit_number=payload.permit_number,
            validity_hours=payload.validity_hours,
            issuer_name=payload.issuer_name,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/enterprise/audit-logs")
def get_audit_logs():
    init_db()
    return {"logs": list_audit_logs()}


@app.post("/api/enterprise/loto/lock")
def apply_loto_lock(payload: LotoLockPayload):
    try:
        return register_loto_lock(
            permit_id=payload.permit_id,
            equipment_tag=payload.equipment_tag,
            padlock_serial_no=payload.padlock_serial_no,
            isolation_type=payload.isolation_type,
            locked_by=payload.locked_by,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/enterprise/permits/{permit_id}/close")
def api_close_permit(permit_id: str, payload: ClosePermitPayload):
    res = close_permit(
        permit_id=permit_id,
        closed_by=payload.closed_by,
        unlock_all_loto=payload.unlock_all_loto,
    )
    if not res.get("closed"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res


@app.post("/api/assessments")
def create_assessment(payload: AssessmentPayload):
    try:
        return evaluate_assessment(payload.model_dump(), persist=payload.persist)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/assessments/export-pdf")
def export_assessment_pdf(payload: AssessmentPayload):
    try:
        eval_data = evaluate_assessment(payload.model_dump(), persist=False)
        pdf_bytes = generate_pdf_report(eval_data)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=AEC_Cooling_RA_PTW.pdf"},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
