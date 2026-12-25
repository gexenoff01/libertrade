from pathlib import Path

root = Path("src/app/src/main/java/com/quantumai/trader")

# Repair literal escaped newlines introduced in the source archive.
for filename in ("Models.kt", "SettingsScreen.kt"):
    path = root / filename
    source = path.read_text(encoding="utf-8")
    source = source.replace(r"\n    ", "\n    ")
    path.write_text(source, encoding="utf-8")

# Make reset refresh synchronously and show the actual server state.
vm = root / "AppViewModel.kt"
source = vm.read_text(encoding="utf-8")
old = """    fun resetDemo() {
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
new = """    fun resetDemo(balance: Double) {
        viewModelScope.launch {
            busy = true
            try {
                val reset = safe { it.resetDemo(balance) }
                if (reset != null) {
                    safe { a ->
                        status = a.status()
                        account = a.account()
                        positions = a.positions()
                        events = a.events()
                        history = a.history(30)
                        stats = a.stats(90)
                    }
                    message = reset.message
                }
            } finally {
                busy = false
            }
        }
    }"""
if old in source:
    source = source.replace(old, new)
elif "fun resetDemo(balance: Double)" not in source:
    raise SystemExit("Could not locate AppViewModel.resetDemo")
vm.write_text(source, encoding="utf-8")

# Reset dialog accepts a user-selected virtual balance.
screen = root / "SettingsScreen.kt"
source = screen.read_text(encoding="utf-8")
source = source.replace(
    '    var showReset by remember { mutableStateOf(false) }',
    '    var showReset by remember { mutableStateOf(false) }\n    var resetBalance by remember { mutableStateOf("10000") }'
)
old_dialog = """    if (showReset) {
        AlertDialog(
            onDismissRequest = { showReset = false },
            title = { Text("Сбросить демо-счёт?") },
            text = { Text("Баланс вернётся к 10 000 USD. Все открытые позиции и история внутреннего демо-счёта будут удалены. Реальный и брокерский MT5-счёт не затрагиваются.") },
            confirmButton = {
                TextButton(onClick = { showReset = false; vm.resetDemo() }) { Text("Сбросить") }
            },
            dismissButton = { TextButton(onClick = { showReset = false }) { Text("Отмена") } },
        )
    }"""
new_dialog = """    if (showReset) {
        AlertDialog(
            onDismissRequest = { showReset = false },
            title = { Text("Сбросить демо-счёт?") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Укажи новый виртуальный баланс в USD (от 1 до 10 000 000). Открытые позиции и история будут очищены.")
                    OutlinedTextField(
                        value = resetBalance,
                        onValueChange = { resetBalance = it.filter { ch -> ch.isDigit() }.take(8) },
                        label = { Text("Стартовый баланс, USD") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    val amount = resetBalance.toLongOrNull()
                    if (amount != null && amount in 1..10000000L) {
                        showReset = false
                        vm.resetDemo(amount.toDouble())
                    } else {
                        resetBalance = "10000"
                    }
                }) { Text("Сбросить") }
            },
            dismissButton = { TextButton(onClick = { showReset = false }) { Text("Отмена") } },
        )
    }"""
if old_dialog in source:
    source = source.replace(old_dialog, new_dialog)
elif 'vm.resetDemo(amount.toDouble())' not in source:
    raise SystemExit("Could not locate demo reset dialog")
screen.write_text(source, encoding="utf-8")

# API client: pass selected reset balance to the backend.
api = root / "ApiClient.kt"
source = api.read_text(encoding="utf-8")
source = source.replace(
    'suspend fun resetDemo(): DemoResetResponse = postEmpty("/demo/reset")',
    'suspend fun resetDemo(balance: Double): DemoResetResponse = postEmpty("/demo/reset?balance=$balance")'
)
api.write_text(source, encoding="utf-8")

# Backend reset accepts a bounded virtual balance.
backend = Path("src/backend/app")
main = backend / "main.py"
source = main.read_text(encoding="utf-8")
source = source.replace(
    'def reset_demo(_: str = Depends(auth)):\n    return svc.reset_demo()',
    'def reset_demo(balance: float = 10000.0, _: str = Depends(auth)):\n    return svc.reset_demo(balance)'
)
main.write_text(source, encoding="utf-8")

trading = backend / "trading.py"
source = trading.read_text(encoding="utf-8")
source = source.replace(
    '    def reset_demo(self) -> dict:\n',
    '    def reset_demo(self, balance: float = 10000.0) -> dict:\n'
)
source = source.replace(
    '        acc = self.client.account()\n        if acc.get("mode") != "DEMO" or not self.client.mock:\n',
    '        if not 1 <= float(balance) <= 10000000:\n            raise ValueError("Стартовый баланс должен быть от 1 до 10 000 000 USD")\n        acc = self.client.account()\n        if acc.get("mode") != "DEMO" or not self.client.mock:\n'
)
source = source.replace(
    '        self.client.reset_demo()\n        self.db.log("INFO", "MOCK demo account reset to 10000 USD; positions and history cleared")\n        return {"ok": True, "balance": 10000.0, "message": "Демо-счёт сброшен до 10 000 USD. История очищена."}',
    '        self.client.reset_demo(float(balance))\n        self.db.log("INFO", f"MOCK demo account reset to {float(balance):g} USD; positions and history cleared")\n        return {"ok": True, "balance": float(balance), "message": f"Демо-счёт сброшен до {float(balance):g} USD. Позиции и история очищены."}'
)
trading.write_text(source, encoding="utf-8")

client = backend / "mt5_client.py"
source = client.read_text(encoding="utf-8")
source = source.replace(
    '    def reset_demo(self):\n        """Reset the local mock account to its initial virtual balance."""\n        with self.lock:\n            self.balance = 10000.0',
    '    def reset_demo(self, balance: float = 10000.0):\n        """Reset the local mock account to a selected virtual balance."""\n        with self.lock:\n            self.balance = float(balance)'
)
client.write_text(source, encoding="utf-8")

print("Source fixes and configurable demo reset applied")
