"""SpotiFan — Sade, yerel Windows donanim araci arayuzu (tkinter/ttk).

Web sitesi degildir. Sanal fan icermez; yalnizca gercek laptop fanlarini gosterir ve yonetir.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Dict, List, Optional

from spotifan import __app_name__, __version__
from spotifan.core.engine import EngineTelemetry, SpotiFanEngine
from spotifan.core.melodies import BUILT_IN_MELODIES
from spotifan.hardware.base import FanInfo


# Klasik koyu Windows araci renk paleti (VS Code / Task Manager / FanControl tarzi)
BG_WIN = "#1E1E1E"
BG_PANEL = "#252526"
BG_INPUT = "#2D2D30"
BORDER = "#3C3C3C"
FG_TEXT = "#D4D4D4"
FG_MUTED = "#8C8C8C"
ACCENT = "#0078D4"
ACCENT_ACTIVE = "#106EBE"
WARN_AMBER = "#D97706"
DANGER_RED = "#C53030"
OK_GREEN = "#2E8B57"

FONT_UI = ("Segoe UI", 9) if sys.platform == "win32" else ("DejaVu Sans", 9)
FONT_UI_BOLD = ("Segoe UI", 9, "bold") if sys.platform == "win32" else ("DejaVu Sans", 9, "bold")
FONT_MONO = ("Consolas", 10) if sys.platform == "win32" else ("DejaVu Sans Mono", 10)
FONT_MONO_LG = ("Consolas", 14, "bold") if sys.platform == "win32" else ("DejaVu Sans Mono", 14, "bold")

MODE_OPTIONS = (
    ("Melodi", "melody"),
    ("Ritim", "rhythm"),
    ("Coklu", "harmony"),
    ("Test", "test_melody"),
)
ROLE_MAP = {"Melodi": "melody", "Bas": "bass", "Tiz": "treble"}
ROLE_REV = {v: k for k, v in ROLE_MAP.items()}


class FanRowWidget(tk.Frame):
    """Tek bir gercek laptop fanini tablo satiri gibi gosterir."""

    def __init__(self, master: tk.Widget, fan: FanInfo, engine: SpotiFanEngine) -> None:
        super().__init__(master, bg=BG_PANEL, highlightbackground=BORDER, highlightthickness=1)
        self.fan_id = fan.fan_id
        self.engine = engine
        fcfg = engine.config.get_fan_settings(fan.fan_id)

        self.columnconfigure(1, weight=1)

        self.enabled_var = tk.BooleanVar(value=fcfg.enabled)
        chk = ttk.Checkbutton(self, variable=self.enabled_var, command=self._apply)
        chk.grid(row=0, column=0, padx=(8, 4), pady=6, sticky="w")

        self.name_lbl = tk.Label(
            self,
            text=fan.name,
            bg=BG_PANEL,
            fg=FG_TEXT,
            font=FONT_UI_BOLD,
            anchor="w",
        )
        self.name_lbl.grid(row=0, column=1, padx=4, pady=6, sticky="ew")

        self.rpm_lbl = tk.Label(
            self,
            text="   0 RPM",
            bg=BG_PANEL,
            fg=FG_TEXT,
            font=FONT_MONO,
            width=9,
            anchor="e",
        )
        self.rpm_lbl.grid(row=0, column=2, padx=6, pady=6)

        self.pwm_lbl = tk.Label(
            self,
            text="  0%",
            bg=BG_PANEL,
            fg=FG_MUTED,
            font=FONT_MONO,
            width=5,
            anchor="e",
        )
        self.pwm_lbl.grid(row=0, column=3, padx=(2, 4), pady=6)

        self.pwm_bar = ttk.Progressbar(
            self,
            orient="horizontal",
            length=86,
            mode="determinate",
            maximum=100,
            style="Util.Horizontal.TProgressbar",
        )
        self.pwm_bar.grid(row=0, column=4, padx=(0, 8), pady=6)

        self.role_var = tk.StringVar(value=ROLE_REV.get(fcfg.role, "Melodi"))
        role_cb = ttk.Combobox(
            self,
            textvariable=self.role_var,
            values=list(ROLE_MAP.keys()),
            state="readonly",
            width=7,
        )
        role_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply())
        role_cb.grid(row=0, column=5, padx=4, pady=6)

        self.min_var = tk.StringVar(value=str(int(fcfg.min_pwm)))
        min_sp = tk.Spinbox(
            self,
            from_=15,
            to=70,
            increment=5,
            width=4,
            textvariable=self.min_var,
            command=self._apply,
            bg=BG_INPUT,
            fg=FG_TEXT,
            buttonbackground=BG_PANEL,
            insertbackground=FG_TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
            font=FONT_MONO,
        )
        min_sp.bind("<FocusOut>", lambda _e: self._apply())
        min_sp.bind("<Return>", lambda _e: self._apply())
        min_sp.grid(row=0, column=6, padx=4, pady=6)

        self.max_var = tk.StringVar(value=str(int(fcfg.max_pwm)))
        max_sp = tk.Spinbox(
            self,
            from_=50,
            to=100,
            increment=5,
            width=4,
            textvariable=self.max_var,
            command=self._apply,
            bg=BG_INPUT,
            fg=FG_TEXT,
            buttonbackground=BG_PANEL,
            insertbackground=FG_TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
            font=FONT_MONO,
        )
        max_sp.bind("<FocusOut>", lambda _e: self._apply())
        max_sp.bind("<Return>", lambda _e: self._apply())
        max_sp.grid(row=0, column=7, padx=(4, 8), pady=6)

    def _apply(self) -> None:
        fcfg = self.engine.config.get_fan_settings(self.fan_id)
        fcfg.enabled = bool(self.enabled_var.get())
        fcfg.role = ROLE_MAP.get(self.role_var.get(), "melody")
        try:
            min_v = max(15.0, min(80.0, float(self.min_var.get())))
        except ValueError:
            min_v = fcfg.min_pwm
        try:
            max_v = max(40.0, min(100.0, float(self.max_var.get())))
        except ValueError:
            max_v = fcfg.max_pwm
        if min_v > max_v - 10:
            min_v = max(15.0, max_v - 10.0)
            self.min_var.set(str(int(min_v)))
        fcfg.min_pwm = min_v
        fcfg.max_pwm = max_v

    def refresh(self, fan: FanInfo) -> None:
        self.rpm_lbl.configure(text=f"{fan.current_rpm:4.0f} RPM")
        self.pwm_lbl.configure(text=f"{fan.current_pwm:3.0f}%")
        self.pwm_bar["value"] = max(0.0, min(100.0, fan.current_pwm))


class SpotiFanApp(tk.Tk):
    """SpotiFan sade Windows donanim araci penceresi."""

    def __init__(self, engine: Optional[SpotiFanEngine] = None) -> None:
        super().__init__()
        self.engine = engine or SpotiFanEngine()
        self.fan_rows: Dict[str, FanRowWidget] = {}
        self._diag_frame: Optional[tk.Frame] = None
        self._downloading_dll = False

        self.title(f"{__app_name__} {__version__}")
        self.geometry("700x520")
        self.minsize(640, 460)
        self.configure(bg=BG_WIN)

        self._configure_styles()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._schedule_refresh()

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure(".", background=BG_WIN, foreground=FG_TEXT, font=FONT_UI)
        style.configure("TFrame", background=BG_WIN)
        style.configure("Panel.TFrame", background=BG_PANEL)
        style.configure("TLabel", background=BG_WIN, foreground=FG_TEXT, font=FONT_UI)
        style.configure("Panel.TLabel", background=BG_PANEL, foreground=FG_TEXT, font=FONT_UI)
        style.configure("Muted.TLabel", background=BG_PANEL, foreground=FG_MUTED, font=FONT_UI)

        style.configure(
            "TButton",
            background=BG_INPUT,
            foreground=FG_TEXT,
            bordercolor=BORDER,
            lightcolor=BG_INPUT,
            darkcolor=BG_INPUT,
            padding=(10, 4),
            relief="solid",
        )
        style.map(
            "TButton",
            background=[("active", "#3A3A3D"), ("disabled", "#252526")],
            foreground=[("disabled", "#666666")],
        )

        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="#FFFFFF",
            bordercolor=ACCENT,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            padding=(14, 4),
            font=FONT_UI_BOLD,
        )
        style.map(
            "Primary.TButton",
            background=[("active", ACCENT_ACTIVE), ("disabled", "#2B3E50")],
            foreground=[("disabled", "#8A9AA9")],
        )

        style.configure(
            "Danger.TButton",
            background=DANGER_RED,
            foreground="#FFFFFF",
            bordercolor=DANGER_RED,
            lightcolor=DANGER_RED,
            darkcolor=DANGER_RED,
            padding=(12, 4),
            font=FONT_UI_BOLD,
        )
        style.map("Danger.TButton", background=[("active", "#A62626")])

        style.configure(
            "TRadiobutton",
            background=BG_PANEL,
            foreground=FG_TEXT,
            indicatorcolor=BG_INPUT,
            font=FONT_UI,
        )
        style.map(
            "TRadiobutton",
            background=[("active", BG_PANEL)],
            indicatorcolor=[("selected", ACCENT)],
        )

        style.configure(
            "TCheckbutton",
            background=BG_PANEL,
            foreground=FG_TEXT,
            indicatorcolor=BG_INPUT,
        )
        style.map(
            "TCheckbutton",
            background=[("active", BG_PANEL)],
            indicatorcolor=[("selected", ACCENT)],
        )

        style.configure(
            "TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_INPUT,
            foreground=FG_TEXT,
            bordercolor=BORDER,
            arrowcolor=FG_TEXT,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG_INPUT)],
            foreground=[("readonly", FG_TEXT)],
        )

        style.configure(
            "Util.Horizontal.TProgressbar",
            troughcolor="#1A1A1A",
            background=ACCENT,
            bordercolor=BORDER,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=7,
        )
        style.configure(
            "Meter.Horizontal.TProgressbar",
            troughcolor="#1A1A1A",
            background="#4A90E2",
            bordercolor=BG_PANEL,
            lightcolor="#4A90E2",
            darkcolor="#4A90E2",
            thickness=5,
        )

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        # 1) Ust Donanim Bilgi Seridi
        top = tk.Frame(self, bg=BG_PANEL, highlightbackground=BORDER, highlightthickness=1)
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        top.columnconfigure(1, weight=1)

        self.device_lbl = tk.Label(
            top, text="Laptop: Taraniyor...", bg=BG_PANEL, fg=FG_TEXT, font=FONT_UI_BOLD, anchor="w"
        )
        self.device_lbl.grid(row=0, column=0, padx=(10, 12), pady=7, sticky="w")

        self.driver_lbl = tk.Label(
            top, text="Surucu: --", bg=BG_PANEL, fg=FG_MUTED, font=FONT_UI, anchor="w"
        )
        self.driver_lbl.grid(row=0, column=1, padx=4, pady=7, sticky="ew")

        self.admin_lbl = tk.Label(
            top, text="Standart", bg=BG_PANEL, fg=WARN_AMBER, font=FONT_MONO, anchor="e"
        )
        self.admin_lbl.grid(row=0, column=2, padx=10, pady=7)

        ttk.Button(top, text="Tekrar Tara", command=self._on_rescan).grid(
            row=0, column=3, padx=(0, 8), pady=5
        )

        # 2) Spotify & Oynatma Satiri
        sp_bar = tk.Frame(self, bg=BG_PANEL, highlightbackground=BORDER, highlightthickness=1)
        sp_bar.grid(row=1, column=0, sticky="ew", padx=10, pady=4)
        sp_bar.columnconfigure(1, weight=1)

        tk.Label(sp_bar, text="Spotify:", bg=BG_PANEL, fg=FG_MUTED, font=FONT_UI).grid(
            row=0, column=0, padx=(10, 6), pady=8
        )
        self.track_lbl = tk.Label(
            sp_bar, text="Bekleniyor...", bg=BG_PANEL, fg=FG_TEXT, font=FONT_UI_BOLD, anchor="w"
        )
        self.track_lbl.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ew")

        ttk.Button(sp_bar, text="Onceki", width=7, command=self.engine.spotify_previous).grid(
            row=0, column=2, padx=2, pady=6
        )
        ttk.Button(sp_bar, text="Oynat/Dur", width=9, command=self.engine.spotify_play_pause).grid(
            row=0, column=3, padx=2, pady=6
        )
        ttk.Button(sp_bar, text="Sonraki", width=7, command=self.engine.spotify_next).grid(
            row=0, column=4, padx=(2, 10), pady=6
        )

        self.start_btn = ttk.Button(
            sp_bar, text="Baslat", style="Primary.TButton", width=11, command=self._toggle_play
        )
        self.start_btn.grid(row=0, column=5, padx=(0, 8), pady=6)

        # 3) Mod + Canli Ses Analizi Seridi
        ctrl = tk.Frame(self, bg=BG_PANEL, highlightbackground=BORDER, highlightthickness=1)
        ctrl.grid(row=2, column=0, sticky="ew", padx=10, pady=4)
        ctrl.columnconfigure(2, weight=1)

        # Sol: Nota ve Hz
        pitch_box = tk.Frame(ctrl, bg=BG_PANEL)
        pitch_box.grid(row=0, column=0, rowspan=2, padx=(10, 12), pady=6, sticky="ns")

        self.note_lbl = tk.Label(
            pitch_box, text="--", bg=BG_PANEL, fg=FG_TEXT, font=FONT_MONO_LG, width=4, anchor="w"
        )
        self.note_lbl.pack(anchor="w")

        self.freq_lbl = tk.Label(
            pitch_box, text="  0.0 Hz", bg=BG_PANEL, fg=FG_MUTED, font=FONT_MONO, anchor="w"
        )
        self.freq_lbl.pack(anchor="w")

        # Orta: Bas / Orta / Tiz ince cubuklar
        meters = tk.Frame(ctrl, bg=BG_PANEL)
        meters.grid(row=0, column=1, rowspan=2, padx=(0, 14), pady=6, sticky="ns")
        self.bass_bar = self._make_meter(meters, 0, "Bas")
        self.mid_bar = self._make_meter(meters, 1, "Orta")
        self.treble_bar = self._make_meter(meters, 2, "Tiz")

        # Sag Ust: Mod secimi + Test melodisi
        mode_row = tk.Frame(ctrl, bg=BG_PANEL)
        mode_row.grid(row=0, column=2, sticky="ew", padx=(0, 10), pady=(6, 2))

        self.mode_var = tk.StringVar(value=self.engine.config.play_mode)
        for text, val in MODE_OPTIONS:
            ttk.Radiobutton(
                mode_row,
                text=text,
                value=val,
                variable=self.mode_var,
                command=self._on_mode_change,
            ).pack(side="left", padx=(0, 8))

        melody_titles = [m.title for m in BUILT_IN_MELODIES.values()]
        self._melody_title_to_key = {m.title: m.key for m in BUILT_IN_MELODIES.values()}
        cur_m = BUILT_IN_MELODIES.get(self.engine.config.test_melody_name)
        self.melody_var = tk.StringVar(value=cur_m.title if cur_m else melody_titles[0])
        melody_cb = ttk.Combobox(
            mode_row,
            textvariable=self.melody_var,
            values=melody_titles,
            state="readonly",
            width=22,
        )
        melody_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_melody_change())
        melody_cb.pack(side="right")

        # Sag Alt: Hassasiyet ve Yumusatma
        tune_row = tk.Frame(ctrl, bg=BG_PANEL)
        tune_row.grid(row=1, column=2, sticky="ew", padx=(0, 10), pady=(2, 6))

        tk.Label(tune_row, text="Hassasiyet:", bg=BG_PANEL, fg=FG_MUTED, font=FONT_UI).pack(
            side="left", padx=(0, 4)
        )
        self.sens_var = tk.DoubleVar(value=self.engine.config.audio_sensitivity)
        tk.Scale(
            tune_row,
            from_=0.4,
            to=2.5,
            resolution=0.1,
            orient="horizontal",
            variable=self.sens_var,
            command=lambda _v: setattr(self.engine.config, "audio_sensitivity", float(self.sens_var.get())),
            length=110,
            showvalue=False,
            bg=BG_PANEL,
            troughcolor=BG_INPUT,
            highlightthickness=0,
            sliderrelief="flat",
            activebackground=ACCENT,
        ).pack(side="left", padx=(0, 14))

        tk.Label(tune_row, text="Yumusatma:", bg=BG_PANEL, fg=FG_MUTED, font=FONT_UI).pack(
            side="left", padx=(0, 4)
        )
        self.smooth_var = tk.DoubleVar(value=self.engine.config.smoothing_alpha)
        tk.Scale(
            tune_row,
            from_=0.15,
            to=0.95,
            resolution=0.05,
            orient="horizontal",
            variable=self.smooth_var,
            command=lambda _v: setattr(self.engine.config, "smoothing_alpha", float(self.smooth_var.get())),
            length=110,
            showvalue=False,
            bg=BG_PANEL,
            troughcolor=BG_INPUT,
            highlightthickness=0,
            sliderrelief="flat",
            activebackground=ACCENT,
        ).pack(side="left")

        # 4) Gercek Laptop Fanlari Tablosu
        fans_box = tk.Frame(self, bg=BG_WIN, highlightbackground=BORDER, highlightthickness=1)
        fans_box.grid(row=3, column=0, sticky="nsew", padx=10, pady=4)
        fans_box.columnconfigure(0, weight=1)
        fans_box.rowconfigure(1, weight=1)

        # Tablo Basligi
        hdr = tk.Frame(fans_box, bg="#2A2A2D")
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.columnconfigure(1, weight=1)

        tk.Label(hdr, text=" ", bg="#2A2A2D", fg=FG_MUTED, width=3).grid(row=0, column=0, padx=(8, 4), pady=4)
        tk.Label(hdr, text="Gercek Laptop Fanlari", bg="#2A2A2D", fg=FG_MUTED, font=FONT_UI_BOLD, anchor="w").grid(
            row=0, column=1, padx=4, pady=4, sticky="ew"
        )
        tk.Label(hdr, text="RPM", bg="#2A2A2D", fg=FG_MUTED, font=FONT_UI, width=9, anchor="e").grid(
            row=0, column=2, padx=6, pady=4
        )
        tk.Label(hdr, text="PWM", bg="#2A2A2D", fg=FG_MUTED, font=FONT_UI, width=16, anchor="center").grid(
            row=0, column=3, padx=4, pady=4
        )
        tk.Label(hdr, text="Rol", bg="#2A2A2D", fg=FG_MUTED, font=FONT_UI, width=9).grid(
            row=0, column=4, padx=4, pady=4
        )
        tk.Label(hdr, text="Min%", bg="#2A2A2D", fg=FG_MUTED, font=FONT_UI, width=5).grid(
            row=0, column=5, padx=4, pady=4
        )
        tk.Label(hdr, text="Max%", bg="#2A2A2D", fg=FG_MUTED, font=FONT_UI, width=6).grid(
            row=0, column=6, padx=(4, 8), pady=4
        )

        self.fans_container = tk.Frame(fans_box, bg=BG_WIN)
        self.fans_container.grid(row=1, column=0, sticky="nsew", padx=6, pady=6)
        self.fans_container.columnconfigure(0, weight=1)

        # 5) Alt Termal Koruma ve Aksiyon Cubugu
        bottom = tk.Frame(self, bg=BG_PANEL, highlightbackground=BORDER, highlightthickness=1)
        bottom.grid(row=4, column=0, sticky="ew", padx=10, pady=(4, 4))
        bottom.columnconfigure(1, weight=1)

        self.temp_lbl = tk.Label(
            bottom, text="CPU: --.- C   GPU: --.- C", bg=BG_PANEL, fg=FG_TEXT, font=FONT_MONO, anchor="w"
        )
        self.temp_lbl.grid(row=0, column=0, padx=(10, 12), pady=7, sticky="w")

        lim_box = tk.Frame(bottom, bg=BG_PANEL)
        lim_box.grid(row=0, column=1, sticky="w", pady=6)
        tk.Label(lim_box, text="Sicaklik Limiti:", bg=BG_PANEL, fg=FG_MUTED, font=FONT_UI).pack(side="left", padx=(0, 4))
        self.temp_limit_var = tk.StringVar(value=str(int(self.engine.config.max_safe_temp_c)))
        temp_sp = tk.Spinbox(
            lim_box,
            from_=65,
            to=95,
            increment=1,
            width=4,
            textvariable=self.temp_limit_var,
            command=self._on_temp_limit_change,
            bg=BG_INPUT,
            fg=FG_TEXT,
            buttonbackground=BG_PANEL,
            insertbackground=FG_TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
            font=FONT_MONO,
        )
        temp_sp.bind("<FocusOut>", lambda _e: self._on_temp_limit_change())
        temp_sp.bind("<Return>", lambda _e: self._on_temp_limit_change())
        temp_sp.pack(side="left")
        tk.Label(lim_box, text="C", bg=BG_PANEL, fg=FG_MUTED, font=FONT_UI).pack(side="left", padx=(3, 0))

        self.calib_btn = ttk.Button(bottom, text="Kalibre Et", command=self.engine.start_calibration)
        self.calib_btn.grid(row=0, column=2, padx=(0, 6), pady=6)

        ttk.Button(
            bottom,
            text="Otomatige Al",
            style="Danger.TButton",
            command=self.engine.emergency_restore_auto,
        ).grid(row=0, column=3, padx=(0, 8), pady=6)

        # 6) Klasik Durum Cubugu
        self.status_lbl = tk.Label(
            self,
            text="Hazir",
            bg="#181818",
            fg=FG_MUTED,
            font=FONT_UI,
            anchor="w",
            padx=10,
            pady=4,
        )
        self.status_lbl.grid(row=5, column=0, sticky="ew")

    def _make_meter(self, parent: tk.Frame, row: int, label: str) -> ttk.Progressbar:
        tk.Label(parent, text=label, bg=BG_PANEL, fg=FG_MUTED, font=FONT_UI, width=4, anchor="w").grid(
            row=row, column=0, padx=(0, 4), pady=1
        )
        bar = ttk.Progressbar(
            parent,
            orient="horizontal",
            length=84,
            mode="determinate",
            maximum=100,
            style="Meter.Horizontal.TProgressbar",
        )
        bar.grid(row=row, column=1, pady=1)
        return bar

    # ------------------------------------------------------------------
    # Donanim bulunamadiginda gosterilen durust tanilama kutusu (sanal fan yok!)
    # ------------------------------------------------------------------
    def _show_no_fans_diagnostics(self, tel: EngineTelemetry) -> None:
        if self._diag_frame is not None:
            self._diag_frame.destroy()

        frame = tk.Frame(self.fans_container, bg=BG_PANEL, highlightbackground=BORDER, highlightthickness=1)
        frame.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        frame.columnconfigure(0, weight=1)
        self._diag_frame = frame

        diag = tel.diagnostics
        tk.Label(
            frame,
            text="Kontrol edilebilir gercek laptop fani bulunamadi.",
            bg=BG_PANEL,
            fg=WARN_AMBER,
            font=FONT_UI_BOLD,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))

        checks = [
            f"[{'OK' if diag.is_admin else 'EKSIK'}] Yonetici (Administrator) yetkisi",
            f"[{'OK' if diag.lhm_dll_found else 'EKSIK'}] LibreHardwareMonitorLib.dll (GPU / EC fan kontrolu)",
            f"[{'OK' if diag.nbfc_path else 'EKSIK'}] NoteBook FanControl (nbfc.exe - laptop EC fan kontrolu)",
        ]
        if tel.probe_errors:
            checks.append("")
            checks.append("Tarama ayrintilari:")
            for err in tel.probe_errors[:4]:
                checks.append(f"  - {err}")

        checks.extend(
            [
                "",
                "Bu laptopta BIOS/EC dogrudan PWM yazimini engelliyor olabilir.",
                "- Dogrudan EC kontrolu icin NoteBook FanControl (NBFC) kurup profil secebilirsiniz.",
                "- Veya hemen asagidan 'EC Kilitli Laptop Modu'nu acarak kontrollu CPU yukuyle",
                "  gercek laptop faninizi Spotify ritmine gore calistirabilirsiniz.",
            ]
        )

        tk.Label(
            frame,
            text="\n".join(checks),
            bg=BG_PANEL,
            fg=FG_TEXT,
            font=FONT_MONO,
            justify="left",
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=12, pady=(2, 8))

        btn_row = tk.Frame(frame, bg=BG_PANEL)
        btn_row.grid(row=2, column=0, sticky="w", padx=12, pady=(0, 10))

        ttk.Button(
            btn_row,
            text="EC Kilitli Laptop Modunu Ac (Gercek Fan)",
            style="Primary.TButton",
            command=self._enable_thermal_fallback,
        ).pack(side="left", padx=(0, 8))
        self.dl_btn = ttk.Button(btn_row, text="LHM DLL Indir", command=self._download_lhm_async)
        self.dl_btn.pack(side="left", padx=(0, 8))
        ttk.Button(btn_row, text="Tekrar Tara", command=self._on_rescan).pack(side="left")

    def _enable_thermal_fallback(self) -> None:
        self.engine.enable_thermal_fallback(True)
        self._rebuild_fan_rows([], None)

    def _download_lhm_async(self) -> None:
        if self._downloading_dll:
            return
        self._downloading_dll = True
        self.status_lbl.configure(text="LibreHardwareMonitorLib.dll indiriliyor...")

        def _worker() -> None:
            from spotifan.hardware.lhm_downloader import download_lhm_dll

            try:
                download_lhm_dll()
                self.after(0, self._on_rescan)
            except Exception as exc:
                self.after(0, lambda err=exc: self.status_lbl.configure(text=f"DLL indirilemedi: {err}"))
            finally:
                self._downloading_dll = False

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Olay isleyiciler
    # ------------------------------------------------------------------
    def _on_rescan(self) -> None:
        self.engine.rescan_hardware()
        self._rebuild_fan_rows([], None)

    def _toggle_play(self) -> None:
        if self.engine.get_telemetry().running:
            self.engine.stop_playing()
        else:
            self.engine.start_playing()

    def _on_mode_change(self) -> None:
        self.engine.set_play_mode(self.mode_var.get())

    def _on_melody_change(self) -> None:
        key = self._melody_title_to_key.get(self.melody_var.get())
        if key:
            self.engine.config.test_melody_name = key
            if self.engine.config.play_mode == "test_melody":
                self.engine.set_play_mode("test_melody")

    def _on_temp_limit_change(self) -> None:
        try:
            v = max(65.0, min(95.0, float(self.temp_limit_var.get())))
        except ValueError:
            return
        self.engine.config.max_safe_temp_c = v
        self.engine.config.emergency_temp_c = min(98.0, v + 7.0)
        self.engine.config.cooldown_temp_c = max(50.0, v - 9.0)

    # ------------------------------------------------------------------
    # Periyodik guncelleme
    # ------------------------------------------------------------------
    def _rebuild_fan_rows(self, fans: List[FanInfo], tel: Optional[EngineTelemetry]) -> None:
        for row in self.fan_rows.values():
            row.destroy()
        self.fan_rows.clear()
        if self._diag_frame is not None:
            self._diag_frame.destroy()
            self._diag_frame = None

        if not fans:
            if tel is not None:
                self._show_no_fans_diagnostics(tel)
            return

        for idx, fan in enumerate(fans):
            row = FanRowWidget(self.fans_container, fan, self.engine)
            row.grid(row=idx, column=0, sticky="ew", pady=(0, 4))
            self.fan_rows[fan.fan_id] = row

    def _schedule_refresh(self) -> None:
        self._refresh_ui()
        self.after(60, self._schedule_refresh)

    def _refresh_ui(self) -> None:
        tel = self.engine.get_telemetry()

        # Ust bilgi
        self.device_lbl.configure(text=f"Laptop: {tel.diagnostics.device_label}")
        self.driver_lbl.configure(text=f"Surucu: {tel.backend_name}")
        if tel.diagnostics.is_admin:
            self.admin_lbl.configure(text="ADMIN", fg=OK_GREEN)
        else:
            self.admin_lbl.configure(text="ADMIN YOK", fg=WARN_AMBER)

        # Baslat/Durdur
        has_fans = len(tel.fans) > 0
        if tel.running:
            self.start_btn.configure(text="Durdur", style="Danger.TButton", state="normal")
        else:
            self.start_btn.configure(
                text="Baslat",
                style="Primary.TButton",
                state="normal" if has_fans else "disabled",
            )

        # Spotify
        self.track_lbl.configure(text=tel.track.display_text)

        # Nota & Spektrum
        self.note_lbl.configure(text=tel.audio.note_name)
        freq_s = f"{tel.audio.pitch_hz:6.1f} Hz" if tel.audio.pitch_hz else "  0.0 Hz"
        self.freq_lbl.configure(text=freq_s)
        self.bass_bar["value"] = tel.audio.bass_energy * 100.0
        self.mid_bar["value"] = tel.audio.mid_energy * 100.0
        self.treble_bar["value"] = tel.audio.treble_energy * 100.0

        # Fan satirlari veya tanilama
        cur_ids = [f.fan_id for f in tel.fans]
        if cur_ids != list(self.fan_rows.keys()) or (not cur_ids and self._diag_frame is None):
            self._rebuild_fan_rows(tel.fans, tel)

        for fan in tel.fans:
            row = self.fan_rows.get(fan.fan_id)
            if row is not None:
                row.refresh(fan)

        # Sicakliklar
        cpu_s = f"{tel.thermals.cpu_temp_c:4.1f} C" if tel.thermals.cpu_temp_c is not None else "--.- C"
        gpu_s = f"{tel.thermals.gpu_temp_c:4.1f} C" if tel.thermals.gpu_temp_c is not None else "--.- C"
        temp_fg = FG_TEXT
        if tel.safety.override_active:
            temp_fg = DANGER_RED
        elif tel.thermals.max_temp_c is not None and tel.thermals.max_temp_c >= self.engine.config.max_safe_temp_c - 6:
            temp_fg = WARN_AMBER
        self.temp_lbl.configure(text=f"CPU: {cpu_s}   GPU: {gpu_s}", fg=temp_fg)

        # Kalibrasyon butonu
        if tel.calibrating:
            self.calib_btn.configure(state="disabled", text=f"Kalibrasyon %{int(tel.calibration_progress * 100)}")
        else:
            self.calib_btn.configure(state="normal" if has_fans else "disabled", text="Kalibre Et")

        # Durum cubugu
        if tel.safety.override_active:
            self.status_lbl.configure(text=tel.safety.reason, fg=DANGER_RED)
        else:
            self.status_lbl.configure(text=tel.status_message, fg=FG_MUTED)

    def _on_close(self) -> None:
        self.engine.shutdown()
        self.destroy()


def run_gui() -> None:
    app = SpotiFanApp()
    app.mainloop()
