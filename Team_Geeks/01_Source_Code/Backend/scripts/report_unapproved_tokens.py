"""List complaints that share another complaint's token without an officer's approval. Report only.

    python -m scripts.report_unapproved_tokens

Nothing is changed. A token belongs to the report that started its group (or whose database id is the
token's serial). Anyone else holding it needs a CONFIRMED membership in a group that has that token.
Sensitive cases are counted, never listed.
"""
from app.db.models import Grievance, Incident, IncidentMember
from app.db.session import SessionLocal
from app.services.clustering import is_sensitive_case
from app.services.token_service import parse_token


def find_unapproved_tokens(db):
    """Returns (rows, number of sensitive cases left out). Reads only."""
    holders = {}
    for g in db.query(Grievance).filter(Grievance.incident_token.isnot(None)).order_by(Grievance.id).all():
        holders.setdefault(g.incident_token, []).append(g)
    rows, hidden, cache = [], 0, {}
    for token, cases in holders.items():
        if len(cases) < 2:
            continue
        roots = {i.root_grievance_id for i in db.query(Incident).filter(Incident.incident_token == token).all()}
        serial = parse_token(token).get("serial")
        owner = (next((g for g in cases if g.reference_no in roots), None)
                 or next((g for g in cases if g.id == serial), None))
        for g in cases:
            if g is owner:
                continue
            members = (db.query(IncidentMember, Incident).join(Incident, IncidentMember.incident_id == Incident.id)
                       .filter(IncidentMember.grievance_id == g.reference_no, Incident.incident_token == token).all())
            if any(m.status == "CONFIRMED" for m, _ in members):
                continue
            if is_sensitive_case(g, db, cache):
                hidden += 1
                continue
            rows.append({
                "reference_no": g.reference_no,
                "token": token,
                "owner": owner.reference_no if owner and not is_sensitive_case(owner, db, cache) else "-",
                "incident_id": members[-1][1].id if members else "-",
                "member_status": members[-1][0].status if members else "NO_MEMBERSHIP",
            })
    return rows, hidden


def main() -> None:
    with SessionLocal() as db:
        rows, hidden = find_unapproved_tokens(db)
        print(f"{len(rows)} ticket(s) share a token without officer approval")
        for r in rows:
            print(f"  {r['reference_no']}: token {r['token']}  owner {r['owner']}  "
                  f"incident {r['incident_id']}  member {r['member_status']}")
        if hidden:
            print(f"{hidden} sensitive case(s) also share a token and are not listed")
        print("Report only: no data was changed.")


if __name__ == "__main__":
    main()
