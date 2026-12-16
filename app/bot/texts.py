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

# --- ОБНОВЛЕНО ПО ТЗ: Структура сообщения ---
def alert_text(d: dict, threshold: int) -> str:
    pollutant = d.get("dominant") or "PM2.5/PM10"
    advice = d.get("advice") or "Закройте окна, используйте очиститель воздуха, ограничьте пребывание на улице."
    return (
        f"🚨 <b>Внимание! Качество воздуха в районе «{escape(d['name'])}» ухудшилось.</b>\n\n"
        f"📊 <b>Индекс:</b> {d['aqi']} ({escape(d['label'])})\n"
        f"⚠️ <b>Основной загрязнитель:</b> {pollutant}\n"
        f"🌬️ <b>Контекст:</b> Возможна ночная инверсия или штиль.\n\n"
        f"💡 <b>Рекомендация:</b> {advice}\n\n"
        f"<i>(Порог вашего оповещения: {threshold})</i>"
    )

def clear_text(d: dict) -> str:
    # Гистерезис: сообщение уходит только когда индекс упал ниже порогового буфера
    return (
        f"✅ <b>{escape(d['name'])}</b>: воздух нормализовался!\n"
        f"Индекс упал до {d['aqi']} ({escape(d['label'])}). Можно проветривать помещение."
    )
# ---------------------------------------------

def history_text(name: str, dn: dict) -> str:
    f = lambda v: "—" if v is None else str(v)  # noqa: E731
    return (f"<b>{escape(name)}</b> — за последние 48 ч\n"
            f"☀️ День (09–21): средний AQI {f(dn['day_avg_aqi'])}, максимум {f(dn['day_max_aqi'])}\n"
            f"🌙 Ночь (21–09): средний AQI {f(dn['night_avg_aqi'])}, максимум {f(dn['night_max_aqi'])}")

def eco_route_text(start_name: str, end_name: str, route: dict) -> str:
    waypoints = route.get("waypoints", [])
    avg_aqi = route.get("avg_aqi")
    total_dist = route.get("total_distance_km", 0)
    
    lines = [f"🗺️ <b>Эко-маршрут</b>: {escape(start_name)} → {escape(end_name)}"]
    if avg_aqi is not None:
        lines.append(f"🌬️ Средний AQI по маршруту: <b>{avg_aqi}</b> ({aqi_emoji(avg_aqi)})")
    lines.append(f"📏 Примерное расстояние: <b>{total_dist:.1f}</b> км\n")
    
    lines.append("<b>Точки маршрута:</b>")
    for wp in waypoints:
        if wp["type"] == "start":
            lines.append("🟢 Старт")
        elif wp["type"] == "end":
            lines.append("🏁 Финиш")
        else:
            aqi_str = f" (AQI {wp['aqi']})" if wp.get("aqi") is not None else ""
            lines.append(f"📍 {escape(wp.get('station', 'Промежуточная точка'))}{aqi_str}")
            
    lines.append("\n💡 <i>Совет: Следуйте через зоны с лучшим качеством воздуха, чтобы минимизировать воздействие загрязнений.</i>")
    return "\n".join(lines)

HELP = (
    "Я показываю качество воздуха в районах Новокузнецка (AQI по PM2.5/PM10/NO₂) "
    "и предупреждаю о режиме «Чёрного неба».\n\n"
    "/air — сводка по всем районам\n"
    "/district — подробности по району\n"
    "/history — день и ночь за 48 часов\n"
    "/eco — построить эко-маршрут между районами\n"
    "/stations — список станций и их текущий AQI\n"
    "/subscribe — оповещения о превышении\n"
    "/report — сообщить о выбросе (гражданский контроль)\n"
    "/settings — настройки уведомлений\n"
    "/mysubs — мои подписки\n"
    "/map — открыть карту"
)