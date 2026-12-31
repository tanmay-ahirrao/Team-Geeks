"""Admin import of policy snapshots and the version log (Track T5). Off unless POLICY_VERSIONS_ENABLED."""
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.security import require_roles
from app.db.models import User
from app.db.session import get_db
from app.services import policy_store



def _enabled() -> None:
    if not settings.POLICY_VERSIONS_ENABLED:
        raise HTTPException(404, "Not found")


# the flag is checked before sign-in, so a switched-off feature answers 404 to everyone
router = APIRouter(prefix="/admin/policy", tags=["policy"], dependencies=[Depends(_enabled)])
ADMIN = require_roles(roles.ADMIN)


@router.post("/import")
def import_policy(version: str = Form(...), dry_run: bool = Form(False),
                  department_directory: Optional[UploadFile] = File(None),
                  grievance_category_master: Optional[UploadFile] = File(None),
                  local_rules: Optional[UploadFile] = File(None),
                  fields: Optional[UploadFile] = File(None),
                  user: User = Depends(ADMIN), db: Session = Depends(get_db)):
    uploads = {"department_directory": department_directory, "grievance_category_master": grievance_category_master,
               "local_rules": local_rules, "fields": fields}
    files = {name: up.file.read(policy_store.MAX_FILE_BYTES + 1) for name, up in uploads.items() if up is not None}
    try:
        return policy_store.import_snapshot(db, files, version, user.username, dry_run=dry_run)
    except policy_store.PolicyError as exc:
        return JSONResponse(status_code=422, content={"status": "rejected", "errors": exc.errors})


@router.get("/versions")
def versions(user: User = Depends(ADMIN), db: Session = Depends(get_db)):
    return {"versions": policy_store.version_log(db)}
