"""Hulpfuncties om waarden af te ronden en om te zetten, ook de lege waarden (``NULL``) van Qt."""

from qgis.core import NULL


def try_round(value_or_function, decimals=0, default_value=None):
    """Rond een waarde af en geef een standaardwaarde als dat niet lukt.

    Parameters
    ----------
    value_or_function : object or callable
        De waarde, of een functie zonder argumenten die de waarde levert. Een tekst wordt eerst
        naar een kommagetal omgezet.
    decimals : int, optional
        Aantal decimalen.
    default_value : object, optional
        Waarde als de invoer ``None`` is, de functie een ``ValueError`` of ``TypeError`` geeft of
        het afronden niet lukt.

    Returns
    -------
    object
        De afgeronde waarde of ``default_value``.
    """
    if callable(value_or_function):
        try:
            value = value_or_function()
        except (ValueError, TypeError):
            return default_value
    else:
        value = value_or_function
    if value is None:
        return default_value
    try:
        return round(value, decimals)
    except TypeError:
        # if string
        try:
            return round(float(value), decimals)
        except (ValueError, TypeError):
            return default_value

    except ValueError:
        return default_value


def python_value(value, default_value=None, func=None):
    """Zet een lege QVariant om naar een Python-waarde.

    Parameters
    ----------
    value : object
        QVariant of Python-waarde.
    default_value : object, optional
        Waarde als ``value`` een lege QVariant is, of als ``value`` ``None`` is en er een
        standaardwaarde is opgegeven.
    func : callable, optional
        Functie waarmee de waarde wordt omgezet.

    Returns
    -------
    object
        De Python-waarde, omgezet met ``func`` als die is opgegeven.
    """
    # check on QVariantNull... type
    if hasattr(value, "isNull") and value.isNull():
        return default_value
    else:
        if default_value is not None and value is None:
            return default_value
        else:
            if func is not None:
                return func(value)
            else:
                return value


def make_type(value, typ, default_value=None, round_digits=None, factor=1):
    """Zet een waarde om naar een type, met een standaardwaarde voor ``None`` en Qt ``NULL``.

    Getallen (``float`` en ``int``) worden vermenigvuldigd met ``factor`` en afgerond.

    Parameters
    ----------
    value : object
        Waarde die wordt omgezet.
    typ : type
        Het type, bijvoorbeeld ``int``, ``str`` of ``float``.
    default_value : object, optional
        Waarde als ``value`` ``None`` of ``NULL`` is, of als omzetten niet lukt.
    round_digits : int, optional
        Aantal decimalen waarop wordt afgerond.
    factor : float or int, optional
        Vermenigvuldigingsfactor.

    Returns
    -------
    object
        De omgezette waarde of ``default_value``.

    Notes
    -----
    De voorwaarde ``if round is not None`` test de ingebouwde functie ``round`` en niet
    ``round_digits``; ze is altijd waar. Getallen worden dus altijd afgerond, en zonder
    ``round_digits`` op een geheel getal.
    """
    if value is None or value == NULL:
        return default_value
    try:
        output = typ(value)
        if typ in (
            float,
            int,
        ):
            if round is not None:
                return round(factor * output, round_digits)
            else:
                return factor * output
        else:
            return output

    except (TypeError, ValueError):
        return default_value


def transform_none(value):
    """Zet de waarde ``NULL`` van Qt om naar ``None``.

    Parameters
    ----------
    value : object
        Invoerwaarde.

    Returns
    -------
    object
        ``None`` als de waarde ``NULL`` is, anders de waarde zelf.
    """
    if value == NULL:
        return None
    else:
        return value
