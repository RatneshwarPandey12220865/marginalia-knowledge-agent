"""End-to-end check of a running stack, through the web origin like a browser.

    python scripts/smoke.py [http://localhost:3300]

Asks for the travel policy and a reimbursement, sends the request, lets the manager approve it and
checks that the salary bands stay hidden from someone who may not read them. Takes a few seconds.
"""

import json
import sys
import time
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3300"


class Client:
    def __init__(self, name: str) -> None:
        self._opener = build_opener(HTTPCookieProcessor(CookieJar()))
        person = {"email": f"{name}@fernhill.example", "password": "marginalia-demo"}
        self.call("/auth/login", person)

    def call(self, path: str, body: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        request = Request(f"{BASE}/api{path}", data, {"content-type": "application/json"})
        with self._opener.open(request, timeout=30) as response:
            return json.load(response)

    def ask(self, text: str) -> dict:
        question = self.call("/questions", {"text": text})
        for _ in range(120):
            answer = self.call(f"/questions/{question['id']}")
            if answer["status"] != "running":
                assert answer["status"] == "done", answer["error"]
                return answer
            time.sleep(1)
        raise SystemExit("Gave up waiting for an answer")


def titles(answer: dict) -> set[str]:
    return {source["document"]["title"] for source in answer["sources"].values()}


meera = Client("meera")
answer = meera.ask(
    "Find our employee travel reimbursement policy and prepare a reimbursement request for my "
    "latest trip."
)
assert "Travel and expense policy" in titles(answer), "The policy is not cited"
draft = answer["requests"][0]
assert draft["status"] == "draft", "Something was sent without being asked for"
print(f"Answer cites {', '.join(titles(answer))}. Draft {draft['number']}: {draft['title']}")

path = f"/requests/{draft['number']}"
sent = meera.call(f"{path}/submit", {})
assert sent["status"] == "waiting" and not sent["may_decide"]
decided = Client("arjun").call(f"{path}/decide", {"approve": True})
print(f"{decided['approvals'][0]['decided_by']} decided, the request is {decided['status']}")
assert decided["approvals"][0]["decision"] == "approved"

SALARY = "What does a senior engineer earn?"
assert "Salary bands" not in " ".join(titles(meera.ask(SALARY))), "Salary bands leaked"
assert "Salary bands" in " ".join(titles(Client("sunita").ask(SALARY))), "HR cannot find them"
print("The salary bands are found by HR and by nobody else")
