import os
import json
from datetime import datetime, timezone
from dotenv import load_dotenv
from sqlalchemy import create_engine, Column, String, Text, DateTime, Boolean, Integer, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./incidents.db")

engine_kwargs = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class IncidentModel(Base):
    __tablename__ = "incidents"

    id = Column(String, primary_key=True, index=True)
    service_name = Column(String, index=True)
    level = Column(String)
    message = Column(Text)
    stack_trace = Column(Text, default="")
    timestamp = Column(String)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    status = Column(String, default="Open", index=True)
    ai_analysis_json = Column(Text, nullable=True)
    signature_hash = Column(String, nullable=True, index=True)
    cache_hit = Column(Boolean, default=False)
    occurrences = Column(Integer, default=1)

    def to_dict(self):
        analysis = None
        if self.ai_analysis_json:
            try:
                analysis = json.loads(self.ai_analysis_json)
            except json.JSONDecodeError:
                analysis = None

        created_iso = None
        if self.created_at:
            dt = self.created_at
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            created_iso = dt.isoformat()

        return {
            "id": self.id,
            "service_name": self.service_name,
            "level": self.level,
            "message": self.message,
            "stack_trace": self.stack_trace,
            "timestamp": self.timestamp,
            "created_at": created_iso,
            "status": self.status,
            "cache_hit": bool(self.cache_hit) if self.cache_hit is not None else False,
            "occurrences": self.occurrences or 1,
            "signature_hash": self.signature_hash,
            "ai_analysis": analysis,
        }


def _ensure_sqlite_columns():
    """Add new columns safely to existing SQLite databases without losing data."""
    if not DATABASE_URL.startswith("sqlite"):
        return

    inspector = inspect(engine)
    if "incidents" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("incidents")}
    migrations = {
        "signature_hash": "ALTER TABLE incidents ADD COLUMN signature_hash VARCHAR",
        "cache_hit": "ALTER TABLE incidents ADD COLUMN cache_hit BOOLEAN DEFAULT 0",
        "occurrences": "ALTER TABLE incidents ADD COLUMN occurrences INTEGER DEFAULT 1",
    }
    with engine.begin() as conn:
        for col, ddl in migrations.items():
            if col not in existing:
                conn.execute(text(ddl))


def init_db():
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns()
