# Libertrade

Android trading application with a Python FastAPI backend and MetaTrader 5 integration.

## Project contents

- `app/` — Android application (Kotlin / Jetpack Compose)
- `backend/` — FastAPI backend, trading logic, risk controls, indicators, and MT5 client
- `.github/workflows/` — Android build workflow

## Important integration status

MetaTrader 5 client code is included in the source. Libertex and Excent connectivity must be verified against their supported APIs before enabling live trading. Demo mode and explicit live-trading safeguards should be used during development.

## Source archive

The original project source archive will be added to this repository during migration.
