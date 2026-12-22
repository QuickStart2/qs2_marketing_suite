# QS2 Marketing Suite per Odoo 20

> Branch `20.0`: porting a Odoo 20 dei moduli che servono al **webhook di acquisizione lead**. La suite completa (tracking web, WhatsApp, insights, report, portale) resta sul branch `19.0`, il suo README descrive tutti i moduli.

| Modulo | Versione | Stato su Odoo 20 |
|--------|----------|------------------|
| `qs2_marketing_suite_base` | 20.0.1.0.0 | Portato: è una dipendenza del webhook |
| `qs2_lead_webhook` | 20.0.1.0.0 | Portato |

Gli altri moduli del branch `19.0` non sono in questo branch: Odoo 20 li scarterebbe comunque come non installabili, perché la loro versione inizia per `19.0`.

## Cosa è cambiato rispetto a 19.0

Collaudo fatto su Odoo 20 Community: installazione su DB nuovo, aggiornamento `-u`, i 3 test del modulo più un giro di prova su routing, piano media, rating, blocklist, chatbot e vincoli di unicità.

- **Permessi**: Odoo 20 ha eliminato `ir.model.access`. Permessi e regole di record stanno ora in `ir.access`, dichiarati in `security/ir.access.csv` con il nome tecnico del modello, le operazioni in lettere (`crud`, `cru`, `r`) e un dominio opzionale. I permessi sono gli stessi di 19.0.
- **Parametri di sistema**: `ir.config_parameter.get_param()` non esiste più. Il webhook usa `get_int()` per `qs2_lead_webhook.default_user_id` e `CHATBOT_TAG`, e `get_str()` per `qs2_lead_webhook.email_blocklist`. I valori salvati restano validi.
- **Vincoli SQL**: da `_sql_constraints` a `models.Constraint` (vedi le note del modulo base).

---

### `qs2_marketing_suite_base` — Marketing Suite Base
**Application · v20.0.1.0.0 · dipende da:** `base`, `utm`, `crm`, `sales_team`

La radice della suite. Introduce le anagrafiche **Brand** e **Agenzie**, il **Piano Media** e le **Inserzioni**, e arricchisce il lead CRM con i campi marketing.

Il **Piano Media** (`qs2.media.plan`) è la riga di consuntivo per la combinazione campagna UTM + origine + mezzo + brand + mese/anno (combinazione unica per company). Inserisci a mano impressions, click e costo; il modulo incrocia il dato con i lead CRM collegati e calcola:

| Metrica | Formula |
|---------|---------|
| CTR % | `clicks / impressions × 100` |
| CPM | `cost / impressions × 1000` |
| CPC | `cost / clicks` |
| CPL | `cost / lead` |
| Conv. Rate % | `conversioni / lead × 100` |
| CPA | `cost / conversioni` |
| ROAS | `ricavo / cost` |

Tutte restituiscono **0** quando il denominatore è zero — mai un errore, mai un valore vuoto (attenzione: ROAS = 0 anche con ricavo > 0, se il costo è 0).

Sul lead aggiunge il tab **Marketing Insights** con la filiera completa (brand, agenzia, iniziativa, campagna, origine, mezzo, inserzione, piano media) e l'anteprima della creatività vista dal contatto. In più un **rating 0-5 stelle** calcolato da criteri configurabili: `(somma pesi criteri soddisfatti / somma pesi criteri attivi) × 5`. I criteri (`qs2.lead.rating.criterion`) si valutano in tre modi — campo valorizzato (`truthy`), campo uguale a un valore (`equals`), oppure il lead matcha un domain Odoo. All'install ne vengono creati 5 di default (email, telefono, azienda, inserzione tracciata, ricavo atteso > 1.000 €).

