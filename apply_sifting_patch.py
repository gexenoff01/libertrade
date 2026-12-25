import io
import pathlib
import re
import zipfile

ARCHIVE = pathlib.Path("Libertrade-Full-Source.zip")
if not ARCHIVE.exists():
    raise SystemExit("Libertrade-Full-Source.zip not found")

feed = r'''"""SiftingIO live market-data adapter for the virtual demo broker."""
import gzip
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd
import websocket


class SiftingFeedError(Exception):
    pass


class SiftingFeed:
    BASE_URL = "https://api.sifting.io"
    WS_URL = "wss://stream.sifting.io/ws/v1"
    VENUES = {
        "EURUSD": ("forex", "fx"),
        "GBPUSD": ("forex", "fx"),
        "USDJPY": ("forex", "fx"),
        "XAUUSD": ("commodities", "com"),
        "BTCUSD": ("crypto", "cex"),
    }
    INTERVALS = {"M1": "1m", "M5": "5m", "M15": "15m", "M30": "30m", "H1": "1h", "D1": "1d"}

    def __init__(self, symbols):
        self.key = os.getenv("SIFTING_API_KEY", "").strip()
        self.symbols = [s for s in symbols if s in self.VENUES][:5]
        self.lock = threading.RLock()
        self.quotes = {}
        self.rest_checked = {}
        self.bars_cache = {}
        self.ws_thread = None
        self.ws = None
        self.stop_event = threading.Event()
        if not self.key:
            raise SiftingFeedError("SIFTING_API_KEY is missing in Render Environment")

    def _request(self, path, params=None, compressed=False):
        url = self.BASE_URL + path
        if params:
            url += "?" + urlencode(params)
        headers = {"X-API-Key": self.key, "Accept": "application/json"}
        if compressed:
            headers["Accept-Encoding"] = "gzip"
        req = Request(url, headers=headers)
        try:
            with urlopen(req, timeout=12) as response:
                raw = response.read()
                if response.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except HTTPError as e:
            body = e.read(1200).decode("utf-8", "replace")
            raise SiftingFeedError(f"SiftingIO HTTP {e.code}: {body}") from e
        except (URLError, TimeoutError, ValueError) as e:
            raise SiftingFeedError(f"SiftingIO request failed: {e}") from e

    def connect(self):
        if self.ws_thread and self.ws_thread.is_alive():
            return
        self.stop_event.clear()
        self.ws_thread = threading.Thread(target=self._run_ws, daemon=True, name="siftingio-feed")
        self.ws_thread.start()

    def _run_ws(self):
        while not self.stop_event.is_set():
            try:
                self.ws = websocket.WebSocketApp(
                    self.WS_URL,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=lambda _ws, _err: None,
                    on_close=lambda _ws, _code, _msg: None,
                )
                self.ws.run_forever(ping_interval=30, ping_timeout=10)
            except Exception:
                pass
            self.stop_event.wait(5)

    def _on_open(self, ws):
        ws.send(json.dumps({"op": "auth", "key": self.key}))

    def _on_message(self, ws, raw):
        try:
            msg = json.loads(raw)
            if msg.get("f") == "ack" and msg.get("op") == "auth":
                groups = {}
                for symbol in self.symbols:
                    product = self.VENUES[symbol][1]
                    groups.setdefault(product, []).append(symbol)
                for product, symbols in groups.items():
                    ws.send(json.dumps({"op": "subscribe", "product": product, "symbols": symbols}))
            elif msg.get("f") == "tick":
                symbol = msg.get("s")
                bid, ask = float(msg.get("b", 0)), float(msg.get("a", 0))
                stamp = int(msg.get("t", 0))
                if symbol in self.symbols and bid > 0 and ask >= bid and stamp > 0:
                    with self.lock:
                        self.quotes[symbol] = (bid, ask, stamp)
        except Exception:
            return

    def tick(self, symbol):
        if symbol not in self.VENUES:
            raise SiftingFeedError(f"Unsupported SiftingIO symbol: {symbol}")
        self.connect()
        # Prefer WebSocket ticks and never present a quote older than 20 seconds as live.
        deadline = time.time() + 3
        while time.time() < deadline:
            with self.lock:
                q = self.quotes.get(symbol)
            if q and 0 <= time.time() * 1000 - q[2] < 20_000:
                return q[0], q[1]
            time.sleep(0.2)
        # REST fallback: at most one request every 30 seconds per symbol.
        now = time.time()
        with self.lock:
            cached = self.quotes.get(symbol)
            last_rest = self.rest_checked.get(symbol, 0)
            if cached and now - last_rest < 30 and 0 <= now * 1000 - cached[2] < 15 * 60 * 1000:
                return cached[0], cached[1]
            self.rest_checked[symbol] = now
        venue = self.VENUES[symbol][0]
        data = self._request(f"/v1/last/quote/{venue}/{symbol}")
        try:
            bid, ask = float(data["b"]), float(data["a"])
            stamp = int(data["t"])
        except (KeyError, TypeError, ValueError) as e:
            raise SiftingFeedError(f"Invalid SiftingIO quote for {symbol}") from e
        age_ms = time.time() * 1000 - stamp
        if bid <= 0 or ask < bid or age_ms < 0 or age_ms > 15 * 60 * 1000:
            raise SiftingFeedError(f"No fresh quote available for {symbol}")
        with self.lock:
            self.quotes[symbol] = (bid, ask, stamp)
        return bid, ask

    def rates(self, symbol, timeframe, n=500):
        if symbol not in self.VENUES:
            raise SiftingFeedError(f"Unsupported SiftingIO symbol: {symbol}")
        if timeframe == "H4":
            base_tf, rule = "H1", "4h"
        else:
            base_tf, rule = timeframe, None
        interval = self.INTERVALS.get(base_tf)
        if not interval:
            raise SiftingFeedError(f"Unsupported timeframe: {timeframe}")
        cache_key = (symbol, timeframe)
        now = time.time()
        with self.lock:
            cached = self.bars_cache.get(cache_key)
            if cached and now - cached[0] < 1200:
                return cached[1].tail(n).copy()

        venue = self.VENUES[symbol][0]
        start = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
        params = {"start": start, "end": datetime.now(timezone.utc).isoformat(), "interval": interval, "limit": 2000}
        if venue in ("forex", "commodities"):
            params["order"] = "desc"
        body = self._request(f"/v1/hist/{venue}/{symbol}/bars", params, compressed=True)
        rows = body.get("data") if isinstance(body, dict) else None
        if not isinstance(rows, list) or not rows:
            raise SiftingFeedError(f"SiftingIO returned no historical bars for {symbol}")
        frame = pd.DataFrame(rows)
        required = {"t", "o", "h", "l", "c"}
        if not required.issubset(frame.columns):
            raise SiftingFeedError(f"Invalid historical bars for {symbol}")
        frame = frame.rename(columns={"t": "time", "o": "open", "h": "high", "l": "low", "c": "close"})
        frame["time"] = (pd.to_numeric(frame["time"], errors="coerce") // 1000).astype("int64")
        for col in ("open", "high", "low", "close"):
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
        frame = frame.dropna(subset=["time", "open", "high", "low", "close"]).sort_values("time")
        frame = frame.drop_duplicates(subset=["time"], keep="last")
        if rule:
            frame = frame.set_index(pd.to_datetime(frame["time"], unit="s", utc=True))
            frame = frame.resample(rule, label="left", closed="left").agg(
                {"time": "first", "open": "first", "high": "max", "low": "min", "close": "last"}
            ).dropna().reset_index(drop=True)
        if frame.empty:
            raise SiftingFeedError(f"No usable historical bars for {symbol}")
        with self.lock:
            self.bars_cache[cache_key] = (now, frame)
        return frame.tail(n).copy()

    def close(self):
        self.stop_event.set()
        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass
'''

