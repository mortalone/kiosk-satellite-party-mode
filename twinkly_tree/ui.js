const EFFECT_LABELS = {
  pure_w: "Kun W-diode",
  custom_rgbw: "Egen RGBW",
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
const chR = document.getElementById("ch-r");
const chG = document.getElementById("ch-g");
const chB = document.getElementById("ch-b");
const chW = document.getElementById("ch-w");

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

  const rgbw = s.effect === "custom_rgbw"
    ? (s.custom_rgbw || [0, 0, 0, 255])
    : (s.warm_rgbw || s.custom_rgbw || [0, 0, 0, 255]);
  chR.value = rgbw[0];
  chG.value = rgbw[1];
  chB.value = rgbw[2];
  chW.value = rgbw[3];
  document.getElementById("val-ch-r").textContent = rgbw[0];
  document.getElementById("val-ch-g").textContent = rgbw[1];
  document.getElementById("val-ch-b").textContent = rgbw[2];
  document.getElementById("val-ch-w").textContent = rgbw[3];
}

async function refresh() {
  try {
    const res = await fetch("api/status");
    if (res.ok) render(await res.json());
  } catch (e) {
    statusEl.textContent = `Fejl ved hentning af status: ${e}`;
  }
}

function sendCustomRgbw() {
  const rgbw = [Number(chR.value), Number(chG.value), Number(chB.value), Number(chW.value)];
  document.getElementById("val-ch-r").textContent = rgbw[0];
  document.getElementById("val-ch-g").textContent = rgbw[1];
  document.getElementById("val-ch-b").textContent = rgbw[2];
  document.getElementById("val-ch-w").textContent = rgbw[3];
  postControl({ mode: "effect", effect: "custom_rgbw", custom_rgbw: rgbw });
}

let warmthTimer = null;
warmthEl.oninput = () => {
  document.getElementById("val-warmth").textContent = `${warmthEl.value} K`;
  clearTimeout(warmthTimer);
  warmthTimer = setTimeout(() => postControl({ mode: "effect", warmth: Number(warmthEl.value) }), 100);
};
warmthEl.onchange = () => {
  clearTimeout(warmthTimer);
  postControl({ mode: "effect", warmth: Number(warmthEl.value) });
};
brightnessEl.oninput = () => {
  document.getElementById("val-brightness").textContent = `${brightnessEl.value}%`;
};
brightnessEl.onchange = () => postControl({ brightness: Number(brightnessEl.value) });
speedEl.oninput = () => {
  document.getElementById("val-speed").textContent = `${Number(speedEl.value).toFixed(1)}x`;
};
speedEl.onchange = () => postControl({ speed: Number(speedEl.value) });
chR.onchange = sendCustomRgbw;
chG.onchange = sendCustomRgbw;
chB.onchange = sendCustomRgbw;
chW.onchange = sendCustomRgbw;
document.getElementById("btn-off").onclick = () => postControl({ mode: "off" });
document.getElementById("btn-restore").onclick = () => postControl({ mode: "restore" });

refresh();
setInterval(refresh, 4000);