**Da sapere:**
- Il lead si collega al Piano Media **solo tramite un'inserzione**: `qs2_media_plan_id` è un related di `qs2_ad_id.media_plan_id`, non impostabile direttamente.
- Il campo **Ricavo non è fatturato reale**: è la somma di `expected_revenue` dei lead in stage con `is_won = True`.
- Il rating si ricalcola sui campi del lead, **non** al variare dei criteri: se aggiungi o modifichi un criterio, i lead esistenti restano al vecchio punteggio finché non vengono ri-scritti.
- I criteri di tipo `domain` fanno una `search_count` per ogni lead × ogni criterio: pesanti su ricalcoli massivi.
- Da Odoo 20 i vincoli di unicità sono **attivi** (in 19 la sintassi `_sql_constraints` era ignorata con un avviso): nomi di Brand e Agenzie unici, una sola riga di Piano Media per combinazione. Su un DB migrato da 19 con doppioni Odoo non riesce a creare il vincolo e lo segnala nel log: vanno ripuliti prima.
- Il vincolo del Piano Media **non scatta se il Mezzo è vuoto**: in PostgreSQL due `NULL` non sono uguali, quindi due piani identici senza mezzo restano ammessi.

---

### `qs2_lead_webhook` — Lead Webhook
**v20.0.1.1.0 · dipende da:** `base`, `crm`, `sales_team`, `project`, `hr_recruitment`, `qs2_marketing_suite_base`

La porta d'ingresso dei lead. Espone 4 endpoint HTTP POST che permettono a sistemi esterni (Make/Integromat, chatbot, form di landing page) di creare record in Odoo. Mappa i parametri sui campi UTM standard **e** sui campi marketing QS2, poi un motore di regole (`qs2.lead.routing.rule`, configurabile da *CRM > Configurazione > Routing lead webhook*) assegna venditore e team senza hard-codare nulla nel controller.

| Endpoint | Auth | Cosa fa | Stato |
|----------|------|---------|-------|
| `POST /crm_lead_form/` | `public` + token | Crea un lead CRM da form esterno | Funzionante |
| `POST /crm_update_chatbot/` | `public` + token | Aggiorna un lead esistente identificato per telefono | Funzionante |
| `POST /assist_excel_form/` | `public` + token | Crea un `project.task` da Excel/form | Funzionante |
| `POST /crm_hr_form/` | `public` + token | Crea una candidatura HR (`hr.applicant`) | Funzionante |

**Token condiviso** (da 20.0.1.1.0). Si attiva valorizzando il parametro di sistema `qs2_lead_webhook.token` (*Impostazioni > Tecnico > Parametri di sistema*) con una stringa lunga e casuale. Da quel momento ogni chiamata, su tutti e 4 gli endpoint, deve inviare lo stesso valore nel parametro POST `token`, altrimenti riceve **403** `Error - invalid token` e non crea nulla. Il token non viene mai scritto nelle descrizioni o nelle note dei record. Con il parametro vuoto il controllo è spento e gli endpoint restano aperti come prima.

> [!WARNING]
> Gli endpoint restano `auth="public"` con `csrf=False` e creano in `sudo()`: il token è un segreto condiviso, non un'autenticazione forte. Mandalo solo in HTTPS, nel corpo della POST e non nell'URL, che finisce nei log. C'è anche un vettore di spam sulle anagrafiche: gli endpoint fanno get-or-create di `utm.source`, `utm.medium`, `utm.campaign` e `qs2.brand`, quindi chi ha il token può gonfiare le tabelle di configurazione. Se il token esce, cambialo nel parametro di sistema.

**Parametri di `/crm_lead_form/`** (form `application/x-www-form-urlencoded` o multipart):