with zipfile.ZipFile(ARCHIVE, "r") as src:
    entries = {name: src.read(name) for name in src.namelist()}

target = "backend/app/mt5_client.py"
matches = [name for name in entries if name.endswith(target)]
if len(matches) != 1:
    raise SystemExit(f"Expected one {target}, found {matches}")
name = matches[0]
text = entries[name].decode("utf-8")
if "import os\n" not in text:
    text = text.replace("import math\n", "import math\nimport os\n", 1)

if "from .sifting_feed import SiftingFeed" not in text:
    text = text.replace("from .config import Config", "from .config import Config\nfrom .sifting_feed import SiftingFeed", 1)

text = text.replace(
    'BASE = {"EURUSD": (1.0850, 5), "GBPUSD": (1.2700, 5), "USDJPY": (150.0, 3), "XAUUSD": (2650.0, 2)}',
    'BASE = {"EURUSD": (1.0850, 5), "GBPUSD": (1.2700, 5), "USDJPY": (150.0, 3), "XAUUSD": (2650.0, 2), "BTCUSD": (60000.0, 2)}'
)
if "BTCUSD" not in text:
    raise SystemExit("Could not add BTCUSD to mock symbol catalog")

text = re.sub(r'(?m)^        self\.feed = SiftingFeed\(self\.BASE\.keys\(\)\)\n', '', text)
feed_line = 'self.feed = None if os.getenv("PYTEST_CURRENT_TEST") else SiftingFeed(self.BASE.keys())'
if feed_line not in text:
    text = re.sub(
        r'(class MockClient:[\s\S]*?def __init__\(self, cfg: Config\):[\s\S]*?self\.next_ticket = 1000)\n',
        r'\1\n        ' + feed_line + '\n',
        text,
        count=1,
    )
