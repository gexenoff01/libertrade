from pathlib import Path
import sys
root = Path(sys.argv[1])
base = root / "app/src/main/java/com/quantumai/trader"
replacements = {
"LoginScreen.kt": {
'"Your MT5 credentials stay on your backend and never reach this phone. " +\n                "Trading runs on a demo account unless you explicitly enable real trading in Settings."':
'"Данные доступа MT5 хранятся на сервере и не передаются на этот телефон. " +\n                "По умолчанию используется демо-счёт. Реальную торговлю можно отдельно разрешить в настройках."',
},
"SignalsScreen.kt": {
'"Market order at about ${price(s.entry)}\\nStop loss ${price(s.stopLoss)}\\nTake profit ${price(s.takeProfit)}\\n" +':
'"Рыночный ордер примерно по цене ${price(s.entry)}\\nСтоп-лосс ${price(s.stopLoss)}\\nТейк-профит ${price(s.takeProfit)}\\n" +',
'"Size ${s.suggestedLot?.toString() ?: "по настройкам риска"} lots\\n\\n" +':
'"Объём: ${s.suggestedLot?.toString() ?: "по настройкам риска"} лота\\n\\n" +',
'"Signals come from EMA, RSI and MACD rules on closed candles. They are not predictions and no strategy " +\n                    "guarantees profit. Trading with leverage can lose more than you expect. Test on demo first."':
'"Сигналы формируются по индикаторам EMA, RSI и MACD на закрытых свечах. Это не прогноз, и ни одна стратегия " +\n                    "не гарантирует прибыль. Торговля с кредитным плечом связана с риском потерь. Сначала проверьте работу на демо-счёте."',
},
"DashboardScreen.kt": {
'"Virtual demo broker: balance and trades are simulated. Market quotes are requested from SiftingIO."': '"Демо-брокер: баланс и сделки виртуальные. Котировки запрашиваются у SiftingIO."',
        '"Running on the server, scans every 20s" else "Off: you place trades manually from Signals"':
'"Работает на сервере, проверка каждые 20 сек." else "Выключена: сделки открываются вручную в разделе «Сигналы»"',
'"${p.volume} lots"': '"${p.volume} лота"',
},
"TradesScreen.kt": {
'"${t.volume} lots"': '"${t.volume} лота"',
'"${if (t.openPrice > 0) price(t.openPrice) else "?"} -> ${price(t.closePrice)}   closed ${fmtTime(t.closeTime)}"':
'"${if (t.openPrice > 0) price(t.openPrice) else "?"} → ${price(t.closePrice)}   закрыта ${fmtTime(t.closeTime)}"',
},
"ApiClient.kt": {
'"Enter a valid server address, e.g. https://trader.example.com"': '"Введите корректный адрес сервера, например https://trader.example.com"',
'"Use https:// for remote servers. Plain http is only allowed on your local network."': '"Для удалённых серверов используйте https://. Обычный http разрешён только в локальной сети."',
'"Server error (HTTP ${r.code})"': '"Ошибка сервера (HTTP ${r.code})"',
},
}
for filename, mapping in replacements.items():
    path = base / filename
    content = path.read_text(encoding="utf-8")
    for old, new in mapping.items():
        if old not in content:
            print(f"Пропуск отсутствующего или уже изменённого фрагмента {filename}: {old[:90]!r}")
            continue
        content = content.replace(old, new, 1)
    path.write_text(content, encoding="utf-8")
print("Russian localization applied.")
