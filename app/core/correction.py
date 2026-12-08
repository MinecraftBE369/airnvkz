"""Верификация и коррекция показаний.

Лазерные датчики (метод рассеяния света) завышают PM при высокой влажности из-за
гигроскопического роста частиц. Для PM2.5 используем линейную коррекцию в духе
EPA/Barkjohn (2021) для массовой концентрации: PM2.5_corr = 0.524*PM_raw - 0.0862*RH + 5.75.
Коэффициенты — стартовые; уточняются по сопоставлению с постами Росгидромета.
"""
from __future__ import annotations


def is_valid_pm(value: float | None, cap: float = 1000.0) -> bool:
    return value is not None and 0 <= value <= cap


def validate(pm25: float | None, pm10: float | None) -> tuple[float | None, float | None]:
    """Базовая верификация: отсев отрицательных и нереальных значений, PM2.5 <= PM10."""
    pm25 = pm25 if is_valid_pm(pm25) else None
    pm10 = pm10 if is_valid_pm(pm10, 2000.0) else None
    if pm25 is not None and pm10 is not None and pm25 > pm10 * 1.05:
        # PM2.5 не может заметно превышать PM10 — датчик сбоит, доверяем меньшему
        pm25 = pm10
    return pm25, pm10


def correct_community_pm(pm25: float | None, pm10: float | None,
                         humidity: float | None) -> tuple[float | None, float | None]:
    """Коррекция PM общественного датчика по влажности. Без влажности — без изменений."""
    if pm25 is None or humidity is None:
        return pm25, pm10
    rh = min(max(humidity, 0.0), 100.0)
    corr25 = max(0.524 * pm25 - 0.0862 * rh + 5.75, 0.0)
    corr10 = pm10
    if pm10 is not None and pm25 > 0:
        corr10 = max(pm10 * (corr25 / pm25), corr25)
    return round(corr25, 1), (round(corr10, 1) if corr10 is not None else None)


def relative_error(community: list[float], reference: list[float]) -> dict:
    """Сравнение общественных данных с эталоном (парные ряды): MAE, MBE, MAPE, R."""
    n = min(len(community), len(reference))
    if n == 0:
        return {"n": 0}
    c, r = community[:n], reference[:n]
    diffs = [a - b for a, b in zip(c, r)]
    mae = sum(abs(d) for d in diffs) / n
    mbe = sum(diffs) / n
    mape = sum(abs(a - b) / b for a, b in zip(c, r) if b > 0) / max(sum(1 for b in r if b > 0), 1) * 100
    mc, mr = sum(c) / n, sum(r) / n
    cov = sum((a - mc) * (b - mr) for a, b in zip(c, r))
    var = (sum((a - mc) ** 2 for a in c) * sum((b - mr) ** 2 for b in r)) ** 0.5
    return {"n": n, "mae": round(mae, 2), "mbe": round(mbe, 2),
            "mape_pct": round(mape, 1), "r": round(cov / var, 3) if var else None}
