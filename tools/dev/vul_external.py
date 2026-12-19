"""Vul de map ``external/`` met de pakketten die de plugin zelf meebrengt.

De versies komen uit ``pixi.lock`` (pixi-omgeving ``plugin``), zodat ``external/`` bij
iedereen dezelfde inhoud heeft. Installeren gebeurt met de Python van QGIS, omdat een
pakket met gecompileerde onderdelen bij die Python-versie moet passen.

Gebruik::

    pixi run external                                # met de Python van de pixi-omgeving
    pixi run external --python <pad naar QGIS-python>
"""

import argparse
import json
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
EXTERNAL_DIR = ROOT / "external"


def plugin_package_names(manifest_path=ROOT / "pixi.toml"):
    """Lees welke pakketten de plugin zelf meebrengt.

    Parameters
    ----------
    manifest_path : str or pathlib.Path, optional
        Pad naar ``pixi.toml``.

    Returns
    -------
    set of str
        Genormaliseerde namen uit ``[feature.plugin.pypi-dependencies]``.
    """
    with open(manifest_path, "rb") as f:
        manifest = tomllib.load(f)
    names = manifest["feature"]["plugin"]["pypi-dependencies"]
    return {normalize(name) for name in names}


def normalize(name):
    """Schrijf een pakketnaam zoals pip hem vergelijkt.

    Parameters
    ----------
    name : str
        Naam van een pakket.

    Returns
    -------
    str
        De naam in kleine letters, met ``-`` in plaats van ``_`` en ``.``.
    """
    return name.lower().replace("_", "-").replace(".", "-")


def locked_packages(environment="plugin"):
    """Geef de pakketten van de plugin met hun versie uit de pixi-omgeving.

    Parameters
    ----------
    environment : str, optional
        Naam van de pixi-omgeving.

    Returns
    -------
    list of str
        Eisen in de vorm ``naam==versie``, gesorteerd op naam.
    """
    output = subprocess.run(
        ["pixi", "list", "--environment", environment, "--json"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return requirements_from_listing(json.loads(output), plugin_package_names())


def requirements_from_listing(listing, names):
    """Maak pip-eisen van de uitvoer van ``pixi list --json``.

    Parameters
    ----------
    listing : list of dict
        Pakketten met de sleutels ``name`` en ``version``.
    names : set of str
        Genormaliseerde namen van de pakketten die in ``external/`` horen.

    Returns
    -------
    list of str
        Eisen in de vorm ``naam==versie``, gesorteerd op naam.

    Raises
    ------
    ValueError
        Als een gevraagd pakket niet in de omgeving staat.
    """
    versions = {normalize(package["name"]): package["version"] for package in listing}
    missing = sorted(names - set(versions))
    if missing:
        raise ValueError("niet in de pixi-omgeving: {0}".format(", ".join(missing)))
    return ["{0}=={1}".format(name, versions[name]) for name in sorted(names)]


def main(argv=None):
    """Installeer de pakketten uit de pixi-omgeving ``plugin`` in ``external/``.

    Parameters
    ----------
    argv : list of str, optional
        Argumenten van de commandoregel; standaard ``sys.argv``.

    Returns
    -------
    int
        Afsluitcode van pip.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--python", default=sys.executable, help="Python waarmee pip draait (die van QGIS)")
    args = parser.parse_args(argv)

    requirements = locked_packages()
    print("Installeren in {0}: {1}".format(EXTERNAL_DIR, ", ".join(requirements)))
    command = [args.python, "-m", "pip", "install", "--upgrade", "--no-deps", "--target", str(EXTERNAL_DIR)]
    return subprocess.run(command + requirements, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
