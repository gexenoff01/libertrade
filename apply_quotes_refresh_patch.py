import io
import zipfile
from pathlib import Path

archive = Path("Libertrade-Full-Source.zip")
with zipfile.ZipFile(archive, "r") as src:
    files = {n: src.read(n) for n in src.namelist()}

def get(suffix):
    matches = [n for n in files if n.endswith(suffix)]
    if len(matches) != 1:
        raise SystemExit(f"Expected one {suffix}, found {matches}")
    return matches[0]

def edit(suffix, replacements):
    name = get(suffix)
    value = files[name].decode("utf-8")
    for old, new in replacements:
        if new in value:
            continue
        if old not in value:
            raise SystemExit(f"Patch anchor missing in {name}: {old[:100]!r}")
        value = value.replace(old, new, 1)
    files[name] = value.encode("utf-8")

edit("backend/app/main.py", [(
'''@app.get("/positions")
def positions(_: str = Depends(auth)):
    return svc.client.positions()
''',
'''@app.get("/positions")
def positions(_: str = Depends(auth)):
    return svc.client.positions()


@app.get("/quotes/refresh")
def refresh_quotes(_: str = Depends(auth)):
    symbols = list(getattr(svc.client, "BASE", {}).keys()) or list(svc.settings.symbols)
    refreshed, failed = [], []
    for symbol in symbols:
        try:
            bid, ask = svc.client.tick(symbol)
            refreshed.append(f"{symbol} {bid:.5f}/{ask:.5f}")
        except Exception as e:
            failed.append(f"{symbol}: {e}")
    if not refreshed:
        raise MT5Error("Не удалось обновить котировки: " + "; ".join(failed))
    result = "Котировки обновлены: " + ", ".join(refreshed)
    if failed:
        result += ". Ошибки: " + "; ".join(failed)
    return result
''')])

edit("app/src/main/java/com/quantumai/trader/ApiClient.kt", [(
'''    suspend fun status(): Status = get("/status")
''',
'''    suspend fun status(): Status = get("/status")
    suspend fun refreshQuotes(): String = get("/quotes/refresh")
''')])

edit("app/src/main/java/com/quantumai/trader/AppViewModel.kt", [(
'''    var problem by mutableStateOf<String?>(null); private set
''',
'''    var problem by mutableStateOf<String?>(null); private set
    var quotesRefreshing by mutableStateOf(false); private set
    var quotesMessage by mutableStateOf<String?>(null); private set
'''),(
'''    fun refreshSignals() {
''',
'''    fun refreshQuotes() {
        viewModelScope.launch {
            quotesRefreshing = true
            quotesMessage = null
            try {
                val result = safe(false) { it.refreshQuotes() }
                if (result != null) {
                    quotesMessage = result
                    message = result
                }
            } finally {
                quotesRefreshing = false
            }
        }
    }

    fun refreshSignals() {
''')])

edit("app/src/main/java/com/quantumai/trader/DashboardScreen.kt", [(
'''        vm.problem?.let { item { Banner(it, QColors.Red) } }
''',
'''        vm.problem?.let { item { Banner(it, QColors.Red) } }
        item {
            Panel {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Котировки", color = QColors.Text, fontWeight = FontWeight.SemiBold)
                        Text(vm.quotesMessage ?: "Нажми, чтобы запросить свежие цены", color = QColors.Muted, fontSize = 11.sp)
                    }
                    TextButton(onClick = { vm.refreshQuotes() }, enabled = !vm.quotesRefreshing) {
                        Text(if (vm.quotesRefreshing) "Обновление…" else "Обновить котировки")
                    }
                }
            }
        }
''')])

out = io.BytesIO()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
    for name, data in files.items():
        dst.writestr(name, data)
archive.write_bytes(out.getvalue())
print("QUOTE_REFRESH_PATCH_OK")
