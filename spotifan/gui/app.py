"""SpotiFan yerel Windows masaustu uygulamasi (CustomTkinter — web sitesi degildir)."""

from __future__ import annotations

import math
import sys
import tkinter as tk
from typing import Dict, Optional

import customtkinter as ctk

from spotifan import __app_name__, __version__
from spotifan.core.engine import EngineTelemetry, SpotiFanEngine
from spotifan.core.melodies import BUILT_IN_MELODIES
from spotifan.hardware.base import FanInfo
from spotifan.hardware.windows_lhm import is_windows_admin


# Renk paleti (Spotify koyu masaustu temasi)
BG_MAIN = "#121212"
BG_CARD = "#1A1A1A"
BG_ELEVATED = "#242424"
ACCENT_GREEN = "#1DB954"
ACCENT_GREEN_HOVER = "#1ED760"
ACCENT_AMBER = "#F59E0B"
ACCENT_RED = "#E53935"
ACCENT_RED_HOVER = "#FF5252"
TEXT_PRIMARY = "#FFFFFF"
TEXT_MUTED = "#A7A7A7"

MODE_LABELS = {
    "Melodi (Spotify)": "melody",
    "Ritim / Bas": "rhythm",
    "Coklu Fan Armoni": "harmony",
    "Test Melodisi": "test_melody",
}
MODE_VALUES_TO_LABELS = {v: k for k, v in MODE_LABELS.items()}

ROLE_LABELS = {"Melodi": "melody", "Bas": "bass", "Tiz": "treble"}
ROLE_VALUES_TO_LABELS = {v: k for k, v in ROLE_LABELS.items()}


class FanSpinnerCanvas(tk.Canvas):
    """Fan RPM hizina gore gercek zamanli donen kanat animasyonu."""

    def __init__(self, master, size: int = 56, blade_count: int = 7) -> None:
        super().__init__(
            master,
            width=size,
            height=size,
            bg=BG_ELEVATED,
            highlightthickness=0,
            bd=0,
        )
        self.size = size
        self.blade_count = blade_count
        self.angle = 0.0
        self._draw(rpm=0.0, active=False)

    def update_spin(self, rpm: float, blade_count: int, active: bool) -> None:
        self.blade_count = max(3, blade_count)
        # Gorsel donus hizi (RPM'e orantili ama gozle secilebilir)
        step = max(2.0, min(38.0, (rpm / 90.0))) if rpm > 50 else 0.0
        self.angle = (self.angle + step) % 360.0
        self._draw(rpm=rpm, active=active)

    def _draw(self, rpm: float, active: bool) -> None:
        self.delete("all")
        cx = cy = self.size / 2.0
        r_outer = (self.size / 2.0) - 4.0
        r_hub = self.size * 0.16

        ring_color = ACCENT_GREEN if active else "#3A3A3A"
        blade_color = "#D1FAE5" if active else "#6B7280"

        self.create_oval(
            cx - r_outer,
            cy - r_outer,
            cx + r_outer,
            cy + r_outer,
            outline=ring_color,
            width=2,
        )

        for i in range(self.blade_count):
            a_deg = self.angle + (360.0 / self.blade_count) * i
            a1 = math.radians(a_deg)
            a2 = math.radians(a_deg + (180.0 / self.blade_count))
            x1 = cx + r_hub * math.cos(a1)
            y1 = cy + r_hub * math.sin(a1)
            x2 = cx + (r_outer - 3) * math.cos(a1 + 0.18)
            y2 = cy + (r_outer - 3) * math.sin(a1 + 0.18)
            x3 = cx + (r_outer - 5) * math.cos(a2)
            y3 = cy + (r_outer - 5) * math.sin(a2)
            self.create_polygon(x1, y1, x2, y2, x3, y3, fill=blade_color, outline="")

        self.create_oval(
            cx - r_hub,
            cy - r_hub,
            cx + r_hub,
            cy + r_hub,
            fill=ring_color,
            outline=BG_ELEVATED,
            width=1,
        )


