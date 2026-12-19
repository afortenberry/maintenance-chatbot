# Maintenance request chatbot

A conversational AI bot that lets apartment residents report maintenance issues and check ticket status in plain English. Amazon Lex V2 understands the request and collects the details, a Python Lambda creates the ticket, and DynamoDB stores it. It's a small-scale version of the conversational AI implementations I lead for enterprise property management customers.

```
Resident: my sink is leaking
Bot:      What's your unit number?
Resident: 4B
Bot:      How urgent is it: emergency, urgent or routine?
Resident: routine
Bot:      Just to confirm: a routine plumbing issue in unit 4B. Should I submit it?
Resident: yes
Bot:      Thanks! Ticket #1001 is open for a plumbing issue in unit 4B. A technician will
          reach out within 3 business days.
```

## Architecture

```
Resident (Lex console / CLI / web or voice channel)
        │  "my sink is leaking"
        ▼
Amazon Lex V2 bot ── NLU: intent = ReportMaintenance, slot IssueType = plumbing ("sink" is a synonym)
        │  asks for missing slots (UnitNumber, Urgency), confirms
        ▼
Lambda fulfillment (Python 3.13) ── atomic ticket counter + PutItem ──▶ DynamoDB (tickets)
        │
        └──▶ CloudWatch Logs (structured, 7-day retention)
```

| Piece | Why |
|---|---|
| **Intents** | `ReportMaintenance`, `CheckTicketStatus`, `Greeting` and the built-in `FallbackIntent`. |
| **Custom slot types** | `IssueType` maps everyday words to categories (sink, toilet, leak → plumbing; fridge, oven → appliance). `Urgency` maps "flooding", "asap" or "no rush" to emergency, urgent or routine. |
| **Built-in slot types** | `AMAZON.AlphaNumeric` for unit numbers like 4B, `AMAZON.Number` for ticket IDs. |
| **Confirmation prompt** | The bot reads the details back before creating anything, which prevents bad tickets. |
| **Lambda fulfillment** | Business rules: response-time promises by urgency, a safety message for emergencies, and a ticket lookup. |
| **Atomic counter** | `UpdateItem ADD` gives sequential, human-friendly ticket numbers with no race conditions. |
| **IAM** | The Lambda can only Get, Put or Update one table. The Lex role only has Polly (for voice). The Lambda permission only allows this bot's alias. |
| **Terraform + CloudFormation** | Terraform deploys everything. The Lex bot definition lives in `infra/lex-bot.yaml` and is deployed via `aws_cloudformation_stack`, because CloudFormation's `AWS::Lex::Bot` can define the entire bot (intents, slots, prompts and the test alias Lambda hook) declaratively in one place. |

## Live web chat

The bot also powers a chat widget on [alvinfortenberry.com](https://alvinfortenberry.com):

```
Browser widget ──POST /chat──▶ API Gateway (HTTP API, CORS locked to my domain, 2 req/s throttle)
                                   ▼
                            chat-proxy Lambda ── input validation ──▶ Lex RecognizeText (prod alias)
```

- **Prod alias + bot version:** the site talks to an immutable, numbered bot version through a `prod` alias. The built-in test alias is only for console testing.
- **No credentials in the browser:** the page calls a public API, and only the proxy Lambda's role can call `lex:RecognizeText`, and only on the prod alias.
- **Abuse and cost guardrails:** API throttling (2 requests/s, burst 5), 200-character message limit, session ID validation, and demo tickets auto-expire after 7 days (DynamoDB TTL).

## Run it

```powershell
cd infra
terraform init
terraform apply      # about 2 minutes; Lex builds the bot automatically
```

Then either:
- **Console:** open the `console_url` output, click **maintenance-chatbot**, then **Intents**, then **Test**, and type "my sink is leaking".
- **CLI:** run the `cli_test_example` output, then keep the same `--session-id` and send the answers.

Tear down with `terraform destroy`.

Unit tests run offline:

```
pip install boto3
python -m unittest discover -s tests -v
```

## Cost

Lex text requests are $0.00075 each (free tier: 10,000 a month for the first year). Lambda and DynamoDB on-demand stay within the free tier. A demo costs well under $1.

## Design notes and trade-offs

- **Fair Housing and safety:** the emergency path always tells residents to call a phone line. A bot should never be the only channel for life-safety issues.
- **NLU confidence threshold 0.40:** below this, Lex uses the fallback intent instead of guessing.
- **Test alias only:** for production I'd publish a bot version and a `prod` alias, and put channel integrations (web, SMS, Amazon Connect voice) in front of it.
- **Not built yet:** authentication (verifying the resident actually lives in that unit), a ticket-status update API for technicians, and analytics on missed utterances.

## What I'd add next

- Amazon Connect for phone calls using the same bot
- Bedrock-powered free-text descriptions ("describe the problem"), plus summarizing for technicians
- An SNS/email alert to on-call maintenance for emergency tickets