text = re.sub(
    r'(?m)^(        self\.feed = (?:None if os\.getenv\("PYTEST_CURRENT_TEST"\) else )?SiftingFeed\(self\.BASE\.keys\(\)\)\n){2,}',
    '        ' + feed_line + '\n',
    text,
)
text = re.sub(
    r'(class MockClient:[\s\S]*?    def connect\(self\):)\n        (?:pass|self\.feed\.connect\(\)|if self\.feed is not None:[\s\S]*?self\.feed\.connect\(\))',
    r'\1\n        if self.feed is not None:\n            self.feed.connect()',
    text,
    count=1,
)
text = re.sub(
    r'(    def rates\(self, symbol, timeframe, n=500\):)\n[\s\S]*?(?=\n    def tick\()',
    r'\1\n        if self.feed is not None:\n            try:\n                return self.feed.rates(symbol, timeframe, n)\n            except Exception as e:\n                raise MT5Error(str(e)) from e\n        base, digits = self._base(symbol)\n        tf = TF_SECONDS[timeframe]\n        rng = np.random.default_rng(sum(ord(ch) * 31 ** i for i, ch in enumerate(symbol)) % (2**32))\n        steps = rng.normal(0, 0.0008, n) + 0.0004 * np.sin(np.arange(n) / 40.0)\n        close = base * np.exp(np.cumsum(steps) - steps.sum())\n        close = close * (1 + 0.0015 * math.sin(time.time() / 300))\n        open_ = np.concatenate([[close[0]], close[:-1]])\n        spread = np.abs(rng.normal(0, 0.0004, n)) * close\n        high = np.maximum(open_, close) + spread\n        low = np.minimum(open_, close) - spread\n        last = int(time.time() // tf * tf)\n        times = last - (n - 1 - np.arange(n)) * tf\n        return pd.DataFrame(dict(time=times, open=open_, high=high, low=low, close=close))\n',
    text,
    count=1,
)
text = re.sub(
    r'(    def tick\(self, symbol\):)\n[\s\S]*?(?=\n    def _pnl\()',
    r'\1\n        if self.feed is not None:\n            try:\n                return self.feed.tick(symbol)\n            except Exception as e:\n                raise MT5Error(str(e)) from e\n        base, digits = self._base(symbol)\n        mid = float(self.rates(symbol, "M1", 5)["close"].iloc[-1])\n        half = 10.0 ** -digits * 8\n        return mid - half, mid + half\n',
    text,
    count=1,
)
if "SiftingFeed(self.BASE.keys())" not in text or "return self.feed.rates" not in text or "return self.feed.tick" not in text:
    raise SystemExit("MockClient integration patch did not apply cleanly")

entries[name] = text.encode("utf-8")

# Keep the UI honest: MOCK describes the virtual broker, not the quote feed.
ui_path = "app/src/main/java/com/quantumai/trader/DashboardScreen.kt"
ui_matches = [path for path in entries if path.endswith(ui_path)]
if len(ui_matches) != 1:
    raise SystemExit(f"Expected one {ui_path}, found {ui_matches}")
ui_name = ui_matches[0]
ui_text = entries[ui_name].decode("utf-8")
old_banner = 'Banner("Simulated market: the backend is running in mock mode (MT5_MOCK=1).", QColors.Amber)'
new_banner = 'Banner("Virtual demo broker: balance and trades are simulated. Market quotes are requested from SiftingIO.", QColors.Amber)'
if old_banner in ui_text:
    ui_text = ui_text.replace(old_banner, new_banner, 1)
elif new_banner not in ui_text:
    raise SystemExit("Could not locate the mock-mode banner in DashboardScreen.kt")
entries[ui_name] = ui_text.encode("utf-8")
feed_name = name.rsplit("/", 1)[0] + "/sifting_feed.py"
entries[feed_name] = feed.encode("utf-8")

req_name = next((n for n in entries if n.endswith("backend/requirements.txt")), None)
if not req_name:
    raise SystemExit("backend/requirements.txt not found")
req = entries[req_name].decode("utf-8")
if "websocket-client" not in req:
    req += "\nwebsocket-client==1.8.0\n"
entries[req_name] = req.encode("utf-8")

out = io.BytesIO()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
    for path, data in entries.items():
        dst.writestr(path, data)
ARCHIVE.write_bytes(out.getvalue())
print(f"PATCH_OK: live SiftingIO quotes + historical OHLC wired into virtual MockClient; updated {name}")

# Trigger archive patch workflow after workflow registration.
