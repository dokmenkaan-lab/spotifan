"""Windows Spotify masaustu penceresinden sarki okuma ve medya tuslariyla kontrol."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from typing import Optional


@dataclass
class TrackInfo:
    """Calan Spotify sarkisinin ozet bilgisi."""

    title: str = "Spotify calmiyor"
    artist: str = ""
    is_playing: bool = False
    source: str = "none"  # "windows" | "web_api" | "test_melody" | "none"

    @property
    def display_text(self) -> str:
        if self.artist:
            return f"{self.artist} — {self.title}"
        return self.title


# Windows sanal medya tusu kodlari
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002


class WindowsSpotifyBridge:
    """API anahtari gerektirmeden Windows Spotify uygulamasini izler ve kontrol eder."""

    def get_current_track(self) -> TrackInfo:
        if sys.platform != "win32":
            return TrackInfo(
                title="Spotify penceresi yalnizca Windows'ta otomatik okunur",
                is_playing=False,
                source="none",
            )

        title = self._find_spotify_window_title()
        if not title:
            return TrackInfo(title="Spotify acik degil", is_playing=False, source="windows")

        # Spotify duraklatildiginda pencere basligi "Spotify", "Spotify Free" veya "Spotify Premium" olur
        if title.strip().lower() in ("spotify", "spotify free", "spotify premium"):
            return TrackInfo(title="Spotify duraklatildi", is_playing=False, source="windows")

        if " - " in title:
            artist, song = title.split(" - ", 1)
            return TrackInfo(
                title=song.strip(),
                artist=artist.strip(),
                is_playing=True,
                source="windows",
            )

        return TrackInfo(title=title.strip(), is_playing=True, source="windows")

    def _find_spotify_window_title(self) -> Optional[str]:
        try:
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            found: list[str] = []

            enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def _cb(hwnd, _lparam):
                if not user32.IsWindowVisible(hwnd):
                    return True
                cls_buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls_buf, 256)
                if cls_buf.value != "Chrome_WidgetWin_0" and cls_buf.value != "Chrome_WidgetWin_1":
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                txt_buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, txt_buf, length + 1)
                text = txt_buf.value.strip()
                if not text:
                    return True
                # Spotify penceresini ayirt et: baslikta Spotify varsa veya surec adi Spotify.exe ise
                pid = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if self._is_spotify_pid(pid.value):
                    found.append(text)
                    return False
                return True

            user32.EnumWindows(enum_proc(_cb), 0)
            return found[0] if found else None
        except Exception:
            return None

    @staticmethod
    def _is_spotify_pid(pid: int) -> bool:
        try:
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            psapi = ctypes.windll.psapi  # type: ignore[attr-defined]
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            try:
                buf = ctypes.create_unicode_buffer(512)
                if psapi.GetModuleFileNameExW(handle, None, buf, 512):
                    return buf.value.lower().endswith("spotify.exe")
                size = ctypes.c_ulong(512)
                if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    return buf.value.lower().endswith("spotify.exe")
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            pass
        return False

    @staticmethod
    def _send_media_key(vk_code: int) -> bool:
        if sys.platform != "win32":
            return False
        try:
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY, 0)
            user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
            return True
        except Exception:
            return False

    def play_pause(self) -> bool:
        return self._send_media_key(VK_MEDIA_PLAY_PAUSE)

    def next_track(self) -> bool:
        return self._send_media_key(VK_MEDIA_NEXT_TRACK)

    def previous_track(self) -> bool:
        return self._send_media_key(VK_MEDIA_PREV_TRACK)
