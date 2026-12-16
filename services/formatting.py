from datetime import date as date_cls, timedelta

WEEKDAYS_SHORT = ("pon", "wt", "śr", "czw", "pt", "sob", "nd")
WEEKDAYS_FULL = (
    "poniedziałek",
    "wtorek",
    "środa",
    "czwartek",
    "piątek",
    "sobota",
    "niedziela",
)
MONTHS_GENITIVE = (
    "stycznia",
    "lutego",
    "marca",
    "kwietnia",
    "maja",
    "czerwca",
    "lipca",
    "sierpnia",
    "września",
    "października",
    "listopada",
    "grudnia",
)


def format_time(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    return f"{hours:02d}:{mins:02d}"


def format_price(pln: int) -> str:
    return f"{pln} zł"


def format_date_short(day: date_cls) -> str:
    return f"{WEEKDAYS_SHORT[day.weekday()]} {day.day:02d}.{day.month:02d}"


def format_date_long(day: date_cls) -> str:
    return f"{WEEKDAYS_FULL[day.weekday()]}, {day.day} {MONTHS_GENITIVE[day.month - 1]}"


def format_date_relative(day: date_cls, today: date_cls) -> str:
    if day == today:
        return f"dziś, {day.day:02d}.{day.month:02d}"
    if day == today + timedelta(days=1):
        return f"jutro, {day.day:02d}.{day.month:02d}"
    return format_date_short(day)


def format_lead(minutes: int) -> str:
    if minutes % 60 == 0 and minutes > 0:
        hours = minutes // 60
        if hours == 1:
            return "godzinę"
        if 2 <= hours % 10 <= 4 and not 12 <= hours % 100 <= 14:
            return f"{hours} godziny"
        return f"{hours} godzin"
    return f"{minutes} minut"


def encode_date(day: date_cls) -> int:
    return day.year * 10000 + day.month * 100 + day.day


def decode_date(value: int) -> date_cls:
    return date_cls(value // 10000, (value // 100) % 100, value % 100)
