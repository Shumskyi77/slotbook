import logging
from datetime import date as date_cls
from html import escape as esc

from aiogram import Bot

from bot.config import Settings
from bot.keyboards import admin_booking_kb
from db.models import BookingView
from services.formatting import (
    format_date_long,
    format_date_relative,
    format_price,
    format_time,
)

logger = logging.getLogger(__name__)


def admin_new_booking_text(booking: BookingView) -> str:
    day = date_cls.fromisoformat(booking.slot_date)
    return (
        f"<b>Nowa wizyta #{booking.id}</b>\n"
        f"Klient: {esc(booking.client_name)}, {esc(booking.client_phone)}\n"
        f"Usługa: {esc(booking.service_name)}, {format_price(booking.price_pln)}\n"
        f"Osoba: {esc(booking.master_name)}\n"
        f"Termin: {format_date_long(day)}, {format_time(booking.start_min)}"
    )


async def notify_new_booking(bot: Bot, config: Settings, booking: BookingView) -> None:
    admins = config.admin_ids
    if not admins:
        logger.warning("No ADMIN_CHAT_IDS configured; booking %s not delivered", booking.id)
        return
    text = admin_new_booking_text(booking)
    for chat_id in admins:
        try:
            await bot.send_message(
                chat_id,
                text,
                reply_markup=admin_booking_kb(booking.id),
            )
        except Exception:
            logger.exception(
                "Failed to notify admin %s about booking %s", chat_id, booking.id
            )


def client_cancelled_text(booking: BookingView, today: date_cls) -> str:
    day = date_cls.fromisoformat(booking.slot_date)
    return (
        f"<b>Wizyta #{booking.id} odwołana</b>\n"
        f"{esc(booking.service_name)} u {esc(booking.master_name)}, "
        f"{format_date_relative(day, today)}, {format_time(booking.start_min)}.\n"
        "Jeśli chcesz, wybierz nowy termin: /start"
    )


async def notify_client_cancelled(
    bot: Bot, booking: BookingView, today: date_cls
) -> None:
    try:
        await bot.send_message(booking.client_id, client_cancelled_text(booking, today))
    except Exception:
        logger.exception(
            "Failed to notify client %s about cancelled booking %s",
            booking.client_id,
            booking.id,
        )
