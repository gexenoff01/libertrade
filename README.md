# Libertrade

Android trading application with a Python FastAPI backend and a virtual demo account.

## Project contents

- `Libertrade-Full-Source.zip` — full Android and backend source archive used by Render and the Android build workflow.
- `.github/workflows/` — source patching and Android build workflows.

## Market data

The backend's demo broker uses SiftingIO market data for supported instruments:
- Forex: EURUSD, GBPUSD, USDJPY
- Gold: XAUUSD
- Crypto: BTCUSD

Set `SIFTING_API_KEY` in the Render environment. The key is read only from the server environment and must never be committed to this repository.

Market quotes and historical OHLC bars are fetched from SiftingIO. Orders, positions, balance, and P/L remain virtual in the demo broker; this integration does not connect to a live broker or send real-money orders.

## Build and deployment

Render extracts `Libertrade-Full-Source.zip` and installs the backend requirements. GitHub Actions builds the Android APK from the same archive.


Live quote handling prefers fresh WebSocket ticks and uses a rate-limited REST refresh when the stream is silent.
