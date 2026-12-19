"""Kleuren berekenen uit een waarde en een kleurenschaal."""


def interpolated_color(value, color_map, alpha=255):
    """Bepaal de kleur bij een waarde door lineair te interpoleren in een kleurenschaal.

    Parameters
    ----------
    value : float or None
        Waarde waarvoor de kleur gezocht wordt.
    color_map : list of tuple
        Kleurenschaal als ``(waarde, (r, g, b))``, oplopend in waarde.
    alpha : int, optional
        Dekking (0 tot 255) die achter de kleur wordt gezet.

    Returns
    -------
    list
        ``[r, g, b, alpha]``. Zwart als de waarde None is. Onder de eerste waarde van de schaal de
        eerste kleur, boven de laatste waarde de laatste kleur. Tussenliggende kleuren kunnen
        kommagetallen zijn.
    """
    if value is None:
        return [0, 0, 0, alpha]
    for i, cm in enumerate(color_map):
        if value <= cm[0]:
            if i == 0:
                return list(cm[1]) + [alpha]
            else:
                prev = color_map[i - 1]
                fraction = (value - prev[0]) / (cm[0] - prev[0])
                return [p * (1 - fraction) + n * fraction for p, n in zip(prev[1], cm[1])] + [alpha]
    return list(color_map[-1][1]) + [alpha]
