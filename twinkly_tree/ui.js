const EFFECT_LABELS = {
  warm_glow: "Ren Varm Glød",
  warm_twinkle: "Varm + Stjerneglimt",
  candlelight: "Stearinlys",
  ember_drift: "Pejseglød",
  christmas_wave: "Julebølge",
  aurora: "Nordlys",
  winter_frost: "Vinterfrost",
  festive_sparkle: "Festligt Glimmer"
};

const statusEl = document.getElementById("status");
const effectsEl = document.getElementById("effects");
const warmthEl = document.getElementById("warmth");
const brightnessEl = document.getElementById("brightness");
const speedEl = document.getElementById("speed");

async function postControl(payload) {
  const res = await fetch("api/control", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!res.ok) throw new Error(await res.text());
  render(await res.json());
}

function render(s) {
  const conn = s.connected
    ? `Forbundet til <strong>${s.device_name || "Twinkly"}</strong> (${s.leds} LEDs, ${s.led_profile})`
    : `Ikke forbundet${s.error ? `: ${s.error}` : ""}`;
  statusEl.innerHTML = `${conn}<br>Tilstand: <strong>${s.mode}</strong> · Effekt: <strong>${EFFECT_LABELS[s.effect] || s.effect}</strong> · Frame: ${s.last_frame_ms} ms`;

  effectsEl.innerHTML = "";
  (s.effects || []).forEach((id) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = EFFECT_LABELS[id] || id;
    if (s.mode === "effect" && s.effect === id) btn.classList.add("active");
    btn.onclick = () => postControl({ mode: "effect", effect: id });
    effectsEl.appendChild(btn);
  });

  document.getElementById("btn-off").classList.toggle("active", s.mode === "off");
  document.getElementById("btn-restore").classList.toggle("active", s.mode === "restore");

  warmthEl.value = s.warmth;
  document.getElementById("val-warmth").textContent = `${s.warmth} K`;
  brightnessEl.value = s.brightness;
  document.getElementById("val-brightness").textContent = `${s.brightness}%`;
  speedEl.value = s.speed;
  document.getElementById("val-speed").textContent = `${Number(s.speed).toFixed(1)}x`;
}

async function refresh() {
  try {
    const res = await fetch("api/status");
    if (res.ok) render(await res.json());
  } catch (e) {
    statusEl.textContent = `Fejl ved hentning af status: ${e}`;
  }
}

warmthEl.onchange = () => postControl({ mode: "effect", warmth: Number(warmthEl.value) });
brightnessEl.onchange = () => postControl({ brightness: Number(brightnessEl.value) });
speedEl.onchange = () => postControl({ speed: Number(speedEl.value) });
document.getElementById("btn-off").onclick = () => postControl({ mode: "off" });
document.getElementById("btn-restore").onclick = () => postControl({ mode: "restore" });

refresh();
setInterval(refresh, 4000);
