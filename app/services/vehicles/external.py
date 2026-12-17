from flask import current_app

from .base import VehicleInfo, VehicleLookupNotConfigured, VehicleLookupProvider


class ExternalVehicleLookup(VehicleLookupProvider):
    name = "externo"

    def lookup(self, plate, driver_rut=None) -> VehicleInfo:
        url = current_app.config.get("VEHICLE_API_URL")
        key = current_app.config.get("VEHICLE_API_KEY")
        if not (url and key):
            raise VehicleLookupNotConfigured("Faltan VEHICLE_API_URL o VEHICLE_API_KEY.")
        # TODO integración real (según la API del proveedor elegido), por ejemplo:
        #   resp = requests.get(f"{url}/vehiculos/{plate}", timeout=5,
        #                       headers={"Authorization": f"Bearer {key}"})
        #   if resp.status_code == 404: return VehicleInfo(found=False)
        #   d = resp.json()
        #   return VehicleInfo(found=True, vehicle_type=d["tipo"],
        #                      description=f'{d["marca"]} {d["modelo"]} {d["anio"]}',
        #                      owner_rut=d.get("rut_propietario"),
        #                      alert="ENCARGO" if d.get("encargo_robo") else None)
        raise VehicleLookupNotConfigured("Integración real del registro de vehículos pendiente.")
