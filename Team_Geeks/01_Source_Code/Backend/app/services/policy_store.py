"""Versioned policy snapshots (Track T5).

A snapshot is four CSV files that are validated together and activated in one transaction:
department_directory, grievance_category_master, local_rules and fields. Departments and categories are written
to their existing tables. local_rules, fields and the new category columns are kept in the version record and read
with `active_snapshot` (used by later tracks). policy_cases.csv is test data and is never read here.

Error messages name the file, row and cause. They only repeat short policy IDs, never free text from a cell.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from typing import Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Category, Department, PolicyVersion, _utcnow_naive
from app.services import urgency

DEPARTMENTS, CATEGORIES, RULES, FIELDS = "department_directory", "grievance_category_master", "local_rules", "fields"
FILES = (DEPARTMENTS, CATEGORIES, RULES, FIELDS)
MAX_FILE_BYTES = 1_000_000
MAX_ERRORS = 100
_LOCK_KEY = 727_411_005

_REQUIRED = {
    DEPARTMENTS: ("department_id", "department_name", "service_scope", "jurisdiction_type", "jurisdiction_mapping",
                  "contact_email_demo", "contact_channel", "mock_webhook_id", "is_real_contact", "notes"),
    CATEGORIES: ("category_id", "category", "subcategory", "responsible_department_id", "responsible_department",
                 "default_assignee", "sla_days", "sensitive", "identity_hiding", "default_priority",
                 "auto_resolution_allowed", "policy_note"),
    RULES: ("category_id", "taluka", "department_id", "sla_days", "require_review"),
    FIELDS: ("field_id", "prompt", "type", "constraint"),
}
_OPTIONAL = {CATEGORIES: ("required_fields", "evidence_mode", "escalation_hours")}
_KEYS = {DEPARTMENTS: ("department_id",), CATEGORIES: ("category_id",),
         RULES: ("category_id", "taluka"), FIELDS: ("field_id",)}
_MAY_BE_EMPTY = {"notes", "policy_note", "constraint", "responsible_department",
                 "required_fields", "evidence_mode", "escalation_hours"}
_EVIDENCE_MODES = ("officer_note", "before_after")
_FIELD_TYPES = ("text", "integer", "boolean", "enum")
# columns copied to the existing tables
_DEPT_COLUMNS = _REQUIRED[DEPARTMENTS]
_CAT_COLUMNS = _REQUIRED[CATEGORIES]
_BOOL_COLUMNS = {"is_real_contact", "sensitive", "identity_hiding", "auto_resolution_allowed"}


class PolicyError(ValueError):
    def __init__(self, errors: List[dict]):
        super().__init__(f"{len(errors)} policy error(s)")
        self.errors = errors


def _err(errors: list, file: str, row: Optional[int], cause: str) -> None:
    if len(errors) < MAX_ERRORS:
        errors.append({"file": f"{file}.csv", "row": row, "cause": cause})


def _ref(value: str) -> str:
    """An ID that is safe to repeat in a message."""
    return value if re.fullmatch(r"[A-Za-z0-9_\-]{1,30}", value or "") else "(unreadable value)"


def _read(name: str, data: bytes, errors: list) -> List[tuple]:
    """[(row number, {column: value})]. Row numbers are file line numbers (the header is line 1)."""
    if len(data) > MAX_FILE_BYTES:
        _err(errors, name, None, "file is too large")
        return []
    try:
        content = data.decode("utf-8-sig")
        reader = csv.reader(io.StringIO(content, newline=""), strict=True)
        header = next(reader, [])
        header = [h.strip() for h in header]
        missing = [c for c in _REQUIRED[name] if c not in header]
        unknown = [c for c in header if c not in _REQUIRED[name] + _OPTIONAL.get(name, ())]
        if missing:
            _err(errors, name, 1, "missing column(s): " + ", ".join(missing))
        if unknown:
            _err(errors, name, 1, f"{len(unknown)} unknown column(s)")
        if len(set(header)) != len(header):
            _err(errors, name, 1, "a column name is repeated")
        if missing or unknown or len(set(header)) != len(header):
            return []
        rows = []
        for cells in reader:
            if not cells:
                continue
            if len(cells) != len(header):
                _err(errors, name, reader.line_num, "wrong number of columns")
                continue
            rows.append((reader.line_num, {h: c.strip() for h, c in zip(header, cells)}))
    except UnicodeDecodeError:
        _err(errors, name, None, "file is not UTF-8")
        return []
    except csv.Error:
        _err(errors, name, None, "file is not valid CSV")
        return []
    if not rows and name != RULES:
        _err(errors, name, None, "file has no rows")
    return rows


def _positive_int(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9]{1,4}", value)) and int(value) > 0


def _check_common(name: str, rows: list, model, errors: list) -> None:
    seen = {}
    for line, row in rows:
        for col, value in row.items():
            if not value and col not in _MAY_BE_EMPTY:
                _err(errors, name, line, f"{col} is empty")
            if model is not None and col in model.__table__.c:
                limit = getattr(model.__table__.c[col].type, "length", None)
                if limit and len(value) > limit:
                    _err(errors, name, line, f"{col} is longer than {limit} characters")
            if col in _BOOL_COLUMNS or col == "require_review":
                if value not in ("True", "False"):
                    _err(errors, name, line, f"{col} must be True or False")
        key = tuple(row[k] for k in _KEYS[name])
        if key in seen:
            _err(errors, name, line, f"duplicate key {' / '.join(_ref(k) for k in key)} (first at row {seen[key]})")
        else:
            seen[key] = line


def _check_field(line: int, row: dict, errors: list) -> None:
    kind, rule = row["type"], row["constraint"]
    if kind not in _FIELD_TYPES:
        _err(errors, FIELDS, line, "type must be text, integer, boolean or enum")
    elif kind == "integer":
        m = re.fullmatch(r"(-?[0-9]{1,9})\.\.(-?[0-9]{1,9})", rule)
        if not m or int(m.group(1)) > int(m.group(2)):
            _err(errors, FIELDS, line, "integer constraint must be a..b with a not above b")
    elif kind == "enum":
        choices = rule.split("|")
        if not all(c.strip() for c in choices) or len(set(choices)) != len(choices):
            _err(errors, FIELDS, line, "enum constraint must be distinct choices separated by |")
    elif rule:
        _err(errors, FIELDS, line, f"{kind} fields take no constraint")


def parse_snapshot(files: Dict[str, bytes]) -> Dict[str, list]:
    """Validate the four files together. Returns {file: [row dicts sorted by key]} or raises PolicyError."""
    errors: list = []
    for name in FILES:
        if name not in files:
            _err(errors, name, None, "file is missing")
    if errors:
        raise PolicyError(errors)
    rows = {name: _read(name, files[name], errors) for name in FILES}
    if errors:
        raise PolicyError(errors)
    for name, model in ((DEPARTMENTS, Department), (CATEGORIES, Category), (RULES, None), (FIELDS, None)):
        _check_common(name, rows[name], model, errors)

    departments = {r["department_id"]: r["department_name"] for _, r in rows[DEPARTMENTS]}
    categories = {r["category_id"] for _, r in rows[CATEGORIES]}
    fields = {r["field_id"] for _, r in rows[FIELDS]}
    for line, row in rows[FIELDS]:
        _check_field(line, row, errors)

    for line, row in rows[CATEGORIES]:
        dept = row["responsible_department_id"]
        if dept not in departments:
            _err(errors, CATEGORIES, line, f"unknown department {_ref(dept)}")
        elif row["responsible_department"] not in ("", departments[dept]):
            _err(errors, CATEGORIES, line, "responsible_department does not match the directory name")
        if not _positive_int(row["sla_days"]):
            _err(errors, CATEGORIES, line, "sla_days must be a positive whole number")
        if not urgency.normalize(row["default_priority"]):
            _err(errors, CATEGORIES, line, "default_priority is not a known level")
        if "True" in (row["sensitive"], row["identity_hiding"]) and row["auto_resolution_allowed"] == "True":
            _err(errors, CATEGORIES, line, f"protected category {_ref(row['category_id'])} cannot allow auto-resolution")
        for field in filter(None, row.get("required_fields", "").split("|")):
            if field not in fields:
                _err(errors, CATEGORIES, line, f"unknown field {_ref(field)}")
        mode = row.get("evidence_mode", "")
        if mode and mode not in _EVIDENCE_MODES:
            _err(errors, CATEGORIES, line, "evidence_mode must be officer_note or before_after")
        hours = row.get("escalation_hours", "")
        if hours:
            parts = hours.split("|")
            if len(parts) != 2 or not all(_positive_int(p) for p in parts):
                _err(errors, CATEGORIES, line, "escalation_hours must be two positive numbers separated by |")

    for line, row in rows[RULES]:
        if row["category_id"] not in categories:
            _err(errors, RULES, line, f"unknown category {_ref(row['category_id'])}")
        if row["department_id"] not in departments:
            _err(errors, RULES, line, f"unknown department {_ref(row['department_id'])}")
        if not _positive_int(row["sla_days"]):
            _err(errors, RULES, line, "sla_days must be a positive whole number")

    if errors:
        raise PolicyError(errors)
    return {name: sorted((r for _, r in rows[name]), key=lambda r: [r[k] for k in _KEYS[name]]) for name in FILES}


def content_hash(snapshot: Dict[str, list]) -> str:
    """Same policy content gives the same hash, whatever the row order, column order, BOM or line endings."""
    canonical = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _table_snapshot(db: Session) -> Dict[str, list]:
    """The policy as it is in the tables now, recorded as V1 before the first import."""
    def dump(model, columns, key):
        out = []
        for obj in db.query(model).order_by(getattr(model, key)):
            row = {}
            for col in columns:
                value = getattr(obj, col)
                row[col] = "" if value is None else str(value)
            out.append(row)
        return out
    return {DEPARTMENTS: dump(Department, _DEPT_COLUMNS, "department_id"),
            CATEGORIES: dump(Category, _CAT_COLUMNS, "category_id"), RULES: [], FIELDS: []}


def active_version(db: Session) -> Optional[PolicyVersion]:
    return db.query(PolicyVersion).filter(PolicyVersion.is_active.is_(True)).first()


def active_snapshot(db: Session) -> Optional[Dict[str, list]]:
    """The active version's four files, or None when no policy was ever imported."""
    version = active_version(db)
    return json.loads(version.snapshot) if version else None


