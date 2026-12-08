from __future__ import annotations

from html import escape


def aqi_emoji(aqi: int | None) -> str:
    if aqi is None:
        return "⚪"
    for lim, e in ((50, "🟢"), (100, "🟡"), (150, "🟠"), (200, "🔴"), (300, "🟣")):
        if aqi <= lim:
            return e
    return "🟤"


def district_card(d: dict) -> str:
    lines = [f"{aqi_emoji(d['aqi'])} <b>{escape(d['name'])}</b> — AQI <b>{d['aqi'] if d['aqi'] is not None else '—'}</b> ({escape(d['label'])})"]
    if d["black_sky"]:
        lines.append("⚠️ <b>Режим «Чёрного неба»</b>")
    if d["advice"]:
        lines.append(escape(d["advice"]))
    parts = []
    if d["pm25"] is not None:
        parts.append(f"PM2.5 {d['pm25']} мкг/м³")
    if d["pm10"] is not None:
        parts.append(f"PM10 {d['pm10']} мкг/м³")
    if d["no2"] is not None:
        parts.append(f"NO₂ {d['no2']:.0f} мкг/м³")
    if d["bap_pdk"] is not None:
        parts.append(f"бензпирен {d['bap_pdk']} ПДК")
    if parts:
        lines.append("\n" + " · ".join(parts))
    if d.get("gas_interpolated"):
        lines.append("<i>NO₂ и бензпирен — интерполяция по ближайшим постам.</i>")
    return "\n".join(lines)


def city_summary(districts: list[dict]) -> str:
    rows = sorted(districts, key=lambda d: d["aqi"] if d["aqi"] is not None else -1, reverse=True)
    out = ["<b>Качество воздуха в Новокузнецке</b>\n"]
    for d in rows:
        out.append(f"{aqi_emoji(d['aqi'])} {escape(d['name'])}: <b>{d['aqi'] if d['aqi'] is not None else '—'}</b> — {escape(d['label'])}")
    red = [d["name"] for d in rows if d["black_sky"]]
    if red:
        out.append("\n⚠️ Режим «Чёрного неба»: " + ", ".join(escape(n) for n in red))
    return "\n".join(out)


def alert_text(d: dict, threshold: int) -> str:
    return (f"🚨 <b>{escape(d['name'])}: AQI {d['aqi']}</b> (порог {threshold})\n\n"
            f"{district_card(d)}")


def clear_text(d: dict) -> str:
    return f"✅ <b>{escape(d['name'])}</b>: воздух стал лучше, AQI {d['aqi']} ({escape(d['label'])})."


def history_text(name: str, dn: dict) -> str:
    f = lambda v: "—" if v is None else str(v)  # noqa: E731
    return (f"<b>{escape(name)}</b> — за последние 48 ч\n"
            f"☀️ День (09–21): средний AQI {f(dn['day_avg_aqi'])}, максимум {f(dn['day_max_aqi'])}\n"
            f"🌙 Ночь (21–09): средний AQI {f(dn['night_avg_aqi'])}, максимум {f(dn['night_max_aqi'])}")


HELP = (
    "Я показываю качество воздуха в районах Новокузнецка (AQI по PM2.5/PM10/NO₂) "
    "и предупреждаю о режиме «Чёрного неба».\n\n"
    "/air — сводка по всем районам\n"
    "/district — подробности по району\n"
    "/history — день и ночь за 48 часов\n"
    "/subscribe — оповещения о превышении\n"
    "/mysubs — мои подписки\n"
    "/unsubscribe — отписаться\n"
    "/map — открыть карту\n"
    "/feedback текст — отправить отзыв"
)
