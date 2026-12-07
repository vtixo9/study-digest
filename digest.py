#!/usr/bin/env python3
"""Сводка учёбы в Telegram. Работает в GitHub Actions, без компьютера.

Переменные окружения (в репозитории — через Secrets):
    GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN
    TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
    MODE  — необязательно: morning | evening | weekly (иначе по времени МСК)
"""
import json
import re
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

MSK = timezone(timedelta(hours=3))
WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
SCHEDULE_CAL = "76953ac64c4a43e47d2cf3eefcca1872ec92d9347c4c37e2cfc60b6d1acd2bd6@group.calendar.google.com"

# дополнительные календари: подпись -> id
EXTRA_CALS = {
    "ЛИЧНОЕ":    "d30a1d0ce2dfdfe7667a845bd64f0893c4392e2fcb9bbcb59ed39c35b4f8337e@group.calendar.google.com",
    "Актив":     "a1086941223c21794e2f5087a34c4eb13e9957ac4041b6130467916a647b5de6@group.calendar.google.com",
    "Отработки": "5144bb0cb9c56119c67f79d060f4314c9ac3522708eced1366fc35736397bbd9@group.calendar.google.com",
}

TG_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")


def http(url, data=None, headers=None, method=None):
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def access_token():
    payload = {
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }
    return http("https://oauth2.googleapis.com/token", payload)["access_token"]


def get_events(token, cal_id, start, end):
    q = urllib.parse.urlencode({
        "timeMin": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "timeMax": end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "singleEvents": "true",
        "maxResults": "500",
        "orderBy": "startTime",
    })
    url = f"https://www.googleapis.com/calendar/v3/calendars/{urllib.parse.quote(cal_id, safe='')}/events?{q}"
    try:
        return http(url, headers={"Authorization": f"Bearer {token}"}).get("items", [])
    except Exception as e:
        print(f"calendar error {cal_id}: {e}", file=sys.stderr)
        return []


def ev_start(ev):
    s = ev.get("start", {})
    if "dateTime" in s:
        return datetime.fromisoformat(s["dateTime"]).astimezone(MSK), False
    return datetime.fromisoformat(s["date"]).replace(tzinfo=MSK), True


