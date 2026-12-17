"""Interfaz para consultar una patente en un registro externo de vehículos.

Un proveedor real consultaría datos del Registro de Vehículos Motorizados (marca, modelo,
año, propietario) y, si lo ofrece, si el vehículo tiene encargo por robo.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class VehicleLookupNotConfigured(Exception):
    pass


@dataclass
class VehicleInfo:
    found: bool
    vehicle_type: str | None = None    # "auto" | "moto"
    description: str | None = None     # p. ej. "Toyota Yaris 2019"
    owner_rut: str | None = None       # propietario según el registro, si el proveedor lo entrega
    alert: str | None = None           # p. ej. "ENCARGO" (encargo por robo)


class VehicleLookupProvider(ABC):
    name: str = ""

    @abstractmethod
    def lookup(self, plate: str, driver_rut: str | None = None) -> VehicleInfo:
        """Consulta la patente normalizada (BBCD12). `driver_rut` sólo lo usa el simulador."""


_REGISTRY: dict[str, VehicleLookupProvider] = {}


def register(provider: VehicleLookupProvider) -> VehicleLookupProvider:
    _REGISTRY[provider.name] = provider
    return provider


def get_provider(name: str) -> VehicleLookupProvider | None:
    return _REGISTRY.get(name)
