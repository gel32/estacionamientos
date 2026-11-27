from flask import current_app

from .base import PaymentIntent, PaymentNotConfigured, PaymentProvider, PaymentResult


class MercadoPagoProvider(PaymentProvider):
    name = "mercadopago"
    label = "MercadoPago"
    description = "Tarjetas, saldo MercadoPago"

    def is_configured(self) -> bool:
        return bool(current_app.config.get("MERCADOPAGO_ACCESS_TOKEN"))

    def create_payment(self, payment, return_url, notify_url) -> PaymentIntent:
        if not self.is_configured():
            raise PaymentNotConfigured("MercadoPago no está configurado (MERCADOPAGO_ACCESS_TOKEN).")
        # TODO integración real (SDK `mercadopago`):
        #   sdk = mercadopago.SDK(token)
        #   pref = sdk.preference().create({
        #       "items": [{"title": f"Estacionamiento {payment.stay.plate}",
        #                  "quantity": 1, "currency_id": "CLP", "unit_price": payment.amount}],
        #       "external_reference": payment.public_token,
        #       "back_urls": {"success": return_url, "failure": return_url, "pending": return_url},
        #       "notification_url": notify_url, "auto_return": "approved"})
        #   return PaymentIntent(redirect_url=pref["response"]["init_point"],
        #                        external_id=pref["response"]["id"])
        raise PaymentNotConfigured("Integración real de MercadoPago pendiente.")

    def handle_webhook(self, request) -> PaymentResult | None:
        # TODO: leer `data.id`, consultar sdk.payment().get(id), validar firma x-signature,
        # y devolver PaymentResult(payment_token=external_reference, approved=status=="approved").
        return None
