import hashlib

from ...utils.plate import validate_plate
from .base import VehicleInfo, VehicleLookupProvider

_AUTOS = ["Toyota Yaris", "Chevrolet Sail", "Suzuki Swift", "Hyundai Accent", "Kia Morning",
          "Nissan Versa", "Peugeot 208", "Mazda 3"]
_MOTOS = ["Honda CB 190R", "Yamaha FZ 2.0", "Suzuki GN 125", "Bajaj Pulsar NS 200"]

# Ficticio, sólo para la simulación: RUT de un "propietario" distinto del conductor.
_OTHER_OWNER = "111111111"


class SimulatedVehicleLookup(VehicleLookupProvider):
    """Registro de demostración con datos inventados pero deterministas.

    Reglas para probar cada caso en la demo:
      * patente que empieza con ZZ  -> no existe en el registro (se rechaza el ingreso)
      * patente que termina en 99   -> vehículo con encargo por robo (alerta al operador)
      * patente que empieza con P   -> el propietario no es el conductor (auto prestado)
      * cualquier otra              -> vehículo encontrado, propietario = conductor
    """

    name = "simulado"

    def lookup(self, plate, driver_rut=None) -> VehicleInfo:
        if plate.startswith("ZZ"):
            return VehicleInfo(found=False)
        _, vtype, _ = validate_plate(plate)
        seed = int(hashlib.sha256(plate.encode()).hexdigest(), 16)
        models = _MOTOS if vtype == "moto" else _AUTOS
        # "(simulado)" para que nadie confunda el dato inventado con uno del registro real.
        description = f"{models[seed % len(models)]} {2010 + seed % 15} (simulado)"
        owner = _OTHER_OWNER if plate.startswith("P") else driver_rut
        alert = "ENCARGO" if plate.endswith("99") else None
        return VehicleInfo(found=True, vehicle_type=vtype, description=description,
                           owner_rut=owner, alert=alert)
