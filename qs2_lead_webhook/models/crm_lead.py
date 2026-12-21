import logging
import re
from datetime import date, datetime

import requests

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Formati con cui la data di arrivo puo' presentarsi nel form. I moduli
# esterni la mandano spesso compatta e senza separatori ("17122026"), che
# letta a occhio non si capisce: va riportata a una data vera.
QS2_DATE_FORMATS = (
    "%d%m%Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%Y-%m-%d", "%Y/%m/%d", "%d/%m/%y", "%d-%m-%y",
)

# Particelle che fanno parte del cognome e non vanno scambiate per il nome.
QS2_SURNAME_PARTICLES = (
    "de", "del", "della", "dello", "dei", "degli", "delle",
    "di", "da", "dal", "dalla", "lo", "la", "li",
    "van", "von", "der", "den", "ten", "ter", "mac", "mc",
)


class Lead(models.Model):
    _inherit = "crm.lead"

    # ------------------------------------------------------------------
    # Campi compilati all'ingresso del lead
    # ------------------------------------------------------------------
    qs2_first_name = fields.Char(
        string="Nome",
        index=True,
        help=(
            "Solo il nome di battesimo, ricavato da nome e cognome quando il "
            "lead entra. Serve ai messaggi automatici: «Buongiorno Daniel» "
            "invece di «Buongiorno Daniel Santello»."
        ),
    )
    qs2_goal = fields.Text(
        string="Cosa vorrebbe ottenere",
        help=(
            "Quello che la persona ha scritto nel form alla domanda sul suo "
            "obiettivo. Sta in un campo suo, e non solo in fondo alla "
            "descrizione, per poterlo leggere a colpo d'occhio."
        ),
    )
    qs2_revenue_band = fields.Char(
        string="Fatturato dichiarato",
        help="Il fatturato indicato nel form, come l'ha scritto la persona.",
    )
    qs2_entry_date = fields.Date(
        string="Data di arrivo",
        index=True,
        help=(
            "Giorno in cui il lead e' arrivato. Se il form porta una data la "
            "si usa, altrimenti e' il giorno in cui il lead e' stato creato."
        ),
    )

    # ------------------------------------------------------------------
    # Compilazione automatica
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Completa i campi di lettura rapida senza che nessuno li scriva.

        Vale per ogni lead, da qualunque strada arrivi: webhook, import di
        un foglio, inserimento a mano. Un valore gia' presente nei vals non
        viene mai sovrascritto: chi scrive esplicitamente ha ragione.
        """
        for vals in vals_list:
            self._qs2_fill_entry_fields(vals)
        return super().create(vals_list)

    @api.model
    def _qs2_fill_entry_fields(self, vals):
        """Riempie nome di battesimo, contatto e data di arrivo nei vals."""
        intero = (vals.get("contact_name") or "").strip()

        # Il contatto: il webhook metteva nome e cognome solo nel titolo
        # dell'opportunita', lasciando vuoto il campo del contatto. Senza,
        # i campi standard della persona restano vuoti in tutta Odoo.
        # Dal titolo si prende il nome solo se il titolo E' un nome di
        # persona: «Daniel Santello» si', «Fantinelli - percorso di
        # coaching» no, o il contatto si riempie di testo che non c'entra.
        if not intero and not vals.get("partner_id"):
            candidato = (vals.get("name") or "").strip()
            if self._qs2_looks_like_person(candidato):
                intero = candidato
                vals["contact_name"] = candidato

        if intero and not vals.get("qs2_first_name"):
            nome = self._qs2_split_first_name(intero)
            if nome:
                vals["qs2_first_name"] = nome

        if not vals.get("qs2_entry_date"):
            vals["qs2_entry_date"] = self._qs2_parse_date(
                vals.pop("qs2_entry_date_raw", None)
            ) or fields.Date.context_today(self)

        return vals

    @api.model
    def _qs2_looks_like_person(self, testo):
        """Vero se la stringa puo' essere il nome di una persona.

        Serve a non travasare nel contatto un titolo di opportunita'. Si
        escludono le stringhe con separatori da titolo, cifre, simboli o
        troppe parole.
        """
        testo = (testo or "").strip()
        if not testo or len(testo) > 60:
            return False
        if any(sep in testo for sep in (" - ", " – ", ":", "|", "/", "@")):
            return False
        if any(c.isdigit() for c in testo):
            return False
        parole = testo.split()
        if not 1 <= len(parole) <= 4:
            return False
        return all(p.replace("'", "").replace("-", "").isalpha() for p in parole)

    @api.model
    def _qs2_split_first_name(self, intero):
        """Il solo nome di battesimo da una stringa «nome cognome».

        I form mandano nome e cognome in una colonna sola. Si prende la
        prima parola, con due eccezioni: la forma «Cognome, Nome», e i
        cognomi che cominciano per particella («De Luca Marco»), dove la
        prima parola non e' il nome.
        """
        testo = re.sub(r"\s+", " ", (intero or "").strip())
        if not testo:
            return ""

        # «Rossi, Mario» -> Mario
        if "," in testo:
            coda = testo.split(",", 1)[1].strip()
            if coda:
                return coda.split(" ")[0]

        parti = testo.split(" ")
        if len(parti) == 1:
            return parti[0]

        # «De Luca Marco»: la particella apre il cognome, il nome viene dopo.
        if parti[0].lower() in QS2_SURNAME_PARTICLES:
            for i, p in enumerate(parti[1:], start=1):
                if p.lower() not in QS2_SURNAME_PARTICLES:
                    resto = parti[i + 1:]
                    return resto[0] if resto else p
        return parti[0]

    @api.model
    def _qs2_parse_date(self, grezza):
        """Una data vera da quello che manda il form, o False."""
        if not grezza:
            return False
        if isinstance(grezza, date):
            return grezza
        testo = str(grezza).strip()
        if not testo:
            return False
        # Le date compatte arrivano anche con separatori misti.
        for formato in QS2_DATE_FORMATS:
            try:
                return datetime.strptime(testo, formato).date()
            except ValueError:
                continue
        _logger.info("qs2_lead_webhook: data di arrivo non riconosciuta: %r", testo)
        return False

    # ------------------------------------------------------------------
    # Chiamate HTTP in uscita
    # ------------------------------------------------------------------
    @api.model
    def crm_post_data(self, url, headers, json_data):
        try:
            response = requests.post(url, headers=headers, json=json_data, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            _logger.error("crm_post_data failed: %s", e)
            return None
