"""Track F tools. Read tools return aggregates only; numbers are rounded here, once."""
from __future__ import annotations

import hashlib

from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from app.agents.contracts import Autonomy, ToolResult, ToolSpec

from . import models, ports

METRICS = ("complaint_count", "avg_resolution_days", "sla_breach_rate", "rating_avg",
           "override_rate")
RATES = ("sla_breach_rate", "override_rate")          # reported as percentages
DIMENSIONS = ("taluka", "category", "status")
PERIODS = ("last_7_days", "last_30_days", "last_90_days", "all")
MAX_ROWS = 20


def _s(values=None):
    return {"type": "string", "enum": list(values)} if values else {"type": "string", "maxLength": 64}


FILTERS = {"type": "object", "additionalProperties": False,
           "properties": {**{d: _s() for d in DIMENSIONS}, "period": _s(PERIODS)}}


def _schema(required, **props):
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}


def valid(value, schema) -> bool:
    """The subset of JSON Schema used in this file."""
    kind = schema["type"]
    if kind == "string":
        return (isinstance(value, str) and len(value) <= schema.get("maxLength", 200)
                and ("enum" not in schema or value in schema["enum"]))
    return (isinstance(value, dict) and set(value) <= set(schema["properties"])
            and set(schema.get("required", [])) <= set(value)
            and all(valid(v, schema["properties"][k]) for k, v in value.items()))


def _rows(ctx, metric, group_by, filters):
    checked = [d for d in DIMENSIONS if d in filters]
    if checked:
        vocab = ports.PORTS.vocabulary(ctx.db)
        if any(filters[d] not in vocab.get(d, []) for d in checked):
            raise ValueError("unknown_filter_value")
    rows = []
    for r in ports.metric(metric)(ctx.db, group_by, dict(filters)):
        value = r["value"]
        if value is None:
            continue
        value = round(value * 100 if metric in RATES else value, 2)
        value = int(value) if value == int(value) else value
        rows.append({"key": str(r["key"]), "value": value, "n": int(r["n"])})
    return rows


def _result(metric, filters, rows, **extra):
    unit = "percent" if metric in RATES else "days" if metric == "avg_resolution_days" else ""
    return ToolResult(ok=True, data={"metric": metric, "unit": unit, "filters": dict(filters),
                                     "rows": rows, **extra})


def _guard(fn):
    def run(ctx, args):
        try:
            return fn(ctx, args)
        except ports.NotWired:
            return ToolResult(ok=False, error="not_wired")
        except ValueError:
            return ToolResult(ok=False, error="bad_args")
        except Exception:
            return ToolResult(ok=False, error="port_error")
    return run


@_guard
def in_metric(ctx, args):
    metric, group_by, filters = args["metric"], args.get("group_by"), args.get("filters", {})
    rows = _rows(ctx, metric, group_by, filters)
    order = args.get("order", "desc")
    rows.sort(key=lambda r: (r["value"], r["key"]), reverse=order == "desc")
    return _result(metric, filters, rows[:MAX_ROWS], group_by=group_by or "",
                   truncated=len(rows) > MAX_ROWS)


@_guard
def in_compare(ctx, args):
    metric, dim, filters = args["metric"], args["dimension"], args.get("filters", {})
    rows = []
    for value in (args["a"], args["b"]):
        found = _rows(ctx, metric, None, {**filters, dim: value})
        rows.append({"key": value, "value": found[0]["value"], "n": found[0]["n"]} if found
                    else {"key": value, "value": None, "n": 0})
    a, b = rows[0]["value"], rows[1]["value"]
    diff = None if a is None or b is None else round(abs(a - b), 2)
    return _result(metric, filters, rows, difference=diff)


@_guard
def in_trend(ctx, args):
    metric, filters = args["metric"], args.get("filters", {})
    rows = sorted(_rows(ctx, metric, args["interval"], filters), key=lambda r: r["key"])
    return _result(metric, filters, rows[-MAX_ROWS:], group_by=args["interval"])


@_guard
def in_explain_hotspot(ctx, args):
    filters = {"taluka": args["taluka"], "period": args.get("period", "last_30_days")}
    rows = _rows(ctx, "complaint_count", "category", filters)
    rows.sort(key=lambda r: (-r["value"], r["key"]))
    return _result("complaint_count", filters, rows[:5], group_by="category")


DIGEST_PARTS = (("Complaints by status", "complaint_count", "status"),
                ("Complaints by taluka", "complaint_count", "taluka"),
                ("SLA breach rate (percent) by taluka", "sla_breach_rate", "taluka"))


@_guard
def in_send_digest(ctx, args):
    """Content is built here from metrics; the only argument is the period label."""
    if ctx.db is None:
        return ToolResult(ok=False, error="no_db")
    lines = ["Weekly grievance digest (last 7 days)"]
    for title, metric, group_by in DIGEST_PARTS:
        rows = _rows(ctx, metric, group_by, {"period": "last_7_days"})
        lines += ["", title] + ([f"  {r['key']}: {r['value']} (n={r['n']})" for r in rows]
                                or ["  no data"])
    body = "\n".join(lines)
    addresses = sorted(set(ports.PORTS.admin_emails(ctx.db)))
    if not addresses:
        return ToolResult(ok=False, error="no_recipients")
    models.ensure_tables(ctx.db)
    sent = duplicate = failed = 0
    for address in addresses:
        key = f"{args['period']}:{hashlib.sha256(address.encode()).hexdigest()}"
        claimed = False
        try:
            with ctx.db.begin_nested():     # claim and enqueue succeed or fail together
                ctx.db.execute(insert(models.digests).values(dedupe_key=key,
                                                             sent_at=ctx.now.isoformat()))
                claimed = True
                ports.PORTS.enqueue_email(ctx.db, address, lines[0], body)
            sent += 1
        except IntegrityError:
            if claimed:
                failed += 1
            else:
                duplicate += 1
        except ports.NotWired:
            return ToolResult(ok=False, error="not_wired")
        except Exception:
            failed += 1
    return ToolResult(ok=not failed, data={"sent": sent, "duplicate": duplicate, "failed": failed},
                      error="send_failed" if failed else None)


def _read(name, description, fn, schema):
    return ToolSpec(name, description, schema, Autonomy.L0_SUGGEST, True, fn,
                    allowed_when_sensitive=True)


READ_TOOLS = (
    _read("in_metric", "One metric, optionally grouped and filtered.", in_metric,
          _schema(["metric"], metric=_s(METRICS), group_by=_s(DIMENSIONS + ("locality",)),
                  order=_s(("asc", "desc")), filters=FILTERS)),
    _read("in_compare", "Compare one metric between two values of a dimension.", in_compare,
          _schema(["metric", "dimension", "a", "b"], metric=_s(METRICS), dimension=_s(DIMENSIONS),
                  a=_s(), b=_s(), filters=FILTERS)),
    _read("in_trend", "One metric by week or month.", in_trend,
          _schema(["metric", "interval"], metric=_s(METRICS), interval=_s(("week", "month")),
                  filters=FILTERS)),
    _read("in_explain_hotspot", "Top complaint categories in a taluka.", in_explain_hotspot,
          _schema(["taluka"], taluka=_s(), period=_s(PERIODS))),
)
SEND_TOOL = ToolSpec("in_send_digest", "Email the weekly digest to administrators.",
                     _schema(["period"], period=_s()), Autonomy.L1_ACT_NOTIFY, False,
                     in_send_digest)
TOOLS = READ_TOOLS + (SEND_TOOL,)
