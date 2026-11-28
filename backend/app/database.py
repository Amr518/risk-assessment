import json
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "enterprise_hse.db"


def get_connection(db_path: Path = None) -> sqlite3.Connection:
    target = db_path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path = None):
    """إنشاء الجداول الصناعية السبعة بالمعايير الكاملة (UUIDs + LOTO + SIMOPS Index)"""
    conn = get_connection(db_path)
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS facility_zones (
        zone_id TEXT PRIMARY KEY,
        zone_code TEXT UNIQUE NOT NULL,
        zone_name TEXT NOT NULL,
        is_hazardous_area INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS workers_registry (
        worker_id TEXT PRIMARY KEY,
        badge_qr_code TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        company_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'Technician',
        certifications TEXT NOT NULL DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS risk_assessments (
        ra_id TEXT PRIMARY KEY,
        ra_reference_no TEXT UNIQUE NOT NULL,
        zone_id TEXT REFERENCES facility_zones(zone_id),
        contractor_name TEXT NOT NULL,
        client_company_name TEXT NOT NULL,
        client_rep_name TEXT,
        inspector_name TEXT NOT NULL,
        task_description TEXT NOT NULL,
        overall_residual_risk INTEGER NOT NULL,
        risk_tier TEXT NOT NULL,
        status TEXT CHECK (status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED')),
        offline_created_at TEXT NOT NULL,
        synced_at TEXT DEFAULT CURRENT_TIMESTAMP,
        audit_hash TEXT
    );

    CREATE TABLE IF NOT EXISTS permits_to_work (
        permit_id TEXT PRIMARY KEY,
        permit_number TEXT UNIQUE NOT NULL,
        ra_id TEXT REFERENCES risk_assessments(ra_id) ON DELETE RESTRICT,
        zone_id TEXT REFERENCES facility_zones(zone_id),
        permit_type TEXT NOT NULL,
        valid_from TEXT NOT NULL,
        valid_until TEXT NOT NULL,
        fire_watch_required_until TEXT,
        status TEXT CHECK (status IN ('PENDING_LOTO', 'PENDING_APPROVAL', 'ACTIVE', 'SUSPENDED', 'CLOSED')),
        issuer_sign_hash TEXT,
        hse_approver_sign_hash TEXT,
        plant_manager_sign_hash TEXT,
        closed_by_sign_hash TEXT
    );

    CREATE TABLE IF NOT EXISTS permit_loto_locks (
        lock_id TEXT PRIMARY KEY,
        permit_id TEXT REFERENCES permits_to_work(permit_id) ON DELETE CASCADE,
        equipment_tag TEXT NOT NULL,
        padlock_serial_no TEXT NOT NULL,
        isolation_type TEXT CHECK (isolation_type IN ('ELECTRICAL', 'MECHANICAL', 'PNEUMATIC', 'HYDRAULIC')),
        locked_by TEXT NOT NULL,
        locked_at TEXT DEFAULT CURRENT_TIMESTAMP,
        unlocked_at TEXT
    );

    CREATE TABLE IF NOT EXISTS permit_workers_attendance (
        attendance_id TEXT PRIMARY KEY,
        permit_id TEXT REFERENCES permits_to_work(permit_id) ON DELETE CASCADE,
        worker_id TEXT REFERENCES workers_registry(worker_id),
        signed_in_at TEXT DEFAULT CURRENT_TIMESTAMP,
        signed_out_at TEXT,
        UNIQUE(permit_id, worker_id)
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        log_id TEXT PRIMARY KEY,
        permit_id TEXT,
        ra_id TEXT,
        actor_name TEXT NOT NULL,
        action_taken TEXT NOT NULL,
        details TEXT,
        logged_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE INDEX IF NOT EXISTS idx_simops_lookup
        ON permits_to_work (zone_id, status, valid_from, valid_until);
    """)

    # تعبئة بيانات أولية للمناطق الصناعية والعمال إذا كانت فارغة
    cur.execute("SELECT COUNT(*) FROM facility_zones")
    if cur.fetchone()[0] == 0:
        zones = [
            (str(uuid.uuid4()), "ROOF-CHILLER-01", "سطح المبنى عند الشيلرات (Trane Chillers Roof)", 0),
            (str(uuid.uuid4()), "PROD-LINE-02", "خط الإنتاج رقم 2 (Production Line 02)", 0),
            (str(uuid.uuid4()), "TANK-FARM-01", "منطقة التنكات والمذيبات (Tank Farm - ATEX)", 1),
            (str(uuid.uuid4()), "MAIN-SUBSTATION", "محطة المحولات واللوحات الرئيسية (Substation)", 1),
        ]
        cur.executemany(
            "INSERT INTO facility_zones (zone_id, zone_code, zone_name, is_hazardous_area) VALUES (?, ?, ?, ?)",
            zones
        )

    cur.execute("SELECT COUNT(*) FROM workers_registry")
    if cur.fetchone()[0] == 0:
        now = datetime.now()
        workers = [
            (
                str(uuid.uuid4()),
                "EMP-405",
                "أحمد محمود",
                "AEC Cooling",
                "لحام أرجون وأكسي أسيتيلين",
                json.dumps({
                    "Certified_Welder_6G": (now + timedelta(days=180)).isoformat(),
                    "Hot_Work_Safety": (now + timedelta(days=180)).isoformat(),
                }, ensure_ascii=False)
            ),
            (
                str(uuid.uuid4()),
                "EMP-406",
                "سامي إبراهيم",
                "AEC Cooling",
                "فني تبريد وشيلرات",
                json.dumps({
                    "LOTO_Authorized": (now + timedelta(days=120)).isoformat(),
                    "Refrigerant_Recovery": (now + timedelta(days=200)).isoformat(),
                    "Working_At_Height": (now + timedelta(days=90)).isoformat(),
                }, ensure_ascii=False)
            ),
            (
                str(uuid.uuid4()),
                "EMP-407",
                "كريم حسن",
                "AEC Cooling",
                "فني تركيبات ورفع",
                json.dumps({
                    "Working_At_Height": (now - timedelta(days=10)).isoformat(),  # منتهية للاختبار
                    "Rigger_Level_1": (now + timedelta(days=150)).isoformat(),
                }, ensure_ascii=False)
            ),
        ]
        cur.executemany(
            "INSERT INTO workers_registry (worker_id, badge_qr_code, full_name, company_name, role, certifications) VALUES (?, ?, ?, ?, ?, ?)",
            workers
        )

    conn.commit()
    conn.close()


def list_zones(db_path: Path = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    rows = conn.execute("SELECT * FROM facility_zones ORDER BY zone_code").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_workers(db_path: Path = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    rows = conn.execute("SELECT * FROM workers_registry ORDER BY badge_qr_code").fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["certifications"] = json.loads(d["certifications"])
        result.append(d)
    return result


def get_zone_by_id_or_code(zone_key: str, db_path: Path = None) -> Optional[Dict[str, Any]]:
    conn = get_connection(db_path)
    row = conn.execute(
        "SELECT * FROM facility_zones WHERE zone_id = ? OR zone_code = ?",
        (zone_key, zone_key)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_active_permits_in_zone(zone_id: str, db_path: Path = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    rows = conn.execute(
        """
        SELECT p.*, z.zone_code, z.zone_name
        FROM permits_to_work p
        JOIN facility_zones z ON p.zone_id = z.zone_id
        WHERE p.zone_id = ? AND p.status IN ('ACTIVE', 'PENDING_LOTO', 'PENDING_APPROVAL')
        """,
        (zone_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_all_permits(db_path: Path = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    rows = conn.execute(
        """
        SELECT p.*, z.zone_code, z.zone_name, r.ra_reference_no, r.contractor_name, r.inspector_name, r.task_description
        FROM permits_to_work p
        LEFT JOIN facility_zones z ON p.zone_id = z.zone_id
        LEFT JOIN risk_assessments r ON p.ra_id = r.ra_id
        ORDER BY p.valid_from DESC
        """
    ).fetchall()
    permits = []
    for row in rows:
        d = dict(row)
        locks = conn.execute(
            "SELECT * FROM permit_loto_locks WHERE permit_id = ? ORDER BY locked_at DESC",
            (d["permit_id"],)
        ).fetchall()
        d["loto_locks"] = [dict(lk) for lk in locks]
        permits.append(d)
    conn.close()
    return permits


def log_audit_event(actor_name: str, action_taken: str, details: str = "", permit_id: str = None, ra_id: str = None, db_path: Path = None):
    conn = get_connection(db_path)
    conn.execute(
        "INSERT INTO audit_logs (log_id, permit_id, ra_id, actor_name, action_taken, details) VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), permit_id, ra_id, actor_name, action_taken, details)
    )
    conn.commit()
    conn.close()


def list_audit_logs(limit: int = 50, db_path: Path = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM audit_logs ORDER BY logged_at DESC LIMIT ?",
        (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_manual_permit(
    permit_type: str,
    zone_code: str = "ROOF-CHILLER-01",
    permit_number: Optional[str] = None,
    validity_hours: int = 8,
    issuer_name: str = "AEC Cooling Supervisor",
    db_path: Path = None,
) -> Dict[str, Any]:
    init_db(db_path)
    zone = get_zone_by_id_or_code(zone_code, db_path)
    if not zone:
        zones = list_zones(db_path)
        zone = zones[0] if zones else None
    zone_id = zone["zone_id"] if zone else None

    now = datetime.now()
    valid_until = now + timedelta(hours=int(validity_hours or 8))
    permit_id = str(uuid.uuid4())
    p_num = (permit_number or "").strip() or f"PTW-{permit_type[:4].upper()}-{now.strftime('%Y%m%d')}-{str(uuid.uuid4())[:4].upper()}"
    status = "PENDING_LOTO" if permit_type == "LOTO" else "ACTIVE"
    fire_watch = (valid_until + timedelta(minutes=60)).isoformat() if permit_type == "HOT_WORK" else None

    conn = get_connection(db_path)
    conn.execute(
        """
        INSERT INTO permits_to_work (
            permit_id, permit_number, ra_id, zone_id, permit_type,
            valid_from, valid_until, fire_watch_required_until, status
        ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?)
        """,
        (
            permit_id,
            p_num,
            zone_id,
            permit_type,
            now.isoformat(),
            valid_until.isoformat(),
            fire_watch,
            status,
        ),
    )
    conn.commit()
    conn.close()
    log_audit_event(
        actor_name=issuer_name,
        action_taken="CREATE_MANUAL_PERMIT",
        details=f"Created {permit_type} ({p_num}) for {validity_hours}h",
        permit_id=permit_id,
        db_path=db_path,
    )
    return {
        "permit_id": permit_id,
        "permit_number": p_num,
        "permit_type": permit_type,
        "zone_code": zone["zone_code"] if zone else zone_code,
        "status": status,
        "valid_from": now.isoformat(),
        "valid_until": valid_until.isoformat(),
    }
