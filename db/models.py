from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Service:
    id: int
    name: str
    duration_min: int
    price_pln: int


@dataclass(frozen=True, slots=True)
class Master:
    id: int
    name: str
    role: str


@dataclass(frozen=True, slots=True)
class BookingView:
    id: int
    client_id: int
    client_name: str
    client_phone: str
    service_id: int
    service_name: str
    master_id: int
    master_name: str
    slot_date: str
    start_min: int
    end_min: int
    price_pln: int
    status: str
    reminder_sent: bool
    created_at: str
