# Облачная сводка учёбы

Отправляет сводку в Telegram по расписанию **без участия компьютера**:
GitHub Actions запускает `digest.py` на своей машине, тот читает Google
Календарь и пишет боту.

## Что нужно один раз сделать

### 1. Создать репозиторий

На [github.com/new](https://github.com/new) создай **приватный** репозиторий,
например `study-digest`. Приватный — потому что в Secrets будут лежать токены.

### 2. Загрузить файлы

Из папки `cloud-digest` отправить в репозиторий `digest.py` и `.github/workflows/digest.yml`.

### 3. Добавить Secrets

Settings → Secrets and variables → Actions → **New repository secret**:

| Имя | Откуда взять |
|---|---|
| `GOOGLE_CLIENT_ID` | из `gcp-oauth.keys.json`, поле `installed.client_id` |
| `GOOGLE_CLIENT_SECRET` | оттуда же, `installed.client_secret` |
| `GOOGLE_REFRESH_TOKEN` | из `tokens.json`, поле `normal.refresh_token` |
| `TELEGRAM_TOKEN` | токен @VadimStudyBot |
| `TELEGRAM_CHAT_ID` | `5906639597` |

### 4. Опубликовать OAuth-приложение — критично

В Google Cloud Console: **APIs & Services → OAuth consent screen → Publish app**.

Пока приложение в статусе *Testing*, Google отзывает refresh-токены **через 7 дней**,
и облако перестанет работать каждую неделю. После публикации токен живёт,
пока его не отзовут вручную.

### 5. Проверить

Actions → **Study digest** → **Run workflow** (поле mode можно оставить пустым).
Через ~20 секунд в Telegram придёт сводка.

## Расписание

| Время МСК | Что приходит |
|---|---|
07:30 | пары на день, сессия, дедлайны |
21:30 | что сделано за день, просрочки |

GitHub может задерживать cron на 5–15 минут в часы пик — это нормально.

## Ограничения

- Журнал времени (`time-log.csv`) живёт на компьютере, в облако он не попадает:
  вечерний блок «сделано» там будет пустым, пока файл не окажется в репозитории.
  Дедлайны, пары и сессия работают полностью.
- Часы GitHub Actions в приватном репозитории тратятся из бесплатных 2000 минут
  в месяц; один запуск занимает меньше минуты, то есть примерно 60 минут в месяц.

## Локальная проверка

```powershell
$env:GOOGLE_CLIENT_ID="..."; $env:GOOGLE_CLIENT_SECRET="..."
$env:GOOGLE_REFRESH_TOKEN="..."; $env:TELEGRAM_TOKEN="..."
$env:TELEGRAM_CHAT_ID="5906639597"; $env:DRY_RUN="1"; $env:MODE="morning"
python digest.py
```
