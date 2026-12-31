"""Citizens chat, file and read their complaints; a few officers read the queue."""
import os
import uuid

from locust import HttpUser, between, task

MESSAGE = "Deep potholes on the main road near Vazirabad in Nanded causing accidents"


class Citizen(HttpUser):
    weight = 20
    wait_time = between(1, 5)

    def on_start(self):
        r = self.client.post("/api/auth/register", json={"username": f"lt_{uuid.uuid4().hex[:12]}",
                                                         "password": "Load-" + uuid.uuid4().hex[:12]})
        self.ok = r.status_code == 200
        if self.ok:
            self.client.headers["Authorization"] = "Bearer " + r.json()["access_token"]
        self.ref = None

    @task(2)
    def chat_and_file(self):
        if not self.ok:
            return
        r = self.client.post("/api/intake/chat", json={"conversation_history": [], "message": MESSAGE})
        draft = r.json().get("draft") if r.status_code == 200 else None
        if draft:
            r = self.client.post("/api/intake/confirm", json={"draft": draft})
            if r.status_code == 200:
                self.ref = r.json().get("reference_no")

    @task(5)
    def my_cases(self):
        if self.ok:
            self.client.get("/api/my/grievances")

    @task(3)
    def one_case(self):
        if self.ref:
            self.client.get(f"/api/grievances/{self.ref}", name="/api/grievances/[ref]")


class Officer(HttpUser):
    weight = 1
    wait_time = between(1, 3)

    def on_start(self):
        r = self.client.post("/api/auth/login", json={"username": os.getenv("LT_ADMIN_USER", "admin"),
                                                      "password": os.getenv("LT_ADMIN_PASSWORD", ""), "portal": "admin"})
        self.ok = r.status_code == 200
        if self.ok:
            self.client.headers["Authorization"] = "Bearer " + r.json()["access_token"]

    @task
    def queue(self):
        if self.ok:
            self.client.get("/api/grievances?limit=25", name="/api/grievances?limit=25")
