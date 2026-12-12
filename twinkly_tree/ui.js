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

const titleEl = document.getElementById("title");
const statusEl = document.getElementById("status");
const effectsEl = document.getElementById("effects");
const warmthEl = document.getElementById("warmth");
const brightnessEl = document.getElementById("brightness");
const speedEl = document.getElementById("speed");
const chR = document.getElementById("ch-r");
const chG = document.getElementById("ch-g");
const chB = document.getElementById("ch-b");
const chW = document.getElementById("ch-w");
const rowChW = document.getElementById("row-ch-w");
const channelsTitleEl = document.getElementById("channels-title");
const ipBoxEl = document.getElementById("ip-box");
const hostInputEl = document.getElementById("host-input");
const tabTreeEl = document.getElementById("tab-tree");
const tabBeadsEl = document.getElementById("tab-beads");
const dotTreeEl = document.getElementById("dot-tree");
const dotBeadsEl = document.getElementById("dot-beads");

let activeTarget = "tree";
let lastData = null;

async function postControl(payload) {
  const res = await fetch("api/control", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target: activeTarget, ...payload })
  });
  if (!res.ok) throw new Error(await res.text());
  render(await res.json());
}

let activeSlider = null;

function render(root) {
  lastData = root;
  const targets = root.targets || { tree: root };
  const s = targets[activeTarget] || root;

  tabTreeEl.classList.toggle("active", activeTarget === "tree");
  tabBeadsEl.classList.toggle("active", activeTarget === "beads");
  dotTreeEl.classList.toggle("ok", Boolean(targets.tree && targets.tree.connected));
  dotBeadsEl.classList.toggle("ok", Boolean(targets.beads && targets.beads.connected));

  titleEl.textContent = s.label || (activeTarget === "beads" ? "Twinkly Beads (RGB)" : "Juletræ (RGBW)");
  const conn = s.connected
    ? `Forbundet til <strong>${s.device_name || "Twinkly"}</strong> (${s.leds} LEDs, ${s.led_profile})`
    : `Ikke forbundet${s.error ? `: ${s.error}` : ""}`;
  statusEl.innerHTML = `${conn}<br>Tilstand: <strong>${s.mode}</strong> · Effekt: <strong>${EFFECT_LABELS[s.effect] || s.effect}</strong> · Frame: ${s.last_frame_ms} ms`;

  ipBoxEl.classList.toggle("hidden", Boolean(s.connected));
  if (document.activeElement !== hostInputEl) {
    hostInputEl.value = s.host || "";
  }

  const isRgbw = s.bytes_per_led !== 3;
  rowChW.classList.toggle("hidden", !isRgbw);
  channelsTitleEl.textContent = isRgbw ? "Direkte kanaler (Egen RGBW)" : "Direkte kanaler (Egen RGB)";

  const effectIds = s.effects || [];
  if (effectsEl.childElementCount !== effectIds.length) {
    effectsEl.innerHTML = "";
    effectIds.forEach((id) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.dataset.effect = id;
      btn.textContent = EFFECT_LABELS[id] || id;
      btn.onclick = () => postControl({ mode: "effect", effect: id });
      effectsEl.appendChild(btn);
    });
  }
  Array.from(effectsEl.children).forEach((btn) => {
    btn.classList.toggle("active", s.mode === "effect" && s.effect === btn.dataset.effect);
  });

  document.getElementById("btn-off").classList.toggle("active", s.mode === "off");
  document.getElementById("btn-restore").classList.toggle("active", s.mode === "restore");

  if (activeSlider !== warmthEl) {
    warmthEl.value = s.warmth;
    document.getElementById("val-warmth").textContent = `${s.warmth} K`;
  }
  if (activeSlider !== brightnessEl) {
    brightnessEl.value = s.brightness;
    document.getElementById("val-brightness").textContent = `${s.brightness}%`;
  }
  if (activeSlider !== speedEl) {
    speedEl.value = s.speed;
    document.getElementById("val-speed").textContent = `${Number(s.speed).toFixed(1)}x`;
  }

  const rgbw = s.effect === "custom_rgbw"
    ? (s.custom_rgbw || [0, 0, 0, 255])
    : (s.warm_rgbw || s.custom_rgbw || [0, 0, 0, 255]);
  const chEls = [
    [chR, "val-ch-r", rgbw[0]],
    [chG, "val-ch-g", rgbw[1]],
    [chB, "val-ch-b", rgbw[2]],
    [chW, "val-ch-w", isRgbw ? rgbw[3] : 0],
  ];
  chEls.forEach(([el, valId, val]) => {
    if (activeSlider !== el) {
      el.value = val;
      document.getElementById(valId).textContent = val;
    }
  });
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

function bindSlider(el, onLiveLabel, onSend) {
  let timer = null;
  el.addEventListener("pointerdown", () => { activeSlider = el; });
  el.addEventListener("touchstart", () => { activeSlider = el; }, { passive: true });
  const release = () => { if (activeSlider === el) activeSlider = null; };
  el.addEventListener("pointerup", release);
  el.addEventListener("touchend", release);
  el.oninput = () => {
    activeSlider = el;
    onLiveLabel();
    clearTimeout(timer);
    timer = setTimeout(onSend, 60);
  };
  el.onchange = () => {
    clearTimeout(timer);
    release();
    onSend();
  };
}

bindSlider(
  warmthEl,
  () => { document.getElementById("val-warmth").textContent = `${warmthEl.value} K`; },
  () => postControl({ mode: "effect", warmth: Number(warmthEl.value) })
);
bindSlider(
  brightnessEl,
  () => { document.getElementById("val-brightness").textContent = `${brightnessEl.value}%`; },
  () => postControl({ brightness: Number(brightnessEl.value) })
);
bindSlider(
  speedEl,
  () => { document.getElementById("val-speed").textContent = `${Number(speedEl.value).toFixed(1)}x`; },
  () => postControl({ speed: Number(speedEl.value) })
);
[chR, chG, chB, chW].forEach((el, idx) => {
  const ids = ["val-ch-r", "val-ch-g", "val-ch-b", "val-ch-w"];
  bindSlider(
    el,
    () => { document.getElementById(ids[idx]).textContent = el.value; },
    sendCustomRgbw
  );
});

tabTreeEl.onclick = () => {
  activeTarget = "tree";
  if (lastData) render(lastData);
};
tabBeadsEl.onclick = () => {
  activeTarget = "beads";
  if (lastData) render(lastData);
};
document.getElementById("btn-host").onclick = () => {
  postControl({ host: hostInputEl.value.trim() });
};
document.getElementById("btn-copy").onclick = () => {
  const other = activeTarget === "tree" ? "beads" : "tree";
  postControl({ copy_to: other });
};
document.getElementById("btn-off").onclick = () => postControl({ mode: "off" });
document.getElementById("btn-restore").onclick = () => postControl({ mode: "restore" });

refresh();
setInterval(refresh, 3000);
