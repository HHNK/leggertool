# coding=utf-8
"""Common functionality used by regression tests."""

import atexit
import logging
import os
import sys
import shutil
import tempfile


LOGGER = logging.getLogger("QGIS")
QGIS_APP = None  # Static variable used to hold hand to running QGIS app
CANVAS = None
PARENT = None
IFACE = None


def get_qgis_app():
    """Start one QGIS application to test against.
    :returns: Handle to QGIS app, canvas, iface and parent. If there are any
        errors the tuple members will be returned as None.
    :rtype: (QgsApplication, CANVAS, IFACE, PARENT)
    If QGIS is already running the handle to that app will be returned.
    """

    try:
        from qgis.PyQt import QtCore, QtWidgets
        from qgis.core import QgsApplication
        from qgis.gui import QgsMapCanvas
        from .qgis_interface import QgisInterface
    except ImportError:
        return None, None, None, None

    global QGIS_APP  # pylint: disable=W0603

    if QGIS_APP is None:
        gui_flag = True  # All test will run qgis in gui mode
        # noinspection PyPep8Naming
        # eigen profielmap: zonder laat QGIS bestanden (symbology-style.db) achter in de werkmap
        profile_folder = tempfile.mkdtemp(prefix="legger_qgis_profiel_")
        atexit.register(shutil.rmtree, profile_folder, ignore_errors=True)
        os.environ["QGIS_CUSTOM_CONFIG_PATH"] = profile_folder
        # eigen instellingen: de vensters bewaren keuzes in QSettings; zonder dit lezen en schrijven de
        # tests in de instellingen van de ontwikkelaar
        QtCore.QSettings.setDefaultFormat(QtCore.QSettings.IniFormat)
        QtCore.QSettings.setPath(QtCore.QSettings.IniFormat, QtCore.QSettings.UserScope, profile_folder)
        # zonder prefix vindt QGIS in een conda-omgeving de providers (spatialite, postgres, ...) niet
        prefix = os.environ.get("QGIS_PREFIX_PATH")
        if not prefix:
            for candidate in (sys.prefix, os.path.join(sys.prefix, "Library")):
                if os.path.isdir(os.path.join(candidate, "lib", "qgis")):
                    prefix = candidate
        if prefix:
            QgsApplication.setPrefixPath(prefix, True)
        QGIS_APP = QgsApplication([], gui_flag, profile_folder)
        QGIS_APP.initQgis()
        s = QGIS_APP.showSettings()
        LOGGER.debug(s)

    global PARENT  # pylint: disable=W0603
    if PARENT is None:
        # noinspection PyPep8Naming
        PARENT = QtWidgets.QWidget()

    global CANVAS  # pylint: disable=W0603
    if CANVAS is None:
        # noinspection PyPep8Naming
        CANVAS = QgsMapCanvas(PARENT)
        CANVAS.resize(QtCore.QSize(400, 400))

    global IFACE  # pylint: disable=W0603
    if IFACE is None:
        # QgisInterface is a stub implementation of the QGIS plugin interface
        # noinspection PyPep8Naming
        IFACE = QgisInterface(CANVAS)

    return QGIS_APP, CANVAS, IFACE, PARENT
