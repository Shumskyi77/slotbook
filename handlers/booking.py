import logging
from datetime import date as date_cls
from datetime import datetime, timedelta
from html import escape as esc
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.callbacks import (
    ConfirmCB,
    DayCB,
    FlowCB,
    MasterCB,
    MenuCB,
    ServiceCB,
    SlotCB,
)
from bot.config import Settings
from bot.keyboards import (
    confirm_kb,
    days_kb,
    flow_cancel_kb,
    main_menu_kb,
    masters_kb,
    services_kb,
    slots_kb,
)
from bot.ui import edit_or_resend
from db.models import Master, Service
from db.repository import Repository, SlotTakenError
from services.formatting import (
    decode_date,
    format_date_long,
    format_lead,
    format_price,
    format_time,
)
from services.notifications import notify_new_booking
from services.slots import available_slots
from services.validation import clean_name, normalize_phone

logger = logging.getLogger(__name__)
router = Router(name="booking")


class BookingStates(StatesGroup):
    service = State()
    master = State()
    day = State()
    time = State()
    name = State()
    phone = State()
    confirm = State()


def _now(config: Settings) -> datetime:
    return datetime.now(ZoneInfo(config.timezone))


def _next_days(hours: dict[int, tuple[int, int]], today: date_cls) -> list[date_cls]:
    days: list[date_cls] = []
    for offset in range(14):
        day = today + timedelta(days=offset)
        if day.weekday() in hours:
            days.append(day)
    return days


async def _stale(callback: CallbackQuery) -> None:
    await callback.answer(
        "Sesja wygasła. Wpisz /start i zacznij jeszcze raz.",
        show_alert=True,
    )


async def _load_booking_context(
    repo: Repository, data: dict
) -> tuple[Service, Master] | None:
    service_id = data.get("service_id")
    master_id = data.get("master_id")
    if service_id is None or master_id is None:
        return None
    service = await repo.get_service(int(service_id))
    master = await repo.get_master(int(master_id))
    if service is None or master is None:
        return None
    return service, master


async def _free_slots(
    repo: Repository,
    config: Settings,
    service: Service,
    master: Master,
    day: date_cls,
) -> list[int]:
    hours = await repo.list_working_hours(master.id)
    window = hours.get(day.weekday())
    if window is None:
        return []
    work_start, work_end = window
    now = _now(config)
    min_start = (
        now.hour * 60 + now.minute + 1 if day == now.date() else None
    )
    busy = await repo.list_busy(master.id, day.isoformat())
    return available_slots(
        work_start,
        work_end,
        service.duration_min,
        busy,
        min_start=min_start,
    )


async def _render_services(
    message: Message, state: FSMContext, repo: Repository
) -> None:
    await state.set_state(BookingStates.service)
    services = await repo.list_services()
    if not services:
        await edit_or_resend(
            message,
            "Nie ma teraz usług do wyboru. Spróbuj później.",
            main_menu_kb(),
        )
        return
    await edit_or_resend(message, "Wybierz usługę:", services_kb(services))


async def _render_masters(
    message: Message,
    state: FSMContext,
    repo: Repository,
    service: Service,
) -> None:
    masters = await repo.list_masters(service.id)
    if not masters:
        services = await repo.list_services()
        await state.set_state(BookingStates.service)
        await edit_or_resend(
            message,
            "Dla tej usługi nie ma teraz dostępnych osób. Wybierz inną usługę.",
            services_kb(services),
        )
        return
    await state.set_state(BookingStates.master)
    await state.update_data(service_id=service.id, master_id=None)
    await edit_or_resend(
        message,
        f"{esc(service.name)} · {service.duration_min} min · "
        f"{format_price(service.price_pln)}\n\nWybierz osobę:",
        masters_kb(masters),
    )


