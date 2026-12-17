from .base import (  # noqa: F401
    VehicleInfo,
    VehicleLookupNotConfigured,
    VehicleLookupProvider,
    get_provider,
    register,
)
from .external import ExternalVehicleLookup
from .simulated import SimulatedVehicleLookup

register(SimulatedVehicleLookup())
register(ExternalVehicleLookup())
