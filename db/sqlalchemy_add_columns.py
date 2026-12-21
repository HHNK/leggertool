# -*- coding: utf-8 -*-
"""Tabellen en kolommen aan een database toevoegen op basis van de modellen van SQLAlchemy.

Overgenomen van Stack Overflow:
https://stackoverflow.com/questions/2103274/sqlalchemy-add-new-field-to-class-and-create-corresponding-column-in-table
"""

import logging
import re

from sqlalchemy import MetaData, Table, exc, text

log = logging.getLogger(__name__)


def create_and_upgrade(engine, metadata):
    """Breng de database in lijn met de modellen, voor zover dat zonder verlies kan.

    Een tabel die nog niet bestaat wordt aangemaakt. Bij een bestaande tabel worden ontbrekende
    kolommen toegevoegd met ``ALTER TABLE``, in de volgorde waarin ze in het model staan. Kolommen waarvan de specificatie in de database afwijkt
    van het model en kolommen die wel in de database maar niet in het model staan, worden alleen als
    waarschuwing gelogd.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Engine van de database die wordt bijgewerkt.
    metadata : sqlalchemy.MetaData
        Metadata met de tabellen zoals ze volgens de modellen horen te zijn.

    Notes
    -----
    Lukt het toevoegen van een kolom niet, om welke reden ook, dan wordt dat alleen als waarschuwing
    gelogd. Een kolom met een constraint wordt daardoor niet toegevoegd.
    Geeft het vergelijken van een kolom een ``CompileError``, dan wordt die kolom overgeslagen.
    De waarschuwingen over afwijkende en overtollige kolommen verschijnen alleen als ``metadata``
    de modellen zelf bevat. De plugin geeft de metadata uit ``LeggerDatabase.get_metadata`` mee,
    waarin de kolommen uit de database die van de modellen al hebben vervangen; dan zijn er geen
    verschillen te vinden.
    """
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
            to_create = [column.name for column in model_table.c if column.name not in db_columns]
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

            for c in to_check:
                model_column = model_table.c[c]
                db_column = db_table.c[c]
                log.info("Checking column %s.%s" % (model_table.name, model_column.name))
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
                    log.warning(
                        "Column %s.%s has specification %r in the model "
                        "but %r in the database" % (model_table.name, model_column.name, model_col_spec, db_col_spec)
                    )

                if model_column.constraints or db_column.constraints:
                    log.debug("Column constraints not checked.")

            for c in to_remove:
                model_column = getattr(db_table.c, c)
                log.warning("Column %s.%s in the database is not in the model" % (model_table.name, model_column.name))


def _column_names(table):
    """Geef de kolomnamen van een tabel.

    Parameters
    ----------
    table : sqlalchemy.Table
        Tabel uit het model of uit de database.

    Returns
    -------
    set of str
        De namen van de kolommen.
    """
    # Autoloaded columns return unicode column names - make sure we treat all
    # are equal
    return set((i.name for i in table.c))
