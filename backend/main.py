"""Backend API with SQLite storage for Enterprise RA & PTW System (ACE Cooling)"""
import os
import sqlite3
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional

app = FastAPI(title='Enterprise RA & PTW System (ACE Cooling) Backend')

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = Path(os.getenv("DATABASE_PATH", "app.db"))

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor = conn.execute("SELECT count(*) FROM records")
        if cursor.fetchone()[0] == 0:
            conn.execute("INSERT INTO records (title) VALUES ('System initialized')")
        conn.commit()

@app.on_event("startup")
def startup_event():
    init_db()

class Record(BaseModel):
    id: int
    title: str

class RecordCreate(BaseModel):
    title: str

@app.get("/api/data")
def get_dashboard_data():
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        count = conn.execute("SELECT count(*) FROM records").fetchone()[0]
    return {
        "app": 'Enterprise RA & PTW System (ACE Cooling)',
        "metrics": {"records_count": count, "uptime": "100%"},
        "status": "ready"
    }

@app.get("/api/records", response_model=List[Record])
def list_records():
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("SELECT id, title FROM records").fetchall()
    return [{"id": r[0], "title": r[1]} for r in rows]

@app.post("/api/records", response_model=Record)
def create_record(item: RecordCreate):
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute("INSERT INTO records (title) VALUES (?)", (item.title,))
        new_id = cursor.lastrowid
        conn.commit()
    return {"id": new_id, "title": item.title}
