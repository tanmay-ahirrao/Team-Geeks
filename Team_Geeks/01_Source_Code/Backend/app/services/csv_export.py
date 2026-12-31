"""Streamed CSV: UTF-8 with BOM (Excel then reads Marathi and Hindi), every cell formula-guarded, no row limit."""
import csv
import io
from typing import Callable, Iterable, List

from fastapi.responses import StreamingResponse

from app.db.session import SessionLocal
from app.services.csv_safe import cell

CHUNK = 500


def _lines(rows: Iterable[list]) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows([cell(v) for v in row] for row in rows)
    return buf.getvalue()


def stream(header: List[str], ids: list, load: Callable, filename: str) -> StreamingResponse:
    """ids fixes which cases and in what order. load(db, chunk) returns {id: row} and must apply access limits again,
    so a case that leaves the user's view while the file is downloading is left out."""
    def body():
        yield "\ufeff" + _lines([header])
        db = SessionLocal()          # the request's own session may be closed before the last chunk is sent
        try:
            for start in range(0, len(ids), CHUNK):
                chunk = ids[start:start + CHUNK]
                rows = load(db, chunk)
                yield _lines(rows[i] for i in chunk if i in rows)
                db.expunge_all()
        finally:
            db.close()

    return StreamingResponse(body(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f"attachment; filename={filename}", "Cache-Control": "private, no-store"})
