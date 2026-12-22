# -*- coding: utf-8 -*-
"""Riempie la data di arrivo sui lead gia' in archivio.

`qs2_entry_date` si compila alla creazione, quindi sui lead entrati prima del
modulo resta vuota: in produzione erano vuote tutte e diciotto, e la colonna
«Data di arrivo» appariva inutile proprio sulle righe che Cristina guarda.

Il dato c'e' gia': la data di creazione del lead. E' la stessa regola che il
controller applica quando il form non manda `data_ingresso`, quindi qui si
estende all'indietro, una volta sola.

Non si tocca una data gia' valorizzata: se e' arrivata dal form vale piu' del
giorno in cui il record e' nato.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute(
        """
        UPDATE crm_lead
           SET qs2_entry_date = create_date::date
         WHERE qs2_entry_date IS NULL
           AND create_date IS NOT NULL
        """
    )
    if cr.rowcount:
        _logger.info(
            "qs2_lead_webhook: data di arrivo riempita su %s lead, "
            "presa dalla data di creazione",
            cr.rowcount,
        )
