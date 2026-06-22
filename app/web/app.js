/* Mapa interactivo de circuitos de Peravia para siting fotovoltaico. */
window.__lastError = '';
window.addEventListener('error', e => { window.__lastError = String(e.message); });

const YLORRD = ['#ffffcc','#ffeda0','#fed976','#feb24c','#fd8d3c',
                '#fc4e2a','#e31a1c','#bd0026','#800026'];

const METRICS = {
  energia_suministrada: { label: 'Energia suministrada (GWh)', redHigh: true,  fmt: v => v.toFixed(2) + ' GWh' },
  demanda_mw:           { label: 'Demanda promedio (MW)',      redHigh: true,  fmt: v => v.toFixed(2) + ' MW' },
  score_pv:             { label: 'Score de idoneidad PV',      redHigh: true,  fmt: v => v.toFixed(0) },
  pct_perdida:          { label: '% Perdida',                  redHigh: true,  fmt: v => v.toFixed(1) + '%' },
  pct_servicio:         { label: '% Servicio',                 redHigh: false, fmt: v => v.toFixed(1) + '%' },
};

let DATA = null;          // dataset completo
let MAP = null;
let MUNI_LAYER = null;
let MARKERS = {};         // id -> circleMarker
let MARKER_GROUP = null;

/* ---------- utilidades de color ---------- */
function lerpColor(a, b, t) {
  const ah = parseInt(a.slice(1), 16), bh = parseInt(b.slice(1), 16);
  const ar = ah >> 16, ag = (ah >> 8) & 255, ab = ah & 255;
  const br = bh >> 16, bg = (bh >> 8) & 255, bb = bh & 255;
  const r = Math.round(ar + (br - ar) * t);
  const g = Math.round(ag + (bg - ag) * t);
  const bl = Math.round(ab + (bb - ab) * t);
  return 'rgb(' + r + ',' + g + ',' + bl + ')';
}
function rampColor(t) {  // t en [0,1] sobre la escala YlOrRd
  t = Math.max(0, Math.min(1, t));
  const seg = t * (YLORRD.length - 1);
  const i = Math.floor(seg);
  if (i >= YLORRD.length - 1) return YLORRD[YLORRD.length - 1];
  return lerpColor(YLORRD[i], YLORRD[i + 1], seg - i);
}

/* ---------- acceso a metricas ---------- */
function metricValue(c, key) {
  if (key === 'score_pv') return c.score_pv;
  const r = c.serie[c.default_mes];
  return r ? r[key] : null;
}
function refRow(c) { return c.serie[c.default_mes] || {}; }

/* ---------- filtros ---------- */
function filteredCircuits() {
  const onlyRecent = document.getElementById('recent').checked;
  const q = document.getElementById('search').value.trim().toUpperCase();
  return DATA.circuitos.filter(c => {
    if (c.lat == null) return false;
    if (onlyRecent && !c.reciente) return false;
    if (q && c.id.indexOf(q) === -1) return false;
    return true;
  });
}

/* ---------- normalizador segun metrica + conjunto visible ---------- */
function makeColorScale(circuits, key) {
  const cfg = METRICS[key];
  const vals = circuits.map(c => {
    let v = metricValue(c, key);
    if (v == null) return null;
    if (key === 'pct_perdida') v = Math.max(0, v); // perdidas negativas -> 0 para color
    return v;
  }).filter(v => v != null);
  const lo = vals.length ? Math.min(...vals) : 0;
  const hi = vals.length ? Math.max(...vals) : 1;
  const norm = (v) => {
    if (v == null) return null;
    if (key === 'pct_perdida') v = Math.max(0, v);
    if (hi === lo) return 0.5;
    let t = (v - lo) / (hi - lo);
    return cfg.redHigh ? t : 1 - t;  // servicio: menor = mas rojo
  };
  return { lo, hi, color: (v) => (v == null ? '#c8d0da' : rampColor(norm(v))) };
}

/* ---------- mapa base ---------- */
function initMap() {
  MAP = L.map('map', { zoomControl: true }).setView([18.30, -70.33], 11);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, attribution: '&copy; OpenStreetMap'
  }).addTo(MAP);
  MARKER_GROUP = L.layerGroup().addTo(MAP);
}

