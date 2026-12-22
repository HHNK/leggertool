"""Standaardprofielen toevoegen als profielvariant en automatisch invullen in de legger.

De standaardprofielen staan in ``standaard_profielen.csv``, per grondsoort en debietklasse. Per
hydrovak worden ze als variant toegevoegd, met het verhang dat bij het debiet van het hydrovak
hoort. Daarna kan per hydrovak het standaardprofiel worden gekozen dat past bij het debiet en
binnen de gemeten breedte en diepte van de watergang valt.
"""

import csv
import logging
import os.path
from copy import deepcopy

from legger.core.theoretical_profiles import calc_pitlo_griffioen, get_gradient_norm
from legger.db.spatialite import load_spatialite

log = logging.getLogger(__name__)


class AutomaticFillLegger(object):
    """Voegt standaardprofielen toe aan hydrovakken en kiest waar mogelijk een profiel.

    De tabel met standaardprofielen is een csv-bestand met de kolommen ``grondsoort``, ``debiet``,
    ``variant``, ``prioriteit``, ``begroeiingsgraad`` (``kwart``, ``half`` of ``vol``), ``profiel_code``
    en de maten van het profiel. Maten met een ``l`` ervoor horen bij het leggerprofiel (``ldiepte``,
    ``lwbreedte``, ``lbbreedte``, ``ltalud``), maten met een ``h`` bij het hydraulische profiel
    (``hdiepte``, ``hwbreedte``, ``hbbreedte``, ``htalud``).

    Parameters
    ----------
    spatialite_path : str
        Pad naar de leggerdatabase.
    legger_table : str, optional
        Pad naar het csv-bestand met standaardprofielen. Standaard ``standaard_profielen.csv`` in de
        map van deze module.
    """

    def __init__(self, spatialite_path, legger_table=None):
        self.spatialite_path = spatialite_path
        self.legger_table = (
            os.path.join(os.path.dirname(__file__), "standaard_profielen.csv")
            if legger_table is None
            else legger_table
        )
        self._cursor = None
        self._begroeiingsvariant_mapping = None
        self._begroeiingsvariant = None

    @property
    def _db_cursor(self):
        """Cursor (sqlite3.Cursor) op de leggerdatabase; de verbinding wordt bij het eerste gebruik geopend."""
        if not self._cursor:
            con_legger = load_spatialite(self.spatialite_path)
            self._cursor = con_legger.cursor()
        return self._cursor

    def get_table(self):
        """Lees het csv-bestand met standaardprofielen in.

        Returns
        -------
        dict
            Geneste dict ``{grondsoort: {debiet: {"debiet": float, "varianten": [dict, ...]}}}``.
            De sleutel ``debiet`` is de tekst uit het bestand; elke variant is een regel uit het
            bestand als dict, met alle waarden als tekst.

        Notes
        -----
        Het bestand wordt bij elke aanroep opnieuw gelezen.
        """
        with open(self.legger_table, "r") as f:
            settings = csv.DictReader(f)

            tmp = {}

            for setting in settings:
                if setting["grondsoort"] not in tmp:
                    tmp[setting["grondsoort"]] = {}

                debiet = setting["debiet"]

                if debiet not in tmp[setting["grondsoort"]]:
                    tmp[setting["grondsoort"]][debiet] = {"debiet": float(debiet), "varianten": []}
                tmp[setting["grondsoort"]][debiet]["varianten"].append(dict(setting))

            return tmp

    def filter_table_on_talud(self, table, taludvoorkeur):
        """Houd alleen de standaardprofielen over met het gevraagde talud.

        Parameters
        ----------
        table : dict
            Standaardprofielen van één grondsoort, zoals ``get_table`` ze teruggeeft:
            ``{debiet: {"debiet": float, "varianten": [dict, ...]}}``.
        taludvoorkeur : float
            Voorkeurstalud (1:x). Een profiel blijft over als ``ltalud`` minder dan 0,00001 afwijkt.

        Returns
        -------
        dict
            Dezelfde opbouw als ``table``, met alleen de passende varianten. Debietklassen zonder
            passende variant vervallen.
        """
        out = {}
        for debiet, vars in table.items():
            filtered_varianten = [
                variant
                for variant in vars["varianten"]
                if abs(float(variant.get("ltalud")) - float(taludvoorkeur)) < 0.00001
            ]
            if filtered_varianten:
                out[debiet] = {"debiet": vars["debiet"], "varianten": filtered_varianten}
        return out

    def get_hydrovakken(self):
        """Haal de hydrovakken op waarvoor standaardprofielen worden bepaald.

        Alleen hydrovakken met een rij in ``kenmerken`` waarvan ``soort_vak`` leeg is.

        Returns
        -------
        list of dict
            Per hydrovak de sleutels ``id``, ``code``, ``debiet``, ``diepte``, ``breedte``, ``lengte``,
            ``grondsoort``, ``zpeil_diff`` (zomerpeil min streefpeil), ``debiet_inlaat`` en
            ``taludvoorkeur``.
        """
        self._db_cursor.execute("""
            SELECT
                ho.id,
                ho.code,
                ho.debiet,
                k.diepte,
                k.breedte,
                k.lengte,
                k.grondsoort,
                (ho.zomerpeil - ho.streefpeil) as zpeil_diff,
                ho.debiet_inlaat,
                k.taludvoorkeur
            FROM
                hydroobject ho
            INNER JOIN kenmerken k ON k.hydro_id = ho.id
            WHERE k.soort_vak is NULL
        """)
        hydroobjects = [
            dict(
                id=r[0],
                code=r[1],
                debiet=r[2],
                diepte=r[3],
                breedte=r[4],
                lengte=r[5],
                grondsoort=r[6],
                zpeil_diff=r[7],
                debiet_inlaat=r[8],
                taludvoorkeur=r[9],
            )
            for r in self._db_cursor.fetchall()
        ]

        return hydroobjects

    @property
    def begroeiingsvariant_mapping(self):
        """Id van de begroeiingsvariant per naam (dict), gelezen uit de tabel ``begroeiingsvariant``.

        Staat de naam ``basis`` in de tabel, dan worden de namen uit het csv-bestand toegevoegd:
        ``kwart`` voor ``basis``, ``half`` voor ``half vol`` en ``vol`` voor ``volledig begroeid``.
        De uitkomst wordt onthouden.
        """
        # (3, 'vol', 1, 34, 65, 0.9),
        # (2, 'half', 0, 34, 30, 0.5),
        # (1, 'kwart', 0, 34, 30, 0.25)
        if self._begroeiingsvariant_mapping is None:
            self._db_cursor.execute("""
                SELECT naam, id
                FROM begroeiingsvariant
            """)
            self._begroeiingsvariant_mapping = dict([(a[0], a[1]) for a in self._db_cursor.fetchall()])
            if "basis" in self._begroeiingsvariant_mapping:
                self._begroeiingsvariant_mapping["kwart"] = self._begroeiingsvariant_mapping["basis"]
                self._begroeiingsvariant_mapping["half"] = self._begroeiingsvariant_mapping["half vol"]
                self._begroeiingsvariant_mapping["vol"] = self._begroeiingsvariant_mapping["volledig begroeid"]

        return self._begroeiingsvariant_mapping

    @property
    def begroeiingsvarianten(self):
        """Ruwheden per begroeiingsgraad (dict), gelezen uit de tabel ``begroeiingsvariant``.

        De sleutels zijn ``kwart``, ``half`` en ``vol``; elke waarde is een dict met
        ``friction_manning``, ``friction_begroeiing`` en ``begroeiingsdeel``. De uitkomst wordt
        onthouden.
        """
        if self._begroeiingsvariant is None:
            self._db_cursor.execute("""
                SELECT id, friction_manning, friction_begroeiing, begroeiingsdeel
                FROM begroeiingsvariant
            """)

            begroeiingsvariant = dict(
                [
                    (
                        a[0],
                        {
                            "friction_manning": a[1],
                            "friction_begroeiing": a[2],
                            "begroeiingsdeel": a[3],
                        },
                    )
                    for a in self._db_cursor.fetchall()
                ]
            )

            self._begroeiingsvariant = {
                "kwart": begroeiingsvariant[self.begroeiingsvariant_mapping["kwart"]],
                "half": begroeiingsvariant[self.begroeiingsvariant_mapping["half"]],
                "vol": begroeiingsvariant[self.begroeiingsvariant_mapping["vol"]],
            }
        return self._begroeiingsvariant

    def add_default_variants(self, hydro_id, hydro_code, flow_profile_options, debiet, debiet_inlaat, zpeil_diff=0.0):
        """Schrijf de standaardprofielen van een hydrovak als varianten naar de database.

        Voor elk standaardprofiel (van alle debietklassen) wordt het verhang berekend met
        ``calc_pitlo_griffioen``, op het hydraulische profiel (``hbbreedte``, ``hdiepte``, ``htalud``)
        en met de ruwheden van de begroeiingsgraad van het profiel. Daarna worden de profielen
        opgeslagen in de tabel ``varianten`` met id ``<hydro_code>_stand_<profiel_code>``.

        Hoort een van die ids al bij een ander hydrovak (een dubbele of lege code), dan wordt er
        niets geschreven en komt er een waarschuwing in het log; de varianten van het andere
        hydrovak blijven dan ongewijzigd.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.
        hydro_code : str
            Code van het hydrovak; wordt gebruikt in het id van de variant.
        flow_profile_options : dict
            Standaardprofielen per debietklasse, zie ``get_profile_options_for_hydrovak``. De dicts
            van de varianten worden aangevuld met ``verhang``, ``verhang_inlaat``, ``afvoer_leidend``
            en ``variant_id``.
        debiet : float
            Debiet bij afvoer [m3/s]; er wordt met de absolute waarde gerekend.
        debiet_inlaat : float or None
            Debiet bij inlaat [m3/s]. Bij None wordt geen verhang voor inlaat berekend.
        zpeil_diff : float, optional
            Zomerpeil min streefpeil [m]; wordt voor de inlaat bij de hydraulische diepte opgeteld.

        Returns
        -------
        bool
            True als de standaardprofielen zijn geschreven, False als het hydrovak is overgeslagen
            omdat de ids al bij een ander hydrovak horen. Bij False is ``variant_id`` van elke
            variant None.

        Notes
        -----
        ``afvoer_leidend`` is 0 als het verhang bij inlaat groter is dan dat bij afvoer, anders 1.

        Bestaat de variant al, dan worden de maten en verhangen bijgewerkt. ``hydraulische_talud``,
        ``hydro_id`` en ``standaard_profiel_code`` blijven dan zoals ze waren. De wijzigingen worden
        direct gecommit.

        Een ``debiet`` van None telt als 0: de standaardprofielen worden toegevoegd met een verhang
        van 0. Bij de inlaat is er geen ondergrens voor de diepte, anders dan in
        ``theoretical_profiles.create_variants``.
        """
        options = [
            opt for profile_options in flow_profile_options.values() for opt in profile_options.get("varianten")
        ]
        for option in options:
            begroeiingsvariant = self.begroeiingsvarianten[option.get("begroeiingsgraad")]
            option["afvoer_leidend"] = 1

            option["verhang"] = calc_pitlo_griffioen(
                abs(debiet) if debiet is not None else 0.0,
                float(option.get("hbbreedte")),
                float(option.get("hdiepte")),
                float(option.get("htalud")),
                begroeiingsvariant["friction_manning"],
                begroeiingsvariant["friction_begroeiing"],
                begroeiingsvariant["begroeiingsdeel"],
            )

            if debiet_inlaat is not None:
                option["verhang_inlaat"] = calc_pitlo_griffioen(
                    abs(debiet_inlaat),
                    float(option.get("hbbreedte")),
                    float(option.get("hdiepte")) + zpeil_diff,
                    float(option.get("htalud")),
                    begroeiingsvariant["friction_manning"],
                    begroeiingsvariant["friction_begroeiing"],
                    begroeiingsvariant["begroeiingsdeel"],
                )

                if option["verhang_inlaat"] > option["verhang"]:
                    option["afvoer_leidend"] = 0

            else:
                option["verhang_inlaat"] = None

        variant_ids = [f"{hydro_code}_stand_{option.get('profiel_code')}" for option in options]
        if variant_ids:
            self._db_cursor.execute(
                "SELECT id, hydro_id FROM varianten WHERE id IN ({0})".format(", ".join("?" * len(variant_ids))),
                variant_ids,
            )
            bezet = [(a[0], a[1]) for a in self._db_cursor.fetchall() if a[1] != hydro_id]
            if bezet:
                log.warning(
                    "standaardprofielen voor hydrovak %s (code %r) niet toegevoegd: variant %s hoort al bij "
                    "hydrovak %s; geef elk hydrovak een eigen code",
                    hydro_id,
                    hydro_code,
                    bezet[0][0],
                    bezet[0][1],
                )
                for option in options:
                    option["variant_id"] = None
                return False

        self._db_cursor.executemany(
            """
                INSERT INTO varianten (
                id,
                begroeiingsvariant_id,
                diepte, waterbreedte, bodembreedte, talud,
                verhang, verhang_inlaat,
                hydraulische_diepte, hydraulische_waterbreedte, hydraulische_bodembreedte, hydraulische_talud,
                afvoer_leidend,
                hydro_id, standaard_profiel_code)
                VALUES
                (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO
                UPDATE SET
                    begroeiingsvariant_id = excluded.begroeiingsvariant_id,
                    diepte = excluded.diepte,
                    waterbreedte = excluded.waterbreedte,
                    bodembreedte = excluded.bodembreedte,
                    talud = excluded.talud,
                    verhang = excluded.verhang,
                    verhang_inlaat = excluded.verhang_inlaat,
                    hydraulische_diepte = excluded.hydraulische_diepte,
                    hydraulische_waterbreedte = excluded.hydraulische_waterbreedte,
                    hydraulische_bodembreedte = excluded.hydraulische_bodembreedte,
                    afvoer_leidend = excluded.afvoer_leidend
                """,
            [
                (
                    variant_id,
                    self.begroeiingsvariant_mapping.get(option.get("begroeiingsgraad")),
                    option.get("ldiepte"),
                    option.get("lwbreedte"),
                    option.get("lbbreedte"),
                    option.get("ltalud"),
                    option.get("verhang"),
                    option.get("verhang_inlaat"),
                    option.get("hdiepte"),
                    option.get("hwbreedte"),
                    option.get("hbbreedte"),
                    option.get("htalud"),
                    option.get("afvoer_leidend"),
                    hydro_id,
                    option.get("profiel_code"),
                )
                for variant_id, option in zip(variant_ids, options)
            ],
        )

        self._db_cursor.connection.commit()
        self._db_cursor.execute(
            """
            SELECT id, standaard_profiel_code
            FROM varianten
            WHERE standaard_profiel_code IS NOT NULL AND hydro_id = ?
        """,
            [hydro_id],
        )

        available = dict([(a[1], a[0]) for a in self._db_cursor.fetchall()])

        for option in options:
            option["variant_id"] = available.get(option.get("profiel_code"))
        return True

    def save_to_database(self, selected_variants):
        """Leg de gekozen varianten vast in de tabel ``geselecteerd``.

        Parameters
        ----------
        selected_variants : dict
            Per id van een hydrovak de keuze: een dict met ``hydrovak`` (dict met ``id``) en
            ``option`` (dict met ``variant_id``), of None als er niets gekozen is.

        Notes
        -----
        Een bestaande keuze voor het hydrovak wordt overschreven; ``selected_on`` krijgt het
        tijdstip van nu. De wijzigingen worden direct gecommit.

        Een keuze wordt alleen overgeslagen als ``option["variant"]`` ontbreekt. Dat is de kolom
        ``variant`` uit het csv-bestand en niet ``variant_id``; een keuze zonder ``variant_id``
        wordt dus niet uitgefilterd.
        """
        items = [
            (selected["hydrovak"].get("id"), selected["option"].get("variant_id"))
            for hydro_id, selected in selected_variants.items()
            if selected is not None and selected["option"].get("variant") is not None
        ]

        self._db_cursor.executemany(
            """
        INSERT INTO geselecteerd(hydro_id, variant_id, selected_on)
        VALUES (?, ?, datetime('now'))
        ON CONFLICT(hydro_id) DO
          UPDATE SET
            variant_id=excluded.variant_id,
            selected_on=datetime('now')
          --WHERE hydro_id = excluded.hydro_id;
        """,
            items,
        )

        self._db_cursor.connection.commit()

    def get_profile_options_for_hydrovak(self, grondsoort, taludvoorkeur):
        """Geef de standaardprofielen die bij de grondsoort en het voorkeurstalud van een hydrovak horen.

        Parameters
        ----------
        grondsoort : str or None
            Grondsoort van het hydrovak. Die wordt zonder onderscheid in hoofdletters en zonder
            witruimte aan begin en eind met het csv-bestand vergeleken; komt hij daar niet in voor
            (of is hij leeg), dan gelden de profielen van ``overig``.
        taludvoorkeur : float or None
            Voorkeurstalud (1:x). Als dit is ingevuld blijven alleen profielen met dat talud over.

        Returns
        -------
        dict
            Kopie van de standaardprofielen per debietklasse:
            ``{debiet: {"debiet": float, "varianten": [dict, ...]}}``. Kan leeg zijn als geen
            profiel het voorkeurstalud heeft.

        Notes
        -----
        In het meegeleverde csv-bestand staan ``overig`` en ``Veen``; ``veen`` en ``VEEN`` krijgen dus
        ook de profielen van ``Veen``.
        """
        prof_table = self.get_table()

        namen = {naam.strip().lower(): naam for naam in prof_table}
        gsr = prof_table[namen.get((grondsoort or "").strip().lower(), "overig")]

        options = deepcopy(gsr)

        if taludvoorkeur:
            options = self.filter_table_on_talud(options, taludvoorkeur)

        return options

    def add_default_profiles(self):
        """Voeg voor alle hydrovakken de standaardprofielen toe als variant.

        Per hydrovak worden alle standaardprofielen van de grondsoort (en het voorkeurstalud)
        toegevoegd, voor alle debietklassen. Er wordt nog geen profiel gekozen.

        Notes
        -----
        De controle op None na ``get_profile_options_for_hydrovak`` heeft geen effect; die methode
        geeft altijd een dict.
        """
        hydrovakken = self.get_hydrovakken()

        for hydrovak in hydrovakken:
            hydro_id = hydrovak.get("id")
            code = hydrovak.get("code")
            debiet = hydrovak.get("debiet")
            debiet_inlaat = hydrovak.get("debiet_inlaat")
            grondsoort = hydrovak.get("grondsoort")
            zpeil_diff = hydrovak.get("zpeil_diff") or 0.0
            taludvoorkeur = hydrovak.get("taludvoorkeur")

            profile_options_grondsoort = self.get_profile_options_for_hydrovak(grondsoort, taludvoorkeur)
            if profile_options_grondsoort is None:
                continue

            self.add_default_variants(hydro_id, code, profile_options_grondsoort, debiet, debiet_inlaat, zpeil_diff)

    def fill_default_profiles(self):
        """Kies per hydrovak een standaardprofiel en leg dat vast in de legger.

        Werkwijze per hydrovak:

        1. De standaardprofielen van de grondsoort (en het voorkeurstalud) worden als variant
           toegevoegd, zoals in ``add_default_profiles``.
        2. De debietklasse wordt gekozen met het grootste van het debiet bij afvoer en het debiet
           bij inlaat (absolute waarden): de kleinste klasse waarvan het debiet groter dan of
           gelijk aan dit debiet is. Is het debiet groter dan de grootste klasse, dan wordt er
           niets gekozen.
        3. Uit die klasse komen de profielen in aanmerking waarvan de waterbreedte (``lwbreedte``)
           en de diepte (``ldiepte``) kleiner dan of gelijk aan de gemeten breedte en diepte van
           het hydrovak zijn. Dat vraagt dat breedte en diepte allebei bekend zijn.
        4. Is er zo niets gevonden en zijn debiet en inlaatdebiet allebei hoogstens 0,042 m3/s
           (ongeveer 25 ha), dan wordt alleen op de breedte getoetst. Het inlaatdebiet moet
           daarvoor zijn ingevuld.
        5. Van de profielen die in aanmerking komen wordt het eerste gekozen waarvan het verhang
           bij inlaat aan de norm voldoet (``get_gradient_norm``), of waarvoor geen verhang bij
           inlaat is berekend. De volgorde is die van het csv-bestand, omgekeerd.

        De keuzes worden opgeslagen met ``save_to_database``.

        Notes
        -----
        Het verhang bij afvoer wordt bij de keuze niet aan de norm getoetst; de kolom ``prioriteit``
        uit het csv-bestand wordt niet gebruikt.

        In stap 4 worden de debieten met teken vergeleken (niet de absolute waarde), anders dan in
        stap 2.

        De keuzes worden bijgehouden per id van het hydrovak. Een hydrovak waarvan de
        standaardprofielen niet zijn toegevoegd omdat de code al bij een ander hydrovak hoort (zie
        ``add_default_variants``), krijgt geen keuze.

        Een hydrovak zonder debiet telt als een hydrovak met debiet 0. Een hydrovak zonder
        grondsoort geeft een fout (``None.lower()`` in ``get_gradient_norm``); daar wordt niet op
        gecontroleerd. Voor de controle op None geldt hetzelfde als bij ``add_default_profiles``.
        """
        hydrovak_selected = {}
        hydrovakken = self.get_hydrovakken()

        def filter_options_on_debiet(options, debiet):
            """Kies de debietklasse die bij een debiet hoort.

            Parameters
            ----------
            options : dict
                Standaardprofielen per debietklasse.
            debiet : float
                Debiet van het hydrovak [m3/s]; er wordt met de absolute waarde gerekend.

            Returns
            -------
            dict or None
                De kleinste debietklasse waarvan het debiet groter dan of gelijk aan ``debiet`` is
                (``{"debiet": float, "varianten": [...]}``), of None als het debiet groter is dan
                de grootste klasse.
            """
            debieten = list(options.keys())
            debieten.sort(key=lambda op: float(op), reverse=True)

            selected_debiet = None

            for cat_debiet in debieten:
                if abs(debiet) <= float(cat_debiet):
                    selected_debiet = cat_debiet

            if not selected_debiet:
                return None

            options_out = options[selected_debiet]
            return options_out

        for hydrovak in hydrovakken:
            hydro_id = hydrovak.get("id")
            code = hydrovak.get("code")
            debiet = hydrovak.get("debiet")
            debiet_inlaat = hydrovak.get("debiet_inlaat")
            grondsoort = hydrovak.get("grondsoort")
            profiel_breedte = hydrovak.get("breedte")
            profiel_diepte = hydrovak.get("diepte")
            zpeil_diff = hydrovak.get("zpeil_diff") or 0.0
            taludvoorkeur = hydrovak.get("taludvoorkeur")

            debiet_def = max(abs(debiet if debiet else 0.0), abs(debiet_inlaat if debiet_inlaat else 0.0))

            profile_options_grondsoort = self.get_profile_options_for_hydrovak(grondsoort, taludvoorkeur)
            if profile_options_grondsoort is None:
                continue

            if not self.add_default_variants(
                hydro_id, code, profile_options_grondsoort, debiet, debiet_inlaat, zpeil_diff
            ):
                continue

            profile_options = filter_options_on_debiet(profile_options_grondsoort, debiet_def)

            if profile_options is None:
                continue

            varianten = profile_options.get("varianten")
            varianten.reverse()
            selected_variants = []
            gradient_norm = get_gradient_norm(grondsoort)

            if profiel_breedte is not None and profiel_diepte is not None:
                for option in varianten:
                    if (
                        float(option.get("lwbreedte")) <= profiel_breedte
                        and float(option.get("ldiepte")) <= profiel_diepte
                    ):
                        selected_variants.append(
                            {
                                "option": option,
                                "hydrovak": hydrovak,
                                "gradient_inlaat_ok": (
                                    not option.get("verhang_inlaat")
                                    or float(option.get("verhang_inlaat")) <= gradient_norm
                                ),
                            }
                        )
            # als niet gevonden, dan alleen op breedte voor hydrovakken met een oppervlak kleiner dan 25 ha (0.042 m3/s)
            if (
                len(selected_variants) == 0
                and profiel_breedte is not None
                and debiet_inlaat is not None
                and (debiet or 0.0) <= 0.042
                and debiet_inlaat <= 0.042
            ):
                for option in varianten:
                    if float(option.get("lwbreedte")) <= profiel_breedte:
                        selected_variants.append(
                            {
                                "option": option,
                                "hydrovak": hydrovak,
                                "gradient_inlaat_ok": (
                                    not option.get("verhang_inlaat")
                                    or float(option.get("verhang_inlaat")) <= gradient_norm
                                ),
                            }
                        )

            hydrovak_selected[hydro_id] = selected_variants

        for hydro_id, selected_variants in hydrovak_selected.items():
            valid_variants = [item for item in selected_variants if item.get("gradient_inlaat_ok")]
            if len(valid_variants):
                selected = valid_variants[0]
            else:
                selected = None
            hydrovak_selected[hydro_id] = selected

        self.save_to_database(hydrovak_selected)

    def run(self):
        """Voeg de standaardprofielen toe en kies daarna per hydrovak een profiel.

        Notes
        -----
        ``fill_default_profiles`` voegt de standaardprofielen zelf toe voordat het een profiel
        kiest; een aparte aanroep van ``add_default_profiles`` is daarom niet nodig.
        """
        self.fill_default_profiles()


def automatic_fill_legger(polder_sqlite_path, add_only=False, fill_where_possible=False):
    """Voeg standaardprofielen toe aan de leggerdatabase en vul de legger waar mogelijk in.

    Parameters
    ----------
    polder_sqlite_path : str
        Pad naar de leggerdatabase.
    add_only : bool, optional
        Voeg alleen de standaardprofielen toe als variant (``add_default_profiles``). Gaat voor
        ``fill_where_possible``.
    fill_where_possible : bool, optional
        Kies alleen per hydrovak een profiel (``fill_default_profiles``).

    Notes
    -----
    Zonder een van beide opties wordt ``AutomaticFillLegger.run`` uitgevoerd: toevoegen en daarna
    invullen.
    """
    af = AutomaticFillLegger(polder_sqlite_path, None)
    if add_only:
        af.add_default_profiles()
        return
    if fill_where_possible:
        af.fill_default_profiles()
        return
    af.run()
