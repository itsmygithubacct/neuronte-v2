"""Run on an isolated Xvfb display. No real desktop is used or captured."""

import argparse
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch


def test(src, library, out):
    if os.environ.get("ATLAS_ISOLATED_DISPLAY") != "yes":
        raise SystemExit("Run on an isolated display, as described in the build notes.")
    data = json.loads((src / "catalogue.json").read_text())
    cli = runpy.run_path(str(src / "bin" / "neuronte-atlas"))
    sys.path.insert(0, str(src / "bin"))
    import atlas_studio as studio

    out.mkdir(parents=True, exist_ok=True)
    root = tk.Tk(className="NeuronteAtlas")
    errors = []
    root.report_callback_exception = lambda *err: errors.append(str(err[1]))
    ui = studio.Studio(
        root, src, data["families"], data["families"][0], cli["library"](library), cli["draw"]
    )

    def ready(test, timeout=25):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            root.update()
            if errors:
                raise AssertionError(errors)
            if test():
                return
            time.sleep(0.015)
        raise AssertionError(("timed out", ui.state.get(), ui.get_text()))

    def wait_render():
        ready(lambda: ui.rendered is not None or "does not contain" in ui.state.get())
        assert ui.image is not None and ui.rendered
        assert str(ui.savebutton.cget("state")) == "normal"

    def proof(name):
        root.update()
        if shutil.which("import"):
            subprocess.run(
                ["import", "-window", str(root.winfo_id()), str(out / (name + ".png"))],
                check=True,
                timeout=10,
            )

    try:
        wait_render()
        assert ui.get_text() == "Bell Tower"
        assert ui.image.width() > 100
        proof("native")
        ui.lookup.set("ninja")
        assert [f["name"] for f in ui.visible] == ["Shinobi"]
        ui.select_first()
        wait_render()
        assert ui.active["name"] == "Shinobi" and ui.get_text() == "NIGHT RUN"
        ui.clear_filter()
        ui.replace("City limits\nRoute 66")
        ui.boldwidget.invoke()
        ui.px.set(62)
        ui.swap()
        ui.step(1)
        wait_render()
        assert ui.active["name"] == "Sundown" and ui.get_text() == "City limits\nRoute 66"
        want = cli["draw"](ui.library, ui.active, ui.get_text(), 62, 1, 0xFFFFFFFF, 0xFF151819)
        assert ui.rendered == want
        proof("multiline")
        with tempfile.TemporaryDirectory(dir=out) as t:
            target = Path(t) / "proof.png"
            with patch.object(studio.filedialog, "asksaveasfilename", return_value=str(target)):
                ui.save()
                assert target.read_bytes() == want
                target.write_bytes(b"original")
                with patch.object(studio.messagebox, "showinfo") as warning:
                    ui.save()
                    warning.assert_called_once()
                assert target.read_bytes() == b"original"
        ui.replace("Hello 🌍")
        ready(lambda: "U+1F30D" in ui.state.get())
        assert (
            ui.image is None
            and ui.rendered is None
            and str(ui.savebutton.cget("state")) == "disabled"
        )
        ui.replace("")
        ready(lambda: "Enter a line" in ui.state.get())
        ui.lookup.set("nonexistent-term")
        assert not ui.visible
        ui.clear_filter()
        ui.px.set(120)
        ui.replace("WXYZ WXYZ WXYZ WXYZ WXYZ")
        wait_render()
        root.update_idletasks()
        assert ui.hscroll.winfo_ismapped()
        ui.boldwidget.invoke()
        ui.swap()
        ui.px.set(50)
        root.geometry("700x506")
        ui.choose(data["families"][0], True)
        wait_render()
        root.update_idletasks()
        for widget in (ui.title, ui.inkbutton, ui.paperbutton, ui.savebutton, ui.sample, ui.canvas):
            assert widget.winfo_ismapped()
            assert (
                widget.winfo_rootx() + widget.winfo_width()
                <= root.winfo_rootx() + root.winfo_width()
            ), str(widget)
        assert ui.canvas.winfo_height() > 64
        proof("compact")
        ui.replace("One")
        ui.replace("Two")
        ui.replace("Three")
        wait_render()
        assert ui.rendered == cli["draw"](
            ui.library, ui.active, "Three", 50, 0, 0xFF151819, 0xFFFFFFFF
        )
        assert not errors
        assert not ui.switch_model.winfo_ismapped()
        print(
            "Studio passed native output, selection, search, async updates, overflow, save and compact layout tests."
        )
    finally:
        ui.close()
        ui.thread.join(timeout=15)
        assert not ui.thread.is_alive()
    if not (src / "extras/extended.json").exists():
        return
    faces = data["families"]
    base = cli["find"](faces, "Bonanza").copy()
    reader = cli["select_extended"](faces, None)
    choice = cli["find"](faces, "Bonanza")
    root = tk.Tk(className="NeuronteAtlas")
    root.report_callback_exception = lambda *err: errors.append(str(err[1]))
    ui = studio.Studio(
        root, src, faces, choice, cli["library"](reader), cli["draw"], size=84, text="BRASS & IRON"
    )
    try:
        wait_render()
        assert ui.switch_model.winfo_ismapped() and "107 networks" in ui.state.get()
        full = ui.rendered
        proof("bonanza-full")
        ui.switch_model.invoke()
        assert ui.rendered is None and str(ui.savebutton.cget("state")) == "disabled"
        wait_render()
        small = ui.rendered
        assert small != full and "91 networks" in ui.state.get()
        assert small == cli["draw"](
            cli["library"](library), base, "BRASS & IRON", 84, 0, 0xFF151819, 0xFFFFFFFF
        )
        proof("bonanza-standard")
        ui.step(1)
        root.update()
        assert not ui.switch_model.winfo_ismapped()
        ui.step(-1)
        ui.switch_model.invoke()
        root.geometry("700x506")
        wait_render()
        assert ui.rendered == full and "107 networks" in ui.state.get()
        assert ui.switch_model.winfo_x() > 0 and ui.switch_model.winfo_width() >= 100
        proof("bonanza-compact")
        assert not errors
        print(
            "The 48 MiB studio changed models without changing the text or size. Standard matched stock."
        )
    finally:
        ui.close()
        ui.thread.join(timeout=15)
        assert not ui.thread.is_alive()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("src", type=Path)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    test(a.src.resolve(), a.library.resolve(), a.out.resolve())
