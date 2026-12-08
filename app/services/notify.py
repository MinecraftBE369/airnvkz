"""Логика оповещений: уведомляем при пересечении порога вверх и при улучшении.

Subscription.last_level используется как флаг состояния: 1 — подписчик уже оповещён
о превышении и ещё не получил «отбой», 0 — всё спокойно.
Гистерезис (HYSTERESIS) защищает от «дребезга» вокруг порога.
"""
from __future__ import annotations

HYSTERESIS = 10


def decide(alerted: int, aqi: int | None, threshold: int) -> str | None:
    """Возвращает 'alert', 'clear' или None."""
    if aqi is None:
        return None
    if not alerted and aqi >= threshold:
        return "alert"
    if alerted and aqi < threshold - HYSTERESIS:
        return "clear"
    return None
