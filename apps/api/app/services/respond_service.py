"""The Monday response desk for the Regional Epidemiologist (proposal Sections 2 and 7.3).

* desk()      districts that need attention this week, their contacts, and the state of each alert
              (new, acknowledged, escalated, closed), with message drafts in the proposal's format
              (tier, rule, top reasons, data age).
* team_notify.send() (optional) sends the alert to the team's own test group with an Acknowledge button;
              health offices are never messaged by the server.
* act()       records what the user did: acknowledge, escalate, a message drafted or shared, a
              checklist step, an outcome (real surge / false alarm). Nothing is ever sent by the
              server: messages are drafts that the user sends from their own phone or mail.
* ledger()    the forecast ledger: each week's issued forecast is committed with a SHA-256 hash that
              chains to the previous entry, so nobody can quietly change a forecast after the cases
              are known. verify() recomputes the chain.

Everything is population-level. Nothing here assesses an individual or recommends a treatment.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
from typing import Any

from fastapi import HTTPException

from app.config import settings

LIVE = settings.leptowatch_root / "data" / "live"
CONTACTS = settings.leptowatch_root / "data" / "contacts" / "rdhs_contacts.json"
ACK_HOURS = 48          # proposal: alerts must be acknowledged, escalating to the Epidemiology Unit if not
_lock = threading.Lock()
ACTIONS = {"acknowledge", "escalate", "close", "message_drafted", "message_shared", "checklist", "outcome", "note", "team_sent", "team_dry_run"}
RANK = {"Warning": 3, "Advisory": 2, "Watch": 1, "Unverified": 1, "None": 0}

# the three weekly decisions the proposal names for the Regional Epidemiologist
DECISIONS = [
    {"key": "phi_visits", "label": "Prioritise PHI field visits and farmer-organisation sessions in the most exposed MOH areas"},
    {"key": "campaign", "label": "Time the district prevention campaign to land before field preparation peaks"},
    {"key": "hospitals", "label": "Tell district hospitals to prepare for a rise in admissions"},
    {"key": "verify", "label": "Confirm the latest counts with MOH offices (e-surveillance returns)"},
]


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _read_jsonl(name: str) -> list[dict]:
    p = LIVE / name
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def _append_jsonl(name: str, row: dict) -> None:
    LIVE.mkdir(parents=True, exist_ok=True)
    with open(LIVE / name, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _contacts_path():
    """The contact list is private and never in git. Looked for, in order: LW_CONTACTS_PATH, the local
    data/contacts/ file (laptop), then a Render Secret File named rdhs_contacts.json."""
    import os
    from pathlib import Path
    cands = [os.environ.get("LW_CONTACTS_PATH"), CONTACTS, "/etc/secrets/rdhs_contacts.json",
             settings.leptowatch_root / "rdhs_contacts.json"]
    for c in cands:
        if c and Path(c).is_file():
            return Path(c)
    return None


def contacts() -> dict:
    import os
    from pathlib import Path
    p = _contacts_path()
    if p is None:
        return {"national": [], "areas": [], "status": "contacts file missing"}
    book = json.loads(p.read_text(encoding="utf-8"))
    for a in book.get("areas", []):                     # the page expects lists, even where a field is absent
        a.setdefault("phones", [])
        a.setdefault("sources", [])
    resolved = p.resolve()
    configured = os.environ.get("LW_CONTACTS_PATH")
    if configured and resolved == Path(configured).resolve():
        book["source"] = "LW_CONTACTS_PATH"
    elif resolved == CONTACTS.resolve():
        book["source"] = "local private file"
    elif resolved == Path("/etc/secrets/rdhs_contacts.json").resolve():
        book["source"] = "Render Secret File"
    elif resolved == (settings.leptowatch_root / "rdhs_contacts.json").resolve():
        book["source"] = "server root fallback"
    else:
        book["source"] = "other configured path"
    return book


def _n(x) -> str:
    return "-" if x is None else f"{x:.0f}"


def _message(a: dict, now: dict, contact_name: str) -> dict:
    win = f"{now['target_window']['start']} to {now['target_window']['end']}"
    tier = a["tier"] if a["tier"] != "Unverified" else f"Unverified (model view: {a['model_tier']})"
    reasons = "; ".join(a.get("reasons", [])[:3]) or "seasonal pattern"
    ages = ", ".join(f"{k} {v['age_days']} days" for k, v in now["inputs"].items()
                     if v.get("used_by_model") and v.get("age_days") is not None)
    subject = f"LeptoWatch {a['tier']}: {a['rdhs']}, leptospirosis outlook {win}"
    body = (f"To: {contact_name}\n"
            f"LeptoWatch weekly outlook, issued Monday {now['issue_week']}\n\n"
            f"District: {a['rdhs']}\nTier: {tier}\nRule: {a.get('model_rule') or a.get('rule') or '-'}\n"
            f"Chance reported cases exceed the usual level for {win}: {round(100 * (a['pE'] or 0))}%\n"
            f"Expected cases (80% range): {_n(a['lo'])} to {_n(a['hi'])}\n"
            f"Main reasons: {reasons}\nData age: {ages}\n\n"
            "Please review and acknowledge. This is a population-level research prototype outlook, not "
            "approved for operational use and not clinical advice; decisions rest with the RE/MOH.")
    sms = (f"LeptoWatch {a['model_tier']} {a['rdhs']} {win}: {round(100 * (a['pE'] or 0))}% chance above usual, "
           f"expect {_n(a['lo'])}-{_n(a['hi'])} cases. Reasons: {reasons}. Research prototype; please review.")
    return {"subject": subject, "body": body, "sms": sms[:320]}


def desk() -> dict:
    from app.services.finals_service import finals_service
    now = finals_service.now()
    log = _read_jsonl("response_log.jsonl")
    book = contacts()
    by_area = {c["rdhs"]: c for c in book.get("areas", [])}
    try:
        from app.services.disease_service import disease_engine
        multi = {m["rdhs"]: [k for k in m["flagged"] if k != "leptospirosis"] for m in disease_engine.matrix()["areas"]}
    except Exception:  # noqa: BLE001
        multi = {}
    issue = now["issue_week"]
    rows = []
    for a in now["areas"]:
        if a["model_tier"] == "None" and a["tier"] != "Unverified":
            continue
        mine = [x for x in log if x.get("rdhs") == a["rdhs"] and x.get("issue_week") == issue]
        state = "new"
        for x in mine:
            if x["action"] in ("acknowledge", "escalate", "close"):
                state = {"acknowledge": "acknowledged", "escalate": "escalated", "close": "closed"}[x["action"]]
        done = sorted({x.get("detail", {}).get("key") for x in mine if x["action"] == "checklist"} - {None})
        c = by_area.get(a["rdhs"], {})
        rows.append({**a, "state": state, "checklist_done": done, "other_diseases": multi.get(a["rdhs"], []),
                     "contact": c, "message": _message(a, now, c.get("office") or f"RDHS {a['rdhs']}"),
                     "events": mine[-6:]})
    rows.sort(key=lambda r: (-RANK.get(r["model_tier"], 0), -(r["pE"] or 0)))
    issued = dt.datetime.fromisoformat(issue + "T08:00:00")
    due = issued + dt.timedelta(hours=ACK_HOURS)
    return {"issue_week": issue, "target_window": now["target_window"], "data_ok": now["data_ok"],
            "problems": now["problems"], "inputs": now["inputs"], "tier_counts": now["tier_counts"],
            "ack_due": due.isoformat(timespec="minutes"), "ack_hours": ACK_HOURS,
            "overdue": dt.datetime.now() > due, "rows": rows, "decisions": DECISIONS,
            "national": book.get("national", []), "contacts_source": book.get("source"), "contacts_national_count": len(book.get("national", [])), "contacts_rdhs_count": len(book.get("areas", [])), "contacts_status": book.get("status"),
            "contacts_checked_on": book.get("checked_on"), "log": log[-40:][::-1],
            "ledger": ledger_summary(), "sending": _sending(), "scope": "Population-level outlook only. Never assesses an individual or recommends treatment."}


def _sending() -> dict:
    try:
        from app.services.team_notify import config
        return config()
    except Exception:  # noqa: BLE001
        return {"enabled": False}


def act(body: dict) -> dict:
    action = str(body.get("action", ""))
    if action not in ACTIONS:
        raise HTTPException(400, f"Unknown action '{action}'")
    row = {"at": _now(), "action": action, "rdhs": body.get("rdhs"), "issue_week": body.get("issue_week"),
           "user": str(body.get("user") or "Regional Epidemiologist (demo)")[:80],
           "detail": body.get("detail") or {}, "simulated": True}
    with _lock:
        _append_jsonl("response_log.jsonl", row)
    return {"ok": True, "logged": row}


# ------------------------------------------------------------------ forecast ledger
def _hash(entry: dict) -> str:
    core = {k: entry[k] for k in ("issue_week", "committed_at", "forecasts", "prev_hash")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def commit_forecast() -> dict:
    """Commit this week's forecasts to the ledger (once per issue week)."""
    from app.services.finals_service import finals_service
    now = finals_service.now()
    with _lock:
        chain = _read_jsonl("forecast_ledger.jsonl")
        if any(e["issue_week"] == now["issue_week"] for e in chain):
            return {"ok": True, "already_committed": True, **ledger_summary()}
        entry = {"issue_week": now["issue_week"], "committed_at": _now(),
                 "forecasts": [{"rdhs": a["rdhs"], "tier": a["model_tier"], "pE": a["pE"], "mu": a["mu"],
                                "lo": a["lo"], "hi": a["hi"]} for a in now["areas"]],
                 "prev_hash": chain[-1]["hash"] if chain else "0" * 64}
        entry["hash"] = _hash(entry)
        _append_jsonl("forecast_ledger.jsonl", entry)
    return {"ok": True, "already_committed": False, **ledger_summary()}


def verify() -> dict:
    chain = _read_jsonl("forecast_ledger.jsonl")
    prev = "0" * 64
    for i, e in enumerate(chain):
        if e.get("prev_hash") != prev or _hash(e) != e.get("hash"):
            return {"ok": False, "entries": len(chain), "broken_at": i, "issue_week": e.get("issue_week")}
        prev = e["hash"]
    return {"ok": True, "entries": len(chain)}


def ledger_summary() -> dict:
    chain = _read_jsonl("forecast_ledger.jsonl")
    v = verify()
    return {"entries": [{"issue_week": e["issue_week"], "committed_at": e["committed_at"], "hash": e["hash"],
                         "prev_hash": e["prev_hash"], "n": len(e["forecasts"]),
                         "alerts": sum(f["tier"] != "None" for f in e["forecasts"])} for e in chain[-8:]][::-1],
            "valid": v["ok"], "count": len(chain)}
