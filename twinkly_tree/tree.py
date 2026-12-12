"""Standalone 4-channel RGBW controller and HTTP API for Twinkly Christmas tree."""
import hmac
import io
import json
import logging
import math
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from effects import EFFECTS, encode_rgbw, render_frame, warm_color

LOG = logging.getLogger("twinkly_tree")
MODES = {"effect", "off", "restore"}


def validate_control(data):
    """Validate and normalize control payload from HTTP API."""
    if not isinstance(data, dict):
        raise ValueError("Payload must be a JSON object")
    result = {}
    if "mode" in data:
        mode = data["mode"]
        if mode not in MODES:
            raise ValueError(f"Unknown mode: {mode}")
        result["mode"] = mode
    if "effect" in data:
        effect = data["effect"]
        if effect not in EFFECTS:
            raise ValueError(f"Unknown effect: {effect}")
        result["effect"] = effect
    for key, low, high, is_int in (
        ("brightness", 0, 100, True),
        ("warmth", 1800, 3500, True),
        ("speed", 0.1, 5.0, False),
    ):
        if key in data:
            val = float(data[key])
            if not math.isfinite(val) or not (low <= val <= high):
                raise ValueError(f"{key} must be {low}..{high}")
            result[key] = int(round(val)) if is_int else round(val, 2)
    if "custom_rgbw" in data:
        arr = data["custom_rgbw"]
        if not isinstance(arr, list) or len(arr) != 4:
            raise ValueError("custom_rgbw must be a list of 4 integers (0..255)")
        cleaned = []
        for c in arr:
            iv = int(c)
            if not (0 <= iv <= 255):
                raise ValueError("custom_rgbw channels must be 0..255")
            cleaned.append(iv)
        result["custom_rgbw"] = cleaned
    if "host" in data:
        host = str(data["host"] or "").strip()
        if len(host) > 128 or any(ch.isspace() for ch in host):
            raise ValueError("Invalid host")
        result["host"] = host
    return result


def pack_frame(pixels, bytes_per_led=4):
    """Pack (r, g, b, w) tuples into Twinkly RT byte payload."""
    buf = bytearray(len(pixels) * bytes_per_led)
    if bytes_per_led == 4:
        for idx, (r, g, b, w) in enumerate(pixels):
            off = idx * 4
            buf[off] = w
            buf[off + 1] = r
            buf[off + 2] = g
            buf[off + 3] = b
    else:
        for idx, (r, g, b, w) in enumerate(pixels):
            off = idx * 3
            if w:
                r = min(255, r + w)
                g = min(255, g + int(round(w * 0.92)))
                b = min(255, b + int(round(w * 0.78)))
            buf[off] = r
            buf[off + 1] = g
            buf[off + 2] = b
    return bytes(buf)


def default_factory(host):
    import socket
    from xled.control import HighControlInterface

    dev = HighControlInterface(host)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.bind(("", 0))
    dev.udpclient._handle = sock
    return dev


