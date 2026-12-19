"""Toegang tot de leggerdatabase: SpatiaLite laden en engine, sessie en metadata van SQLAlchemy."""

import copy
import logging
import os

from osgeo import ogr
from sqlalchemy import create_engine
from sqlalchemy.event import listen
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from sqlalchemy.sql import text

from .legger import Base
from .spatialite import load_spatialite, load_spatialite_base  # noqa: F401 (ook voor importeurs)
from .sqlalchemy_add_columns import create_and_upgrade

log = logging.getLogger(__name__)


class LeggerDatabase(object):
    """Schil om SQLAlchemy voor de leggerdatabase: aanmaken, bijwerken en verbindingen ophalen.

    De klasse is afgeleid van ``ThreediDatabase``; ``create_db`` en ``get_metadata`` zijn toegevoegd
    vanwege de koppeling met de ``Base`` van de leggermodellen en ``fix_views`` is uitgeschakeld.

    Parameters
    ----------
    path : str
        Pad van het SQLite-bestand; een lege tekst geeft een database in het geheugen.
    echo : bool, optional
        Als ``True`` logt SQLAlchemy alle SQL.

    Notes
    -----
    De attributen ``_combined_base`` en ``_base`` worden gezet maar nergens gebruikt.
    """

    def __init__(self, path, echo=False):
        self.path = path

        self.echo = echo

        self._engine = None
        self._combined_base = None  # TODO: unused?
        self._base = None  # TODO: unused?
        self._base_metadata = None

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

    def fix_views(self):
        """Niet van toepassing op de leggerdatabase.

        Raises
        ------
        NotImplementedError
            Altijd.
        """
        raise NotImplementedError("fix views not relevant in this context")

    def create_and_check_fields(self):
        """Maak ontbrekende tabellen en kolommen aan volgens de modellen en meld afwijkende kolommen in het log."""
        # engine = self.get_engine()
        create_and_upgrade(self.engine, self.get_metadata())
        # self.metadata(engine=engine, force_refresh=True)

    @property
    def engine(self):
        """Engine van SQLAlchemy voor de database.

        Returns
        -------
        sqlalchemy.engine.Engine
            De engine uit ``get_engine``.
        """
        # TODO: can this become a cached_property? Depends on the following method.
        return self.get_engine()

    def get_engine(self, get_seperate_engine=False):
        """Geef de engine voor de database en maak hem aan als hij er nog niet is.

        Bij elke nieuwe verbinding van de engine wordt de SpatiaLite-extensie geladen.

        Parameters
        ----------
        get_seperate_engine : bool, optional
            Als ``True`` wordt een nieuwe engine gemaakt die niet wordt bewaard.

        Returns
        -------
        sqlalchemy.engine.Engine
            De bewaarde engine, of de nieuwe losse engine.
        """
        if self._engine is None or get_seperate_engine:
            if self.path == "":
                # Special case in-memory SQLite:
                # https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#threading-pooling-behavior
                poolclass = None
            else:
                poolclass = NullPool

            engine = create_engine("sqlite:///{0}".format(self.path), echo=self.echo, poolclass=poolclass)
            listen(engine, "connect", load_spatialite_base)
            if get_seperate_engine:
                return engine
            else:
                self._engine = engine

        return self._engine

    def get_metadata(self, including_existing_tables=True, engine=None):
        """Geef de metadata van de leggermodellen.

        Parameters
        ----------
        including_existing_tables : bool, optional
            Als ``True`` (standaard) wordt een nieuwe kopie gemaakt waarin ook de tabellen die al in de
            database staan zijn ingelezen. Anders komt de bewaarde kopie van alleen de modellen terug.
        engine : sqlalchemy.engine.Engine, optional
            Engine om de tabellen mee in te lezen; standaard de eigen engine.

        Returns
        -------
        sqlalchemy.MetaData
            Kopie van de metadata van ``Base``.
        """
        if including_existing_tables:
            metadata = copy.deepcopy(Base.metadata)
            if engine is None:
                engine = self.engine

            metadata.bind = engine
            metadata.reflect(extend_existing=True, bind=engine)
            return metadata
        else:
            if self._base_metadata is None:
                self._base_metadata = copy.deepcopy(Base.metadata)
            return self._base_metadata

    def get_session(self):
        """Maak een nieuwe sessie op de database.

        Returns
        -------
        sqlalchemy.orm.Session
            Sessie die aan de engine gebonden is.
        """
        return sessionmaker(bind=self.engine)()

    def run_vacuum(self):
        """Voer ``VACUUM`` uit, zodat SQLite ongebruikte ruimte in het bestand vrijgeeft."""
        statement = """VACUUM;"""
        with self.engine.begin() as connection:
            connection.execute(text(statement))
