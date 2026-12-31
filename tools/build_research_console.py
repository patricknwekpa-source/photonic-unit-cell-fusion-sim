from pathlib import Path
import json

root = Path(__file__).resolve().parents[1]
data = json.loads((root / "results/research_screen.json").read_text())
data["readiness"] = json.loads((root / "results/research_readiness.json").read_text())
template = (root / "web/research.html").read_text()
assert template.count("__SCREEN_JSON__") == 1
(root / "results/research_console.html").write_text(
    template.replace(
        "__SCREEN_JSON__", json.dumps(data, allow_nan=False).replace("<", r"\u003c")
    )
)
