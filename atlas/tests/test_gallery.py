"""Smoke-test a local, offline Atlas page in an isolated browser profile."""

import argparse
import base64
import contextlib
import json
import os
import select
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


class Browser:
    def __init__(self, folder):
        self.folder = folder
        self.seq = 0
        self.wire = b""
        self.events = []
        self.sid = None

    def __enter__(self):
        self.profile = tempfile.mkdtemp(prefix="profile-", dir=self.folder)
        self.ri, self.wo = os.pipe()
        self.ro, self.wi = os.pipe()

        def map_fds():
            os.dup2(self.ri, 3)
            os.dup2(self.wi, 4)

        # Allocate both ends before duplicating so the child sees fd 3 and 4.
        self.log = open(self.folder / "browser-verification.log", "wb")
        self.proc = subprocess.Popen(
            [
                "chromium",
                "--headless",
                "--no-first-run",
                "--disable-sync",
                "--disable-component-update",
                "--disable-background-networking",
                "--disable-gpu",
                "--remote-debugging-pipe",
                "--user-data-dir=" + self.profile,
                "about:blank",
            ],
            preexec_fn=map_fds,
            pass_fds=tuple(set((self.ri, self.wi, 3, 4))),
            stdin=subprocess.DEVNULL,
            stdout=self.log,
            stderr=self.log,
        )
        os.close(self.ri)
        os.close(self.wi)
        r = self.call("Target.getTargets")
        page = next(t["targetId"] for t in r["targetInfos"] if t["type"] == "page")
        self.sid = self.call("Target.attachToTarget", targetId=page, flatten=True)["sessionId"]
        for item in ["Page.enable", "Runtime.enable", "Log.enable", "Network.enable"]:
            self.call(item)
        return self

    def call(self, method, **params):
        self.seq += 1
        msg = dict(id=self.seq, method=method, params=params)
        if self.sid:
            msg["sessionId"] = self.sid
        blob = json.dumps(msg).encode() + b"\x00"
        while blob:
            n = os.write(self.wo, blob)
            blob = blob[n:]
        end = time.monotonic() + 40
        while time.monotonic() < end:
            while not b"\x00" in self.wire:
                if not select.select([self.ro], [], [], 40)[0]:
                    raise TimeoutError(method)
                chunk = os.read(self.ro, 65536)
                if not chunk:
                    raise ConnectionError(method)
                self.wire += chunk
            line, self.wire = self.wire.split(b"\x00", 1)
            data = json.loads(line)
            if data.get("id") == self.seq:
                if "error" in data:
                    raise ValueError((method, data["error"]))
                return data.get("result", {})
            if data.get("method") in (
                "Runtime.exceptionThrown",
                "Log.entryAdded",
                "Network.requestWillBeSent",
            ):
                self.events.append(data)
        raise TimeoutError(method)

    def eval(self, s):
        r = self.call("Runtime.evaluate", expression=s, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise ValueError(str(r["exceptionDetails"])[:500])
        return r["result"].get("value")

    def go(self, path, width=1380, height=995):
        self.size(width, height)
        self.call("Page.navigate", url=path.resolve().as_uri())
        self.eval("""new Promise((resolve,reject)=>{
          const end=performance.now()+12000
          function ready(){
            if(document.documentElement?.dataset.ready==='yes')resolve(true)
            else if(performance.now()>end)reject(Error('Fonts or scripts failed'))
            else requestAnimationFrame(ready)
          }
          ready()
        })""")

    def size(self, width, height):
        self.call(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=height,
            deviceScaleFactor=1,
            mobile=False,
        )

    def save(self, path):
        self.eval(
            "new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))"
        )
        img = self.call("Page.captureScreenshot", format="png", captureBeyondViewport=False)
        path.write_bytes(base64.b64decode(img["data"]))

    def __exit__(self, *exc):
        with contextlib.suppress(Exception):
            self.call("Browser.close")
        with contextlib.suppress(Exception):
            self.proc.wait(timeout=5)
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=10)
        os.close(self.wo)
        os.close(self.ro)
        self.log.close()
        shutil.rmtree(self.profile, ignore_errors=True)


