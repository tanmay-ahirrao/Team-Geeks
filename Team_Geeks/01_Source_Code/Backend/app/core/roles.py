"""Account roles and role groups. The one place they are defined.

Account roles (users.role) are not the same thing as a complaint's escalation level (grievances.owner_level:
OFFICER | SUPERVISOR | SENIOR_OFFICER). ESCALATION_ACCOUNT_ROLE says which accounts answer for a level.
"""
CITIZEN = "CITIZEN"
WORKER = "WORKER"
JUNIOR = "JUNIOR"
SENIOR = "SENIOR"
ADMIN = "ADMIN"

ROLES = (CITIZEN, WORKER, JUNIOR, SENIOR, ADMIN)
CASE_STAFF = (JUNIOR, SENIOR, ADMIN)         # SENIOR is still limited to SENIOR_ALLOWED_* below
EMAIL_CODE_ROLES = (JUNIOR, SENIOR, ADMIN)   # email-code second step at sign-in
DEPARTMENT_BOUND = (JUNIOR, WORKER)          # an account of this role must be given a department

# sign-in page -> the only role it accepts
PORTALS = {"citizen": CITIZEN, "worker": WORKER, "junior": JUNIOR, "senior": SENIOR, "admin": ADMIN}

ESCALATION_ACCOUNT_ROLE = {"SUPERVISOR": SENIOR, "SENIOR_OFFICER": SENIOR}

# The only signed-in API paths a SENIOR may use until Track 2 adds group scoping. Everything else is refused,
# including routes added later, so a new endpoint cannot leak complaint data by being forgotten.
SENIOR_ALLOWED_PATHS = frozenset({
    "/api/auth/me", "/api/auth/logout", "/api/auth/logout-all", "/api/auth/change-password",
    "/api/me/email", "/api/me/email/request", "/api/me/email/verify",
})

# Complaint routes checked for senior group scope. Add a route here only after checking its scoping.
SENIOR_ALLOWED_ROUTES = frozenset({
    ("GET", "/api/grievances"), ("GET", "/api/grievances/{ref_no}"), ("PATCH", "/api/grievances/{ref_no}/status"),
    ("POST", "/api/field/cases/{ref}/approve"), ("POST", "/api/field/cases/{ref}/send-back"),
    ("GET", "/api/photos/{photo_id}"),
    ("GET", "/api/field/cases/{ref}"), ("POST", "/api/field/cases/{ref}/assign"), ("GET", "/api/field/board"),
    # Track 6 and Track 9, each scoped to the senior's departments
    ("GET", "/api/departments"),
    ("GET", "/api/merges"), ("POST", "/api/incidents/{incident_id}/undo"),
    ("GET", "/api/autonomy/approvals"), ("POST", "/api/approval-requests"),
    ("POST", "/api/autonomy/approvals/{approval_id}/approve"),
    ("POST", "/api/autonomy/approvals/{approval_id}/reject"),
    # Track 7
    ("GET", "/api/transfers"), ("POST", "/api/transfers/{approval_id}/send-back"),
    ("POST", "/api/grievances/{ref_no}/take-over"),
    # Track 8
    ("GET", "/api/grievances/{ref_no}/departments"),
    ("POST", "/api/grievances/{ref_no}/departments/{department_id}/remove"),
    ("POST", "/api/tasks/{task_id}/plan"),
    # Track 13
    ("GET", "/api/dashboard"), ("GET", "/api/notifications"), ("POST", "/api/notifications/read"),
    # Track 12
    ("GET", "/api/worker-flags"), ("POST", "/api/worker-flags/{flag_id}/clear"),   # Track 10
    ("GET", "/api/escalations"), ("POST", "/api/escalations/{review_id}/reject"),     # Track 11
    ("POST", "/api/grievances/{ref_no}/resolution-photo"),
    ("GET", "/api/attention"), ("POST", "/api/attention/{flag_id}/clear"),
})


def portal_accepts(portal, role: str) -> bool:
    return isinstance(portal, str) and PORTALS.get(portal) == role
