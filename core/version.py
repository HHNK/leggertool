"""Versienummer van de plugin, gelezen uit ``metadata.txt``."""

import configparser
from pathlib import Path

METADATA_PATH = Path(__file__).parent.parent / "metadata.txt"
UNKNOWN_VERSION = "onbekend"


def get_version(metadata_path=METADATA_PATH):
    """Lees het versienummer van de plugin uit ``metadata.txt``.

    Parameters
    ----------
    metadata_path : str or pathlib.Path, optional
        Pad naar ``metadata.txt``; standaard het bestand van deze plugin.

    Returns
    -------
    str
        Het versienummer, of ``"onbekend"`` als het niet te lezen is.
    """
    parser = configparser.ConfigParser(interpolation=None)
    try:
        if not parser.read(str(metadata_path), encoding="utf-8"):
            return UNKNOWN_VERSION
        return parser.get("general", "version").strip() or UNKNOWN_VERSION
    except (configparser.Error, OSError, UnicodeDecodeError):
        return UNKNOWN_VERSION


def with_version(title):
    """Zet het versienummer achter een venstertitel.

    Parameters
    ----------
    title : str
        Titel van het venster.

    Returns
    -------
    str
        De titel met daarachter het versienummer, bijvoorbeeld
        ``"Legger (versie 2.3.0)"``.
    """
    return "{0} (versie {1})".format(title, get_version())
