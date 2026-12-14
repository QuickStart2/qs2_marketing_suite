"""Token condiviso degli endpoint pubblici e campi azienda/ruolo/descrizione del lead."""
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

TOKEN = "s3cret-token"


@tagged("post_install", "-at_install")
class TestWebhookToken(HttpCase):

    def _set_token(self, value):
        self.env["ir.config_parameter"].sudo().set_str("qs2_lead_webhook.token", value)

    def _created_id(self, res):
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.text.startswith("OK "), res.text)
        return int(res.text.split()[1])

    def test_token_off_by_default(self):
        res = self.url_open("/crm_lead_form/", data={"name": "Senza token"})
        self._created_id(res)

    @mute_logger("odoo.addons.qs2_lead_webhook.controllers.common")
    def test_token_required_on_all_endpoints(self):
        self._set_token(TOKEN)
        payloads = {
            "/crm_lead_form/": {"name": "Mario Prova"},
            "/crm_update_chatbot/": {"userName": "Mario Prova", "userNumber": "333"},
            "/assist_excel_form/": {"nome_cliente": "Cliente", "titolo_intervento": "Prova"},
            "/crm_hr_form/": {"nome_e_cognome": "Candidato Prova"},
        }
        leads_before = self.env["crm.lead"].search_count([])
        for url, data in payloads.items():
            for token in (None, "", "sbagliato"):
                with self.subTest(url=url, token=token):
                    sent = dict(data, token=token) if token is not None else data
                    res = self.url_open(url, data=sent)
                    self.assertEqual(res.status_code, 403, res.text)
        self.assertEqual(self.env["crm.lead"].search_count([]), leads_before)

    def test_token_accepted_and_not_stored(self):
        self._set_token(TOKEN)
        lead = self.env["crm.lead"].browse(self._created_id(self.url_open(
            "/crm_lead_form/", data={"name": "Con token", "token": TOKEN})))
        self.assertNotIn(TOKEN, str(lead.description))

        task = self.env["project.task"].browse(self._created_id(self.url_open(
            "/assist_excel_form/", data={
                "nome_cliente": "Cliente", "titolo_intervento": "Prova", "token": TOKEN})))
        self.assertNotIn(TOKEN, str(task.description))

        applicant = self.env["hr.applicant"].browse(self._created_id(self.url_open(
            "/crm_hr_form/", data={"nome_e_cognome": "Candidato", "token": TOKEN})))
        self.assertNotIn(TOKEN, str(applicant.applicant_notes))

    def test_company_role_and_description(self):
        lead = self.env["crm.lead"].browse(self._created_id(self.url_open(
            "/crm_lead_form/", data={
                "nome_e_cognome": "Mario Rossi",
                "nome_azienda": "Acme Srl",
                "ruolo": "Direttore commerciale",
                "fatturato": "1-5 milioni",
                "cosa_vorresti_ottenere": "Più clienti <b>qualificati</b>",
                "info_lead": "Chiamare la mattina",
            })))
        self.assertEqual(lead.partner_name, "Acme Srl")
        self.assertEqual(lead.function, "Direttore commerciale")
        description = str(lead.description)
        self.assertIn("<b>Fatturato:</b> 1-5 milioni", description)
        self.assertIn(
            "<b>Cosa vorresti ottenere:</b> Più clienti &lt;b&gt;qualificati&lt;/b&gt;", description)
        self.assertIn("info_lead: Chiamare la mattina", description)
        # fatturato e obiettivo compaiono una volta sola, con l'etichetta
        self.assertNotIn("fatturato: ", description)
        self.assertNotIn("cosa_vorresti_ottenere: ", description)
        # nel dump restano anche i campi mappati, come prima
        self.assertIn("nome_azienda: Acme Srl", description)

    def test_english_aliases(self):
        lead = self.env["crm.lead"].browse(self._created_id(self.url_open(
            "/crm_lead_form/", data={
                "name": "John Smith", "partner_name": "Acme Ltd", "function": "CEO"})))
        self.assertEqual(lead.partner_name, "Acme Ltd")
        self.assertEqual(lead.function, "CEO")
