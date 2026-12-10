import logging
from collections.abc import Generator

from sqlalchemy import ColumnDefault, create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import get_settings

logger = logging.getLogger("paypilot.database")


class Base(DeclarativeBase):
    pass


def _create_engine_with_fallback() -> tuple[Engine, bool]:
    """Try MySQL from DATABASE_URL; fall back to local SQLite if unreachable."""
    settings = get_settings()
    db_url = (settings.DATABASE_URL or "").strip()

    if db_url and not db_url.startswith("sqlite"):
        try:
            mysql_engine = create_engine(
                db_url,
                pool_pre_ping=True,
                pool_recycle=3600,
                connect_args={"connect_timeout": 3},
            )
            with mysql_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Connected to primary database.")
            return mysql_engine, False
        except SQLAlchemyError as exc:
            logger.warning(
                "Primary database unreachable (%s). Falling back to local SQLite: %s",
                type(exc).__name__,
                settings.SQLITE_FALLBACK_PATH,
            )

    sqlite_url = (
        db_url
        if db_url.startswith("sqlite")
        else f"sqlite:///{settings.SQLITE_FALLBACK_PATH}"
    )
    sqlite_engine = create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(sqlite_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return sqlite_engine, True


engine, IS_SQLITE = _create_engine_with_fallback()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _column_sql_type(column, _dialect_name: str) -> str:
    """Compile a column type to a safe SQL type string for ALTER TABLE ADD COLUMN."""
    try:
        return column.type.compile(dialect=engine.dialect)
    except (SQLAlchemyError, AttributeError):
        return "TEXT"


def init_db(target_engine: Engine | None = None) -> None:
    """Create missing tables and add missing columns to existing tables without data loss."""
    eng = target_engine or engine
    import models  # noqa: F401 - ensure all models are registered on Base.metadata

    Base.metadata.create_all(bind=eng)

    inspector = inspect(eng)
    existing_tables = set(inspector.get_table_names())

    with eng.begin() as conn:
        for table_name, table in Base.metadata.tables.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col in table.columns:
                if col.name in existing_cols:
                    continue
                col_type = _column_sql_type(col, eng.dialect.name)
                default_clause = ""
                if isinstance(col.default, ColumnDefault) and col.default.is_scalar:
                    val = col.default.arg
                    if isinstance(val, bool):
                        default_clause = (
                            f" DEFAULT {1 if val else 0}"
                            if eng.dialect.name == "sqlite"
                            else f" DEFAULT {str(val).upper()}"
                        )
                    elif isinstance(val, (int, float)):
                        default_clause = f" DEFAULT {val}"
                    elif isinstance(val, str):
                        default_clause = f" DEFAULT '{val}'"
                stmt = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type} NULL{default_clause}"
                logger.info("Adding missing column %s.%s", table_name, col.name)
                conn.execute(text(stmt))
