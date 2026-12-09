"""Send alerts to the TEAM's own test group only (Telegram group and/or team mailbox), with an Acknowledge
button and one automatic escalation message when the 48 h acknowledgement window passes.

This is the proposal's notification loop (Section 7.3) run as a closed rehearsal: recipients are fixed by
the team in environment variables on their own machine, never chosen in the browser, and health offices
are never messaged (they keep getting drafts on the Response desk). With no variables set, sending is off.

    LW_TEAM_TELEGRAM_TOKEN     bot token from @BotFather (the team's own bot)
    LW_TEAM_TELEGRAM_CHAT_ID   the team group's chat id (negative number for a group)
    LW_TEAM_EMAIL_TO           team mailbox(es), comma separated
    LW_SMTP_HOST, LW_SMTP_PORT, LW_SMTP_USER, LW_SMTP_PASS   e.g. smtp.gmail.com, 465, Gmail + App Password
    LW_DRY_RUN=1               log what would be sent, send nothing

Every send, acknowledgement and escalation is written to data/live/response_log.jsonl.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import smtplib
from email.message import EmailMessage

from app.config import settings

LIVE = settings.leptowatch_root / "data" / "live"
TAG = "[LeptoWatch TEAM TEST: not sent to any health office]"


def _env(k: str) -> str:
    return (os.environ.get(k) or "").strip()


def config() -> dict:
    tg = bool(_env("LW_TEAM_TELEGRAM_TOKEN") and _env("LW_TEAM_TELEGRAM_CHAT_ID"))
    em = bool(_env("LW_TEAM_EMAIL_TO") and _env("LW_SMTP_HOST") and _env("LW_SMTP_USER") and _env("LW_SMTP_PASS"))
    return {"telegram": tg, "email": em, "enabled": tg or em, "dry_run": bool(_env("LW_DRY_RUN")),
            "audience": "team test group only (set on the team laptop); health offices get drafts"}


def _tg(method: str, payload: dict) -> dict:
    import httpx
    r = httpx.post(f"https://api.telegram.org/bot{_env('LW_TEAM_TELEGRAM_TOKEN')}/{method}", json=payload, timeout=30)
    js = r.json()
    if not js.get("ok"):
        raise RuntimeError(f"Telegram {method}: {js.get('description', r.status_code)}")
    return js.get("result")


def _email(subject: str, text: str) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = f"{subject} [team test]", _env("LW_SMTP_USER"), _env("LW_TEAM_EMAIL_TO")
    msg.set_content(f"{TAG}\n\n{text}")
    with smtplib.SMTP_SSL(_env("LW_SMTP_HOST"), int(_env("LW_SMTP_PORT") or 465), timeout=30) as s:
        s.login(_env("LW_SMTP_USER"), _env("LW_SMTP_PASS"))
        s.send_message(msg)


def send(rdhs: str, issue_week: str, subject: str, text: str, channels: list[str]) -> dict:
    from app.services import respond_service as rs

    cfg = config()
    sent, errors = [], []
    for ch in channels:
        if not cfg.get(ch):
            errors.append(f"{ch}: not configured on this machine")
            continue
        try:
            if cfg["dry_run"]:
                sent.append({"channel": ch, "dry_run": True})
            elif ch == "telegram":
                m = _tg("sendMessage", {"chat_id": _env("LW_TEAM_TELEGRAM_CHAT_ID"), "text": f"{TAG}\n\n{text}"[:4000],
                                        "reply_markup": {"inline_keyboard": [[{"text": "Acknowledge",
                                                                               "callback_data": f"ack|{issue_week}|{rdhs}"[:64]}]]}})
                sent.append({"channel": ch, "message_id": m.get("message_id")})
            else:
                _email(subject, text)
                sent.append({"channel": ch})
        except Exception as e:  # noqa: BLE001
            errors.append(f"{ch}: {e}")
    for s in sent:
        rs.act({"action": "team_sent", "rdhs": rdhs, "issue_week": issue_week, "user": "LeptoWatch (team test)",
                "detail": {k: str(v) for k, v in s.items()}})
    return {"ok": bool(sent) and not errors, "sent": sent, "errors": errors}


def _mask(v: str) -> str:
    return "not set" if not v else (v[:2] + "…" + v[-3:] if len(v) > 6 else "set")


def dry_run(rdhs: str, issue_week: str, subject: str, text: str, ack_hours: int = 48) -> dict:
    """T4 notification dry run: build exactly what a team-group send would post, and send NOTHING.

    Works with or without credentials (no network call is made at all). Recipients are only ever the
    team's own group from the LW_TEAM_* variables; health offices are never addressees. The rehearsal is
    logged as action team_dry_run so the audit trail shows that nothing left the machine."""
    from app.services import respond_service as rs

    cfg = config()
    esc = (f"ESCALATION: {rdhs} alert for week {issue_week} was not acknowledged within {ack_hours} h. "
           "In real use this goes to the Epidemiology Unit.")
    out = {
        "sent": False, "network_calls": 0, "issue_week": issue_week, "rdhs": rdhs,
        "audience": "team test group only; health offices get drafts on the Response desk, never a send",
        "channels": [
            {"channel": "telegram", "configured": cfg["telegram"],
             "to": f"team Telegram group (chat id {_mask(_env('LW_TEAM_TELEGRAM_CHAT_ID'))})",
             "text": f"{TAG}\n\n{text}"[:4000], "button": "Acknowledge",
             "callback": f"ack|{issue_week}|{rdhs}"[:64]},
            {"channel": "email", "configured": cfg["email"],
             "to": f"team mailbox ({_mask(_env('LW_TEAM_EMAIL_TO'))})",
             "subject": f"{subject} [team test]", "text": f"{TAG}\n\n{text}"},
        ],
        "escalation_after_hours": ack_hours,
        "escalation_text": f"{TAG}\n\n{esc}",
        "note": "Dry run: nothing was sent and no network call was made. A real rehearsal send needs the LW_TEAM_* "
                "variables on the team laptop and goes only to the team's own group.",
    }
    rs.act({"action": "team_dry_run", "rdhs": rdhs, "issue_week": issue_week, "user": "LeptoWatch (dry run)",
            "detail": {"sent": "nothing", "channels": ",".join(c["channel"] for c in out["channels"])}})
    return out


# ------------------------------------------------------------------ acknowledgement and escalation
def _offset_path():
    return LIVE / "telegram_offset.json"


def poll_acks() -> int:
    """Read Acknowledge presses from the team group and log them. Returns how many were logged."""
    from app.services import respond_service as rs

    if not config()["telegram"] or config()["dry_run"]:
        return 0
    off = json.loads(_offset_path().read_text()).get("offset", 0) if _offset_path().exists() else 0
    ups = _tg("getUpdates", {"offset": off, "timeout": 0, "allowed_updates": ["callback_query"]})
    n = 0
    for u in ups:
        off = max(off, u["update_id"] + 1)
        q = u.get("callback_query") or {}
        parts = str(q.get("data", "")).split("|")
        if len(parts) == 3 and parts[0] == "ack":
            who = (q.get("from") or {}).get("first_name", "team member")
            rs.act({"action": "acknowledge", "rdhs": parts[2], "issue_week": parts[1], "user": f"{who} (Telegram, team test)",
                    "detail": {"via": "telegram"}})
            try:
                _tg("answerCallbackQuery", {"callback_query_id": q["id"], "text": f"Acknowledged: {parts[2]}. Logged."})
            except Exception:  # noqa: BLE001
                pass
            n += 1
    LIVE.mkdir(parents=True, exist_ok=True)
    _offset_path().write_text(json.dumps({"offset": off}))
    return n


def escalate_overdue() -> list[str]:
    """Once per alert: if it was sent to the team group, is still not acknowledged and the 48 h window has
    passed, post one escalation message to the team group and log the escalation."""
    from app.services import respond_service as rs

    if not config()["enabled"]:
        return []
    d = rs.desk()
    if not d["overdue"]:
        return []
    log = rs._read_jsonl("response_log.jsonl")
    done = []
    for r in d["rows"]:
        mine = [x for x in log if x.get("rdhs") == r["rdhs"] and x.get("issue_week") == d["issue_week"]]
        if r["state"] != "new" or not any(x["action"] == "team_sent" for x in mine):
            continue
        text = (f"ESCALATION: {r['rdhs']} {r['model_tier']} alert for week {d['issue_week']} was not acknowledged within "
                f"{d['ack_hours']} h. In real use this goes to the Epidemiology Unit.")
        ch = [c for c in ("telegram", "email") if config()[c]]
        try:
            if not config()["dry_run"]:
                if "telegram" in ch:
                    _tg("sendMessage", {"chat_id": _env("LW_TEAM_TELEGRAM_CHAT_ID"), "text": f"{TAG}\n\n{text}"})
                if "email" in ch:
                    _email(f"LeptoWatch escalation: {r['rdhs']}", text)
        except Exception as e:  # noqa: BLE001
            text += f" (send failed: {e})"
        rs.act({"action": "escalate", "rdhs": r["rdhs"], "issue_week": d["issue_week"], "user": "LeptoWatch (auto, team test)",
                "detail": {"to": "Epidemiology Unit (team-group rehearsal)", "auto": "48 h passed"}})
        done.append(r["rdhs"])
    return done


def tick_time() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")
