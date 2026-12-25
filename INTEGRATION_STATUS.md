# Market data integration

- Provider: SiftingIO REST + WebSocket.
- Supported symbols in the demo mock broker: EURUSD, GBPUSD, USDJPY, XAUUSD, BTCUSD.
- The API key is read from the server-only `SIFTING_API_KEY` environment variable.
- Quotes use live bid/ask ticks; chart/indicator candles use historical OHLC bars.
- All order execution remains inside the virtual demo broker. No live broker order endpoint is called.
- CI uses its existing local test fixture only while pytest is running; production startup requires the SiftingIO API key.

Automated tests run without a provider key; this test-only path is isolated by pytest's runtime marker and is not used by the Render service.