async def _render_days(
    message: Message,
    state: FSMContext,
    repo: Repository,
    config: Settings,
    service: Service,
    master: Master,
) -> None:
    await state.set_state(BookingStates.day)
    await state.update_data(date=None, start_min=None)
    now = _now(config)
    hours = await repo.list_working_hours(master.id)
    days = _next_days(hours, now.date())
    lines = [
        f"{esc(service.name)} u {esc(master.name)} · "
        f"{format_price(service.price_pln)}",
        "",
    ]
    lines.append(
        "Wybierz dzień:"
        if days
        else "W najbliższych dwóch tygodniach brak godzin pracy."
    )
    await edit_or_resend(message, "\n".join(lines), days_kb(days, now.date()))


async def _render_day(
    message: Message,
    state: FSMContext,
    repo: Repository,
    config: Settings,
    service: Service,
    master: Master,
    day: date_cls,
    note: str | None = None,
) -> None:
    slots = await _free_slots(repo, config, service, master, day)
    now = _now(config)
    if slots:
        await state.set_state(BookingStates.time)
        lines = [
            f"{esc(service.name)} u {esc(master.name)}",
            format_date_long(day),
        ]
        if note:
            lines.extend(["", note])
        lines.extend(["", "Wybierz godzinę:"])
        await edit_or_resend(message, "\n".join(lines), slots_kb(day, slots))
        return
    await state.set_state(BookingStates.day)
    hours = await repo.list_working_hours(master.id)
    days = [d for d in _next_days(hours, now.date()) if d != day]
    lines = [
        f"{esc(service.name)} u {esc(master.name)}",
        f"{format_date_long(day)}: brak wolnych terminów.",
    ]
    if note:
        lines.extend(["", note])
    lines.extend(["", "Wybierz inny dzień:"])
    await edit_or_resend(message, "\n".join(lines), days_kb(days, now.date()))


def _summary_text(
    service: Service,
    master: Master,
    day: date_cls,
    start_min: int,
    name: str,
    phone: str,
    config: Settings,
) -> str:
    return (
        "<b>Sprawdź przed potwierdzeniem</b>\n"
        f"Usługa: {esc(service.name)} ({service.duration_min} min)\n"
        f"Osoba: {esc(master.name)}\n"
        f"Termin: {format_date_long(day)}, {format_time(start_min)}\n"
        f"Cena: {format_price(service.price_pln)}\n"
        f"Nazwa: {esc(name)}\n"
        f"Telefon: {esc(phone)}\n"
        f"Salon: {esc(config.business_name)}, {esc(config.business_address)}"
    )


@router.callback_query(MenuCB.filter(F.action == "book"))
async def start_booking(
    callback: CallbackQuery, state: FSMContext, repo: Repository
) -> None:
    await state.clear()
    await _render_services(callback.message, state, repo)
    await callback.answer()


@router.callback_query(ServiceCB.filter())
async def pick_service(
    callback: CallbackQuery,
    callback_data: ServiceCB,
    state: FSMContext,
    repo: Repository,
) -> None:
    service = await repo.get_service(callback_data.id)
    if service is None:
        await callback.answer("Ta usługa nie jest już dostępna.", show_alert=True)
        await _render_services(callback.message, state, repo)
        return
    await _render_masters(callback.message, state, repo, service)
    await callback.answer()


@router.callback_query(MasterCB.filter())
async def pick_master(
    callback: CallbackQuery,
    callback_data: MasterCB,
    state: FSMContext,
    repo: Repository,
    config: Settings,
) -> None:
    data = await state.get_data()
    service_id = data.get("service_id")
    if service_id is None:
        await _stale(callback)
        return
    service = await repo.get_service(int(service_id))
    master = await repo.get_master(callback_data.id)
    if (
        service is None
        or master is None
        or not await repo.master_offers_service(master.id, service.id)
    ):
        await callback.answer(
            "Ta osoba nie prowadzi tej usługi. Wybierz osobę z listy.",
            show_alert=True,
        )
        if service is not None:
            await _render_masters(callback.message, state, repo, service)
        return
    await state.update_data(master_id=master.id)
    await _render_days(callback.message, state, repo, config, service, master)
    await callback.answer()


