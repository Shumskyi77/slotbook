from collections.abc import Iterable

def overlaps(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    return start_a < end_b and start_b < end_a


def iter_slots(work_start: int, work_end: int, duration_min: int) -> list[int]:
    if duration_min <= 0:
        raise ValueError("duration_min must be positive")
    if work_end <= work_start:
        raise ValueError("work_end must be after work_start")
    return list(range(work_start, work_end - duration_min + 1, duration_min))


def is_slot_free(
    start_min: int,
    duration_min: int,
    busy_intervals: Iterable[tuple[int, int]],
) -> bool:
    end_min = start_min + duration_min
    return not any(
        overlaps(start_min, end_min, busy_start, busy_end)
        for busy_start, busy_end in busy_intervals
    )


def available_slots(
    work_start: int,
    work_end: int,
    duration_min: int,
    busy_intervals: Iterable[tuple[int, int]],
    *,
    min_start: int | None = None,
) -> list[int]:
    busy = tuple(busy_intervals)
    result: list[int] = []
    for slot in iter_slots(work_start, work_end, duration_min):
        if min_start is not None and slot < min_start:
            continue
        if is_slot_free(slot, duration_min, busy):
            result.append(slot)
    return result