def build(mode, token):
    now = datetime.now(MSK)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    lines = []

    def add(s=""):
        lines.append(s)

    if mode == "morning":
        add(f"☀️ {now.strftime('%d.%m')}, {WEEKDAYS[now.weekday()]}")
        add()
        pairs = [e for e in get_events(token, SCHEDULE_CAL, today, today + timedelta(days=1))
                 if not (e.get("summary") or "").startswith(("ЗАЧ", "ЭКЗАМ"))]
        if pairs:
            add("Пары сегодня:")
            for p in pairs:
                start, allday = ev_start(p)
                add(f"  {'' if allday else start.strftime('%H:%M')}  {p.get('summary','')}".rstrip())
            add()

        exams = []  # блок сессии убран по просьбе владельца

    elif mode == "evening":
        add(f"🌙 Итоги {now.strftime('%d.%m')}")
        add()
        log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "time-log.csv")
        done_today = []

        # 1) из календаря: задачи, отмеченные выполненными сегодня
        stamp = now.strftime("%Y-%m-%d")
        for e in get_events(token, "primary", today - timedelta(days=7), today + timedelta(days=1)):
            props = (e.get("extendedProperties") or {}).get("private") or {}
            if props.get("dshCompleted") == stamp:
                done_today.append({"task": e.get("summary", ""), "minutes": props.get("dshMinutes", "0")})

        # 2) запасной вариант — локальный журнал (если файл попал в репозиторий)
        if not done_today and os.path.exists(log):
            import csv
            with open(log, encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    if row.get("completed_at", "").startswith(stamp):
                        done_today.append(row)
        if done_today:
            total = sum(int(r["minutes"]) for r in done_today if r.get("minutes", "").isdigit())
            add(f"Сделано: {len(done_today)} задач, {total/60:.1f} ч")
            for r in done_today:
                add(f"  ✅ {r['task']} — {r['minutes']} мин")
        else:
            add("Записей о выполненных задачах нет.")
        add()

    elif mode == "weekly":
        add(f"📊 Разбор недели ({(today - timedelta(days=6)).strftime('%d.%m')} – {today.strftime('%d.%m')})")
        add()
        week_events = get_events(token, "primary", today - timedelta(days=7), today + timedelta(days=1))
        done_week, late, minutes = [], 0, 0
        for e in week_events:
            props = (e.get("extendedProperties") or {}).get("private") or {}
            stamp = props.get("dshCompleted")
            if not stamp:
                continue
            try:
                when = datetime.strptime(stamp, "%Y-%m-%d").date()
            except ValueError:
                continue
            if when < (today - timedelta(days=6)).date():
                continue
            mins = int(props.get("dshMinutes", "0") or 0)
            minutes += mins
            start, _ = ev_start(e)
            if start.date() < when:
                late += 1
            done_week.append((e.get("summary", ""), mins))

        if done_week:
            add(f"Сделано: {len(done_week)} задач, {minutes/60:.1f} ч")
            add(f"Среднее на задачу: {minutes // len(done_week)} мин")
            if late:
                add(f"Закрыто после дедлайна: {late}")
            add()
            for name, mins in sorted(done_week, key=lambda x: -x[1])[:7]:
                add(f"  • {name} — {mins} мин")
        else:
            add("За неделю нет отмеченных задач — журнал пуст.")
        add()

    # дополнительные календари: ЛИЧНОЕ, Актив, Отработки
    for label, cal_id in EXTRA_CALS.items():
        evs = get_events(token, cal_id, today - timedelta(days=14),
                         today + timedelta(days=30))
        shown = []
        for e in evs:
            start, allday = ev_start(e)
            title = (e.get("summary") or "").strip()
            # если в названии уже есть время (18.00 / 11.40) — не дублируем
            tm = "" if allday else start.strftime("%H:%M")
            if re.search(r"\d{1,2}[.:]\d{2}", title):
                tm = ""
            days = (start.date() - today.date()).days
            if days < 0:
                continue                      # прошедшие не показываем
            if mode in ("morning", "weekly") and days > 21:
                continue                      # утренняя сводка — только близкое
            when = "сегодня" if days == 0 else "завтра" if days == 1 else f"через {days} дн."
            shown.append((start, tm, when, title))

        if shown:
            add(f"{label}:")
            for start, tm, when, title in sorted(shown, key=lambda x: x[0]):
                prefix = f"{tm} " if tm else ""
                add(f"  • {prefix}{title} — {when}")
            add()

    skip_colors = ("2", "8")
    upcoming = [e for e in get_events(token, "primary", today, today + timedelta(days=4))
                if e.get("colorId") not in skip_colors]
    overdue = [e for e in get_events(token, "primary", today - timedelta(days=14), today)
               if e.get("colorId") not in skip_colors
               and not (e.get("summary") or "").startswith("Train")]

    if upcoming:
        add(f"Дедлайны (до {(today + timedelta(days=3)).strftime('%d.%m')}):")
        for u in upcoming:
            start, _ = ev_start(u)
            d = (start.date() - today.date()).days
            when = "сегодня" if d == 0 else "завтра" if d == 1 else f"через {d} дн."
            add(f"🔵 {u.get('summary','')} — {when}")
        add()
    if overdue:
        add("Просрочено:")
        for o in overdue:
            start, _ = ev_start(o)
            add(f"⚠️ {o.get('summary','')} — {start.strftime('%d.%m')}")

    return "\n".join(lines).strip() or "Пусто."


def send(text):
    payload = json.dumps({"chat_id": TG_CHAT, "text": text}).encode("utf-8")
    res = http(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", payload,
               {"Content-Type": "application/json; charset=utf-8"})
    if not res.get("ok"):
        raise RuntimeError(f"telegram: {res.get('description')}")


def main():
    mode = os.environ.get("MODE") or ("morning" if datetime.now(MSK).hour < 12 else "evening")
    if not (TG_TOKEN and TG_CHAT):
        print("нет TELEGRAM_TOKEN / TELEGRAM_CHAT_ID", file=sys.stderr)
        return 1
    try:
        token = access_token()
    except Exception as e:
        print(f"ошибка авторизации Google: {e}", file=sys.stderr)
        return 1
    text = build(mode, token)
    print(f"--- {mode} ---\n{text}\n---")
    if os.environ.get("DRY_RUN") == "1":
        print("(dry-run: не отправлено)")
        return 0
    send(text)
    print("отправлено")
    return 0


if __name__ == "__main__":
    sys.exit(main())
