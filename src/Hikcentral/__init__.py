"""
Paquete para integracion con HikCentral Professional OpenAPI.
"""

from .apiHik import HikCentralAPI, HikCentralError, get_version

__all__ = [
    "HikCentralAPI",
    "HikCentralError",
    "get_version",
]

__version__ = "1.0.0"
