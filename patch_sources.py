from pathlib import Path

root = Path("src/app/src/main/java/com/quantumai/trader")
replacements = {
    "Models.kt": [
        (r"\n    val demoLeverage", "\n    val demoLeverage"),
    ],
    "SettingsScreen.kt": [
        (r"\n    var demoLeverage", "\n    var demoLeverage"),
    ],
}
for filename, pairs in replacements.items():
    path = root / filename
    source = path.read_text(encoding="utf-8")
    for old, new in pairs:
        source = source.replace(old, new)
    path.write_text(source, encoding="utf-8")
    if r"\n    " in source:
        raise SystemExit(f"Unexpected escaped newline remains in {filename}")
print("Kotlin source patch applied")

# Make the demo reset refresh every dashboard data source before reporting success.
vm = root / "AppViewModel.kt"
source = vm.read_text(encoding="utf-8")
old_reset = """    fun resetDemo() {
        viewModelScope.launch {
            val r = safe { it.resetDemo() }
            if (r != null) {
                message = r.message
                history = emptyList()
                stats = null
                refreshNow()
            }
        }
    }"""
new_reset = """    fun resetDemo() {
        viewModelScope.launch {
            busy = true
            try {
                val result = safe { a ->
                    val reset = a.resetDemo()
                    // Read back the server state only after the reset response.
                    val freshStatus = a.status()
                    val freshAccount = a.account()
                    val freshPositions = a.positions()
                    val freshEvents = a.events()
                    val freshHistory = a.history(30)
                    val freshStats = a.stats(90)
                    listOf(reset, freshStatus, freshAccount, freshPositions, freshEvents, freshHistory, freshStats)
                }
                if (result != null) {
                    status = result[1] as Status
                    account = result[2] as Account
                    positions = result[3] as List<Position>
                    events = result[4] as List<EventItem>
                    history = result[5] as List<TradeRecord>
                    stats = result[6] as Stats
                    val reset = result[0] as DemoResetResponse
                    message = if (reset.ok && account?.balance == 10000.0 && positions.isEmpty() && history.isEmpty()) {
                        "Демо-счёт сброшен: 10 000 USD, открытых сделок нет, история очищена."
                    } else {
                        "Сервер ответил на сброс, но данные не совпали. Проверь подключение к серверу."
                    }
                }
            } finally {
                busy = false
            }
        }
    }"""
if (!source.includes(old_reset)) throw new Error("resetDemo function pattern not found; no change made");
source = source.replace(old_reset,new_reset);
vm.write_text(source,encoding="utf-8")
print("Demo reset refresh patch applied");