class FanCard(ctk.CTkFrame):
    """Tek bir fan kanalini gosteren ve ayarlayan kart bileseni."""

    def __init__(self, master, fan: FanInfo, engine: SpotiFanEngine) -> None:
        super().__init__(master, fg_color=BG_ELEVATED, corner_radius=12)
        self.fan_id = fan.fan_id
        self.engine = engine
        fcfg = engine.config.get_fan_settings(fan.fan_id)

        self.grid_columnconfigure(1, weight=1)

        # Sol: Donen fan animasyonu
        self.spinner = FanSpinnerCanvas(self, size=56, blade_count=fcfg.blade_count)
        self.spinner.grid(row=0, column=0, rowspan=2, padx=(12, 10), pady=10)

        # Ust satir: Fan adi + aktif checkbox
        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=(8, 2))
        top_row.grid_columnconfigure(0, weight=1)

        self.name_label = ctk.CTkLabel(
            top_row,
            text=fan.name,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.name_label.grid(row=0, column=0, sticky="w")

        self.enabled_var = tk.BooleanVar(value=fcfg.enabled)
        self.enable_chk = ctk.CTkCheckBox(
            top_row,
            text="Aktif",
            variable=self.enabled_var,
            width=60,
            checkbox_width=18,
            checkbox_height=18,
            fg_color=ACCENT_GREEN,
            hover_color=ACCENT_GREEN_HOVER,
            command=self._on_change,
        )
        self.enable_chk.grid(row=0, column=1, sticky="e")

        # Orta satir: RPM / PWM / Frekans + ilerleme cubugu
        mid_row = ctk.CTkFrame(self, fg_color="transparent")
        mid_row.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(0, 6))
        mid_row.grid_columnconfigure(0, weight=1)

        self.stats_label = ctk.CTkLabel(
            mid_row,
            text="0 RPM  •  PWM 0%  •  0 Hz",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.stats_label.grid(row=0, column=0, sticky="w")

        self.pwm_bar = ctk.CTkProgressBar(
            mid_row,
            height=8,
            progress_color=ACCENT_GREEN,
            fg_color="#333333",
        )
        self.pwm_bar.set(0.0)
        self.pwm_bar.grid(row=1, column=0, sticky="ew", pady=(4, 0))

        # Alt satir: Rol, kanat sayisi ve Min/Max PWM ayarlari
        ctrl_row = ctk.CTkFrame(self, fg_color="transparent")
        ctrl_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))

        ctk.CTkLabel(ctrl_row, text="Rol:", font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(
            side="left", padx=(0, 4)
        )
        self.role_menu = ctk.CTkOptionMenu(
            ctrl_row,
            values=list(ROLE_LABELS.keys()),
            width=86,
            height=24,
            fg_color="#2E2E2E",
            button_color="#3A3A3A",
            command=lambda _: self._on_change(),
        )
        self.role_menu.set(ROLE_VALUES_TO_LABELS.get(fcfg.role, "Melodi"))
        self.role_menu.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(ctrl_row, text="Kanat:", font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(
            side="left", padx=(0, 4)
        )
        self.blade_menu = ctk.CTkOptionMenu(
            ctrl_row,
            values=["5", "7", "9", "11"],
            width=62,
            height=24,
            fg_color="#2E2E2E",
            button_color="#3A3A3A",
            command=lambda _: self._on_change(),
        )
        self.blade_menu.set(str(fcfg.blade_count))
        self.blade_menu.pack(side="left", padx=(0, 10))

        self.min_label = ctk.CTkLabel(
            ctrl_row,
            text=f"Min %{int(fcfg.min_pwm)}",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
        )
        self.min_label.pack(side="left", padx=(0, 4))

        self.min_slider = ctk.CTkSlider(
            ctrl_row,
            from_=15,
            to=60,
            number_of_steps=45,
            width=90,
            progress_color=ACCENT_GREEN,
            command=self._on_slider_change,
        )
        self.min_slider.set(fcfg.min_pwm)
        self.min_slider.pack(side="left", padx=(0, 10))

        self.max_label = ctk.CTkLabel(
            ctrl_row,
            text=f"Max %{int(fcfg.max_pwm)}",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
        )
        self.max_label.pack(side="left", padx=(0, 4))

        self.max_slider = ctk.CTkSlider(
            ctrl_row,
            from_=50,
            to=100,
            number_of_steps=50,
            width=90,
            progress_color=ACCENT_GREEN,
            command=self._on_slider_change,
        )
        self.max_slider.set(fcfg.max_pwm)
        self.max_slider.pack(side="left")

    def _on_slider_change(self, _value: float) -> None:
        self._on_change()

    def _on_change(self) -> None:
        fcfg = self.engine.config.get_fan_settings(self.fan_id)
        fcfg.enabled = bool(self.enabled_var.get())
        fcfg.role = ROLE_LABELS.get(self.role_menu.get(), "melody")
        fcfg.blade_count = int(self.blade_menu.get())
        min_v = float(self.min_slider.get())
        max_v = float(self.max_slider.get())
        if min_v > max_v - 10:
            min_v = max(15.0, max_v - 10.0)
            self.min_slider.set(min_v)
        fcfg.min_pwm = round(min_v, 1)
        fcfg.max_pwm = round(max_v, 1)
        self.min_label.configure(text=f"Min %{int(fcfg.min_pwm)}")
        self.max_label.configure(text=f"Max %{int(fcfg.max_pwm)}")

    def refresh(self, fan: FanInfo, blade_hz: float, running: bool) -> None:
        fcfg = self.engine.config.get_fan_settings(self.fan_id)
        self.stats_label.configure(
            text=f"{fan.current_rpm:.0f} RPM   •   PWM %{fan.current_pwm:.0f}   •   Kanat Tonu: {blade_hz:.1f} Hz"
        )
        self.pwm_bar.set(max(0.0, min(1.0, fan.current_pwm / 100.0)))
        self.spinner.update_spin(
            rpm=fan.current_rpm,
            blade_count=fcfg.blade_count,
            active=running and fcfg.enabled,
        )


class SpotiFanApp(ctk.CTk):
    """SpotiFan ana masaustu penceresi."""

    def __init__(self, engine: Optional[SpotiFanEngine] = None) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("green")

        self.engine = engine or SpotiFanEngine()
        self.fan_cards: Dict[str, FanCard] = {}

        self.title(f"{__app_name__} v{__version__} — Bilgisayar Fanlari ile Spotify Cal")
        self.geometry("940x760")
        self.minsize(820, 660)
        self.configure(fg_color=BG_MAIN)

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._schedule_refresh()

    # ------------------------------------------------------------------
    # Arayuz olusturma
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # 1) Ust Baslik Cubugu
        header = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12)
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        header.grid_columnconfigure(1, weight=1)

        title_lbl = ctk.CTkLabel(
            header,
            text="SpotiFan",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=ACCENT_GREEN,
        )
        title_lbl.grid(row=0, column=0, padx=(16, 8), pady=12, sticky="w")

        subtitle = ctk.CTkLabel(
            header,
            text="Bilgisayar Fanlariyla Spotify Muzik Motoru",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        )
        subtitle.grid(row=0, column=1, sticky="w")

        admin_text = (
            "Yonetici: EVET"
            if is_windows_admin()
            else ("Yonetici: HAYIR (Simulasyon)" if sys.platform == "win32" else f"Platform: {sys.platform}")
        )
        admin_color = ACCENT_GREEN if is_windows_admin() else ACCENT_AMBER
        self.admin_badge = ctk.CTkLabel(
            header,
            text=admin_text,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=admin_color,
        )
        self.admin_badge.grid(row=0, column=2, padx=(8, 12))

        self.backend_menu = ctk.CTkOptionMenu(
            header,
            values=["Windows Donanim (LHM)", "Simulasyon Modu"],
            width=195,
            fg_color=BG_ELEVATED,
            button_color="#333333",
            command=self._on_backend_selected,
        )
        self.backend_menu.set(
            "Windows Donanim (LHM)"
            if self.engine.backend.backend_id == "windows_lhm"
            else "Simulasyon Modu"
        )
        self.backend_menu.grid(row=0, column=3, padx=(0, 14), pady=10)

        # 2) Spotify Simdi Caliyor + Kontrol Cubugu
        spotify_card = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12)
        spotify_card.grid(row=1, column=0, sticky="ew", padx=16, pady=6)
        spotify_card.grid_columnconfigure(0, weight=1)

        left_sp = ctk.CTkFrame(spotify_card, fg_color="transparent")
        left_sp.grid(row=0, column=0, sticky="ew", padx=16, pady=12)

        ctk.CTkLabel(
            left_sp,
            text="SPOTIFY SIMDI CALIYOR",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=ACCENT_GREEN,
        ).pack(anchor="w")

        self.track_label = ctk.CTkLabel(
            left_sp,
            text="Spotify bekleniyor...",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.track_label.pack(anchor="w", pady=(2, 0))

        transport = ctk.CTkFrame(spotify_card, fg_color="transparent")
        transport.grid(row=0, column=1, padx=16, pady=12)

        ctk.CTkButton(
            transport,
            text="⏮",
            width=40,
            height=36,
            fg_color=BG_ELEVATED,
            hover_color="#333333",
            command=self.engine.spotify_previous,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            transport,
            text="⏯",
            width=46,
            height=36,
            fg_color=BG_ELEVATED,
            hover_color="#333333",
            command=self.engine.spotify_play_pause,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            transport,
            text="⏭",
            width=40,
            height=36,
            fg_color=BG_ELEVATED,
            hover_color="#333333",
            command=self.engine.spotify_next,
        ).pack(side="left", padx=(3, 14))

        self.start_btn = ctk.CTkButton(
            transport,
            text="▶  Fanlarla Cal",
            width=165,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=ACCENT_GREEN,
            hover_color=ACCENT_GREEN_HOVER,
            text_color="#000000",
            command=self._toggle_play,
        )
        self.start_btn.pack(side="left")

        # 3) Canli Ses Analizi + Mod Secici
        mid_frame = ctk.CTkFrame(self, fg_color="transparent")
        mid_frame.grid(row=2, column=0, sticky="ew", padx=16, pady=6)
        mid_frame.grid_columnconfigure(0, weight=1)
        mid_frame.grid_columnconfigure(1, weight=1)

        # Sol Kart: Nota ve Frekans Gostergesi
        viz_card = ctk.CTkFrame(mid_frame, fg_color=BG_CARD, corner_radius=12)
        viz_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        viz_card.grid_columnconfigure(1, weight=1)

        self.note_label = ctk.CTkLabel(
            viz_card,
            text="--",
            font=ctk.CTkFont(size=42, weight="bold"),
            text_color=ACCENT_GREEN,
            width=96,
        )
        self.note_label.grid(row=0, column=0, rowspan=3, padx=(16, 12), pady=12)

        self.freq_label = ctk.CTkLabel(
            viz_card,
            text="Frekans: -- Hz   •   Vurus: -",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.freq_label.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(12, 4))

        bars_frame = ctk.CTkFrame(viz_card, fg_color="transparent")
        bars_frame.grid(row=1, column=1, rowspan=2, sticky="ew", padx=(0, 14), pady=(0, 12))
        bars_frame.grid_columnconfigure(1, weight=1)

        self.bass_bar = self._make_meter(bars_frame, 0, "Bas")
        self.mid_bar = self._make_meter(bars_frame, 1, "Orta")
        self.treble_bar = self._make_meter(bars_frame, 2, "Tiz")

        # Sag Kart: Mod ve Ayarlar
        mode_card = ctk.CTkFrame(mid_frame, fg_color=BG_CARD, corner_radius=12)
        mode_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        mode_card.grid_columnconfigure(0, weight=1)

        self.mode_seg = ctk.CTkSegmentedButton(
            mode_card,
            values=list(MODE_LABELS.keys()),
            selected_color=ACCENT_GREEN,
            selected_hover_color=ACCENT_GREEN_HOVER,
            command=self._on_mode_change,
        )
        self.mode_seg.set(MODE_VALUES_TO_LABELS.get(self.engine.config.play_mode, "Melodi (Spotify)"))
        self.mode_seg.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))

        sub_ctrl = ctk.CTkFrame(mode_card, fg_color="transparent")
        sub_ctrl.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))

        ctk.CTkLabel(
            sub_ctrl, text="Test Melodisi:", font=ctk.CTkFont(size=12), text_color=TEXT_MUTED
        ).pack(side="left", padx=(0, 6))

        melody_titles = [m.title for m in BUILT_IN_MELODIES.values()]
        self._melody_title_to_key = {m.title: m.key for m in BUILT_IN_MELODIES.values()}
        self.melody_menu = ctk.CTkOptionMenu(
            sub_ctrl,
            values=melody_titles,
            width=210,
            fg_color=BG_ELEVATED,
            button_color="#333333",
            command=self._on_melody_change,
        )
        cur_m = BUILT_IN_MELODIES.get(self.engine.config.test_melody_name)
        if cur_m:
            self.melody_menu.set(cur_m.title)
        self.melody_menu.pack(side="left", padx=(0, 10))

        self.preview_var = tk.BooleanVar(value=self.engine.config.audio_preview_enabled)
        self.preview_chk = ctk.CTkCheckBox(
            sub_ctrl,
            text="Fan Sesi Onizle",
            variable=self.preview_var,
            fg_color=ACCENT_GREEN,
            command=lambda: self.engine.set_audio_preview(bool(self.preview_var.get())),
        )
        self.preview_chk.pack(side="right")

        sliders_row = ctk.CTkFrame(mode_card, fg_color="transparent")
        sliders_row.grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 10))

        ctk.CTkLabel(sliders_row, text="Hassasiyet:", font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(
            side="left", padx=(0, 4)
        )
        self.sens_slider = ctk.CTkSlider(
            sliders_row,
            from_=0.4,
            to=2.5,
            width=120,
            progress_color=ACCENT_GREEN,
            command=self._on_sensitivity_change,
        )
        self.sens_slider.set(self.engine.config.audio_sensitivity)
        self.sens_slider.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(sliders_row, text="Yumusatma:", font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(
            side="left", padx=(0, 4)
        )
        self.smooth_slider = ctk.CTkSlider(
            sliders_row,
            from_=0.15,
            to=0.95,
            width=120,
            progress_color=ACCENT_GREEN,
            command=self._on_smooth_change,
        )
        self.smooth_slider.set(self.engine.config.smoothing_alpha)
        self.smooth_slider.pack(side="left")

        # 4) Fan Listesi ve Kalibrasyon Alani
        fans_outer = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12)
        fans_outer.grid(row=3, column=0, sticky="nsew", padx=16, pady=6)
        fans_outer.grid_columnconfigure(0, weight=1)
        fans_outer.grid_rowconfigure(1, weight=1)

        fans_hdr = ctk.CTkFrame(fans_outer, fg_color="transparent")
        fans_hdr.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        fans_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            fans_hdr,
            text="ALGILANAN FANLAR",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_MUTED,
        ).grid(row=0, column=0, sticky="w")

        self.calib_btn = ctk.CTkButton(
            fans_hdr,
            text="Fanlari Kalibre Et (%30 -> %100)",
            height=28,
            fg_color=BG_ELEVATED,
            hover_color="#333333",
            command=self.engine.start_calibration,
        )
        self.calib_btn.grid(row=0, column=1, sticky="e")

        self.fans_scroll = ctk.CTkScrollableFrame(fans_outer, fg_color="transparent")
        self.fans_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.fans_scroll.grid_columnconfigure(0, weight=1)

        # 5) Termal Guvenlik ve Acil Durum Alt Cubugu
        safety_card = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12)
        safety_card.grid(row=4, column=0, sticky="ew", padx=16, pady=(6, 14))
        safety_card.grid_columnconfigure(1, weight=1)

        self.temp_label = ctk.CTkLabel(
            safety_card,
            text="CPU: --°C  |  GPU: --°C",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.temp_label.grid(row=0, column=0, padx=(14, 12), pady=(10, 4), sticky="w")

        limit_frame = ctk.CTkFrame(safety_card, fg_color="transparent")
        limit_frame.grid(row=0, column=1, sticky="w", pady=(10, 4))

        self.limit_label = ctk.CTkLabel(
            limit_frame,
            text=f"Max Guvenli Sicaklik: {int(self.engine.config.max_safe_temp_c)}°C",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        )
        self.limit_label.pack(side="left", padx=(0, 8))

        self.temp_slider = ctk.CTkSlider(
            limit_frame,
            from_=65,
            to=90,
            number_of_steps=25,
            width=140,
            progress_color=ACCENT_AMBER,
            command=self._on_temp_limit_change,
        )
        self.temp_slider.set(self.engine.config.max_safe_temp_c)
        self.temp_slider.pack(side="left")

        self.panic_btn = ctk.CTkButton(
            safety_card,
            text="ACIL: Fanlari Otomatige Al",
            height=34,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=ACCENT_RED,
            hover_color=ACCENT_RED_HOVER,
            command=self.engine.emergency_restore_auto,
        )
        self.panic_btn.grid(row=0, column=2, padx=14, pady=(10, 4), sticky="e")

        self.status_label = ctk.CTkLabel(
            safety_card,
            text="Hazir",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.status_label.grid(row=1, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 8))

    def _make_meter(self, parent, row: int, label: str) -> ctk.CTkProgressBar:
        ctk.CTkLabel(parent, text=label, width=38, anchor="w", font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).grid(
            row=row, column=0, padx=(0, 6), pady=2
        )
        bar = ctk.CTkProgressBar(parent, height=8, progress_color=ACCENT_GREEN, fg_color="#2E2E2E")
        bar.set(0.0)
        bar.grid(row=row, column=1, sticky="ew", pady=2)
        return bar

    # ------------------------------------------------------------------
    # Olay isleyiciler
    # ------------------------------------------------------------------
    def _toggle_play(self) -> None:
        if self.engine.get_telemetry().running:
            self.engine.stop_playing()
        else:
            self.engine.start_playing()

    def _on_backend_selected(self, label: str) -> None:
        target = "windows_lhm" if "Windows" in label else "simulator"
        self.engine.switch_backend(target)
        self._rebuild_fan_cards([])

    def _on_mode_change(self, label: str) -> None:
        mode = MODE_LABELS.get(label, "melody")
        self.engine.set_play_mode(mode)

    def _on_melody_change(self, title: str) -> None:
        key = self._melody_title_to_key.get(title)
        if key:
            self.engine.config.test_melody_name = key
            if self.engine.config.play_mode == "test_melody":
                self.engine.set_play_mode("test_melody")

    def _on_sensitivity_change(self, val: float) -> None:
        self.engine.config.audio_sensitivity = round(float(val), 2)

    def _on_smooth_change(self, val: float) -> None:
        self.engine.config.smoothing_alpha = round(float(val), 2)

    def _on_temp_limit_change(self, val: float) -> None:
        v = round(float(val), 0)
        self.engine.config.max_safe_temp_c = v
        self.engine.config.emergency_temp_c = min(98.0, v + 5.0)
        self.engine.config.cooldown_temp_c = max(45.0, v - 8.0)
        self.limit_label.configure(text=f"Max Guvenli Sicaklik: {int(v)}°C")

    # ------------------------------------------------------------------
    # Periyodik telemetri guncellemesi (20 FPS)
    # ------------------------------------------------------------------
    def _rebuild_fan_cards(self, fans: list[FanInfo]) -> None:
        for card in self.fan_cards.values():
            card.destroy()
        self.fan_cards.clear()
        for idx, fan in enumerate(fans):
            card = FanCard(self.fans_scroll, fan, self.engine)
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=5)
            self.fan_cards[fan.fan_id] = card

    def _schedule_refresh(self) -> None:
        self._refresh_ui()
        self.after(50, self._schedule_refresh)

    def _refresh_ui(self) -> None:
        tel: EngineTelemetry = self.engine.get_telemetry()

        # Baslat / Durdur dugmesi
        if tel.running:
            self.start_btn.configure(
                text="⏹  Durdur",
                fg_color=ACCENT_RED,
                hover_color=ACCENT_RED_HOVER,
                text_color="#FFFFFF",
            )
        else:
            self.start_btn.configure(
                text="▶  Fanlarla Cal",
                fg_color=ACCENT_GREEN,
                hover_color=ACCENT_GREEN_HOVER,
                text_color="#000000",
            )

        # Spotify sarki bilgisi
        self.track_label.configure(text=tel.track.display_text)

        # Nota & Spektrum
        self.note_label.configure(text=tel.audio.note_name)
        freq_txt = f"{tel.audio.pitch_hz:.1f} Hz" if tel.audio.pitch_hz else "-- Hz"
        beat_txt = "VURUS!" if tel.audio.beat_detected else "-"
        self.freq_label.configure(text=f"Frekans: {freq_txt}   •   Ritim: {beat_txt}")
        self.bass_bar.set(tel.audio.bass_energy)
        self.mid_bar.set(tel.audio.mid_energy)
        self.treble_bar.set(tel.audio.treble_energy)

        # Fan kartlari
        current_ids = [f.fan_id for f in tel.fans]
        if list(self.fan_cards.keys()) != current_ids:
            self._rebuild_fan_cards(tel.fans)

        for fan in tel.fans:
            card = self.fan_cards.get(fan.fan_id)
            if card is not None:
                blade_hz = tel.fan_blade_freqs.get(fan.fan_id, 0.0)
                card.refresh(fan, blade_hz=blade_hz, running=tel.running)

        # Sicakliklar ve guvenlik
        cpu_s = f"{tel.thermals.cpu_temp_c:.1f}°C" if tel.thermals.cpu_temp_c is not None else "--°C"
        gpu_s = f"{tel.thermals.gpu_temp_c:.1f}°C" if tel.thermals.gpu_temp_c is not None else "--°C"
        temp_color = TEXT_PRIMARY
        if tel.safety.override_active:
            temp_color = ACCENT_RED
        elif tel.thermals.max_temp_c is not None and tel.thermals.max_temp_c >= self.engine.config.max_safe_temp_c - 8:
            temp_color = ACCENT_AMBER
        self.temp_label.configure(text=f"CPU: {cpu_s}  |  GPU: {gpu_s}", text_color=temp_color)

        # Kalibrasyon / Durum mesaji
        if tel.calibrating:
            pct = int(tel.calibration_progress * 100)
            self.calib_btn.configure(state="disabled", text=f"Kalibre ediliyor... %{pct}")
        else:
            self.calib_btn.configure(state="normal", text="Fanlari Kalibre Et (%30 -> %100)")

        if tel.safety.override_active:
            self.status_label.configure(text=tel.safety.reason, text_color=ACCENT_RED)
        else:
            self.status_label.configure(text=tel.status_message, text_color=TEXT_MUTED)

    def _on_close(self) -> None:
        self.engine.shutdown()
        self.destroy()


def run_gui() -> None:
    app = SpotiFanApp()
    app.mainloop()
