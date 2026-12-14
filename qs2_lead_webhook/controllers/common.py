"""Controlli comuni agli endpoint pubblici del webhook."""

import hmac
import logging

from odoo.http import request

_logger = logging.getLogger(__name__)

# Nome del parametro POST con cui il chiamante (Make, form, chatbot) invia il token.
TOKEN_PARAM = "token"
# Parametro di sistema con il token atteso. Vuoto = controllo spento.
TOKEN_CONFIG_KEY = "qs2_lead_webhook.token"


def check_token(post):
    """Verifica il token condiviso inviato nel parametro POST `token`.

    Ritorna None se la richiesta può proseguire, altrimenti la risposta 403
    da restituire al chiamante. Se il parametro di sistema
    `qs2_lead_webhook.token` è vuoto il controllo è spento e gli endpoint
    restano aperti come nelle versioni precedenti.
    """
    expected = request.env["ir.config_parameter"].sudo().get_str(TOKEN_CONFIG_KEY).strip()
    if not expected:
        return None
    received = (post.get(TOKEN_PARAM) or "").strip()
    if received and hmac.compare_digest(received.encode(), expected.encode()):
        return None
    _logger.warning(
        "qs2_lead_webhook: token mancante o errato su %s da %s",
        request.httprequest.path, request.httprequest.remote_addr,
    )
    return request.make_response("Error - invalid token", status=403)


def form_items(post, exclude=()):
    """Coppie (chiave, valore) del POST da riportare nelle descrizioni.

    Salta i valori vuoti, il token (non deve finire in chiaro sui record) e
    le chiavi in `exclude`.
    """
    skip = {TOKEN_PARAM, *exclude}
    return [(key, value) for key, value in post.items() if value and key not in skip]
