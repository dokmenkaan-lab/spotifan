"""Opsiyonel Spotify Web API (spotipy) istemcisi."""

from __future__ import annotations

import os
from typing import Optional

from spotifan.spotify.windows_media import TrackInfo


class SpotifyWebApiClient:
    """SPOTIFY_CLIENT_ID ve SPOTIFY_CLIENT_SECRET varsa zengin Spotify kontrolu saglar."""

    SCOPES = "user-read-currently-playing user-read-playback-state user-modify-playback-state"

    def __init__(self) -> None:
        self._sp = None
        self.enabled = False
        self._try_init()

    def _try_init(self) -> None:
        client_id = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
        client_secret = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()
        redirect_uri = os.getenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback").strip()
        if not client_id or not client_secret:
            return
        try:
            import spotipy
            from spotipy.oauth2 import SpotifyOAuth

            self._sp = spotipy.Spotify(
                auth_manager=SpotifyOAuth(
                    client_id=client_id,
                    client_secret=client_secret,
                    redirect_uri=redirect_uri,
                    scope=self.SCOPES,
                    open_browser=True,
                )
            )
            self.enabled = True
        except Exception:
            self._sp = None
            self.enabled = False

    def get_current_track(self) -> Optional[TrackInfo]:
        if not self.enabled or self._sp is None:
            return None
        try:
            playback = self._sp.current_playback()
            if not playback or not playback.get("item"):
                return TrackInfo(title="Spotify duraklatildi", is_playing=False, source="web_api")
            item = playback["item"]
            artists = ", ".join(a.get("name", "") for a in item.get("artists", []))
            return TrackInfo(
                title=item.get("name", "Bilinmeyen Sarki"),
                artist=artists,
                is_playing=bool(playback.get("is_playing", False)),
                source="web_api",
            )
        except Exception:
            return None

    def play_pause(self) -> bool:
        if not self.enabled or self._sp is None:
            return False
        try:
            playback = self._sp.current_playback()
            if playback and playback.get("is_playing"):
                self._sp.pause_playback()
            else:
                self._sp.start_playback()
            return True
        except Exception:
            return False

    def next_track(self) -> bool:
        if not self.enabled or self._sp is None:
            return False
        try:
            self._sp.next_track()
            return True
        except Exception:
            return False

    def previous_track(self) -> bool:
        if not self.enabled or self._sp is None:
            return False
        try:
            self._sp.previous_track()
            return True
        except Exception:
            return False