/* ---------- coropletico municipal ---------- */
function muniEnergyMap() {
  const m = {};
  (DATA.municipios || []).forEach(x => { m[x.nombre] = x; });
  return m;
}
function renderMuni() {
  if (MUNI_LAYER) { MAP.removeLayer(MUNI_LAYER); MUNI_LAYER = null; }
  if (!DATA.geojson || !document.getElementById('showMuni').checked) return;
  const muni = muniEnergyMap();
  const energies = Object.values(muni).map(x => x.energia_suministrada);
  const hi = energies.length ? Math.max(...energies) : 1;
  MUNI_LAYER = L.geoJSON(DATA.geojson, {
    style: f => {
      const name = f.properties.shapeName;
      const e = muni[name] ? muni[name].energia_suministrada : 0;
      return {
        fillColor: rampColor(hi ? e / hi : 0), fillOpacity: 0.45,
        color: '#5a6675', weight: 1.4, dashArray: '4'
      };
    },
    onEachFeature: (f, layer) => {
      const name = f.properties.shapeName;
      const x = muni[name];
      layer.bindTooltip(
        '<b>' + name + '</b><br>' +
        (x ? x.energia_suministrada.toFixed(2) + ' GWh &middot; ' + x.circuitos +
             ' circuitos &middot; ' + x.clientes.toLocaleString('es') + ' clientes'
           : 'sin datos'),
        { sticky: true });
    }
  });
  MUNI_LAYER.addTo(MAP);
  MUNI_LAYER.bringToBack();
}

/* ---------- sparkline de energia (cronologico) ---------- */
function sparkline(c) {
  const meses = (c.meses || []).slice().reverse(); // antiguo -> reciente
  const vals = meses.map(m => (c.serie[m] && c.serie[m].energia_suministrada) || 0);
  if (vals.length < 2) return '';
  const w = 220, h = 36, max = Math.max(...vals) || 1;
  const pts = vals.map((v, i) =>
    (i / (vals.length - 1) * w).toFixed(1) + ',' + (h - (v / max) * (h - 4) - 2).toFixed(1));
  return '<svg class="spark" width="' + w + '" height="' + h + '">' +
    '<polyline fill="none" stroke="#0b66c3" stroke-width="1.6" points="' + pts.join(' ') + '"/>' +
    '</svg>';
}

/* ---------- popup ---------- */
function popupHtml(c) {
  const r = refRow(c);
  const row = (k, v) => '<tr><td class="k">' + k + '</td><td class="v">' + v + '</td></tr>';
  const pct = v => (v == null ? '-' : v.toFixed(2) + '%');
  const gwh = v => (v == null ? '-' : v.toFixed(2) + ' GWh');
  const conf = c.confianza;
  const confLow = conf.total > 0 && conf.geocodificados / conf.total < 0.5;
  const detailUrl = 'https://circuitos.cued.gob.do/Circuitos/Details?ID_Circuito=' + c.id;
  const oldBadge = c.reciente ? '' : ' <span class="badge-old">datos ' + (c.ref_anio || '?') + '</span>';
  let sect = (c.sectores || []).slice(0, 8).join(', ');
  if ((c.sectores || []).length > 8) sect += '&hellip;';

  return '<div class="cpop">' +
    '<h3>' + c.id + oldBadge + '</h3>' +
    '<div class="sub">' + c.distribuidora + ' &middot; ' + c.municipio +
      ' &middot; Tipo ' + c.tipo + ' &middot; datos de ' + c.default_mes + '</div>' +
    '<table>' +
      row('Score idoneidad PV', '<b style="color:' + scoreColor(c.score_pv) + '">' +
          (c.score_pv == null ? '-' : c.score_pv.toFixed(0)) + '</b>') +
      row('Clasificacion', r.clasificacion || '-') +
      row('Clientes', r.clientes == null ? '-' : r.clientes.toLocaleString('es')) +
      row('Energia suministrada', gwh(r.energia_suministrada)) +
      row('Demanda promedio', r.demanda_mw == null ? '-' : r.demanda_mw.toFixed(2) + ' MW') +
      row('Energia facturada', gwh(r.energia_facturada)) +
      row('% Perdida', pct(r.pct_perdida)) +
      row('% Cobranza', pct(r.pct_cobranza)) +
      row('% Servicio', pct(r.pct_servicio)) +
      row('Interrupcion prog. (h)', r.interrupcion_programada == null ? '-' : r.interrupcion_programada.toFixed(2)) +
    '</table>' +
    sparkline(c) +
    '<div class="sub">Energia suministrada - ultimos meses</div>' +
    '<div class="sectores"><b>Zona:</b> ' + (sect || 'n/d') +
      (confLow ? ' <span class="conf-low">(ubicacion aprox.: ' + conf.geocodificados + '/' +
        conf.total + ' sectores)</span>' : '') + '</div>' +
    '<div style="margin-top:6px"><a href="' + detailUrl + '" target="_blank">Ver ficha en CUED &rarr;</a></div>' +
    '</div>';
}

function scoreColor(s) {
  if (s == null) return '#6b7888';
  return rampColor(s / 100);
}

