#!/usr/bin/env python3
"""Сводка учёбы в Telegram. Работает в GitHub Actions, без компьютера.

Переменные окружения (в репозитории — через Secrets):
    GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN
    TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
    MODE  — необязательно: morning | evening | weekly (иначе по времени МСК)
"""
import json
import re
import html as _html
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

# задачи — из основного календаря, дедлайны — из отдельного
TASKS_CAL = "primary"
DEADLINES_CAL = "54ebe4a25ac3fa170fbd106d37c603ac4ee1bd0360dea4a24d2f65429055372e@group.calendar.google.com"
PLAN_CAL = "8a2152c23e638591caee76f17ecea15784d3310dc2044c27650e4a3b62ae36a4@group.calendar.google.com"

MARK_PLAN = "📋"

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


# цветовые маркеры пар — как colorId в календаре
# 11 = красный (лабораторные), 10 = зелёный (лекции), 1 = синий (упражнения)
CLASS_MARK = {"11": "🔴", "10": "🟢", "1": "🔵"}
DEFAULT_CLASS_MARK = "⚪"

# маркеры блоков
MARK_PERSONAL = "🟣"   # личное — фиолетовый кружок
MARK_TASKS = "🟦"      # задачи РАДИК — синий квадрат
MARK_RETAKE = "⏳"     # отработки
MARK_DEADLINE = "🟠"   # дедлайны


def esc(s):
    return _html.escape(s or '', quote=False)


def class_mark(ev):
    return CLASS_MARK.get(str(ev.get("colorId") or ""), DEFAULT_CLASS_MARK)


def short_room(loc):
    """'408, Лабораторный корпус' -> '408L'; '423а, Лабораторный корпус' -> '423аL'."""
    if not loc:
        return ""
    m = re.match(r"^([^,]+),\s*(.+)$", loc.strip())
    if not m:
        return loc.strip()
    room, building = m.group(1).strip(), m.group(2).strip().lower()
    letters = {"центральный": "C", "лабораторный": "L", "бизнес": "B", "первый": "F"}
    for key, letter in letters.items():
        if key in building:
            return f"{room} {letter}"
    return room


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
            add("📚 <b>Пары сегодня</b>")
            for p in pairs:
                start, allday = ev_start(p)
                room = short_room(p.get("location", ""))
                tm = "" if allday else start.strftime("%H:%M")
                line = f"{class_mark(p)} <b>{tm}</b> {esc(p.get('summary',''))}" if tm else f"{class_mark(p)} {esc(p.get('summary',''))}"
                if room:
                    line += f" — <i>{room}</i>"
                add(line)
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

    # дополнительные календари
    MARKERS = {"ЛИЧНОЕ": MARK_PERSONAL, "Отработки": MARK_RETAKE}
    HEADERS = {"ЛИЧНОЕ": "ЛИЧНОЕ", "Отработки": "Отработки", "Актив": "Актив"}

    for label, cal_id in EXTRA_CALS.items():
        if label == "Актив":
            continue                       # по просьбе владельца не показываем
        evs = get_events(token, cal_id, today, today + timedelta(days=30))
        shown = []
        week_end = today + timedelta(days=(6 - today.weekday()) + 1)   # до воскресенья включительно

        for e in evs:
            start, allday = ev_start(e)
            if start.date() < today.date():
                continue
            # отработки — только текущая неделя (до воскресенья)
            if label == "Отработки" and start >= week_end:
                continue
            title = (e.get("summary") or "").strip()
            tm = "" if allday else start.strftime("%H:%M")
            if re.search(r"\d{1,2}[.:]\d{2}", title):
                tm = ""
            days = (start.date() - today.date()).days
            when = "сегодня" if days == 0 else "завтра" if days == 1 else f"через {days} дн."
            shown.append((start, tm, when, title))

        if not shown:
            continue

        marker = MARKERS.get(label, "•")
        add(f"{marker} <b>{HEADERS.get(label, label)}</b>")
        for start, tm, when, title in sorted(shown, key=lambda x: x[0]):
            prefix = f"<b>{tm}</b> " if tm else ""
            add(f"• {prefix}{esc(title)} — <i>{when}</i>")
        add()

    # ПЛАН — рабочие блоки на сегодня из календаря «План»
    plan_events = [e for e in get_events(token, PLAN_CAL, today, today + timedelta(days=1))]
    if plan_events:
        add(f"{MARK_PLAN} <b>План на сегодня</b>")
        for p in sorted(plan_events, key=lambda x: ev_start(x)[0]):
            start, allday = ev_start(p)
            end = start + timedelta(minutes=105)
            if p.get("end", {}).get("dateTime"):
                end = datetime.fromisoformat(p["end"]["dateTime"]).astimezone(MSK)
            mins = int((end - start).total_seconds() / 60)
            add(f"• <b>{start.strftime('%H:%M')}–{end.strftime('%H:%M')}</b> "
                f"{esc(p.get('summary',''))} <i>({mins} мин)</i>")
        add()

    # ЗАДАЧИ — из календаря РАДИК, на сегодня
    skip_colors = ("2", "8")
    today_tasks = [e for e in get_events(token, TASKS_CAL, today, today + timedelta(days=1))
                   if e.get("colorId") not in skip_colors
                   and not (e.get("summary") or "").startswith("Train")]
    if today_tasks:
        add(f"{MARK_TASKS} <b>Задачи на сегодня</b>")
        for t in sorted(today_tasks, key=lambda x: ev_start(x)[0]):
            add(f"• {esc(t.get('summary',''))}")
        add()

    # ДЕДЛАЙНЫ — из календаря «дед лайны», на 3 дня вперёд
    deadlines = [e for e in get_events(token, DEADLINES_CAL, today, today + timedelta(days=4))
                 if e.get("colorId") not in skip_colors]
    if deadlines:
        add(f"{MARK_DEADLINE} <b>Дедлайны</b> (3 дня)")
        for u in sorted(deadlines, key=lambda x: ev_start(x)[0]):
            start, _ = ev_start(u)
            d = (start.date() - today.date()).days
            when = "сегодня" if d == 0 else "завтра" if d == 1 else f"через {d} дн."
            add(f"• {esc(u.get('summary',''))} — <i>{when}</i>")
        add()

    # просроченные задачи — отдельно
    overdue = [e for e in get_events(token, TASKS_CAL, today - timedelta(days=14), today)
               if e.get("colorId") not in skip_colors
               and not (e.get("summary") or "").startswith("Train")]
    if overdue:
        add("⚠️ <b>Просрочено</b>")
        for o in sorted(overdue, key=lambda x: ev_start(x)[0]):
            start, _ = ev_start(o)
            add(f"• {esc(o.get('summary',''))} — <i>{start.strftime('%d.%m')}</i>")

    return "\n".join(lines).strip() or "Пусто."


def send(text):
    payload = json.dumps({"chat_id": TG_CHAT, "text": text,
                          "parse_mode": "HTML",
                          "disable_web_page_preview": True}).encode("utf-8")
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

