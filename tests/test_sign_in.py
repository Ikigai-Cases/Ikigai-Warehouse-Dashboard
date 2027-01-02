"""Everything needs a sign-in, a new route included; the executive dashboard's read gives counts only. No database."""
import base64
import contextlib
import datetime as dt
import hashlib
import os
import sys
import urllib.parse

os.environ["DATABASE_URL"] = "postgresql://nobody@localhost.localdomain/none"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import read_api as A          # noqa: E402
import work_sign_in as W      # noqa: E402

FAILS = []


def check(name, ok):
    print(("  ok  " if ok else "FAIL  ") + name)
    FAILS.extend([] if ok else [name])


def refuse():
    raise AssertionError("the database was reached")


A.connect = refuse
c = A.app.test_client()
for rule in A.app.url_map.iter_rules():
    if rule.rule in A.OPEN_PATHS or rule.rule.startswith("/static/"):
        continue
    for m in rule.methods - {"HEAD", "OPTIONS"}:
        r = c.open(rule.rule, method=m, json={} if m == "POST" else None)
        shut = b"Continue with Google" in r.data and b"/warehouse" not in r.data if rule.rule == "/" else r.status_code == 401
        check(f"signed out: {m} {rule.rule} is shut", shut)
check("no other website may read it", "Access-Control-Allow-Origin" not in c.get("/").headers)

r = c.get("/auth/start?next=/")
q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(r.location).query).items()}
trip = r.headers["Set-Cookie"].split(";")[0]
check("the button goes to the Marketing App", r.location.startswith(W.HUB + "?") and q["app"] == "warehouse")
asked = []


def hub(self, code, proof):
    asked.append((code, proof))
    return "jeff@ikigaicases.com"


W.WorkSignIn._ask = hub
c2 = A.app.test_client(use_cookies=False)
check("a made-up return is refused", c2.get("/auth/back?code=x&s=" + "a" * 43).status_code == 400 and not asked)
check("the wrong state is refused", c2.get("/auth/back?code=x&s=" + "a" * 43, headers={"Cookie": trip}).status_code == 400 and not asked)
r = c2.get(f"/auth/back?code=x&s={q['s']}", headers={"Cookie": trip})
mine = next(h for h in r.headers.getlist("Set-Cookie") if h.startswith("ik_work="))
check("signed in, for 30 days, and back at the page", r.status_code == 302 and r.location == "/" and "HttpOnly; Secure" in mine)
check("the secret matches the hash it sent", base64.urlsafe_b64encode(hashlib.sha256(asked[0][1].encode()).digest()).decode().rstrip("=") == q["c"])
me = {"Cookie": mine.split(";")[0]}
check("signed in: the dashboard opens", b"chart.umd" in c2.get("/", headers=me).data)
check("a changed cookie is refused", c2.get("/roster", headers={"Cookie": me["Cookie"][:-2] + "zz"}).status_code == 401)
check("another service's cookie is refused", A.SIGN_IN.who(W.WorkSignIn("reuse", "x").session("a@b.c")[0].split(";")[0]) is None)
real, W.time.time = W.time.time, lambda: real() + 31 * 86400
check("it ends after 30 days", c2.get("/roster", headers=me).status_code == 401)
W.time.time = real
check("never on to another site", all(W.here(x) == "/" for x in ("//evil.example", "https://evil.example", "/\\evil", "/auth/start", "/a\nb")))


class Cur:
    def execute(self, sql, *_):
        self.sql = sql

    def fetchone(self):
        now = dt.datetime.now(dt.timezone.utc)
        return ("open_order",) if "to_regclass" in self.sql else (7, 1, 2, now) if "required_ship_date" in self.sql else (9, 999.5, 3, 2, 88.0, now, 1, 1, 1)

    def fetchall(self):
        now = dt.datetime.now(dt.timezone.utc)
        return ([("#IC1", now, 50, "pending", False, None, 1, 2.0)] if "ASC NULLS LAST LIMIT 50" in self.sql
                else [(now.date(), 12)] if "orders_shipped" in self.sql else [])

    __enter__ = lambda s: s
    __exit__ = lambda *a: None


class Conn:
    cursor = lambda s, **k: Cur()


A.connect = lambda: contextlib.nullcontext(Conn())
got = c2.get("/outstanding?shipped=1").get_json()
check("the executive dashboard gets its counts, and only those", set(got) == {"ready", "on_hold", "snapshot_at", "to_ship", "shipped"} and got["to_ship"]["orders"] == 7)
check("a person gets all of it", c2.get("/outstanding?shipped=1", headers=me).get_json()["oldest"][0]["order"] == "#IC1")
print(f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
