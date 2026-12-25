from pathlib import Path
import re

root = Path("src/app/src/main/java/com/quantumai/trader")
backend = Path("src/backend/app")

def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, got {count}")
    return text.replace(old, new, 1)

# Repair escaped newlines that were embedded in two Kotlin source lines.
for filename in ("Models.kt", "SettingsScreen.kt"):
    p = root / filename
    s = p.read_text(encoding="utf-8")
    s = s.replace(r"\\n    ", "\\n    ")
    p.write_text(s, encoding="utf-8")

# API sends the selected amount to the authenticated backend endpoint.
p = root / "ApiClient.kt"
s = p.read_text(encoding="utf-8")
s = replace_once(s,
    'suspend fun resetDemo(): DemoResetResponse = postEmpty("/demo/reset")',
    'suspend fun resetDemo(balance: Long): DemoResetResponse = postEmpty("/demo/reset?balance=$balance")',
    "ApiClient resetDemo")
p.write_text(s, encoding="utf-8")

# Reset dialog: user chooses a bounded starting balance.
p = root / "SettingsScreen.kt"
s = p.read_text(encoding="utf-8")
s = replace_once(s,
    '    var showReset by remember { mutableStateOf(false) }',
    '    var showReset by remember { mutableStateOf(false) }\n    var resetBalance by remember { mutableStateOf("10000") }',
    "reset dialog state")
old_dialog = '''    if (showReset) {
        AlertDialog(
            onDismissRequest = { showReset = false },
            title = { Text("Сбросить демо-счёт?") },
            text = { Text("Баланс вернётся к 10 000 USD. Все открытые позиции и история внутреннего демо-счёта будут удалены. Реальный и брокерский MT5-счёт не затрагиваются.") },
            confirmButton = {
                TextButton(onClick = { showReset = false; vm.resetDemo() }) { Text("Сбросить") }
            },
            dismissButton = { TextButton(onClick = { showReset = false }) { Text("Отмена") } },
        )
    }'''
new_dialog = '''    if (showReset) {
        AlertDialog(
            onDismissRequest = { showReset = false },
            title = { Text("Сбросить демо-счёт?") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Новый виртуальный баланс в USD: от 1 до 10 000 000. Открытые позиции и история будут очищены.")
                    OutlinedTextField(
                        value = resetBalance,
                        onValueChange = { resetBalance = it.filter(Char::isDigit).take(8) },
                        label = { Text("Стартовый баланс, USD") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    val amount = resetBalance.toLongOrNull()
                    if (amount != null && amount in 1L..10000000L) {
                        showReset = false
                        vm.resetDemo(amount)
                    }
                }) { Text("Сбросить") }
            },
            dismissButton = { TextButton(onClick = { showReset = false }) { Text("Отмена") } },
        )
    }'''
s = replace_once(s, old_dialog, new_dialog, "reset dialog body")
p.write_text(s, encoding="utf-8")

# ViewModel waits for the reset response, refreshes all dashboard state, and reports errors.
p = root / "AppViewModel.kt"
s = p.read_text(encoding="utf-8")
old_vm = '''    fun resetDemo() {
        viewModelScope.launch {
            val r = safe { it.resetDemo() }
            if (r != null) {
                message = r.message
                history = emptyList()
                stats = null
                refreshNow()
            }
        }
    }'''
new_vm = '''    fun resetDemo(balance: Long) {
        viewModelScope.launch {
            busy = true
            try {
                val r = safe { it.resetDemo(balance) }
                if (r != null) {
                    safe { a ->
                        status = a.status()
                        account = a.account()
                        positions = a.positions()
                        events = a.events()
                        history = a.history(30)
                        stats = a.stats(90)
                    }
                    message = r.message
                }
            } finally {
                busy = false
            }
        }
    }'''
s = replace_once(s, old_vm, new_vm, "ViewModel resetDemo")
p.write_text(s, encoding="utf-8")

# Backend route validates and forwards the chosen balance.
p = backend / "main.py"
s = p.read_text(encoding="utf-8")
s = replace_once(s,
    'def reset_demo(_: str = Depends(auth)):\n    return svc.reset_demo()',
    'def reset_demo(balance: float = 10000.0, _: str = Depends(auth)):\n    return svc.reset_demo(balance)',
    "backend reset route")
p.write_text(s, encoding="utf-8")

# Service clears positions/history and stores the requested starting balance.
p = backend / "trading.py"
s = p.read_text(encoding="utf-8")
s = replace_once(s,
    '    def reset_demo(self) -> dict:\n        acc = self.client.account()',
    '    def reset_demo(self, balance: float = 10000.0) -> dict:\n        if not 1 <= float(balance) <= 10000000:\n            raise ValueError("Стартовый баланс должен быть от 1 до 10 000 000 USD")\n        acc = self.client.account()',
    "TradingService reset signature")
s = replace_once(s,
    '        self.client.reset_demo()\n        self.db.log("INFO", "MOCK demo account reset to 10000 USD; positions and history cleared")\n        return {"ok": True, "balance": 10000.0, "message": "Демо-счёт сброшен до 10 000 USD. История очищена."}',
    '        self.client.reset_demo(float(balance))\n        self.db.log("INFO", f"MOCK demo account reset to {float(balance):g} USD; positions and history cleared")\n        return {"ok": True, "balance": float(balance), "message": f"Демо-счёт сброшен до {float(balance):g} USD. Позиции и история очищены."}',
    "TradingService reset body")
p.write_text(s, encoding="utf-8")

# Mock broker applies the requested amount.
p = backend / "mt5_client.py"
s = p.read_text(encoding="utf-8")
s = replace_once(s,
    '    def reset_demo(self):\n        """Reset the local mock account to its initial virtual balance."""\n        with self.lock:\n            self.balance = 10000.0',
    '    def reset_demo(self, balance: float = 10000.0):\n        """Reset the local mock account to a selected virtual balance."""\n        with self.lock:\n            self.balance = float(balance)',
    "MockClient reset")
p.write_text(s, encoding="utf-8")

print("PATCH_OK: configurable demo balance is wired app -> API -> service -> mock account")
