# -*- coding: utf-8 -*-
"""Tabellen en kolommen aan een database toevoegen op basis van de modellen van SQLAlchemy.

Overgenomen van Stack Overflow:
https://stackoverflow.com/questions/2103274/sqlalchemy-add-new-field-to-class-and-create-corresponding-column-in-table
"""

import logging
import re

from sqlalchemy import MetaData, Table, exc, text

log = logging.getLogger(__name__)


def create_and_upgrade(engine, metadata, bekende_kolommen=()):
    """Breng de database in lijn met de modellen, voor zover dat zonder verlies kan.

    Een tabel die nog niet bestaat wordt aangemaakt. Bij een bestaande tabel worden ontbrekende
    kolommen toegevoegd met ``ALTER TABLE``, in de volgorde waarin ze in het model staan. Een kolom
    met een ander type dan in het model en een kolom die wel in de database maar niet in het model
    staat, worden niet aangepast: ze worden als waarschuwing gelogd en teruggegeven.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Engine van de database die wordt bijgewerkt.
    metadata : sqlalchemy.MetaData
        Metadata met de tabellen zoals ze volgens de modellen horen te zijn.
    bekende_kolommen : collection of str, optional
        Kolommen als ``tabel.kolom`` die in de database mogen staan zonder dat ze in het model
        staan; ze worden niet gemeld.

    Returns
    -------
    list of str
        Eén regel per afwijking, bijvoorbeeld ``kolom t.k staat in de database, maar niet in het
        model``. Leeg als de database bij de modellen past.

    Notes
    -----
    Lukt het toevoegen van een kolom niet, om welke reden ook, dan wordt dat alleen als waarschuwing
    gelogd. Een kolom met een constraint wordt daardoor niet toegevoegd.
    Geeft het vergelijken van een kolom een ``CompileError``, dan wordt die kolom overgeslagen.
    Typen worden vergeleken zoals SQLite ze behandelt (zie ``_affiniteit``): ``VARCHAR``, ``CHAR``
    en ``TEXT`` zijn gelijk, een lengte of precisie telt niet mee en een verschil in ``NOT NULL``
    ook niet. De vergelijking heeft alleen zin als ``metadata`` de modellen zelf bevat en niet een
    kopie die uit de database is aangevuld (``LeggerDatabase.get_metadata``).
    """
    afwijkingen = []
    db_metadata = MetaData()

    for model_table in metadata.sorted_tables:
        try:
            db_table = Table(model_table.name, db_metadata, autoload_with=engine)
        except exc.NoSuchTableError:
            log.info("Creating table %s" % model_table.name)
            model_table.create(bind=engine)
        else:
            ddl_c = engine.dialect.ddl_compiler(engine.dialect, None)

            log.debug("Table %s already exists. Checking for missing columns" % model_table.name)

            model_columns = _column_names(model_table)
            db_columns = _column_names(db_table)

            # in de volgorde van het model, zodat de kolommen in elke database gelijk komen te staan
            to_create = [column.name for column in model_table.c if column.name in model_columns - db_columns]
            to_remove = db_columns - model_columns
            to_check = db_columns.intersection(model_columns)

            for c in to_create:
                model_column = getattr(model_table.c, c)
                try:
                    log.info("Adding column %s.%s" % (model_table.name, model_column.name))
                    assert not model_column.constraints, (
                        "I cannot automatically add columns with constraints to "
                        "the database. Please consider fixing me if you care!"
                    )
                    model_col_spec = ddl_c.get_column_specification(model_column)
                    sql = "ALTER TABLE %s ADD %s" % (model_table.name, model_col_spec)
                    with engine.connect() as connection:
                        connection.execute(text(sql))
                except Exception:
                    log.warning("Could not add column %s.%s" % (model_table.name, model_column.name))

            # It's difficult to reliably determine if the model has changed
            # a column definition. E.g. the default precision of columns
            # is None, which means the database decides. Therefore when I look
            # at the model it may give the SQL for the column as INTEGER but
            # when I look at the database I have a definite precision,
            # therefore the returned type is INTEGER(11)

            for c in sorted(to_check):
                model_column = model_table.c[c]
                db_column = db_table.c[c]
                log.debug("Checking column %s.%s" % (model_table.name, model_column.name))
                try:
                    model_col_spec = ddl_c.get_column_specification(model_column)
                    db_col_spec = ddl_c.get_column_specification(db_column)
                except exc.CompileError:
                    log.debug("error in compiling  %s.%s" % (model_table.name, model_column.name))
                    continue

                model_col_spec = re.sub(r"[(][\d ,]+[)]", "", model_col_spec)
                db_col_spec = re.sub(r"[(][\d ,]+[)]", "", db_col_spec)
                db_col_spec = db_col_spec.replace("DECIMAL", "NUMERIC")
                db_col_spec = db_col_spec.replace("TINYINT", "BOOL")

                if model_col_spec != db_col_spec:
                    try:
                        model_type = model_column.type.compile(dialect=engine.dialect)
                        db_type = db_column.type.compile(dialect=engine.dialect)
                    except exc.CompileError:
                        continue
                    # een andere schrijfwijze die SQLite hetzelfde behandelt is geen afwijking
                    if _affiniteit(model_type) != _affiniteit(db_type):
                        afwijkingen.append(
                            "kolom {0}.{1} heeft in de database type {2}, in het model {3}".format(
                                model_table.name, model_column.name, db_type, model_type
                            )
                        )

                if model_column.constraints or db_column.constraints:
                    log.debug("Column constraints not checked.")

            for c in sorted(to_remove):
                if "{0}.{1}".format(model_table.name, c) not in bekende_kolommen:
                    afwijkingen.append(
                        "kolom {0}.{1} staat in de database, maar niet in het model".format(model_table.name, c)
                    )

    for afwijking in afwijkingen:
        log.warning("Afwijking van het model: %s", afwijking)
    return afwijkingen


def _affiniteit(type_name):
    """Geef hoe SQLite een kolom met dit type behandelt (de "type affinity").

    Volgt de regels van SQLite: de naam van het type bepaalt de behandeling, niet de precieze
    schrijfwijze. ``VARCHAR(30)``, ``CHAR`` en ``TEXT`` zijn alle drie tekst.

    Parameters
    ----------
    type_name : str
        Naam van het type zoals in ``CREATE TABLE``, bijvoorbeeld ``VARCHAR(30)``.

    Returns
    -------
    str
        ``INTEGER``, ``TEXT``, ``BLOB``, ``REAL`` of ``NUMERIC``.
    """
    name = type_name.upper()
    if "INT" in name:
        return "INTEGER"
    if "CHAR" in name or "CLOB" in name or "TEXT" in name:
        return "TEXT"
    if "BLOB" in name or not name:
        return "BLOB"
    if "REAL" in name or "FLOA" in name or "DOUB" in name:
        return "REAL"
    return "NUMERIC"


def _column_names(table):
    """Geef de kolomnamen van een tabel.

    Parameters
    ----------
    table : sqlalchemy.Table
        Tabel uit het model of uit de database.

    Returns
    -------
    set of str
        De namen van de kolommen, zonder systeemkolommen (``Column(..., system=True)``) zoals
        ``rowid``, die niet in de tabeldefinitie staan.
    """
    # Autoloaded columns return unicode column names - make sure we treat all
    # are equal; een systeemkolom (zoals ``rowid``) staat niet in de tabeldefinitie
    return set((i.name for i in table.c if not i.system))
