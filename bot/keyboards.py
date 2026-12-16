from collections.abc import Iterator, Sequence
from datetime import date as date_cls
from typing import TypeVar

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.callbacks import (
    AdminCB,
    ConfirmCB,
    DayCB,
    FlowCB,
    MasterCB,
    MenuCB,
    ServiceCB,
    SlotCB,
)
from db.models import Master, Service
from services.formatting import (
    encode_date,
    format_date_relative,
    format_price,
    format_time,
)

T = TypeVar("T")


def _btn(text: str, callback: CallbackData) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=callback.pack())


def _chunks(items: Sequence[T], size: int) -> Iterator[list[T]]:
    for index in range(0, len(items), size):
        yield list(items[index : index + size])


def _markup(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu_kb() -> InlineKeyboardMarkup:
    return _markup(
        [
            [
                _btn("Zarezerwuj termin", MenuCB(action="book")),
                _btn("Moje wizyty", MenuCB(action="my")),
            ]
        ]
    )


def services_kb(services: Sequence[Service]) -> InlineKeyboardMarkup:
    rows = [
        [
            _btn(
                f"{service.name} · {service.duration_min} min · {format_price(service.price_pln)}",
                ServiceCB(id=service.id),
            )
        ]
        for service in services
    ]
    rows.append([_btn("Anuluj", FlowCB(action="cancel"))])
    return _markup(rows)


def masters_kb(masters: Sequence[Master]) -> InlineKeyboardMarkup:
    rows = []
    for master in masters:
        label = f"{master.name} · {master.role}" if master.role else master.name
        rows.append([_btn(label, MasterCB(id=master.id))])
    rows.append(
        [
            _btn("Zmień usługę", FlowCB(action="service")),
            _btn("Anuluj", FlowCB(action="cancel")),
        ]
    )
    return _markup(rows)


def days_kb(days: Sequence[date_cls], today: date_cls) -> InlineKeyboardMarkup:
    rows = [
        [
            _btn(format_date_relative(day, today), DayCB(date=encode_date(day)))
            for day in chunk
        ]
        for chunk in _chunks(days, 2)
    ]
    rows.append(
        [
            _btn("Zmień usługę", FlowCB(action="service")),
            _btn("Zmień osobę", FlowCB(action="masters")),
        ]
    )
    rows.append([_btn("Anuluj", FlowCB(action="cancel"))])
    return _markup(rows)


def slots_kb(day: date_cls, slots: Sequence[int]) -> InlineKeyboardMarkup:
    rows = [
        [
            _btn(format_time(start), SlotCB(date=encode_date(day), start=start))
            for start in chunk
        ]
        for chunk in _chunks(slots, 3)
    ]
    rows.append(
        [
            _btn("Inny dzień", FlowCB(action="days")),
            _btn("Anuluj", FlowCB(action="cancel")),
        ]
    )
    return _markup(rows)


def confirm_kb() -> InlineKeyboardMarkup:
    return _markup(
        [
            [_btn("Potwierdź", ConfirmCB(action="ok"))],
            [
                _btn("Zmień godzinę", ConfirmCB(action="time")),
                _btn("Anuluj", ConfirmCB(action="cancel")),
            ],
        ]
    )


def flow_cancel_kb() -> InlineKeyboardMarkup:
    return _markup([[_btn("Anuluj", FlowCB(action="cancel"))]])


def admin_booking_kb(booking_id: int) -> InlineKeyboardMarkup:
    return _markup(
        [[_btn("Odwołaj wizytację", AdminCB(action="cancel", id=booking_id))]]
    )
