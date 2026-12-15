"""Optional local Tk front end for the Neuronte native renderer."""

import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

INK = "#191a18"
RED = "#bf381f"
BG = "#f5f3ee"
PANEL = "#fffefa"
LINE = "#d9d5cd"
SOFT = "#51615d"
SELECT = "#fbdfd4"
FONT = "DejaVu Sans"
CODE = "DejaVu Sans Mono"


class Studio:
    def __init__(
        self,
        root,
        folder,
        faces,
        choice,
        lib,
        draw,
        size=88,
        ink="#151819",
        paper="#ffffff",
        bold=0,
        text="",
    ):
        self.root = root
        self.folder = Path(folder)
        self.all = faces
        self.active = choice
        self.renderer = draw
        self.library = lib
        self.visible = faces
        self.full_model = True
        self.queue = queue.Queue()
        self.results = queue.Queue()
        self.generation = 0
        self.timer = None
        self.image = None
        self.rendered = None
        self.ink = ink
        self.paper = paper
        self.px = tk.IntVar(root, size)
        self.bold = tk.IntVar(root, bold)
        self.lookup = tk.StringVar(root, "")
        self.state = tk.StringVar(root, "")
        self.closed = False
        root.title(
            "Neuronte Atlas  ·  Native studio"
            + ("  ·  48 MiB" if any(f.get("extended") for f in faces) else "")
        )
        root.configure(background=BG)
        width = min(1100, root.winfo_screenwidth() - 32)
        height = min(698, root.winfo_screenheight() - 70)
        root.geometry("%dx%d" % (max(700, width), max(506, height)))
        root.minsize(700, 506)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(1, weight=1)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self.sample.bind("<<Modified>>", self.modified)
        self.sample.bind("<Tab>", lambda e: self.focus_next())
        self.lookup.trace_add("write", lambda *args: self.relist())
        self.px.trace_add("write", lambda *args: self.schedule())
        self.root.bind("<Control-s>", lambda e: self.save())
        self.root.bind("<Control-f>", lambda e: self.focus_lookup())
        self.root.bind("<Control-Down>", lambda e: self.step(1))
        self.root.bind("<Control-Up>", lambda e: self.step(-1))
        self.root.bind("<Escape>", lambda e: self.clear_filter())
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()
        self.relist()
        self.choose(choice, True)
        if text:
            self.replace(text)
        self.receive_timer = self.root.after(35, self.receive)

    def label(self, parent, text, size=10, strong=False, fg=INK, bg=BG, mono=False, **kwargs):
        return tk.Label(
            parent,
            text=text,
            font=(CODE if mono else FONT, -size, "bold" if strong else "normal"),
            fg=fg,
            bg=bg,
            padx=0,
            pady=0,
            anchor="w",
            **kwargs,
        )

    def button(self, parent, text, callback, accent=False, tiny=False):
        return tk.Button(
            parent,
            text=text,
            font=(FONT, -12 if tiny else -13, "bold"),
            fg="white" if accent else INK,
            bg=RED if accent else PANEL,
            activeforeground="white",
            activebackground=INK,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=RED if accent else LINE,
            highlightcolor=RED,
            padx=9 if tiny else 16,
            pady=6 if tiny else 9,
            command=callback,
            cursor="hand2",
        )

    def build(self):
        top = tk.Frame(self.root, bg=INK, padx=22, pady=13)
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.label(top, "Neuronte", 22, True, "white", INK).pack(side="left")
        self.label(top, "v2", 14, True, "#ff835f", INK, True).pack(side="left", padx=(6, 24))
        self.label(top, "NATIVE STUDIO", 12, False, "#e3e1dc", INK, True).pack(side="left")
        self.button(top, "Compare all", self.gallery, False, True).pack(side="right")
        self.switch_model = self.button(top, "Use standard", self.compare_model, False, True)
        side = tk.Frame(self.root, bg=PANEL, width=218, highlightthickness=0)
        side.grid(row=1, column=0, sticky="nsw")
        side.pack_propagate(False)
        section = tk.Frame(side, bg=PANEL)
        section.pack(fill="x", pady=(20, 9), padx=15)
        self.label(section, "Families", 16, True, bg=PANEL).pack(side="left")
        self.total = self.label(section, "", 12, True, RED, PANEL, True)
        self.total.pack(side="right")
        search = tk.Frame(side, bg=BG, highlightbackground=LINE, highlightthickness=1)
        search.pack(fill="x", padx=14, pady=(1, 13))
        self.search = tk.Entry(
            search,
            relief="flat",
            bg=BG,
            fg=INK,
            width=11,
            textvariable=self.lookup,
            font=(FONT, -14),
            highlightthickness=0,
            insertbackground=RED,
        )
        self.search.pack(side="left", fill="x", expand=True, padx=(7, 0), pady=7)
        self.search.bind("<Return>", lambda e: self.select_first())
        self.search.bind("<Down>", lambda e: self.select_first())
        self.filterbutton = tk.Button(
            search,
            command=self.clear_filter,
            text="Find",
            font=(FONT, -12),
            fg=SOFT,
            bg=BG,
            relief="flat",
            bd=0,
            padx=5,
            cursor="hand2",
        )
        self.filterbutton.pack(side="right")
        area = tk.Frame(side, bg=PANEL)
        area.pack(fill="both", expand=True, padx=(8, 5), pady=(0, 8))
        scroll = ttk.Scrollbar(area, orient="vertical")
        self.list = tk.Listbox(
            area,
            exportselection=False,
            activestyle="none",
            bg=PANEL,
            fg=INK,
            selectbackground=SELECT,
            selectforeground=INK,
            bd=0,
            highlightthickness=1,
            highlightbackground=PANEL,
            highlightcolor=RED,
            relief="flat",
            font=(CODE, -15),
            selectborderwidth=3,
            yscrollcommand=scroll.set,
        )
        self.list.bind("<<ListboxSelect>>", self.select)
        scroll.configure(command=self.list.yview)
        scroll.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)
        pane = tk.Frame(self.root, bg=BG, padx=22, pady=17)
        pane.grid(row=1, column=1, sticky="nsew")
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(3, weight=1)
        section = tk.Frame(pane, bg=BG)
        section.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        self.title = self.label(section, "", 26, True)
        self.title.pack(side="left")
        self.number = self.label(section, "", 12, False, RED, BG, True)
        self.number.pack(side="left", padx=16)
        self.button(section, "Use sample", self.use_sample, False, True).pack(side="right")
        self.description = self.label(pane, "", 13, False, SOFT)
        self.description.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        self.sample = tk.Text(
            pane,
            font=(FONT, -17),
            fg=INK,
            bg=PANEL,
            wrap="none",
            height=3,
            width=14,
            highlightcolor=RED,
            highlightbackground=LINE,
            highlightthickness=1,
            bd=0,
            insertbackground=RED,
            relief="flat",
            padx=12,
            pady=9,
            undo=True,
        )
        self.sample.grid(row=2, column=0, sticky="ew")
        box = tk.Frame(pane, highlightthickness=1, highlightbackground=LINE, bg=LINE)
        box.grid(row=3, column=0, sticky="nsew", pady=14)
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(box, width=1, height=1, bg=self.paper, bd=0, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda e: self.place())
        self.hscroll = ttk.Scrollbar(box, orient="horizontal", command=self.canvas.xview)
        self.vscroll = ttk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.hscroll.grid(row=1, column=0, sticky="ew")
        self.vscroll.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(xscrollcommand=self.hscroll.set, yscrollcommand=self.vscroll.set)
        strip = tk.Frame(pane, bg=BG)
        strip.grid(row=4, column=0, sticky="ew")
        strip.columnconfigure(1, weight=1)
        self.readout = self.label(strip, "", 13, True, INK, BG, True, width=6)
        self.readout.grid(row=0, column=0, sticky="w")
        scale = tk.Scale(
            strip,
            variable=self.px,
            from_=8,
            to=256,
            orient="horizontal",
            showvalue=0,
            highlightthickness=0,
            sliderlength=14,
            width=12,
            bg=INK,
            activebackground=RED,
            bd=0,
            troughcolor=LINE,
            sliderrelief="flat",
            relief="flat",
            length=68,
        )
        scale.grid(row=0, column=1, sticky="ew", padx=9)
        self.boldwidget = tk.Checkbutton(
            strip,
            variable=self.bold,
            command=self.schedule,
            text="Bold",
            font=(FONT, -13, "bold"),
            fg=INK,
            bg=BG,
            activebackground=BG,
            selectcolor=PANEL,
            bd=0,
        )
        self.boldwidget.grid(row=0, column=2, padx=(0, 7))
        self.inkbutton = self.button(strip, "Ink", lambda: self.color("ink"), False, True)
        self.paperbutton = self.button(strip, "Paper", lambda: self.color("paper"), False, True)
        self.inkbutton.grid(row=0, column=3, padx=2)
        self.paperbutton.grid(row=0, column=4, padx=2)
        self.button(strip, "Swap", self.swap, False, True).grid(row=0, column=5, padx=(2, 0))
        lower = tk.Frame(pane, bg=BG)
        lower.grid(row=5, column=0, sticky="ew", pady=(14, 0))
        lower.columnconfigure(0, weight=1)
        self.status = self.label(
            lower, "", 12, False, SOFT, textvariable=self.state, justify="left", wraplength=340
        )
        self.status.grid(row=0, column=0, sticky="ew")
        self.savebutton = self.button(lower, "Save PNG", self.save, True)
        self.savebutton.grid(row=0, column=1, padx=(6, 0))
        lower.bind(
            "<Configure>", lambda e: self.status.configure(wraplength=max(132, e.width - 135))
        )
        self.colors()

    def focus_next(self):
        self.sample.tk_focusNext().focus_set()
        return "break"

    def focus_lookup(self):
        self.search.focus_set()
        self.search.selection_range(0, "end")
        return "break"

    def gallery(self):
        path = self.folder / "index.html"
        if not webbrowser.open(path.as_uri()):
            self.state.set(str(path))

    def relist(self):
        query = self.lookup.get().lower().strip().split()
        self.filterbutton.configure(text="Clear" if query else "Find")
        self.visible = [
            f
            for f in self.all
            if all(
                token
                in (
                    " ".join(
                        [
                            f["family"],
                            f["style"],
                            f["id"],
                            f["use"],
                            "mono fixed width" if f["monospace"] else "",
                        ]
                    )
                ).lower()
                for token in query
            )
        ]
        self.list.delete(0, "end")
        for f in self.visible:
            self.list.insert("end", f" {f['id']}  {f['name']}")
        self.total.configure(text=str(len(self.visible)) + " / " + str(len(self.all)))
        self.sync_list()

    def clear_filter(self):
        if not self.lookup.get():
            return self.focus_lookup()
        self.lookup.set("")

    def sync_list(self):
        self.list.selection_clear(0, "end")
        if self.active in self.visible:
            n = self.visible.index(self.active)
            self.list.selection_set(n)
            self.list.activate(n)
            self.list.see(n)

    def select(self, _=None):
        indices = self.list.curselection()
        if indices and indices[0] < len(self.visible):
            self.choose(self.visible[indices[0]])

    def select_first(self):
        if self.visible:
            self.choose(self.visible[0])
            self.list.focus_set()
        return "break"

    def step(self, dir):
        if self.visible:
            n = (
                (self.visible.index(self.active) + dir) % len(self.visible)
                if self.active in self.visible
                else 0
            )
            self.choose(self.visible[n])
        return "break"

    def choose(self, f, force=False):
        default = force or self.get_text() == self.active["sample"]
        self.active = f
        self.sync_list()
        self.title.configure(text=f["name"])
        self.number.configure(text="NRT  /  " + f["id"])
        self.switch_model.pack_forget()
        if f.get("extended"):
            self.switch_model.pack(side="right", padx=10)
        self.description.configure(
            text=f["style"]
            + "   ·   "
            + f["use"]
            + "   ·   "
            + ("Fixed width" if f["monospace"] else "Proportional")
        )
        if default:
            self.use_sample()
        else:
            self.schedule()

    def current_model(self):
        if self.active.get("extended") and not self.full_model:
            return self.active["standard"]
        return self.active

    def compare_model(self):
        if not self.active.get("extended"):
            return
        self.full_model = not self.full_model
        self.switch_model.configure(text="Use standard" if self.full_model else "Use full model")
        self.schedule()

    def replace(self, text):
        self.sample.delete("1.0", "end")
        self.sample.insert("1.0", text)
        self.sample.edit_modified(False)
        self.schedule()

    def use_sample(self):
        self.replace(self.active["sample"])

    def get_text(self):
        return self.sample.get("1.0", "end-1c")

    def colors(self):
        for b, c in ((self.inkbutton, self.ink), (self.paperbutton, self.paper)):
            rgb = [int(c[k : k + 2], 16) for k in [1, 3, 5]]
            contrast = INK if sum(v * w for v, w in zip(rgb, [0.3, 0.59, 0.11])) > 142 else "white"
            b.configure(bg=c, fg=contrast)

    def color(self, key):
        _, value = colorchooser.askcolor(
            getattr(self, key), parent=self.root, title="Choose " + key
        )
        if value:
            setattr(self, key, value)
            self.colors()
            self.schedule()

    def swap(self):
        self.ink, self.paper = self.paper, self.ink
        self.colors()
        self.schedule()

    def modified(self, _):
        if not self.sample.edit_modified():
            return
        self.sample.edit_modified(False)
        self.schedule()

    def schedule(self, *args):
        if self.closed:
            return
        self.generation += 1
        self.rendered = None
        self.readout.configure(text=str(self.px.get()) + " px")
        self.savebutton.configure(state="disabled")
        if self.timer is not None:
            self.root.after_cancel(self.timer)
        self.timer = self.root.after(140, self.enqueue)
        self.state.set("Rendering…")

    def enqueue(self):
        self.timer = None
        text = self.get_text()
        if not text or not text.strip():
            self.error("Enter a line or choose Use sample.")
            return
        if len(text) > 1600:
            self.error("Use up to 1,600 characters in the studio.")
            return
        packed = lambda x: 0xFF000000 | int(x[1:], 16)
        self.queue.put(
            (
                self.generation,
                self.current_model(),
                text,
                self.px.get(),
                self.bold.get(),
                packed(self.ink),
                packed(self.paper),
            )
        )

    def work(self):
        while True:
            args = self.queue.get()
            if args is None:
                return
            if args[0] != self.generation:
                continue
            try:
                blob = self.renderer(self.library, *args[1:])
                self.results.put((args[0], blob, None))
            except Exception as exc:
                self.results.put((args[0], None, str(exc)))

    def error(self, message):
        self.canvas.delete("all")
        self.canvas.configure(bg=self.paper)
        self.state.set(message)
        self.image = None
        self.rendered = None
        self.savebutton.configure(state="disabled")

    def receive(self):
        self.receive_timer = None
        if self.closed:
            return
        while True:
            try:
                n, blob, problem = self.results.get_nowait()
            except queue.Empty:
                break
            if n != self.generation:
                continue
            if problem:
                self.error(problem)
                continue
            try:
                self.image = tk.PhotoImage(data=blob, format="png", master=self.root)
            except tk.TclError as e:
                self.error(str(e))
                continue
            self.rendered = blob
            self.canvas.configure(bg=self.paper)
            self.place()
            self.canvas.xview_moveto(0)
            self.canvas.yview_moveto(0)
            self.savebutton.configure(state="normal")
            selected = self.current_model()
            label = "Neuronte v2"
            if self.active.get("extended"):
                label = (
                    ("Full" if self.full_model else "Standard")
                    + "   ·   "
                    + str(selected["networks"])
                    + " networks"
                )
            self.state.set(
                f"{self.image.width()} × {self.image.height()} px   ·   {label}   ·   {self.active['trained']} characters"
            )
        self.receive_timer = self.root.after(45, self.receive)

    def place(self):
        if self.image is None:
            return
        w, h = self.image.width(), self.image.height()
        a = max(w, self.canvas.winfo_width())
        b = max(h, self.canvas.winfo_height())
        self.canvas.delete("all")
        self.canvas.create_image((a - w) // 2, (b - h) // 2, anchor="nw", image=self.image)
        self.canvas.configure(scrollregion=(0, 0, a, b))
        if self.canvas.winfo_width() < w:
            self.hscroll.grid()
        else:
            self.hscroll.grid_remove()
        if self.canvas.winfo_height() < h:
            self.vscroll.grid()
        else:
            self.vscroll.grid_remove()

    def save(self):
        if self.rendered is None:
            return "break"
        suffix = "-full.png" if self.current_model().get("extended") else ".png"
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save as a new PNG",
            defaultextension=".png",
            initialfile=self.active["name"].lower() + suffix,
            filetypes=[("PNG image", "*.png")],
            confirmoverwrite=False,
        )
        if not target:
            return "break"
        path = Path(target)
        try:
            with path.open("xb") as f:
                f.write(self.rendered)
            self.state.set("Saved " + path.name)
        except FileExistsError:
            messagebox.showinfo(
                "Choose a new name", "The file already exists. Choose a new name.", parent=self.root
            )
        except OSError as e:
            messagebox.showerror("Could not save", str(e), parent=self.root)
        return "break"

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.generation += 1
        for job in (self.timer, self.receive_timer):
            if job is not None:
                self.root.after_cancel(job)
        self.timer = self.receive_timer = None
        self.queue.put(None)
        self.root.destroy()


def launch(*args, **kw):
    try:
        root = tk.Tk(className="NeuronteAtlas")
    except tk.TclError as e:
        raise ValueError("Open the native studio in a graphical desktop session.") from e
    Studio(root, *args, **kw)
    root.mainloop()
