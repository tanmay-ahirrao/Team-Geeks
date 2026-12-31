"""Shared world for the authorization tests: 7 actors and a few records. Imported by the security tests."""
from account_helpers import junior_without_department, portal_of
import uuid
from fastapi.testclient import TestClient

ROUTINE = {"category_id": "C001", "description": "Minor potholes on Station Road Nanded NEEDLE_ROUTINE", "taluka": "Nanded",
           "locality": "Station Road", "urgency": "MEDIUM", "is_ready_for_confirmation": True}
SENSITIVE = {"category_id": "C017", "description": "Boys tease the girls near the bus stand NEEDLE_SENSITIVE", "taluka": "Degloor",
             "locality": "Bus Stand Area", "urgency": "CRITICAL", "language": "English", "is_ready_for_confirmation": True}
PW = "Passw0rd!x"
DEMO = ("Admin@12345", "Officer@12345")        # published demo passwords; only used here to sign in locally


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


class World:
    def __init__(self, client: TestClient):
        c = self.c = client
        tag = uuid.uuid4().hex[:6]
        self.admin = H(c.post("/api/auth/login", json={"username": "admin", "password": DEMO[0], "portal": "admin"}).json()["access_token"])
        self.offX = H(c.post("/api/auth/login", json={"username": "officer", "password": DEMO[1], "portal": "junior"}).json()["access_token"])     # D001
        self.offY = H(c.post("/api/auth/login", json={"username": "GOV-WSD-002", "password": DEMO[1], "portal": "junior"}).json()["access_token"])  # D002
        junior_without_department(f"nodept_{tag}", PW)
        self.offN = H(c.post("/api/auth/login", json={"username": f"nodept_{tag}", "password": PW, "portal": portal_of(f"nodept_{tag}")}).json()["access_token"])
        self.users = {}
        for n in ("A", "B"):
            r = c.post("/api/auth/register", json={"username": f"cit{n}_{tag}", "password": PW, "full_name": f"Citizen {n} Fullname"})
            setattr(self, "cit" + n, H(r.json()["access_token"])); self.users[n] = r.json()["user"]
        self.ref = c.post("/api/intake/confirm", json={"draft": ROUTINE}, headers=self.citA).json()["reference_no"]
        self.sref = c.post("/api/intake/confirm", json={"draft": SENSITIVE}, headers=self.citA).json()["reference_no"]
        self.actors = {"anonymous": {}, "citizenA": self.citA, "citizenB": self.citB, "officerX": self.offX,
                       "officerY": self.offY, "officerNoDept": self.offN, "admin": self.admin}
