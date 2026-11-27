from flask import current_app

from .base import PaymentIntent, PaymentNotConfigured, PaymentProvider, PaymentResult


class WebpayProvider(PaymentProvider):
    name = "webpay"
    label = "Webpay (Transbank)"
    description = "Tarjetas de crédito, débito y prepago"

    def is_configured(self) -> bool:
        cfg = current_app.config
        return bool(cfg.get("WEBPAY_COMMERCE_CODE") and cfg.get("WEBPAY_API_KEY"))

    def create_payment(self, payment, return_url, notify_url) -> PaymentIntent:
        if not self.is_configured():
            raise PaymentNotConfigured("Webpay no está configurado (WEBPAY_COMMERCE_CODE / WEBPAY_API_KEY).")
        # TODO integración real (`transbank-sdk`, Webpay Plus):
        #   tx = Transaction(WebpayOptions(commerce_code, api_key, IntegrationType.LIVE))
        #   resp = tx.create(buy_order=payment.public_token[:26], session_id=str(payment.stay_id),
        #                    amount=payment.amount, return_url=return_url)
        #   Webpay exige POST con token_ws -> usar template con form auto-submit:
        #   return PaymentIntent(template="public/redirect_post.html",
        #                        context={"url": resp["url"], "fields": {"token_ws": resp["token"]}},
        #                        external_id=resp["token"])
        raise PaymentNotConfigured("Integración real de Webpay pendiente.")

    def handle_return(self, request) -> PaymentResult | None:
        # TODO: token_ws = request.values["token_ws"]; resp = tx.commit(token_ws)
        # approved = resp["response_code"] == 0 and resp["status"] == "AUTHORIZED"
        # return PaymentResult(payment_token=<buscar por external_id>, external_id=token_ws, approved=approved)
        return None