def _removed(previous: Dict[str, list], new: Dict[str, list]) -> list:
    errors: list = []
    for name, key in ((DEPARTMENTS, "department_id"), (CATEGORIES, "category_id")):
        gone = {r[key] for r in previous[name]} - {r[key] for r in new[name]}
        for value in sorted(gone):
            _err(errors, name, None, f"{_ref(value)} is in the active policy but missing here; "
                                     "existing cases may point to it")
    return errors


def _value(column: str, value: str):
    if column in _BOOL_COLUMNS:
        return value == "True"
    if column == "sla_days":
        return int(value)
    if column == "default_priority":
        return urgency.normalize(value)
    return value


def _upsert(db: Session, model, key: str, columns: tuple, rows: list) -> dict:
    counts = {"added": 0, "changed": 0}
    for row in rows:
        values = {c: _value(c, row[c]) for c in columns}
        obj = db.get(model, row[key])
        if obj is None:
            db.add(model(**values))
            counts["added"] += 1
            continue
        different = {c: v for c, v in values.items() if getattr(obj, c) != v and not (v == "" and getattr(obj, c) is None)}
        for col, v in different.items():
            setattr(obj, col, v)
        counts["changed"] += bool(different)
    db.flush()
    return counts


def _audit(db: Session, actor: str, action: str, record: str, summary: str) -> None:
    db.add(AuditLog(actor=actor[:100], tool_action=action, affected_record=record, summary=summary))