/* ---------- render principal ---------- */
function render() {
  const key = document.getElementById('metric').value;
  const circuits = filteredCircuits();
  const scale = makeColorScale(circuits, key);

  // energia para tamano (siempre)
  const eVals = circuits.map(c => metricValue(c, 'energia_suministrada') || 0);
  const eMax = Math.max(0.0001, ...eVals);

  MARKER_GROUP.clearLayers();
  MARKERS = {};
  circuits.forEach(c => {
    const e = metricValue(c, 'energia_suministrada') || 0;
    const radius = 6 + 16 * Math.sqrt(e / eMax);
    const v = metricValue(c, key);
    const m = L.circleMarker([c.lat, c.lon], {
      radius: radius,
      fillColor: scale.color(v),
      color: c.reciente ? '#33414f' : '#9aa6b2',
      weight: c.reciente ? 1.4 : 1,
      opacity: 1,
      fillOpacity: 0.9,
      dashArray: c.reciente ? null : '3'
    });
    m.bindPopup(popupHtml(c), { maxWidth: 300, minWidth: 260 });
    m.addTo(MARKER_GROUP);
    MARKERS[c.id] = m;
  });

  renderMuni();
  renderLegend(key, scale);
  renderRanking(circuits);
  renderStats(circuits);
}

/* ---------- leyenda ---------- */
function renderLegend(key, scale) {
  const cfg = METRICS[key];
  const grad = key === 'pct_servicio'
    ? 'linear-gradient(90deg,' + YLORRD.slice().reverse().join(',') + ')'
    : 'linear-gradient(90deg,' + YLORRD.join(',') + ')';
  const dir = cfg.redHigh ? 'Mas rojo = valor mayor' : 'Mas rojo = servicio menor (peor)';
  document.getElementById('legend').innerHTML =
    '<div class="ttl">' + cfg.label + '</div>' +
    '<div class="bar" style="background:' + grad + '"></div>' +
    '<div class="scale"><span>' + cfg.fmt(scale.lo) + '</span><span>' + cfg.fmt(scale.hi) + '</span></div>' +
    '<div class="ttl" style="margin-top:6px">' + dir + '. Tamano = energia suministrada.</div>';
}

/* ---------- ranking ---------- */
function renderRanking(circuits) {
  const ranked = circuits.filter(c => c.score_pv != null)
                         .sort((a, b) => b.score_pv - a.score_pv);
  document.getElementById('rankCount').textContent = ranked.length + ' circuitos';
  const ul = document.getElementById('ranking');
  ul.innerHTML = '';
  ranked.forEach((c, i) => {
    const r = refRow(c);
    const li = document.createElement('li');
    li.className = 'rank-item';
    li.innerHTML =
      '<div class="rank-pos">' + (i + 1) + '</div>' +
      '<div><div class="rank-id">' + c.id +
        (c.reciente ? '' : ' <span class="badge-old">' + (c.ref_anio || '?') + '</span>') +
        '</div><div class="rank-sub">' + c.municipio + ' &middot; ' +
        ((r.demanda_mw || 0).toFixed(2)) + ' MW &middot; ' +
        (r.pct_perdida == null ? '-' : r.pct_perdida.toFixed(0) + '% perd') + '</div></div>' +
      '<div class="rank-score" style="background:' + scoreColor(c.score_pv) + '">' +
        c.score_pv.toFixed(0) + '</div>';
    li.addEventListener('click', () => {
      MAP.flyTo([c.lat, c.lon], 14, { duration: 0.6 });
      const mk = MARKERS[c.id];
      if (mk) setTimeout(() => mk.openPopup(), 650);
    });
    ul.appendChild(li);
  });
}

/* ---------- stats ---------- */
function renderStats(circuits) {
  const all = DATA.circuitos;
  const mapped = all.filter(c => c.lat != null).length;
  const recent = all.filter(c => c.reciente).length;
  const energia = circuits.reduce((s, c) => s + (metricValue(c, 'energia_suministrada') || 0), 0);
  document.getElementById('stats').innerHTML =
    stat(all.length, 'circuitos') +
    stat(mapped, 'mapeados') +
    stat(recent, 'recientes') +
    stat(energia.toFixed(1), 'GWh (vista)');
}
function stat(b, s) { return '<div class="stat"><b>' + b + '</b><span>' + s + '</span></div>'; }

/* ---------- arranque ---------- */
function onData(payload) {
  DATA = payload.dataset;
  DATA.geojson = payload.geojson;
  document.getElementById('loading').classList.add('hidden');
  initMap();
  ['metric', 'recent', 'showMuni', 'search'].forEach(id =>
    document.getElementById(id).addEventListener('input', render));
  render();
}

function start() { window.pywebview.api.get_data().then(onData); }
if (window.pywebview && window.pywebview.api) start();
else window.addEventListener('pywebviewready', start);
