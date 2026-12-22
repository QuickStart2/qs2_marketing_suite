# -*- coding: utf-8 -*-
"""I campi dell'ingresso devono VEDERSI, non solo esserci.

Il 21/12 i quattro campi erano stati aggiunti alla scheda e il controllo era
stato «il nome del campo compare nell'arch»: passava, e sullo schermo tre campi
su quattro non si vedevano. `qs2_first_name` era finito nel gruppo «Contact
Information» e obiettivo e fatturato nella pagina «Notes», perche' l'aggancio
era `description`.

Qui si verifica quello che conta: che esista almeno una occorrenza del campo
fuori dalle schede secondarie e fuori da un contenitore invisibile. I gruppi
`groups="base.group_no_one"` di Odoo arrivano proprio cosi', con
`invisible="1"`, a chi non ha le funzioni tecniche.
"""

from lxml import etree

from odoo.tests.common import TransactionCase, tagged

#: Campi che devono stare fra i dati principali della scheda.
CAMPI_IN_EVIDENZA = [
    "partner_name",
    "contact_name",
    "qs2_first_name",
    "function",
    "city",
    "qs2_entry_date",
]

#: Campi che basta siano nel corpo della scheda, anche piu' in basso, purche'
#: non dentro una pagina del blocco a schede.
CAMPI_NEL_CORPO = ["qs2_goal", "qs2_revenue_band"]


@tagged("post_install", "-at_install")
class TestCampiVisibili(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        arch = cls.env["crm.lead"].get_view(view_type="form")["arch"]
        cls.albero = etree.fromstring(arch)

    def _occorrenze_visibili(self, nome):
        """Nodi del campo che non stanno in un contenitore nascosto."""
        visibili = []
        for nodo in self.albero.xpath("//field[@name='%s']" % nome):
            nascosto = False
            for antenato in nodo.iterancestors():
                if antenato.get("invisible") == "1":
                    nascosto = True
                    break
                if antenato.get("column_invisible") == "1":
                    nascosto = True
                    break
            if not nascosto:
                visibili.append(nodo)
        return visibili

    @staticmethod
    def _dentro_una_scheda(nodo):
        return any(a.tag == "page" for a in nodo.iterancestors())

    def test_campi_in_evidenza_fuori_dalle_schede(self):
        """Azienda, contatto, nome, ruolo, citta' e data stanno in cima."""
        for nome in CAMPI_IN_EVIDENZA:
            visibili = self._occorrenze_visibili(nome)
            self.assertTrue(
                visibili,
                "«%s» non ha nessuna occorrenza visibile nella scheda: sta solo "
                "dentro un contenitore nascosto." % nome,
            )
            fuori = [n for n in visibili if not self._dentro_una_scheda(n)]
            self.assertTrue(
                fuori,
                "«%s» si vede solo dentro una scheda secondaria, non fra i dati "
                "principali." % nome,
            )

    def test_obiettivo_e_fatturato_nel_corpo(self):
        """Cosa vorrebbe ottenere e fatturato non stanno in «Note»."""
        for nome in CAMPI_NEL_CORPO:
            visibili = self._occorrenze_visibili(nome)
            self.assertTrue(
                visibili, "«%s» non si vede nella scheda." % nome
            )
            fuori = [n for n in visibili if not self._dentro_una_scheda(n)]
            self.assertTrue(
                fuori,
                "«%s» e' finito in una pagina del blocco a schede: era il "
                "difetto del 21/12, l'aggancio a `description`." % nome,
            )

    def test_data_di_arrivo_ha_un_etichetta(self):
        """La data non deve stare nella riga dell'email, senza didascalia.

        Dentro un `<div class="o_row">` il campo si attacca all'indirizzo di
        posta e nessuno capisce che cosa sia quel numero.
        """
        visibili = self._occorrenze_visibili("qs2_entry_date")
        self.assertTrue(visibili)
        for nodo in visibili:
            classi_antenati = " ".join(
                a.get("class") or "" for a in nodo.iterancestors()
            )
            self.assertNotIn(
                "o_row",
                classi_antenati,
                "la data di arrivo e' dentro una riga condivisa: fuori di li' "
                "prende la sua etichetta da sola.",
            )

    def test_elenco_mostra_data_e_citta(self):
        """In elenco la data di arrivo c'e' e la citta' e' accesa.

        La colonna «Citta'» Odoo ce l'ha gia', ma con `optional="hide"`: resta
        fra le facoltative e non si vede finche' non la si accende a mano. Non
        basta quindi che il campo esista.
        """
        arch = self.env["crm.lead"].get_view(view_type="list")["arch"]
        albero = etree.fromstring(arch)
        for nome in ("qs2_entry_date", "city"):
            nodi = albero.xpath("//field[@name='%s']" % nome)
            self.assertTrue(
                nodi, "«%s» manca dall'elenco delle opportunita'." % nome
            )
            self.assertEqual(
                len(nodi), 1, "«%s» compare due volte in elenco." % nome
            )
            self.assertNotEqual(
                nodi[0].get("optional"),
                "hide",
                "«%s» c'e' ma resta fra le colonne facoltative spente." % nome,
            )