@router.callback_query(DayCB.filter())
async def pick_day(
    callback: CallbackQuery,
    callback_data: DayCB,
    state: FSMContext,
    repo: Repository,
    config: Settings,
) -> None:
    data = await state.get_data()
    ctx = await _load_booking_context(repo, data)
    if ctx is None:
        await _stale(callback)
        return
    service, master = ctx
    try:
        day = decode_date(callback_data.date)
    except ValueError:
        await callback.answer("Nieprawidłowa data.", show_alert=True)
        return
    now = _now(config)
    if day < now.date():
        await callback.answer("Ten dzień już minął. Wybierz inny.", show_alert=True)
        await _render_days(callback.message, state, repo, config, service, master)
        return
    hours = await repo.list_working_hours(master.id)
    if day.weekday() not in hours:
        await callback.answer("W tym dniu nie ma godzin pracy.", show_alert=True)
        await _render_days(callback.message, state, repo, config, service, master)
        return
    await state.update_data(date=day.isoformat(), start_min=None)
    await _render_day(callback.message, state, repo, config, service, master, day)
    await callback.answer()


@router.callback_query(SlotCB.filter())
async def pick_slot(
    callback: CallbackQuery,
    callback_data: SlotCB,
    state: FSMContext,
    repo: Repository,
    config: Settings,
) -> None:
    data = await state.get_data()
    ctx = await _load_booking_context(repo, data)
    if ctx is None:
        await _stale(callback)
        return
    service, master = ctx
    try:
        day = decode_date(callback_data.date)
    except ValueError:
        await callback.answer("Nieprawidłowa data.", show_alert=True)
        return
    slots = await _free_slots(repo, config, service, master, day)
    start = int(callback_data.start)
    if start not in slots:
        await callback.answer(
            "Ten termin zajął ktoś inny. Lista została odświeżona.",
            show_alert=True,
        )
        await _render_day(
            callback.message,
            state,
            repo,
            config,
            service,
            master,
            day,
            note="Ten termin zajął ktoś inny. Wybierz inną godzinę.",
        )
        return
    await state.update_data(date=day.isoformat(), start_min=start)
    await state.set_state(BookingStates.name)
    await edit_or_resend(
        callback.message,
        f"{esc(service.name)} u {esc(master.name)}\n"
        f"{format_date_long(day)}, {format_time(start)}\n\n"
        "Na jaką nazwę zapisać wizytę? Napisz imię i nazwisko.",
        flow_cancel_kb(),
    )
    await callback.answer()


@router.message(StateFilter(BookingStates.name), F.text, ~F.text.startswith("/"))
async def enter_name(message: Message, state: FSMContext) -> None:
    cleaned = clean_name(message.text or "")
    if cleaned is None:
        await message.answer("Podaj imię i nazwisko (2-80 znaków, bez cyfr).")
        return
    await state.update_data(name=cleaned)
    await state.set_state(BookingStates.phone)
    await message.answer(
        "Podaj numer telefonu do kontaktu. Możesz podać 9 cyfr, "
        "na przykład 501 234 567, albo numer z kierunkowym.",
        reply_markup=flow_cancel_kb(),
    )


@router.message(StateFilter(BookingStates.phone), F.text, ~F.text.startswith("/"))
async def enter_phone(
    message: Message,
    state: FSMContext,
    repo: Repository,
    config: Settings,
) -> None:
    phone = normalize_phone(message.text or "")
    if phone is None:
        await message.answer(
            "Ten numer nie wygląda na poprawny. Przykład: "
            "501 234 567 lub +48 501 234 567."
        )
        return
    data = await state.get_data()
    ctx = await _load_booking_context(repo, data)
    date_raw = data.get("date")
    start_raw = data.get("start_min")
    name = data.get("name")
    if ctx is None or date_raw is None or start_raw is None or name is None:
        await state.clear()
        await message.answer("Sesja wygasła. Wpisz /start i spróbuj jeszcze raz.")
        return
    service, master = ctx
    day = date_cls.fromisoformat(date_raw)
    start_min = int(start_raw)
    await state.update_data(phone=phone)
    await state.set_state(BookingStates.confirm)
    summary = _summary_text(
        service, master, day, start_min, str(name), phone, config
    )
    await message.answer(summary, reply_markup=confirm_kb())