| Parametro | Campo del lead |
|-----------|----------------|
| `nome_e_cognome` o `name` | Opportunità (obbligatorio) |
| `email` | Email |
| `cellulare` o `phone` | Telefono |
| `nome_azienda` o `partner_name` | Nome azienda |
| `ruolo` o `function` | Posizione lavorativa |
| `citta` o `city`, `street`, `provincia` o `state`, `cap` o `zip`, `paese` o `country` | Indirizzo |
| `lingua` o `lang` | Lingua |
| `utm_source`, `utm_medium`, `utm_campaign` | Origine, Mezzo, Campagna (creati se non esistono) |
| `iniziativa` o `utm_term`, `agenzia`, `brand`, `ad_ref` | Campi marketing QS2 |
| `fatturato`, `cosa_vorresti_ottenere` | In testa alla descrizione, con etichetta |
| `token` | Token condiviso, se attivo |
| qualunque altro | In descrizione come `chiave: valore` |

**Da sapere:**
- Se nessuna regola matcha e non è impostato il parametro `qs2_lead_webhook.default_user_id`, il lead resta **senza venditore**, quindi disponibile per l'assegnazione automatica del team. (Fino alla 19.0.1.0.0 ereditava il default di `crm.lead` e finiva assegnato al *Public user*, sparendo dall'assegnazione: corretto in 19.0.1.0.1.)
- Le regole di routing possono filtrare su **paese, provincia, CAP, lingua, origine UTM, brand e iniziativa**. Il paese va inviato come **codice ISO2** (`IT`, `FR`) o nome inglese; se assente ma la provincia è nota, viene dedotto da quella. La lingua è normalizzata contro quelle installate (`it` → `it_IT`).
- `description` del lead si apre con **Fatturato** e **Cosa vorresti ottenere** (se inviati), poi riporta un **dump della POST**: tutti gli altri parametri valorizzati, mappati e non, token escluso. Utile come audit, ma occhio a cosa ci finisce dentro.
- `/assist_excel_form/` crea `project.task` (richiede `project`, già in `depends`). Se è installata l'app FSM Enterprise, valorizza anche il *modello di foglio di lavoro*; su Community quel campo viene semplicemente ignorato. I dati extra del form finiscono nella descrizione del task.
- `/crm_hr_form/` crea `hr.applicant` (richiede `hr_recruitment`, già in `depends`). Il nome del candidato in Selezione del Personale è `nome_candidatura` (fallback su `nome_e_cognome`); origine su campi UTM standard; il resto del form nelle note della candidatura.

### Collegamento da Zapier o Make

Gli endpoint leggono i dati come **form**, non come JSON.

- **Zapier**: azione *Webhooks by Zapier* → *POST*. URL `https://<dominio-odoo>/crm_lead_form/`, **Payload Type `form`**, in *Data* una riga per parametro (`token`, `nome_e_cognome`, `email`, …) mappata sui campi del trigger. Con `json` Odoo non vede i parametri e risponde `Error`.
- **Make**: modulo *HTTP → Make a request*, metodo POST, *Body type* `application/x-www-form-urlencoded`.

Risposte: `OK <id>` se il record è creato, `OK BLOCKED` se l'email è nella blocklist, `Error` (HTTP 200) se manca il nome, **403** se il token manca o è sbagliato. Zapier e Make segnalano come errore solo il 403: per intercettare anche `Error` serve un filtro sul testo della risposta.

---

## Installazione

Basta installare `qs2_lead_webhook`, che porta con sé `qs2_marketing_suite_base`, `crm`, `project` e `hr_recruitment`. Non servono moduli OCA.

## Sicurezza

- **`qs2_lead_webhook`** — 4 endpoint `auth="public"`, `csrf=False`, che creano record in `sudo()`. Attiva il token condiviso (`qs2_lead_webhook.token`) prima di esporli: con il parametro vuoto sono aperti a chiunque conosca l'URL.

## Note di sviluppo

- **Versioni per-modulo.** Su Odoo.sh il bump di versione è ciò che triggera `-u`: incrementa la versione del modulo su ogni commit che lo tocca, o l'aggiornamento non parte.

## Licenza

Tutti i moduli sono **OPL-1** (Odoo Proprietary License v1.0), coerentemente con
il `LICENSE` del repo.