class TreeController:
    """Owns the Twinkly device connection and streams 20 FPS RGBW frames."""

    def __init__(self, options, state_path=Path("/data/state.json"), factory=default_factory, host=None, label=""):
        self.api_token = str(options.get("api_token", "") or "").strip()
        self.fps = max(5, min(30, int(options.get("fps", 20))))
        self.state_path = Path(state_path)
        self.factory = factory
        self.label = label
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.wake = threading.Event()

        saved = self._load_saved_state()
        opt_host = str(options.get("device_ip", "") if host is None else host or "").strip()
        self.host = opt_host or str(saved.get("host", "") or "").strip()
        self.settings = {
            "mode": saved.get("mode", "effect"),
            "effect": saved.get("effect", options.get("effect", "warm_twinkle")),
            "brightness": int(saved.get("brightness", options.get("brightness", 45))),
            "warmth": int(saved.get("warmth", options.get("warmth", 2200))),
            "speed": float(saved.get("speed", options.get("speed", 1.0))),
            "custom_rgbw": list(saved.get("custom_rgbw", [0, 0, 0, 255])),
            "host": self.host,
        }
        if self.settings["effect"] not in EFFECTS:
            self.settings["effect"] = "warm_twinkle"
        self.revision = 0
        self.started_at = time.monotonic()
        self.info = {
            "version": "0.2.2",
            "label": self.label,
            "connected": False,
            "device_name": "",
            "product_code": "",
            "led_profile": "",
            "bytes_per_led": 4,
            "leds": 0,
            "applied_mode": "",
            "last_frame_ms": 0.0,
            "rt_refreshes": 0,
            "error": "",
        }
        self._state_dirty = False
        self._host_changed = False
        self._thread = threading.Thread(target=self._run, name=f"twinkly-{label or 'tree'}-loop", daemon=True)

    def _load_saved_state(self):
        try:
            if self.state_path.exists():
                return json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception as exc:
            LOG.warning("Could not load saved state: %s", exc)
        return {}

    def _save_state(self, settings):
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        except Exception as exc:
            LOG.warning("Could not persist state: %s", exc)

    def start(self):
        self._thread.start()

    def stop(self):
        self.stop_event.set()
        self.wake.set()
        self._thread.join(timeout=5)

    def update(self, patch):
        validated = validate_control(patch)
        with self.lock:
            if "host" in validated and validated["host"] != self.host:
                self.host = validated["host"]
                self._host_changed = True
                self.info.update(connected=False, error="")
            self.settings.update(validated)
            self.revision += 1
            self._state_dirty = True
        self.wake.set()
        return self.status()

    def status(self):
        with self.lock:
            rgb_only = self.info["bytes_per_led"] == 3
            warm_rgbw_bytes = list(encode_rgbw(*warm_color(self.settings["warmth"], 1.0, rgb_only=rgb_only)))
            return {
                **self.info,
                **self.settings,
                "host": self.host,
                "warm_rgbw": warm_rgbw_bytes,
                "fps": self.fps,
                "effects": list(EFFECTS),
                "uptime_s": round(time.monotonic() - self.started_at, 1),
            }

    def _close_device(self, dev):
        if dev is None:
            return
        for attr in ("session", "udpclient"):
            obj = getattr(dev, attr, None)
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass

    def _restore_device(self, dev, original):
        if dev is None or original is None:
            return
        try:
            b = original.get("brightness") or {}
            dev.set_brightness(int(b.get("value", 100)), enabled=b.get("mode") != "disabled")
            dev.set_mode(original.get("mode", "off"))
        except Exception as exc:
            LOG.warning("Failed to restore device: %s", exc)

    def _run(self):
        dev = None
        original = None
        last_brightness = None
        applied_revision = -1
        applied_mode = ""
        next_rt_check = 0.0
        next_retry = 0.0
        last_frame = time.monotonic()

        try:
            while not self.stop_event.is_set():
                with self.lock:
                    settings = dict(self.settings)
                    revision = self.revision
                    host_changed = self._host_changed
                    self._host_changed = False

                if host_changed and dev is not None:
                    self._close_device(dev)
                    dev = None
                    original = None
                    last_brightness = None
                    applied_mode = ""
                    next_retry = 0.0

                mode = settings["mode"]
                if mode == "restore" and dev is None:
                    self.wake.wait(0.25)
                    self.wake.clear()
                    continue

                if time.monotonic() < next_retry and not host_changed:
                    self.wake.wait(0.25)
                    self.wake.clear()
                    continue

                try:
                    if dev is None:
                        if not self.host:
                            raise ValueError("Mangler IP-adresse")
                        dev = self.factory(self.host)
                        d_info = dev.get_device_info()
                        curr_mode = dev.get_mode().get("mode", "off")
                        if original is None:
                            original = {
                                "mode": curr_mode if curr_mode != "rt" else "off",
                                "brightness": dict(dev.get_brightness()),
                            }
                        n_leds = int(d_info.get("number_of_led", 400))
                        bpl = int(d_info.get("bytes_per_led", 4))
                        with self.lock:
                            self.info.update(
                                connected=True,
                                device_name=str(d_info.get("device_name", "")),
                                product_code=str(d_info.get("product_code", "")),
                                led_profile=str(d_info.get("led_profile", "RGBW")),
                                bytes_per_led=bpl,
                                leds=n_leds,
                                error="",
                            )

                    if mode == "restore":
                        if revision != applied_revision:
                            self._restore_device(dev, original)
                            last_brightness = None
                            applied_mode = "restore"
                    elif mode == "off":
                        if revision != applied_revision or applied_mode != "off":
                            dev.set_mode("off")
                            applied_mode = "off"
                    else:
                        if last_brightness != settings["brightness"]:
                            dev.set_brightness(settings["brightness"], enabled=True)
                            last_brightness = settings["brightness"]
                        now = time.monotonic()
                        if now >= next_rt_check or applied_mode != "effect":
                            if dev.get_mode().get("mode") != "rt":
                                dev.set_mode("rt")
                                with self.lock:
                                    self.info["rt_refreshes"] += 1
                            next_rt_check = now + 20.0
                            applied_mode = "effect"

                        with self.lock:
                            n_leds = self.info["leds"]
                            bpl = self.info["bytes_per_led"]

                        t0 = time.monotonic()
                        pixels = render_frame(
                            settings["effect"],
                            n_leds,
                            t0 - self.started_at,
                            warmth_k=settings["warmth"],
                            speed=settings["speed"],
                            custom_rgbw=settings["custom_rgbw"],
                            rgb_only=(bpl == 3),
                        )
                        payload = pack_frame(pixels, bytes_per_led=bpl)
                        dev.set_rt_frame_socket(io.BytesIO(payload), version=3)
                        frame_ms = round((time.monotonic() - t0) * 1000.0, 2)
                        with self.lock:
                            self.info["last_frame_ms"] = frame_ms

                    applied_revision = revision
                    with self.lock:
                        self.info.update(error="", applied_mode=mode)
                except Exception as exc:
                    LOG.warning("Twinkly Tree control error: %s", exc)
                    with self.lock:
                        self.info.update(connected=False, error=str(exc))
                    self._close_device(dev)
                    dev = None
                    last_brightness = None
                    applied_revision = -1
                    applied_mode = ""
                    next_retry = time.monotonic() + 5.0

                now = time.monotonic()
                if self._state_dirty:
                    with self.lock:
                        snapshot = dict(self.settings)
                        self._state_dirty = False
                    self._save_state(snapshot)
                dt = now - last_frame
                last_frame = now
                wait_s = max(0.005, (1.0 / self.fps) - dt) if mode == "effect" else 0.25
                self.wake.wait(wait_s)
                self.wake.clear()
        finally:
            if dev is not None and original is not None and self.settings.get("mode") != "restore":
                self._restore_device(dev, original)
            self._close_device(dev)


