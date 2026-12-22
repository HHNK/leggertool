"""Tests bij de herstelde punten van thema #42 (varianten berekenen)."""

import logging

from legger.core.theoretical_profiles import create_variants
from legger.db.spatialite import load_spatialite

# hydrovak uit de testset in categorie 1; dieptes 1,40 tot en met 1,70 m
HYDROVAK = 339582


def maak_onhaalbaar(path):
    """Maak de norm voor één hydrovak onhaalbaar binnen 1000 stappen en reken alleen dat hydrovak.

    Het hydrovak krijgt een groot debiet en geen gemeten breedte (maximale waterbreedte 999 m);
    de andere hydrovakken krijgen een ``soort_vak`` en worden dus niet berekend.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.
    """
    con = load_spatialite(path)
    con.execute("UPDATE kenmerken SET soort_vak = 1 WHERE hydro_id != ?", (HYDROVAK,))
    con.execute("UPDATE kenmerken SET breedte = NULL WHERE hydro_id = ?", (HYDROVAK,))
    con.execute("UPDATE hydroobject SET debiet = 20 WHERE id = ?", (HYDROVAK,))
    con.commit()
    con.close()


def test_geen_variant_na_1000_stappen_wordt_gemeld_en_oude_rij_verwijderd(ketendatabase, caplog):
    maak_onhaalbaar(ketendatabase)
    con = load_spatialite(ketendatabase)
    con.execute("DELETE FROM geselecteerd WHERE hydro_id = ?", (HYDROVAK,))
    con.commit()
    # een rij van een eerdere berekening, met het debiet van toen
    assert con.execute("SELECT count(*) FROM varianten WHERE id = ?", (f"{HYDROVAK}_1.40-3",)).fetchone()[0] == 1
    con.close()

    with caplog.at_level(logging.WARNING, logger="legger"):
        zonder_variant = create_variants(ketendatabase)

    assert f"{HYDROVAK}_1.40-3" in zonder_variant
    assert f"{HYDROVAK}_1.40-1" not in zonder_variant
    melding = " ".join(record.getMessage() for record in caplog.records)
    assert f"hydrovak {HYDROVAK}, diepte 1.40, begroeiingsvariant 3" in melding

    con = load_spatialite(ketendatabase)
    ids = {rij[0] for rij in con.execute("SELECT id FROM varianten WHERE hydro_id = ?", (HYDROVAK,))}
    con.close()
    assert ids.isdisjoint(zonder_variant)
    assert f"{HYDROVAK}_1.40-1" in ids


def test_gekozen_variant_zonder_nieuwe_uitkomst_blijft_staan(ketendatabase):
    maak_onhaalbaar(ketendatabase)
    con = load_spatialite(ketendatabase)
    con.execute("DELETE FROM geselecteerd WHERE hydro_id = ?", (HYDROVAK,))
    con.execute("INSERT INTO geselecteerd (hydro_id, variant_id) VALUES (?, ?)", (HYDROVAK, f"{HYDROVAK}_1.40-3"))
    con.commit()
    con.close()

    zonder_variant = create_variants(ketendatabase)

    assert f"{HYDROVAK}_1.40-3" in zonder_variant
    con = load_spatialite(ketendatabase)
    assert con.execute("SELECT count(*) FROM varianten WHERE id = ?", (f"{HYDROVAK}_1.40-3",)).fetchone()[0] == 1
    con.close()


def test_zonder_ontbrekende_varianten_geen_uitkomst(ketendatabase):
    # de referentie-uitkomst van stap 02 heeft geen uitkomst.jsonl; dat blijft zo
    assert create_variants(ketendatabase) is None


def test_rekenvenster_meldt_aantal_combinaties_zonder_variant(ketendatabase, iface, monkeypatch):
    from legger.gui.views import calculating_profiles
    from legger.gui.views.calculating_profiles import ProfileCalculationWidget
    from legger.tests.test_vensters_en_knoppen import interface_met_kaart

    meldingen = []
    monkeypatch.setattr(calculating_profiles, "create_variants", lambda path: ["1_0.30-3", "1_0.35-3"])
    monkeypatch.setattr(calculating_profiles, "messagebar_message", lambda *args, **kwargs: meldingen.append(args))
    venster = ProfileCalculationWidget(None, interface_met_kaart([]), ketendatabase, parent_class=None)

    venster.step3_button.click()

    assert len(meldingen) == 1
    assert "Voor 2 combinaties" in meldingen[0][1]
    assert "Profielen zijn berekend." in venster.feedbacktext.toPlainText()
    venster.close()
