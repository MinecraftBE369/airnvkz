const state = { districts: [], stations: [], scale: [], sel: null, hours: 48, chart: null };
const layers = { poly: L.layerGroup(), st: L.layerGroup(), heat: null };
const $ = (id) => document.getElementById(id);

const map = L.map("map", { zoomControl: true }).setView([53.775, 87.17], 11);
L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}", {
  maxZoom: 19,
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(map);
layers.poly.addTo(map); layers.st.addTo(map);

const fmt = (v, d = 0) => (v == null ? "—" : Number(v).toFixed(d));
const darkText = (c) => c === "#e6c200";
const api = (p) => fetch(p).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });

function colorFor(aqi) {
  const c = state.scale.find((s) => aqi <= s.hi) || state.scale[state.scale.length - 1];
  return c ? c.color : "#9aa0a6";
}

function renderList() {
  const ul = $("districts"); ul.innerHTML = "";
  [...state.districts].sort((a, b) => (b.aqi ?? -1) - (a.aqi ?? -1)).forEach((d) => {
    const li = document.createElement("li");
    li.className = d.slug === state.sel ? "sel" : "";
    li.innerHTML = `<span class="chip ${darkText(d.color) ? "dark" : ""}" style="background:${d.color}">${fmt(d.aqi)}</span>
      <span class="nm">${d.name}</span><span class="lb">${d.label}</span>`;
    li.onclick = () => select(d.slug, true);
    ul.appendChild(li);
  });
  const red = state.districts.filter((d) => d.black_sky);
  const b = $("banner");
  if (red.length) { b.hidden = false; b.textContent = `Режим «Чёрного неба»: ${red.map((d) => d.name).join(", ")}`; }
  else b.hidden = true;
}

function renderPolys() {
  layers.poly.clearLayers();
  state.districts.forEach((d) => {
    const p = L.polygon(d.polygon, { color: d.color, weight: d.slug === state.sel ? 3.5 : 1.5, fillColor: d.color, fillOpacity: 0.32 });
    p.bindTooltip(`<b>${d.name}</b><br>AQI ${fmt(d.aqi)} · ${d.label}`, { sticky: true });
    p.on("click", () => select(d.slug, false));
    layers.poly.addLayer(p);
  });
}

function renderStations() {
  layers.st.clearLayers();
  state.stations.forEach((s) => {
    const m = L.circleMarker([s.lat, s.lon], {
      radius: s.kind === "official" ? 9 : 6, color: s.kind === "official" ? "#111" : "#fff",
      weight: s.kind === "official" ? 2.5 : 1.5, fillColor: s.color, fillOpacity: 0.95,
    });
    m.bindPopup(`<div class="pop"><b>${s.name}</b><br>${s.district} · ${s.kind === "official" ? "официальный пост" : "общественный датчик"}<br>
      AQI <b>${fmt(s.aqi)}</b><br>PM2.5 ${fmt(s.pm25, 1)} · PM10 ${fmt(s.pm10, 1)} мкг/м³${s.no2 != null ? `<br>NO₂ ${fmt(s.no2, 1)} мкг/м³` : ""}${s.bap_pdk != null ? `<br>Бензпирен ${fmt(s.bap_pdk, 1)} ПДК` : ""}</div>`);
    layers.st.addLayer(m);
  });
}

