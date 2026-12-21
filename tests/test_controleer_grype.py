"""Tests voor de controle van de lijst met geaccepteerde CVE's (``.grype.yaml``)."""

import datetime
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("controleer_grype", ROOT / "tools" / "dev" / "controleer_grype.py")
controleer_grype = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controleer_grype)

VANDAAG = datetime.date(2026, 12, 18)

GOED = """# commentaar
ignore:
  - vulnerability: CVE-2026-000001
    package:
      name: sqlalchemy
    reden: >-
      Eerste regel van de reden,
      tweede regel.
    geaccepteerd-door: Naam
    datum: 2026-12-01
    vervalt: 2027-02-28
"""


def fouten(tekst):
    return controleer_grype.controleer(controleer_grype.lees_regels(tekst), VANDAAG)


def test_bestand_in_de_repo_heeft_de_juiste_vorm():
    """De lijst in de repo is te lezen, heeft alle velden en geen looptijd boven de 90 dagen.

    De vervaldatum wordt hier niet tegen vandaag gelegd (de datum is ``datetime.date.min``): of
    een acceptatie is verlopen bewaakt de workflow ``security-scan``. Zo wordt deze test niet
    vanzelf rood op de dag dat een acceptatie verloopt.
    """
    tekst = (ROOT / ".grype.yaml").read_text(encoding="utf-8")
    assert controleer_grype.controleer(controleer_grype.lees_regels(tekst), datetime.date.min) == []


def test_lege_lijst():
    assert controleer_grype.lees_regels("# uitleg\nignore: []\n") == []


def test_volledige_regel_wordt_gelezen():
    (item,) = controleer_grype.lees_regels(GOED)
    assert item["vulnerability"] == "CVE-2026-000001"
    assert item["package.name"] == "sqlalchemy"
    assert item["reden"] == "Eerste regel van de reden, tweede regel."
    assert fouten(GOED) == []


def test_ontbrekend_veld():
    tekst = GOED.replace("    geaccepteerd-door: Naam\n", "")
    assert fouten(tekst) == ["CVE-2026-000001: ontbrekende velden: geaccepteerd-door"]


def test_looptijd_langer_dan_negentig_dagen():
    tekst = GOED.replace("vervalt: 2027-02-28", "vervalt: 2027-03-02")
    assert fouten(tekst) == ["CVE-2026-000001: `vervalt` ligt meer dan 90 dagen na `datum`"]


def test_verlopen_acceptatie():
    tekst = GOED.replace("datum: 2026-12-01", "datum: 2026-09-01").replace(
        "vervalt: 2027-02-28", "vervalt: 2026-11-30"
    )
    assert fouten(tekst) == ["CVE-2026-000001: de acceptatie is verlopen op 2026-11-30"]


def test_onbekende_sleutel_of_vorm_geeft_een_fout():
    with pytest.raises(ValueError):
        controleer_grype.lees_regels(GOED.replace("    datum:", "    sinds:"))
    with pytest.raises(ValueError):
        controleer_grype.lees_regels("ignore:\n- vulnerability: CVE-1\n")
    with pytest.raises(ValueError):
        controleer_grype.lees_regels("exclude: []\n")


def test_main_gebruikt_de_meegegeven_datum(tmp_path, capsys):
    path = tmp_path / ".grype.yaml"
    path.write_text(GOED, encoding="utf-8")

    assert controleer_grype.main([str(path)], VANDAAG) == 0
    assert capsys.readouterr().out == f"{path}: 1 geaccepteerde CVE's, in orde\n"

    na_vervallen = datetime.date(2027, 3, 1)
    assert controleer_grype.main([str(path)], na_vervallen) == 1
    assert capsys.readouterr().out == f"{path}: CVE-2026-000001: de acceptatie is verlopen op 2027-02-28\n"


def test_main_meldt_onleesbaar_bestand(tmp_path, capsys):
    assert controleer_grype.main([str(tmp_path / "bestaat_niet.yaml")], VANDAAG) == 1
    assert "bestaat_niet.yaml" in capsys.readouterr().out