def test(b, root, out):
    data = json.loads((root / "catalogue.json").read_text())
    count = len(data["families"])
    b.go(root / "index.html")
    report = b.eval("""({ready:document.documentElement.dataset.ready,
                cards:document.querySelectorAll('.card').length,
                loaded:[...document.fonts].filter(f=>f.status==='loaded').length,
                error:[...document.fonts].filter(f=>f.status==='error').length,
                narrow:[...document.querySelectorAll('.spec')].filter(t=>t.scrollWidth>t.clientWidth+2).length})""")
    print("Catalogue", report, flush=True)
    assert report["cards"] == report["loaded"] == count and report["error"] == report["narrow"] == 0
    b.save(out / "desktop.png")
    assert b.eval(
        """el('find').value='ninja';refresh();filters.map(f=>f.name).includes('Shinobi')"""
    )
    assert b.eval("""el('reset').click();filters.length""") == count
    assert b.eval("""el('preview').value="City Lights";type();el('upper').click();
            [...document.querySelectorAll('.spec')].every(n=>n.textContent==='CITY LIGHTS')""")
    assert (
        b.eval("""el('size').value=43;type();document.querySelector('.spec').style.fontSize""")
        == "43px"
    )
    assert b.eval("""el('preview').value='Hello 🌐';type();!el('warn').hidden""")
    assert b.eval("""el('reset').click();document.querySelector('.star').click();
        el('stars').click(); [saved.size,filters.length,el('save').hidden]""") == [1, 1, False]
    assert b.eval("""el('stars').click();document.querySelector('.star').click();saved.size""") == 0
    assert b.eval("""el('theme').click();document.documentElement.dataset.theme""") == "night"
    assert (
        b.eval("""document.querySelector('.detail').click();el('inventory').open=true;
        listGlyphs();el('glyphs').childElementCount""")
        == 410
    )
    b.eval("el('inventory').open=false")
    assert b.eval("""el('next').click();active.name""") == "Shinobi"
    b.save(out / "detail.png")
    standard = (root / "weights").is_dir()
    extended = (root / "extras/extended.json").is_file()
    links = b.eval("""all.map(f=>{
      openFace(f);return [...document.querySelectorAll('#dialog a[download]')].filter(a=>!a.hidden).map(a=>a.getAttribute('href'))})""")
    assert all((root / p).is_file() for paths in links for p in paths)
    for f, files in zip(data["families"], links):
        expected = [f["ttf"], f["woff2"]]
        if standard:
            expected.append(f["model"])
        if extended and f["name"] == "Bonanza":
            expected.append(json.loads((root / "extras/extended.json").read_text())["model"])
        assert files == expected, (f["name"], expected, files)
    assert b.eval("""el('cmd').textContent.startsWith('neuronte-atlas ')""") == standard
    if extended:
        assert b.eval("""openFace(all.find(f=>f.name==='Bonanza'));el('full').open=true;
            !el('full').hidden && el('fullcmd').textContent.includes('--extended') && el('reader').getAttribute('href')==='./extras/README.md'""")
        assert (root / "extras/README.md").is_file()
        b.save(out / "bonanza.png")
        assert b.eval(
            """el('next').click();el('full').hidden && !el('largeModel').hasAttribute('href')"""
        )
    if not standard:
        assert b.eval(
            """el('cmd').textContent.includes('font-family') && el('model').hidden && !el('model').hasAttribute('href')"""
        )
    static = b.eval(
        """[...document.querySelectorAll('a[href]:not([download])')].map(a=>a.getAttribute('href'))"""
    )
    assert all((root / p).is_file() for p in static)
    b.eval("el('dialog').close();el('theme').click();el('reset').click()")
    groups = b.eval("""Array.from(el('group').options).slice(1).map(o=>{
        el('group').value=o.value;refresh();return filters.length})""")
    assert sum(groups) == count
    b.eval("el('reset').click();window.scrollTo(0,0)")
    b.size(390, 900)
    b.save(out / "mobile.png")
    assert b.eval("document.documentElement.scrollWidth<=innerWidth")
    assert b.eval(
        """document.querySelector('.spec').click();el('dialog').scrollWidth<=el('dialog').clientWidth+1"""
    )
    b.save(out / "mobile-detail.png")
    b.eval("el('dialog').close()")
    b.size(320, 740)
    b.eval("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")
    assert b.eval("document.documentElement.scrollWidth<=innerWidth")
    problems = []
    for event in b.events:
        method = event["method"]
        params = event["params"]
        if method == "Runtime.exceptionThrown":
            problems.append(str(params)[:250])
        if method == "Log.entryAdded" and params["entry"]["level"] == "error":
            problems.append(str(params["entry"]["text"])[:250])
        if method == "Network.requestWillBeSent" and not params["request"]["url"].startswith(
            ("data:", "file:", "about:")
        ):
            problems.append("external resource")
    print("UI tests, groups", groups, "errors", problems, flush=True)
    assert not problems
    report.update(groups=groups, errors=problems, download_targets=sum(map(len, links)))
    (out / "browser-report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with Browser(args.out) as b:
        test(b, args.root, args.out)
