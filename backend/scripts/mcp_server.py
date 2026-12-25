import json
import logging
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import create_db_engine  # noqa: E402
from app.services.file_storage import LocalFileStorage  # noqa: E402
from app.services.mcp_tools import (  # noqa: E402
    ShortlistMCPToolRegistry,
    handle_jsonrpc_message,
)
from app.services.rag_store import build_vector_store  # noqa: E402


def main() -> int:
    # MCP stdio reserves stdout exclusively for JSON-RPC frames; keep logs on stderr.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    storage = LocalFileStorage(
        base_dir=Path(settings.upload_dir),
        max_size_mb=settings.max_upload_size_mb,
    )
    vector_store = build_vector_store(settings)

    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            with SessionLocal() as db:
                registry = ShortlistMCPToolRegistry(
                    db=db,
                    storage=storage,
                    vector_store=vector_store,
                )
                response = handle_jsonrpc_message(registry, line)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
