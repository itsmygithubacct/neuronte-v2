"""Write a self-contained type tester. All font resources are local."""

import argparse
import base64
import json
from pathlib import Path

S = Path(__file__).resolve().parent


def load_fonts(dest, faces):
    css = []
    for f in faces:
        src = base64.b64encode((dest / f["woff2"]).read_bytes()).decode("ascii")
        css.append(
            "@font-face{font-family:'"
            + f["family"]
            + "';font-style:normal;font-weight:400;src:url(data:font/woff2;base64,"
            + src
            + ")format('woff2');font-display:swap}"
        )
    return "\n".join(css)


def render(dest, data):
    """Create a tester for the file types present in this edition."""
    page = (S / "page.html").read_text()
    fontcss = load_fonts(dest, data["families"])
    j = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    out = page.replace("__WEB__", fontcss).replace("__STYLE__", (S / "page.css").read_text())
    return out.replace("__SCRIPT__", (S / "page.js").read_text()).replace("__DATA__", j)


def tester(dest):
    data = json.loads((dest / "catalogue.json").read_text())
    optional = dest / "extras/extended.json"
    if optional.is_file():
        addition = json.loads(optional.read_text())
        current = next((f for f in data["families"] if f["name"] == addition["name"]), None)
        if (
            current
            and current["weights_sha256"] == addition["standard_sha256"]
            and (dest / addition["model"]).is_file()
        ):
            current["largeModel"] = addition["model"]
    (dest / "index.html").write_text(render(dest, data))
    print("Type tester with", len(data["families"]), "families")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=S.parent / "bundle")
    tester(p.parse_args().out)
