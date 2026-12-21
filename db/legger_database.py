"""Toegang tot de leggerdatabase: SpatiaLite laden en engine, sessie en metadata van SQLAlchemy."""

import copy
import logging
import os

from osgeo import ogr
from sqlalchemy import create_engine
from sqlalchemy.event import listen
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from .legger import Base
from .spatialite import load_spatialite, load_spatialite_base  # noqa: F401 (ook voor importeurs)
from .sqlalchemy_add_columns import create_and_upgrade

log = logging.getLogger(__name__)

# kolommen die in bestaande databases staan en bewust niet in het model: ``hydro_verhang`` is in 2023
# met de hand gevuld en wordt door de plugin niet gelezen of geschreven
BEKENDE_KOLOMMEN = frozenset({"geselecteerd.hydro_verhang"})


class LeggerDatabase(object):
    """Schil om SQLAlchemy voor de leggerdatabase: aanmaken, bijwerken en verbindingen ophalen.

    De klasse is afgeleid van ``ThreediDatabase``; ``create_db`` en ``get_metadata`` zijn toegevoegd
    vanwege de koppeling met de ``Base`` van de leggermodellen.

    Parameters
    ----------
    path : str
        Pad van het SQLite-bestand; een lege tekst geeft een database in het geheugen.
    """

    def __init__(self, path):
        self.path = path

        self._engine = None

    def create_db(self, overwrite=False):
        """Maak het SpatiaLite-bestand aan met alle tabellen van de leggermodellen.

        Parameters
        ----------
        overwrite : bool, optional
            Als ``True`` wordt een bestaand bestand eerst verwijderd.
        """
        if overwrite and os.path.isfile(self.path):
            os.remove(self.path)

        drv = ogr.GetDriverByName("SQLite")
        # de naam houdt de gegevensbron open tot de tabellen zijn aangemaakt
        db = drv.CreateDataSource(self.path, ["SPATIALITE=YES"])  # noqa: F841
        Base.metadata.create_all(self.engine)

    def create_and_check_fields(self):
        """Maak ontbrekende tabellen en kolommen aan volgens de modellen en meld wat afwijkt.

        Returns
        -------
        list of str
            Eén regel per kolom die in de database een ander type heeft dan in het model, of die in
            de database staat maar niet in het model. De kolommen uit ``BEKENDE_KOLOMMEN`` worden
            niet gemeld. De afwijkingen staan ook als waarschuwing in het log; de database wordt
            er niet op aangepast.
        """
        return create_and_upgrade(self.engine, Base.metadata, bekende_kolommen=BEKENDE_KOLOMMEN)

    @property
    def engine(self):
        """Engine van SQLAlchemy voor de database.

        Returns
        -------
        sqlalchemy.engine.Engine
            De engine uit ``get_engine``.
        """
        return self.get_engine()

    def get_engine(self):
        """Geef de engine voor de database en maak hem aan als hij er nog niet is.

        Bij elke nieuwe verbinding van de engine wordt de SpatiaLite-extensie geladen.

        Returns
        -------
        sqlalchemy.engine.Engine
            De bewaarde engine.
        """
        if self._engine is None:
            if self.path == "":
                # Special case in-memory SQLite:
                # https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#threading-pooling-behavior
                poolclass = None
            else:
                poolclass = NullPool

            engine = create_engine("sqlite:///{0}".format(self.path), poolclass=poolclass)
            listen(engine, "connect", load_spatialite_base)
            self._engine = engine

        return self._engine

    def get_metadata(self, engine=None):
        """Geef een kopie van de metadata van de leggermodellen, aangevuld vanuit de database.

        Parameters
        ----------
        engine : sqlalchemy.engine.Engine, optional
            Engine om de tabellen mee in te lezen; standaard de eigen engine.

        Returns
        -------
        sqlalchemy.MetaData
            Nieuwe kopie van de metadata van ``Base`` waarin de tabellen uit de database zijn
            ingelezen.

        Notes
        -----
        Het inlezen gebeurt met ``extend_existing=True``: een kolom die in de database staat
        vervangt de gelijknamige kolom van het model, en kolommen die alleen in de database staan
        komen erbij. Kolommen die alleen in het model staan blijven staan. Alleen de tabellen van
        de modellen worden ingelezen; andere tabellen in de database (zoals de virtuele tabellen
        van SpatiaLite) blijven buiten de metadata.
        """
        metadata = copy.deepcopy(Base.metadata)
        if engine is None:
            engine = self.engine

        # alleen de tabellen van de modellen: een virtuele tabel als KNN2 is in een oudere SpatiaLite
        # niet in te lezen en heeft de plugin niet nodig
        metadata.reflect(extend_existing=True, bind=engine, only=lambda name, _: name in Base.metadata.tables)
        return metadata

    def get_session(self):
        """Maak een nieuwe sessie op de database.

        Returns
        -------
        sqlalchemy.orm.Session
            Sessie die aan de engine gebonden is.
        """
        return sessionmaker(bind=self.engine)()
