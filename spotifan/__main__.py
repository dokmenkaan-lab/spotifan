"""SpotiFan komut satiri / masaustu baslatici giris noktasi."""

from __future__ import annotations

import logging
import sys

from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if "--version" in sys.argv:
        from spotifan import __app_name__, __version__

        print(f"{__app_name__} {__version__}")
        return

    from spotifan.gui.app import run_gui

    run_gui()


if __name__ == "__main__":
    main()
