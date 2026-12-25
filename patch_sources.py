from pathlib import Path

root = Path("src/app/src/main/java/com/quantumai/trader")
replacements = {
    "Models.kt": [
        (r"\\n    val demoLeverage", "\n    val demoLeverage"),
    ],
    "SettingsScreen.kt": [
        (r"\\n    var demoLeverage", "\n    var demoLeverage"),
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
