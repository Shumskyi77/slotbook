import asyncio
import logging
from datetime import date as date_cls
from datetime import datetime, timedelta
from html import escape as esc
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from bot.config import Settings
from db.models import BookingView
from db.repository import Repository
from services.formatting import format_date_relative, format_time

logger = logging.getLogger(__name__)


def slot_starts_at(booking: BookingView, tz: ZoneInfo) -> datetime:
    day = date_cls.fromisoformat(booking.slot_date)
    hours, minutes = divmod(booking.start_min, 60)
    return datetime(day.year, day.month, day.day, hours, minutes, tzinfo=tz)


def find_due_bookings(
    bookings: list[BookingView],
    now: datetime,
    lead_minutes: int,
    tz: ZoneInfo,
) -> list[BookingView]:
    horizon = now + timedelta(minutes=lead_minutes)
    due: list[BookingView] = []
    for booking in bookings:
        if booking.status != "confirmed" or booking.reminder_sent:
            continue
        starts_at = slot_starts_at(booking, tz)
        if now < starts_at <= horizon:
            due.append(booking)
    return due


def reminder_text(
    booking: BookingView, now: datetime, config: Settings
) -> str:
    day = date_cls.fromisoformat(booking.slot_date)
    return (
        "<b>Przypomnienie o wizycie</b>\n"
        f"{esc(booking.service_name)} u {esc(booking.master_name)}, "
        f"{format_date_relative(day, now.date())} o {format_time(booking.start_min)}.\n"
        f"{esc(config.business_name)}, {esc(config.business_address)}"
    )


async def reminder_loop(bot: Bot, repo: Repository, config: Settings) -> None:
    tz = ZoneInfo(config.timezone)
    while True:
        try:
            now = datetime.now(tz)
            horizon = now + timedelta(minutes=config.reminder_lead_minutes)
            day_count = (horizon.date() - now.date()).days + 1
            dates = [
                (now.date() + timedelta(days=offset)).isoformat()
                for offset in range(day_count)
            ]
            candidates = await repo.list_confirmed_for_dates(dates)
            for booking in find_due_bookings(
                candidates, now, config.reminder_lead_minutes, tz
            ):
                try:
                    await bot.send_message(
                        booking.client_id,
                        reminder_text(booking, now, config),
                    )
                except (TelegramForbiddenError, TelegramBadRequest):
                    logger.warning(
                        "Reminder for booking %s cannot be delivered, marking as sent",
                        booking.id,
                    )
                    await repo.mark_reminder_sent(booking.id)
                    continue
                except Exception:
                    logger.exception(
                        "Reminder delivery failed for booking %s", booking.id
                    )
                    continue
                await repo.mark_reminder_sent(booking.id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Reminder iteration failed")
        await asyncio.sleep(config.reminder_poll_seconds)