@router.callback_query(ConfirmCB.filter())
async def confirm_booking(
    callback: CallbackQuery,
    callback_data: ConfirmCB,
    state: FSMContext,
    repo: Repository,
    config: Settings,
    bot: Bot,
) -> None:
    if callback.from_user is None:
        await callback.answer()
        return
    action = callback_data.action
    if action == "cancel":
        await state.clear()
        await edit_or_resend(
            callback.message,
            "Rezerwacja anulowana. Wpisz /start, jeśli chcesz zacząć jeszcze raz.",
            main_menu_kb(),
        )
        await callback.answer()
        return
    data = await state.get_data()
    ctx = await _load_booking_context(repo, data)
    date_raw = data.get("date")
    start_raw = data.get("start_min")
    name = data.get("name")
    phone = data.get("phone")
    if (
        ctx is None
        or date_raw is None
        or start_raw is None
        or name is None
        or phone is None
    ):
        await state.clear()
        await _stale(callback)
        return
    service, master = ctx
    day = date_cls.fromisoformat(date_raw)
    start_min = int(start_raw)
    if action == "time":
        await _render_day(callback.message, state, repo, config, service, master, day)
        await callback.answer()
        return
    if action != "ok":
        await callback.answer()
        return
    try:
        booking = await repo.create_booking(
            client_id=callback.from_user.id,
            client_name=str(name),
            client_phone=str(phone),
            service_id=service.id,
            master_id=master.id,
            slot_date=day.isoformat(),
            start_min=start_min,
        )
    except SlotTakenError:
        await callback.answer(
            "Ten termin zajął ktoś inny. Wybierz inny.",
            show_alert=True,
        )
        await _render_day(
            callback.message,
            state,
            repo,
            config,
            service,
            master,
            day,
            note="Ten termin zajął ktoś inny. Wybierz inną godzinę.",
        )
        return
    except ValueError:
        logger.warning(
            "Rejected booking for user %s", callback.from_user.id, exc_info=True
        )
        await state.clear()
        await edit_or_resend(
            callback.message,
            "Nie udało się zapisać wizyty. Wpisz /start i spróbuj jeszcze raz.",
            main_menu_kb(),
        )
        await callback.answer("Nie udało się zapisać wizyty.", show_alert=True)
        return
    await state.clear()
    text = (
        f"<b>Wizyta zapisana, numer #{booking.id}</b>\n"
        f"{esc(booking.service_name)} u {esc(booking.master_name)}\n"
        f"{format_date_long(day)}, {format_time(booking.start_min)} · "
        f"{format_price(booking.price_pln)}\n"
        f"{esc(config.business_name)}, {esc(config.business_address)}\n\n"
        f"Przypomnienie wyślę {format_lead(config.reminder_lead_minutes)} przed wizytą."
    )
    await edit_or_resend(callback.message, text, main_menu_kb())
    await callback.answer("Wizyta zapisana.")
    await notify_new_booking(bot, config, booking)


@router.callback_query(FlowCB.filter())
async def flow_navigation(
    callback: CallbackQuery,
    callback_data: FlowCB,
    state: FSMContext,
    repo: Repository,
    config: Settings,
) -> None:
    action = callback_data.action
    if action == "cancel":
        await state.clear()
        await edit_or_resend(
            callback.message,
            "Rezerwacja anulowana. Wpisz /start, aby wybrać nowy termin.",
            main_menu_kb(),
        )
        await callback.answer()
        return
    data = await state.get_data()
    ctx = await _load_booking_context(repo, data)
    if action == "service":
        await _render_services(callback.message, state, repo)
        await callback.answer()
        return
    if ctx is None:
        await _stale(callback)
        return
    service, master = ctx
    if action == "masters":
        await _render_masters(callback.message, state, repo, service)
    elif action == "days":
        await _render_days(callback.message, state, repo, config, service, master)
    elif action == "slots":
        date_raw = data.get("date")
        if date_raw is None:
            await _render_days(
                callback.message, state, repo, config, service, master
            )
        else:
            day = date_cls.fromisoformat(date_raw)
            await _render_day(
                callback.message, state, repo, config, service, master, day
            )
    await callback.answer()