function hexToRgb(h) { const n = parseInt(h.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; }
function aqiRgb(v) {
  const sc = state.scale; const stops = sc.map((s) => [(s.lo + s.hi) / 2, hexToRgb(s.color)]);
  if (v <= stops[0][0]) return stops[0][1];
  for (let i = 1; i < stops.length; i++) if (v <= stops[i][0]) {
    const [a, ca] = stops[i - 1], [b, cb] = stops[i], t = (v - a) / (b - a);
    return ca.map((x, k) => Math.round(x + (cb[k] - x) * t));
  }
  return stops[stops.length - 1][1];
}

async function renderHeat() {
  if (layers.heat) { map.removeLayer(layers.heat); layers.heat = null; }
  if (!$("l-heat").checked) return;
  const g = await api("/api/grid?nx=40&ny=40");
  if (!g.values || !g.values.length) return;
  const cv = document.createElement("canvas"); cv.width = g.nx; cv.height = g.ny;
  const ctx = cv.getContext("2d"), img = ctx.createImageData(g.nx, g.ny);
  for (let j = 0; j < g.ny; j++) for (let i = 0; i < g.nx; i++) {
    const [r, gg, b] = aqiRgb(g.values[j][i]), o = ((g.ny - 1 - j) * g.nx + i) * 4;
    img.data.set([r, gg, b, 255], o);
  }
  ctx.putImageData(img, 0, 0);
  const [a, b, c, d] = g.bbox;
  layers.heat = L.imageOverlay(cv.toDataURL(), [[a, b], [c, d]], { opacity: 0.5, interactive: false }).addTo(map);
  layers.heat.bringToBack?.();
}

const nightBands = {
  id: "nightBands",
  beforeDatasetsDraw(chart) {
    const { ctx, chartArea: ca, scales: { x } } = chart; const pts = chart.$points || [];
    ctx.save(); ctx.fillStyle = getComputedStyle(document.body).getPropertyValue("--night") || "rgba(0,0,0,.1)";
    pts.forEach((p, i) => {
      if (p.local_hour >= 9 && p.local_hour < 21) return;
      const x0 = x.getPixelForValue(i - 0.5), x1 = x.getPixelForValue(i + 0.5);
      ctx.fillRect(Math.max(x0, ca.left), ca.top, Math.min(x1, ca.right) - Math.max(x0, ca.left), ca.bottom - ca.top);
    });
    ctx.restore();
  },
};

async function renderDetail() {
  const d = state.districts.find((x) => x.slug === state.sel);
  if (!d) return;
  $("detail").hidden = false;
  const badge = $("d-aqi"); badge.textContent = fmt(d.aqi); badge.style.background = d.color; badge.style.color = darkText(d.color) ? "#222" : "#fff";
  $("d-name").textContent = d.name; $("d-label").textContent = d.label;
  $("d-advice").textContent = d.advice; $("d-desc").textContent = d.description;
  const w = d.weather;
  $("d-metrics").innerHTML = [
    ["PM2.5", `${fmt(d.pm25, 1)} мкг/м³`], ["PM10", `${fmt(d.pm10, 1)} мкг/м³`],
    ["NO₂" + (d.gas_interpolated ? " (интерп.)" : ""), `${fmt(d.no2, 0)} мкг/м³`],
    ["Бензпирен" + (d.gas_interpolated ? " (интерп.)" : ""), `${fmt(d.bap_pdk, 1)} ПДК`],
    ["Температура", w ? `${fmt(w.temp, 1)} °C` : "—"], ["Ветер", w ? `${fmt(w.wind_speed, 1)} м/с` : "—"],
  ].map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");

  const h = await api(`/api/districts/${d.slug}/history?hours=${state.hours}`);
  const pts = h.points;
  const labels = pts.map((p) => { const t = new Date(p.ts); return t.toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Novokuznetsk" }); });
  const data = pts.map((p) => p.aqi);
  const cfg = {
    type: "line",
    data: { labels, datasets: [{ label: "AQI", data, borderColor: "#1f6f54", borderWidth: 2, pointRadius: 0, tension: 0.3,
      fill: false, segment: { borderColor: (c) => colorFor(c.p1.parsed.y) } }] },
    options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      plugins: { legend: { display: false } },
      scales: { x: { ticks: { maxTicksLimit: 6, maxRotation: 0 }, grid: { display: false } },
                y: { beginAtZero: true, suggestedMax: 200, title: { display: true, text: "AQI" } } } },
    plugins: [nightBands],
  };
  if (state.chart) state.chart.destroy();
  state.chart = new Chart($("chart"), cfg); state.chart.$points = pts; state.chart.update();
  const dn = h.day_night;
  $("daynight").innerHTML = `<div>День (09–21)<b>${fmt(dn.day_avg_aqi)}</b>макс. ${fmt(dn.day_max_aqi)}</div>
    <div>Ночь (21–09)<b>${fmt(dn.night_avg_aqi)}</b>макс. ${fmt(dn.night_max_aqi)}</div>`;
}

function select(slug, pan) {
  state.sel = slug; renderList(); renderPolys(); renderDetail();
  const d = state.districts.find((x) => x.slug === slug);
  if (pan && d) map.flyTo([d.lat, d.lon], 12, { duration: 0.6 });
  if (window.innerWidth <= 820) $("detail").scrollIntoView({ behavior: "smooth" });
}

async function load() {
  const [districts, stations] = await Promise.all([api("/api/districts"), api("/api/stations")]);
  state.districts = districts; state.stations = stations;
  const newest = districts.map((d) => d.updated).filter(Boolean).sort().pop();
  $("updated").textContent = newest ? new Date(newest).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Novokuznetsk" }) : "—";
  renderList(); renderPolys(); renderStations(); renderHeat();
  if (state.sel) renderDetail();
}

async function init() {
  state.scale = await api("/api/scale");
  $("scale").innerHTML = state.scale.map((s) => `<li><i style="background:${s.color}"></i>${s.label}<span>${s.lo}–${s.hi >= 500 ? "500" : s.hi}</span></li>`).join("");
  const health = await api("/api/health");
  $("footer").textContent = health.mode === "simulator"
    ? "Демо-режим: показания симулируются по суточным профилям районов. Границы районов приблизительные."
    : "Данные: Sensor.Community, Open-Meteo, посты Росгидромета.";
  await load();
  select([...state.districts].sort((a, b) => (b.aqi ?? -1) - (a.aqi ?? -1))[0].slug, false);
  setInterval(load, 60000);
}

$("l-poly").onchange = (e) => (e.target.checked ? layers.poly.addTo(map) : map.removeLayer(layers.poly));
$("l-st").onchange = (e) => (e.target.checked ? layers.st.addTo(map) : map.removeLayer(layers.st));
$("l-heat").onchange = renderHeat;
$("range").onclick = (e) => {
  if (!e.target.dataset.h) return;
  state.hours = +e.target.dataset.h;
  [...$("range").children].forEach((b) => b.classList.toggle("on", b === e.target));
  renderDetail();
};
$("fb-form").onsubmit = async (e) => {
  e.preventDefault();
  const r = await fetch("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: $("fb-text").value }) });
  $("fb-status").textContent = r.ok ? "Спасибо за отзыв!" : "Не удалось отправить";
  if (r.ok) $("fb-text").value = "";
};
init().catch((e) => { document.querySelector(".sub").textContent = "Ошибка загрузки данных: " + e.message; });
