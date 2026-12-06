#!/usr/bin/env python3
"""Автоархивация просроченных задач.

Открытая задача (без цвета), которая просрочена больше чем на STALE_DAYS дней,
красится серым (Graphite) и получает метку dshArchived — перестаёт портить
статистику и попадать в сводки. Обратимо: вернуть цвет в календаре вручную.

Переменные окружения: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET,
GOOGLE_REFRESH_TOKEN. DRY_RUN=1 — только показать, что было бы сделано.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

MSK = timezone(timedelta(hours=3))
STALE_DAYS = int(os.environ.get("STALE_DAYS", "14"))
GREY, DONE = "8", "2"


def http(url, data=None, headers=None, method=None):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def access_token():
    return http("https://oauth2.googleapis.com/token", {
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    })["access_token"]


def main():
    today = datetime.now(MSK).date()
    token = access_token()
    hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}

    q = urllib.parse.urlencode({
        "timeMin": (today - timedelta(days=400)).isoformat() + "T00:00:00Z",
        "timeMax": today.isoformat() + "T23:59:59Z",
        "singleEvents": "true",
        "maxResults": "2500",
    })
    events = http(f"https://www.googleapis.com/calendar/v3/calendars/primary/events?{q}",
                  headers=hdr).get("items", [])

    to_archive = []
    for e in events:
        # архивируем только открытые задачи: у них нет своего цвета.
        # зелёные (сделано), красные (зачёты), серые (уже архив) и тёмно-зелёные не трогаем
        if e.get("colorId"):
            continue
        title = (e.get("summary") or "")
        if title.startswith(("Train", "Flight")) or "ВЫХОДНОЙ" in title.upper():
            continue
        props = (e.get("extendedProperties") or {}).get("private") or {}
        if props.get("dshArchived"):
            continue
        start = e.get("start", {})
        if "date" in start:
            day = datetime.fromisoformat(start["date"]).date()
        elif "dateTime" in start:
            day = datetime.fromisoformat(start["dateTime"]).astimezone(MSK).date()
        else:
            continue
        age = (today - day).days
        if age > STALE_DAYS:
            to_archive.append((e, day, age))

    if not to_archive:
        print("нечего архивировать")
        return 0

    print(f"к архивации: {len(to_archive)}")
    if os.environ.get("DRY_RUN") == "1":
        for e, day, age in to_archive:
            print(f"  {day} ({age} дн.)  {e.get('summary','')}")
        return 0

    ok = 0
    for e, day, age in to_archive:
        body = json.dumps({
            "colorId": GREY,
            "extendedProperties": {"private": {"dshArchived": today.isoformat()}},
        }, ensure_ascii=False).encode("utf-8")
        url = ("https://www.googleapis.com/calendar/v3/calendars/primary/events/"
               + urllib.parse.quote(e["id"], safe=""))
        try:
            http(url, body, hdr, method="PATCH")
            print(f"  архив: {day} {e.get('summary','')}")
            ok += 1
        except Exception as ex:
            print(f"  ошибка: {e.get('summary','')} — {ex}", file=sys.stderr)
    print(f"архивировано: {ok} из {len(to_archive)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())