def import_snapshot(db: Session, files: Dict[str, bytes], label: str, actor: str, dry_run: bool = False) -> dict:
    """Validate and activate one snapshot. All or nothing. Commits on success.

    Raises PolicyError (nothing changed; the rejection is written to the audit log unless dry_run).
    """
    try:
        if not re.fullmatch(r"[A-Za-z0-9._\-]{1,30}", label or ""):
            raise PolicyError([{"file": None, "row": None,
                                "cause": "version label must be 1-30 letters, digits, dot, dash or underscore"}])
        snapshot = parse_snapshot(files)
        digest = content_hash(snapshot)
        if db.get_bind().dialect.name == "postgresql":      # one import at a time
            db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
        current = active_version(db)
        if current is not None and current.content_hash == digest:
            db.rollback()
            return {"status": "unchanged", "version": current.label}
        same_label = db.query(PolicyVersion).filter(PolicyVersion.label == label).first()
        if same_label is not None and same_label.content_hash != digest:
            raise PolicyError([{"file": None, "row": None,
                                "cause": f"version {label} already exists with different content"}])
        previous = json.loads(current.snapshot) if current else _table_snapshot(db)
        removed = _removed(previous, snapshot)
        if removed:
            raise PolicyError(removed)

        if current is None:
            if label == "V1":
                raise PolicyError([{"file": None, "row": None, "cause": "V1 is the name of the starting policy"}])
            db.add(PolicyVersion(label="V1", content_hash=content_hash(previous), activated_by="SYSTEM",
                                 snapshot=json.dumps(previous, ensure_ascii=False), is_active=False))
        counts = {"departments": _upsert(db, Department, "department_id", _DEPT_COLUMNS, snapshot[DEPARTMENTS]),
                  "categories": _upsert(db, Category, "category_id", _CAT_COLUMNS, snapshot[CATEGORIES]),
                  "local_rules": len(snapshot[RULES]), "fields": len(snapshot[FIELDS])}
        if dry_run:
            db.rollback()
            return {"status": "valid", "version": label, "changes": counts}
        if current is not None:
            current.is_active = False
        version = same_label or PolicyVersion(label=label, content_hash=digest,
                                              snapshot=json.dumps(snapshot, ensure_ascii=False))
        version.is_active, version.activated_by, version.activated_at = True, actor[:100], _utcnow_naive()
        db.add(version)
        from app.services import policy_apply
        if policy_apply.enabled():
            counts["re_evaluated"] = policy_apply.apply_to_open_cases(
                db, snapshot, actor=actor[:100], version_label=label
            )
        _audit(db, actor, "activate_policy", label, f"Activated policy {label}: {json.dumps(counts)}")
        db.commit()
        return {"status": "activated", "version": label, "changes": counts}
    except PolicyError as exc:
        db.rollback()
        if not dry_run:
            first = exc.errors[0]
            _audit(db, actor, "reject_policy", "policy_import",
                   f"Rejected a policy import with {len(exc.errors)} error(s). First: {first['file']} "
                   f"row {first['row']}: {first['cause']}")
            db.commit()
        raise
    except IntegrityError:
        db.rollback()
        raise PolicyError([{"file": None, "row": None, "cause": "another import ran at the same time; try again"}])
    except Exception:
        db.rollback()
        raise


def version_log(db: Session) -> list:
    return [{"version": v.label, "active": v.is_active, "content_hash": v.content_hash,
             "activated_by": v.activated_by, "activated_at": v.activated_at.isoformat()}
            for v in db.query(PolicyVersion).order_by(PolicyVersion.id)]
