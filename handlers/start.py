import logging
from datetime import date as date_cls
from datetime import datetime
from html import escape as esc
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.callbacks import MenuCB
from bot.config import Settings
from bot.keyboards import main_menu_kb
from bot.ui import edit_or_resend
from db.repository import Repository
from services.formatting import format_date_relative, format_lead, format_time

logger = logging.getLogger(__name__)
router = Router(name="start")


def _menu_text(config: Settings) -> str:
    return (
        f"<b>{esc(config.business_name)}</b>\n"
        f"{esc(config.business_address)}\n\n"
        "Rezerwacja: wybierasz usługę, osobę i godzinę.\n"
        f"Przypomnienie wyślę {format_lead(config.reminder_lead_minutes)} przed wizytą."
    )


async def _my_text(repo: Repository, config: Settings, client_id: int) -> str:
    today = datetime.now(ZoneInfo(config.timezone)).date()
    bookings = await repo.list_client_upcoming(client_id, today.isoformat())
    if not bookings:
        return "Nie masz zaplanowanych wizyt.\n\nWpisz /start, aby wybrać termin."
    lines = ["<b>Twoje nadchodzące wizyty</b>"]
    for booking in bookings:
        day = date_cls.fromisoformat(booking.slot_date)
        lines.append("")
        lines.append(
            f"#{booking.id} · {format_date_relative(day, today)}, "
            f"{format_time(booking.start_min)}\n"
            f"{esc(booking.service_name)} u {esc(booking.master_name)}"
        )
    lines.append("")
    lines.append(f"{esc(config.business_name)}, {esc(config.business_address)}")
    return "\n".join(lines)


@router.message(CommandStart())
async def start_command(
    message: Message, state: FSMContext, config: Settings
) -> None:
    await state.clear()
    await message.answer(_menu_text(config), reply_markup=main_menu_kb())


@router.message(Command("help"))
async def help_command(message: Message, config: Settings) -> None:
    await message.answer(
        "Polecenia:\n"
        "/start - rezerwacja i menu\n"
        "/my - moje nadchodzące wizyty\n"
        "/cancel - przerwij rezerwację\n\n"
        f"{esc(config.business_name)}, {esc(config.business_address)}"
    )


@router.message(Command("cancel"))
async def cancel_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Rezerwacja przerwana. Wpisz /start, aby wybrać termin.",
        reply_markup=main_menu_kb(),
    )


@router.message(Command("my"))
async def my_command(
    message: Message, repo: Repository, config: Settings
) -> None:
    if message.from_user is None:
        return
    text = await _my_text(repo, config, message.from_user.id)
    await message.answer(text, reply_markup=main_menu_kb())


@router.callback_query(MenuCB.filter(F.action == "my"))
async def my_bookings_callback(
    callback: CallbackQuery, repo: Repository, config: Settings
) -> None:
    if callback.from_user is None:
        await callback.answer()
        return
    text = await _my_text(repo, config, callback.from_user.id)
    await edit_or_resend(callback.message, text, main_menu_kb())
    await callback.answer()
