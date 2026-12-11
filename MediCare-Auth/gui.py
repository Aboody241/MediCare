import tkinter as tk
from queue import Queue
from threading import Thread
import google_login
from pathlib import Path

import customtkinter as ctk
from authorization import can_view_setup, view_setup
from user_store import DuplicateEmail, StoreUnavailable

DESCRIPTIONS = {
    "Admin": "Account administration workspace",
    "Doctor": "Assigned patient workspace",
    "Patient": "Personal prescription workspace",
}


BLUE = "#0B5974"
PALE = "#F3F9F8"
EDGE = "#CADDE1"
CREAM = "#F7F4EF"
WHITE = "#FFFFFF"
INK = "#181A19"
TEAL = "#00675F"
MUTED = "#475954"


class App(ctk.CTk):
    def __init__(self, auth):
        super().__init__()
        self.auth = auth
        self.title("MediCare")
        self.configure(fg_color=CREAM)
        self.geometry("1120x720")
        self.minsize(365, 680)
        self.logo = tk.PhotoImage(file=str(Path(__file__).parent / "assets" / "medicare-logo.png")).subsample(3)
        self.sign_in_screen()

    def screen(self, title, subtitle=None):
        for child in self.winfo_children():
            child.destroy()
        self.panel = ctk.CTkFrame(self, fg_color=WHITE, corner_radius=20,
                                  border_width=1, border_color="#E5E0D9")
        self.panel.place(relx=0.5, rely=0.5, anchor="center")
        self.body = ctk.CTkFrame(self.panel, fg_color=WHITE)
        self.body.pack(padx=28, pady=24)
        brand = ctk.CTkFrame(self.body, fg_color=WHITE)
        brand.pack()
        mark = ctk.CTkFrame(brand, width=36, height=36, fg_color=WHITE)
        mark.pack(side="left", padx=(0, 9))
        for width, height in [(36, 12), (12, 36)]:
            ctk.CTkFrame(mark, width=width, height=height, corner_radius=2,
                         fg_color="#009E91").place(relx=.5, rely=.5, anchor="center")
        ctk.CTkLabel(brand, text="MediCare", font=("Helvetica", 36, "bold"),
                     text_color=INK).pack(side="left")
        ctk.CTkLabel(self.body, text=title, text_color=INK,
                     font=("Helvetica", 27, "bold")).pack(pady=(18, 12))
        if subtitle:
            ctk.CTkLabel(self.body, text=subtitle, text_color=MUTED).pack()

    def button(self, text, command, allowed=True):
        button = ctk.CTkButton(self.body, text=text, command=command, height=42,
                               corner_radius=8, font=("Helvetica", 16, "bold"),
                               text_color=WHITE, text_color_disabled=MUTED,
                               fg_color=TEAL if allowed else "#E3EAE7",
                               hover_color="#00554E", state="normal" if allowed else "disabled")
        button.pack(fill="x", pady=(7, 0))
        return button

    def sign_in_screen(self, registering=False):
        self.auth.sign_out()
        for child in self.winfo_children():
            child.destroy()
        self.page = tk.Frame(self, bg=PALE)
        self.page.pack(fill="both", expand=True)
        if registering:
            self.registration_page()
            return
        self.hero = tk.Canvas(self.page, background=BLUE, highlightthickness=0)
        self.hero.bind("<Configure>", self.draw_hero)
        self.body = tk.Frame(self.page, bg=PALE)
        self.compact_logo = tk.Label(self.body, image=self.logo, bg=BLUE)
        self.heading = self.label("Sign in to MediCare", 26, BLUE, bold=True)
        self.heading.pack(anchor="w")
        self.label("Use your workspace credentials to continue.", 13).pack(anchor="w", pady=(4, 18))
        self.label("Email or username", 13, INK, bold=True).pack(anchor="w")
        self.email = self.input_box(False)
        row = tk.Frame(self.body, bg=PALE)
        row.pack(fill="x", pady=(14, 0))
        tk.Label(row, text="Password", bg=PALE, fg=INK, font=("Helvetica", 13, "bold")).pack(side="left")
        if not registering:
            self.link(row, "Forgot password?", lambda: self.show_error("Password recovery is unavailable in this local demo.")).pack(side="right")
        self.password = self.input_box(True)
        action = self.register if registering else self.submit
        self.password.bind("<Return>", lambda event: action())
        self.login = self.form_button("Create account" if registering else "Sign in", action, primary=True)
        self.login.pack(fill="x", pady=(16, 0))
        self.message = self.label("", 12, "#96382E")
        self.google_controls(self.body, PALE, above=False)
        signup = tk.Frame(self.body, bg=PALE)
        signup.pack(pady=10)
        self.switch = self.link(signup, "Back to sign in" if registering else "Create an account",
                                lambda: self.sign_in_screen(not registering))
        tk.Label(signup, text="New to MediCare?", bg=PALE, fg=MUTED).pack(side="left")
        self.switch.pack(side="left")
        note = ctk.CTkFrame(self.body, fg_color="#FCFEFE", border_width=1, border_color=EDGE)
        note.pack(fill="x")
        ctk.CTkLabel(note, text="Secure role-based access.  Your account determines which workspace and tools you can open.",
                     text_color=INK, justify="left", wraplength=280).pack(anchor="w", padx=14, pady=9)
        self.page.bind("<Configure>", self.layout_login)

    def registration_page(self):
        outer = tk.Frame(self.page, bg=PALE)
        outer.place(relx=.5, rely=.5, anchor="center")
        badge = ctk.CTkLabel(outer, text="♙+", width=48, height=48, corner_radius=12,
                             fg_color="#295875", text_color=WHITE, font=("Helvetica", 21))
        badge.pack()
        tk.Label(outer, text="Create your account", font=("Helvetica", 25, "bold"),
                 fg=INK, bg=PALE).pack(pady=(10, 2))
        tk.Label(outer, text="Sign up to get started", fg=MUTED, bg=PALE).pack()
        card = ctk.CTkFrame(outer, corner_radius=14, fg_color=WHITE, border_width=1, border_color=EDGE)
        card.pack(fill="x", pady=(20, 12))
        self.body = tk.Frame(card, bg=WHITE)
        self.body.pack(fill="both", padx=21, pady=17)
        self.google_controls(self.body, WHITE, above=True)
        fields = []
        for label in ("Email", "Password", "Confirm Password"):
            tk.Label(self.body, text=label, fg=INK, bg=WHITE).pack(anchor="w", pady=(7, 3))
            entry = ctk.CTkEntry(self.body, height=42, corner_radius=9, fg_color=WHITE,
                                 text_color=INK, border_color=EDGE, border_width=1,
                                 placeholder_text="you@example.com" if label == "Email" else None,
                                 show="" if label == "Email" else "*")
            entry.pack(fill="x")
            fields.append(entry)
        self.email, self.password, self.confirm = fields
        self.confirm.bind("<Return>", lambda event: self.register())
        self.login = ctk.CTkButton(self.body, text="Create account", height=44, fg_color="#295875",
                                   command=self.register)
        self.login.pack(fill="x", pady=(14, 0))
        self.message = tk.Label(self.body, text="", bg=WHITE)
        footer = tk.Frame(outer, bg=PALE)
        footer.pack()
        tk.Label(footer, text="Already have an account?", bg=PALE, fg=MUTED).pack(side="left")
        self.link(footer, "Log in", self.sign_in_screen).pack(side="left")
        self.page.bind("<Configure>", lambda e: outer.place_configure(width=min(440, e.width-24)))

    def google_controls(self, parent, background, above):
        row = tk.Frame(parent, bg=background)
        row.pack(fill="x", pady=6)
        btn = ctk.CTkButton(row, text="Continue with Google", height=40, fg_color=WHITE,
                            border_color=EDGE, border_width=1, text_color=BLUE, hover_color=PALE,
                            command=self.google_sign_in)
        divider = tk.Frame(row, bg=background)
        for side in ("left", "right"):
            tk.Frame(divider, height=1, bg=EDGE).pack(side=side, fill="x", expand=True)
            if side == "left":
                tk.Label(divider, text=" OR ", bg=background, fg=MUTED).pack(side="left")
        for widget in ((btn, divider) if above else (divider, btn)):
            widget.pack(fill="x", pady=4)
        self.google_button = btn

    def google_sign_in(self):
        if not google_login.CLIENT_FILE:
            self.show_error("Google sign-in needs the team's Desktop OAuth configuration.")
            return
        page = self.page
        results = Queue()
        self.google_button.configure(state="disabled")

        def verify():
            try:
                results.put(google_login.verify_google_account())
            except Exception:
                results.put(None)

        def finish():
            if not page.winfo_exists():
                return
            if results.empty():
                self.after(150, finish)
                return
            self.google_button.configure(state="normal")
            account = results.get()
            if account is None:
                self.show_error("Google sign-in did not finish. Check setup or try again.")
                return
            try:
                identity = self.auth.start_google_session(*account)
            except DuplicateEmail:
                self.show_error("This email already uses password sign-in.")
                return
            except (ValueError, StoreUnavailable):
                self.show_error("Account unavailable.")
                return
            self.dashboard(identity)

        Thread(target=verify, daemon=True).start()
        self.after(150, finish)

    def label(self, text, size, color="#587681", bold=False):
        return tk.Label(self.body, text=text, bg=PALE, fg=color, anchor="w",
                        font=("Helvetica", size, "bold" if bold else "normal"))

    def form_button(self, text, command, primary=False):
        return ctk.CTkButton(self.body, text=text, command=command, height=44,
                             fg_color=BLUE if primary else WHITE, bg_color=PALE,
                             hover_color="#084C63" if primary else "#E2F0EF",
                             text_color=WHITE if primary else BLUE, border_width=1,
                             border_color=BLUE if primary else EDGE, corner_radius=9)

    def link(self, parent, text, command):
        return ctk.CTkButton(parent, text=text, command=command,
                             width=1, height=22, fg_color=PALE, bg_color=PALE,
                             text_color="#007C91", hover_color="#E2F0EF")

    def input_box(self, secret):
        box = ctk.CTkFrame(self.body, fg_color=WHITE, bg_color=PALE, border_color=EDGE,
                           border_width=1, corner_radius=9)
        box.pack(fill="x", pady=(4, 0))
        icon = tk.Canvas(box, width=18, height=18, bg=WHITE, highlightthickness=0)
        icon.pack(side="left", padx=(12, 3))
        if secret:
            icon.create_arc(5, 1, 13, 13, start=0, extent=180, style="arc", outline=MUTED)
            icon.create_rectangle(3, 8, 15, 16, outline=MUTED)
        else:
            icon.create_rectangle(1, 3, 16, 14, outline=MUTED)
            icon.create_line(1, 4, 9, 9, 16, 4, fill=MUTED)
        entry = ctk.CTkEntry(box, height=40, width=100, fg_color=WHITE, border_width=0,
                             text_color=INK, show="*" if secret else "",
                             placeholder_text=None if secret else "you@medicare.health")
        entry.pack(side="left", expand=True, fill="x", padx=3, pady=2)
        if secret:
            self.reveal = ctk.CTkButton(box, text="Show", width=42, height=26,
                                        fg_color=WHITE, text_color=MUTED, hover_color=PALE,
                                        command=self.toggle_password)
            self.reveal.pack(side="right", padx=(0, 8))
        return entry

    def toggle_password(self):
        visible = self.reveal.cget("text") == "Show"
        self.password.configure(show="" if visible else "*")
        self.reveal.configure(text="Hide" if visible else "Show")

    def layout_login(self, event):
        width, height = event.width, event.height
        split = round(width * .512) if width >= 840 else 0
        if split:
            self.hero.place(x=0, y=0, width=split, height=height)
            self.compact_logo.pack_forget()
        else:
            self.hero.place_forget()
            self.compact_logo.pack(before=self.heading, fill="x", pady=(0, 8))
        available = width - split
        form_width = min(452, round(available * .68) if split else available - 40)
        self.body.place(x=split + available // 2, rely=.5, anchor="center", width=form_width)

    def draw_hero(self, event):
        canvas = self.hero
        w, h = event.width, event.height
        canvas.delete("all")
        x = round(w * .075)
        for radius in (w * .28, w * .17):
            cx, cy = w * .92, h * .38
            canvas.create_oval(cx-radius, cy-radius, cx+radius, cy+radius, outline="#326F85")
        canvas.create_image(x-8, 30, image=self.logo, anchor="nw")
        y = max(112, h * .27)
        title = canvas.create_text(x, y, text="One calm place for your care.", width=w*.77,
                                   font=("Helvetica", 32, "bold"), fill=WHITE, anchor="nw")
        y = canvas.bbox(title)[3] + 14
        intro = canvas.create_text(x, y, width=w*.77, anchor="nw", fill="#C2DAE1",
                                   font=("Helvetica", 15), text="Medications, appointments and clinical records — organised for patients and the clinicians who support them.")
        y = canvas.bbox(intro)[3] + 26
        features = [
            ("◇", "Role-based access", "Patients, doctors and administrators each see their own workspace."),
            ("⚿", "Secure sessions", "Sign out to end access to your workspace."),
            ("∿", "Audited activity", "Clinical access logging is planned for integration."),
        ]
        for icon, title, detail in features:
            canvas.create_rectangle(x, y, x+30, y+30, fill="#296E86", outline="")
            canvas.create_text(x+15, y+15, text=icon, fill=WHITE, font=("Helvetica", 17))
            canvas.create_text(x+43, y, text=title, fill=WHITE, anchor="nw", font=("Helvetica", 14, "bold"))
            item = canvas.create_text(x+43, y+21, text=detail, fill="#B9D4DD", width=w*.77-43,
                                      font=("Helvetica", 13), anchor="nw")
            y = canvas.bbox(item)[3] + 17
        canvas.create_text(x, h-25, text="MEDICARE HEALTH SYSTEMS",
                           fill="#A9C8D3", font=("Helvetica", 10), anchor="sw")

    def show_error(self, text):
        self.message.configure(text=text, fg="#96382E", wraplength=max(260, self.body.winfo_width()-8))
        self.message.pack(after=self.login, fill="x", pady=(4, 0))

    def register(self):
        if self.confirm.get() != self.password.get():
            self.show_error("Passwords do not match.")
            return
        email = self.email.get().strip().casefold()
        try:
            self.auth.register_patient(email, self.password.get())
        except DuplicateEmail:
            self.show_error("This email already has an account. Sign in instead.")
            return
        except ValueError as error:
            self.show_error(str(error))
            return
        except StoreUnavailable:
            self.show_error("User store unavailable. Try again later.")
            return
        self.sign_in_screen()
        self.email.insert(0, email)
        self.show_error("Account created. Enter your password to sign in.")
        self.message.configure(fg=TEAL)
        self.password.focus_set()

    def submit(self):
        try:
            identity = self.auth.sign_in(self.email.get(), self.password.get())
        except StoreUnavailable:
            self.show_error("User store unavailable. Try again later.")
            return
        if not identity:
            self.show_error("Sign-in failed. Check your credentials.")
            return
        self.dashboard(identity)

    def dashboard(self, identity):
        self.screen(f"{identity.role} dashboard", DESCRIPTIONS[identity.role])
        ctk.CTkLabel(self.body, text=identity.email, text_color=MUTED).pack(pady=(0, 12))
        allowed = can_view_setup(identity)
        self.action = self.button("View demo setup", self.open_setup, allowed)
        self.message = ctk.CTkLabel(self.body, text="" if allowed else "Administrator access required.",
                                    width=300, wraplength=290, text_color=MUTED)
        self.message.pack(pady=6)
        self.logout = self.button("Sign out", self.sign_in_screen)

    def open_setup(self):
        try:
            result = view_setup(self.auth)
        except PermissionError as error:
            result = str(error)
        self.message.configure(text=result)