class TreeHandler(BaseHTTPRequestHandler):
    controller = None
    require_auth = False
    assets_dir = Path(__file__).parent

    def log_message(self, fmt, *args):
        LOG.debug(fmt, *args)

    def _authorized(self):
        if not self.require_auth:
            return True
        token = self.controller.api_token
        if not token:
            return False
        auth = self.headers.get("Authorization", "")
        expected = f"Bearer {token}"
        return hmac.compare_digest(auth.encode("utf-8"), expected.encode("utf-8"))

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_asset(self, filename, content_type):
        data = (self.assets_dir / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self._send_json(200, {"ok": True})
        if not self._authorized():
            return self._send_json(401, {"error": "Unauthorized"})
        if path in ("/", "/index.html"):
            return self._send_asset("index.html", "text/html; charset=utf-8")
        if path == "/ui.js":
            return self._send_asset("ui.js", "application/javascript; charset=utf-8")
        if path == "/api/status":
            return self._send_json(200, self.controller.status())
        return self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if not self._authorized():
            return self._send_json(401, {"error": "Unauthorized"})
        if path != "/api/control":
            return self._send_json(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 16384:
                raise ValueError("Invalid Content-Length")
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
            status = self.controller.update(payload)
            return self._send_json(200, status)
        except Exception as exc:
            return self._send_json(400, {"error": str(exc)})


class MultiTreeController:
    """Manages multiple Twinkly strings (tree + beads) side by side."""

    def __init__(self, options, state_dir=Path("/data"), factory=default_factory):
        self.api_token = str(options.get("api_token", "") or "").strip()
        state_dir = Path(state_dir)
        self.controllers = {
            "tree": TreeController(
                options,
                state_path=state_dir / "state.json",
                factory=factory,
                host=options.get("device_ip", ""),
                label="Juletræ (RGBW)",
            ),
            "beads": TreeController(
                options,
                state_path=state_dir / "state_beads.json",
                factory=factory,
                host=options.get("beads_ip", ""),
                label="Twinkly Beads (RGB)",
            ),
        }

    def start(self):
        for ctrl in self.controllers.values():
            ctrl.start()

    def stop(self):
        for ctrl in self.controllers.values():
            ctrl.stop()

    def status(self):
        targets = {key: ctrl.status() for key, ctrl in self.controllers.items()}
        primary = targets["tree"]
        return {**primary, "targets": targets}

    def update(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
        data = dict(payload)
        target = str(data.pop("target", "tree") or "tree")
        if target not in self.controllers:
            raise ValueError(f"Unknown target: {target}")
        copy_to = data.pop("copy_to", None)
        if copy_to is not None:
            if copy_to not in self.controllers:
                raise ValueError(f"Unknown copy_to target: {copy_to}")
            src = self.controllers[target].status()
            self.controllers[copy_to].update({
                "mode": src["mode"],
                "effect": src["effect"],
                "brightness": src["brightness"],
                "warmth": src["warmth"],
                "speed": src["speed"],
                "custom_rgbw": list(src["custom_rgbw"]),
            })
        elif data:
            self.controllers[target].update(data)
        return self.status()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    options_path = Path("/data/options.json")
    options = json.loads(options_path.read_text(encoding="utf-8")) if options_path.exists() else {}
    controller = MultiTreeController(options)
    controller.start()

    class IngressHandler(TreeHandler):
        pass
    IngressHandler.controller = controller
    IngressHandler.require_auth = False

    class ApiHandler(TreeHandler):
        pass
    ApiHandler.controller = controller
    ApiHandler.require_auth = True

    ingress_srv = ThreadingHTTPServer(("0.0.0.0", 8099), IngressHandler)
    api_srv = ThreadingHTTPServer(("0.0.0.0", 8101), ApiHandler)

    t_in = threading.Thread(target=ingress_srv.serve_forever, daemon=True)
    t_api = threading.Thread(target=api_srv.serve_forever, daemon=True)
    t_in.start()
    t_api.start()
    LOG.info("Twinkly Tree ready (ingress :8099, api :8101)")

    stop_sig = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_a: stop_sig.set())
    stop_sig.wait()

    ingress_srv.shutdown()
    api_srv.shutdown()
    controller.stop()


if __name__ == "__main__":
    main()
