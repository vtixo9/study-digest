# Политика конфиденциальности / Privacy Policy

**Приложение:** dsh-calendar (Study Digest)
**Владелец:** частное лицо, личное использование
**Контакт:** vadimtixo123@gmail.com

## На русском

Приложение используется одним человеком — своим владельцем — для получения
сводок о личном расписании в Telegram.

**Какие данные обрабатываются**

- события Google Календаря владельца (название, дата, время, место) — только чтение;
- идентификатор чата Telegram для доставки сообщений.

**Где хранятся данные**

- учётные данные (OAuth-секрет и refresh-токен) — в зашифрованных секретах
  GitHub Actions, недоступных третьим лицам;
- сами события календаря не копируются и не сохраняются: они читаются
  в момент формирования сводки и сразу отправляются владельцу.

**Передача третьим лицам**

Данные не передаются, не продаются и не используются для рекламы или аналитики.
Единственный получатель сообщений — сам владелец, в своём Telegram.

**Удаление данных**

Доступ отзывается в любой момент на странице
https://myaccount.google.com/permissions — после этого приложение теряет
доступ к календарю. Секреты удаляются из репозитория GitHub.

## In English

This application is used by a single person, its owner, to receive personal
schedule summaries in Telegram.

**Data processed:** the owner's Google Calendar events (title, date, time,
location, read-only) and a Telegram chat identifier for delivery.

**Data storage:** OAuth credentials are stored in encrypted GitHub Actions
secrets. Calendar events are not copied or retained; they are read at the moment
a summary is generated and delivered to the owner.

**Third parties:** no data is shared, sold, or used for advertising or analytics.

**Deletion:** access can be revoked at any time at
https://myaccount.google.com/permissions

_Последнее обновление: 7 декабря 2026._