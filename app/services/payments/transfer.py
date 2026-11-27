from flask import current_app

from .base import PaymentIntent, PaymentProvider


class TransferProvider(PaymentProvider):
    name = "transfer"
    label = "Transferencia electrónica"
    description = "Transfiere desde tu banco"

    def is_configured(self) -> bool:
        return bool(current_app.config.get("TRANSFER_ACCOUNT"))

    def create_payment(self, payment, return_url, notify_url) -> PaymentIntent:
        cfg = current_app.config
        return PaymentIntent(
            template="public/transferencia.html",
            context={
                "bank": {
                    "Banco": cfg["TRANSFER_BANK"],
                    "Tipo de cuenta": cfg["TRANSFER_ACCOUNT_TYPE"],
                    "Número de cuenta": cfg["TRANSFER_ACCOUNT"],
                    "RUT": cfg["TRANSFER_RUT"],
                    "Nombre": cfg["TRANSFER_NAME"],
                    "Email": cfg["TRANSFER_EMAIL"],
                },
                # En modo real la transferencia queda PENDIENTE hasta que el operador
                # la confirme en el panel (o hasta integrar un servicio de conciliación).
                "reference": f"EST-{payment.stay.plate}-{payment.id}",
            },
        )
