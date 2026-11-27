from flask import current_app

from .base import PaymentIntent, PaymentNotConfigured, PaymentProvider, PaymentResult


class FlowProvider(PaymentProvider):
    name = "flow"
    label = "Flow"
    description = "Webpay, Servipag, Multicaja vía Flow"

    def is_configured(self) -> bool:
        cfg = current_app.config
        return bool(cfg.get("FLOW_API_KEY") and cfg.get("FLOW_SECRET_KEY"))

    def create_payment(self, payment, return_url, notify_url) -> PaymentIntent:
        if not self.is_configured():
            raise PaymentNotConfigured("Flow no está configurado (FLOW_API_KEY / FLOW_SECRET_KEY).")
        # TODO integración real (API REST https://www.flow.cl/api):
        #   params = {apiKey, commerceOrder: payment.public_token, subject, currency: "CLP",
        #             amount: payment.amount, email, urlConfirmation: notify_url, urlReturn: return_url}
        #   firmar con HMAC-SHA256(secretKey, concatenación ordenada key+value) -> param "s"
        #   POST /payment/create -> {url, token} ; redirect_url = f"{url}?token={token}"
        raise PaymentNotConfigured("Integración real de Flow pendiente.")

    def handle_webhook(self, request) -> PaymentResult | None:
        # TODO: Flow envía `token`; consultar GET /payment/getStatus (firmado) y mapear
        # status == 2 -> aprobado; commerceOrder -> payment_token.
        return None
