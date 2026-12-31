"""Fanlari Spotify olmadan hemen test etmek icin dahili test melodileri."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from spotifan.core.pitch import note_name_to_hz


@dataclass(frozen=True)
class MelodyNote:
    """Tek bir melodi notasi (None ise sus / dinlenme)."""

    note: Optional[str]
    duration_sec: float

    @property
    def freq_hz(self) -> Optional[float]:
        if self.note is None:
            return None
        return note_name_to_hz(self.note)


@dataclass(frozen=True)
class TestMelody:
    """Isimli test melodisi."""

    key: str
    title: str
    notes: Tuple[MelodyNote, ...]

    def total_duration(self) -> float:
        return sum(n.duration_sec for n in self.notes)

    def note_at(self, elapsed_sec: float) -> Tuple[Optional[float], str]:
        """Verilen saniyedeki (frekans_hz, nota_adi) bilgisini dondurur (dongusel)."""
        total = self.total_duration()
        if total <= 0:
            return None, "--"
        t = elapsed_sec % total
        cursor = 0.0
        for item in self.notes:
            cursor += item.duration_sec
            if t < cursor:
                return item.freq_hz, (item.note or "SUS")
        return None, "--"


def _build(pairs: List[Tuple[Optional[str], float]]) -> Tuple[MelodyNote, ...]:
    return tuple(MelodyNote(note=n, duration_sec=d) for n, d in pairs)


BUILT_IN_MELODIES: Dict[str, TestMelody] = {
    "imperial_march": TestMelody(
        key="imperial_march",
        title="Imperial March (Star Wars)",
        notes=_build([
            ("A4", 0.55), ("A4", 0.55), ("A4", 0.55),
            ("F4", 0.40), ("C5", 0.18), ("A4", 0.55),
            ("F4", 0.40), ("C5", 0.18), ("A4", 1.00),
            (None, 0.25),
            ("E5", 0.55), ("E5", 0.55), ("E5", 0.55),
            ("F5", 0.40), ("C5", 0.18), ("G#4", 0.55),
            ("F4", 0.40), ("C5", 0.18), ("A4", 1.00),
            (None, 0.35),
        ]),
    ),
    "mario": TestMelody(
        key="mario",
        title="Super Mario Bros Ana Tema",
        notes=_build([
            ("E5", 0.22), ("E5", 0.22), (None, 0.18), ("E5", 0.22),
            (None, 0.18), ("C5", 0.22), ("E5", 0.38),
            ("G5", 0.50), (None, 0.35), ("G4", 0.50), (None, 0.35),
            ("C5", 0.38), (None, 0.15), ("G4", 0.38), (None, 0.15),
            ("E4", 0.40), (None, 0.15), ("A4", 0.32), ("B4", 0.32),
            ("Bb4", 0.22), ("A4", 0.35),
            (None, 0.30),
        ]),
    ),
    "nokia": TestMelody(
        key="nokia",
        title="Nokia Klasik Zil Sesi",
        notes=_build([
            ("E5", 0.24), ("D5", 0.24), ("F#4", 0.48), ("G#4", 0.48),
            ("C#5", 0.24), ("B4", 0.24), ("D4", 0.48), ("E4", 0.48),
            ("B4", 0.24), ("A4", 0.24), ("C#4", 0.48), ("E4", 0.48),
            ("A4", 0.90), (None, 0.45),
        ]),
    ),
    "scale": TestMelody(
        key="scale",
        title="Do-Re-Mi Gam Testi (C4 -> C5)",
        notes=_build([
            ("C4", 0.65), ("D4", 0.65), ("E4", 0.65), ("F4", 0.65),
            ("G4", 0.65), ("A4", 0.65), ("B4", 0.65), ("C5", 0.95),
            (None, 0.35),
        ]),
    ),
}
