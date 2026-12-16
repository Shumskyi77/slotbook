# SlotBook

Telegram booking bot for small Warsaw service businesses: barbers, clinics, studios.
A client picks a service, a staff member and a free slot, then confirms. Admins get a
notification with a cancel button, and the client gets a reminder 2 hours before the
visit.

## Stack

Python 3.11 · aiogram 3 · SQLite (aiosqlite) · Docker. All handlers are async.

## How booking works

1. `/start` opens the menu. "Zarezerwuj termin" starts the flow, "Moje wizyty" lists
   upcoming bookings.
2. Inline buttons with callback data walk through service, staff member, day, hour,
   name and phone, then a confirmation screen. The flow state is kept in aiogram FSM.
3. Available hours come from `working_hours` minus booked intervals. A slot is not
   offered if it overlaps any confirmed booking, including bookings for a different
   service duration.
4. Double-booking is protected in two layers: the repository checks for overlapping
   confirmed bookings inside a lock, and SQLite enforces a partial unique index on
   `bookings(master_id, slot_date, start_min) WHERE status = 'confirmed'`.
5. On confirmation each admin chat gets a message with the booking details and a
   "Odwołaj wizytację" button. Cancelling sets the status to `cancelled`, frees the
   slot and notifies the client.
6. A background task checks every `REMINDER_POLL_SECONDS` for confirmed bookings
   starting within `REMINDER_LEAD_MINUTES` and sends a reminder once. If the client
   blocked the bot, the row is still marked as reminded so the loop does not repeat.
7. Unexpected errors are logged and answered with a short message; the bot keeps
   polling.

## Quick start

Requires Python 3.11 or newer.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then open Telegram:

1. Write to `@BotFather`, create a bot, copy the token into `BOT_TOKEN` in `.env`.
   Do not commit `.env`; it is gitignored.
2. Write to `@userinfobot` to get your numeric Telegram id and put it in
   `ADMIN_CHAT_IDS`. Use commas for several admins; group chat ids are negative.
3. Start the bot:

```bash
python -m bot
```

On the first start the bot creates `slotbook.db` and inserts demo data for
"Barber Mokotowska 12": four services, two staff members and their working hours.
Set `SEED_DEMO=false` to skip the demo data; tables are created anyway. To match a
real business, edit `db/seed.py` or the SQLite tables directly. Slots are computed
from `working_hours`, `master_services` and `services.duration_min`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

`tests/test_slots.py` covers slot generation, interval overlaps, past-slot filtering
and the database double-booking protection (repository check, partial unique index
and free slot after cancellation).

## Docker

```bash
docker build -t slotbook .
docker run -d --name slotbook \
  --env-file .env \
  -e DB_PATH=/data/slotbook.db \
  -v slotbook-data:/data \
  slotbook
```

The image runs as an unprivileged user and stores the database in `/data`.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `BOT_TOKEN` | required | Token from @BotFather |
| `ADMIN_CHAT_IDS` | empty | Comma separated chat ids for new booking alerts |
| `BUSINESS_NAME` | `Barber Mokotowska 12` | Name shown to clients |
| `BUSINESS_ADDRESS` | `ul. Mokotowska 12, Warszawa` | Address shown to clients |
| `DB_PATH` | `slotbook.db` | SQLite file path (`/data/slotbook.db` in Docker) |
| `TIMEZONE` | `Europe/Warsaw` | Timezone for today checks and reminders |
| `REMINDER_LEAD_MINUTES` | `120` | How long before a visit to send a reminder |
| `REMINDER_POLL_SECONDS` | `60` | Reminder loop interval |
| `SEED_DEMO` | `true` | Insert demo data into an empty database |
| `LOG_LEVEL` | `INFO` | Root logging level |

## Architecture

```
bot/          entry point, config, inline keyboards, callback data, UI helper
handlers/     start/my commands, booking FSM flow, admin cancel callback
services/     pure slot logic, formatting, validation, notifications, reminder loop
db/           SQLite schema, models, repository, demo seed
tests/        pytest suite for slot logic and booking protection
```
