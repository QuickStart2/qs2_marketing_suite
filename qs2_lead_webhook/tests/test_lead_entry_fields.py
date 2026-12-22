"""I campi che si riempiono da soli quando un lead arriva.

Quello che si protegge qui e' il comportamento chiesto in call: il nome di
battesimo per i messaggi automatici, i dati della richiesta leggibili senza
aprire la descrizione, e il titolo dell'opportunita' che NON deve finire nel
nome del contatto.
"""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLeadEntryFields(TransactionCase):

    def test_il_nome_di_battesimo_si_ricava_da_nome_e_cognome(self):
        Lead = self.env["crm.lead"]
        for intero, atteso in (
            ("Daniel Santello", "Daniel"),
            ("Maria Grazia Rossi", "Maria"),
            ("Mario", "Mario"),
            ("  anna   bianchi  ", "anna"),
        ):
            self.assertEqual(Lead._qs2_split_first_name(intero), atteso, intero)

    def test_il_cognome_con_la_particella_non_viene_scambiato_per_il_nome(self):
        Lead = self.env["crm.lead"]
        self.assertEqual(Lead._qs2_split_first_name("De Luca Marco"), "Marco")
        self.assertEqual(Lead._qs2_split_first_name("Van Der Berg Jan"), "Jan")

    def test_la_forma_cognome_virgola_nome_viene_letta_al_contrario(self):
        self.assertEqual(self.env["crm.lead"]._qs2_split_first_name("Rossi, Mario"), "Mario")

    def test_la_data_compatta_del_form_diventa_una_data_vera(self):
        Lead = self.env["crm.lead"]
        for grezza in ("17122026", "17/12/2026", "17-12-2026", "2026-12-17"):
            self.assertEqual(str(Lead._qs2_parse_date(grezza)), "2026-12-17", grezza)

    def test_una_data_illeggibile_non_rompe_la_creazione(self):
        Lead = self.env["crm.lead"]
        self.assertFalse(Lead._qs2_parse_date("non una data"))
        lead = Lead.create({"name": "Anna Bianchi", "qs2_entry_date_raw": "boh"})
        # senza data dal form vale il giorno di creazione
        self.assertTrue(lead.qs2_entry_date)

    def test_il_titolo_dell_opportunita_non_finisce_nel_contatto(self):
        """Il caso che si vede davvero: «Tizio - percorso di coaching»."""
        lead = self.env["crm.lead"].create(
            {"name": "Fantinelli Serramenti - percorso di coaching", "type": "opportunity"}
        )
        self.assertFalse(lead.contact_name)
        self.assertFalse(lead.qs2_first_name)
        # la data di arrivo si mette comunque
        self.assertTrue(lead.qs2_entry_date)

    def test_un_nome_di_persona_nel_titolo_riempie_il_contatto(self):
        lead = self.env["crm.lead"].create({"name": "Daniel Santello", "type": "opportunity"})
        self.assertEqual(lead.contact_name, "Daniel Santello")
        self.assertEqual(lead.qs2_first_name, "Daniel")

    def test_i_dati_della_richiesta_stanno_in_campi_loro(self):
        lead = self.env["crm.lead"].create({
            "name": "Marco De Santis", "type": "opportunity",
            "email_from": "marco@example.com", "phone": "3331234567", "city": "Torino",
            "qs2_goal": "Vorrei far crescere il mio team",
            "qs2_revenue_band": "500.000 - 1.000.000",
            "qs2_entry_date_raw": "17122026",
        })
        self.assertEqual(lead.contact_name, "Marco De Santis")
        self.assertEqual(lead.qs2_first_name, "Marco")
        self.assertEqual(str(lead.qs2_entry_date), "2026-12-17")
        self.assertEqual(lead.qs2_goal, "Vorrei far crescere il mio team")
        self.assertEqual(lead.qs2_revenue_band, "500.000 - 1.000.000")

    def test_quello_che_viene_scritto_esplicitamente_non_si_tocca(self):
        lead = self.env["crm.lead"].create({
            "name": "Giulia Verdi", "contact_name": "Dott.ssa Giulia Verdi",
            "qs2_first_name": "Giulia", "type": "opportunity",
        })
        self.assertEqual(lead.contact_name, "Dott.ssa Giulia Verdi")
        self.assertEqual(lead.qs2_first_name, "Giulia")

    def test_le_viste_del_lead_si_aprono(self):
        for tipo in ("form", "list", "search"):
            self.env["crm.lead"].get_view(view_type=tipo)


@tagged("post_install", "-at_install")
class TestNomeConLaVirgola(TransactionCase):
    """La virgola nel titolo del lead: «Cognome, Nome» e «Azienda, Persona».

    Il 22/12, mandando «Rossi, Anna» al webhook di produzione, contatto e nome
    restavano vuoti. `_qs2_split_first_name` sapeva leggere «Cognome, Nome» —
    e c'era pure un collaudo che lo dimostrava — ma non ci arrivava mai:
    `_qs2_looks_like_person` scartava qualunque stringa con una virgola, perche'
    «Rossi,» non e' alfabetico. Un collaudo giusto sulla giuntura sbagliata.
    """

    def _crea(self, **vals):
        return self.env["crm.lead"].create(vals)

    def test_cognome_virgola_nome(self):
        lead = self._crea(name="Rossi, Anna")
        self.assertEqual(lead.contact_name, "Rossi, Anna")
        self.assertEqual(lead.qs2_first_name, "Anna")

    def test_azienda_virgola_persona(self):
        """Quando la testa e' l'azienda che il form ha gia' mandato."""
        lead = self._crea(name="Mood srls, Paolo", partner_name="Mood srls")
        self.assertEqual(lead.contact_name, "Paolo")
        self.assertEqual(lead.qs2_first_name, "Paolo")

    def test_azienda_diversa_resta_tutto_il_nome(self):
        """Se la testa non e' l'azienda, il titolo e' la persona."""
        lead = self._crea(name="Rossi, Anna", partner_name="Verifica Prod Srl")
        self.assertEqual(lead.contact_name, "Rossi, Anna")
        self.assertEqual(lead.qs2_first_name, "Anna")

    def test_azienda_scritta_in_modo_diverso(self):
        """Il confronto non si fa fermare da punti e maiuscole."""
        lead = self._crea(name="Mood S.R.L.S., Paolo", partner_name="Mood srls")
        self.assertEqual(lead.contact_name, "Paolo")
        self.assertEqual(lead.qs2_first_name, "Paolo")

    def test_titolo_di_opportunita_con_virgola_non_diventa_contatto(self):
        """«Fantinelli, percorso di coaching» non e' il nome di nessuno."""
        lead = self._crea(name="Fantinelli, percorso di coaching")
        self.assertFalse(lead.contact_name)
        self.assertFalse(lead.qs2_first_name)

    def test_due_virgole_non_sono_un_nome(self):
        lead = self._crea(name="Studio X, consulenza, 2026")
        self.assertFalse(lead.contact_name)

    def test_nome_gia_scritto_non_si_tocca(self):
        lead = self._crea(name="Mood srls, Paolo", partner_name="Mood srls",
                          contact_name="Paolo Verdi")
        self.assertEqual(lead.contact_name, "Paolo Verdi")
        self.assertEqual(lead.qs2_first_name, "Paolo")
