# LeadLens

I built LeadLens for the SoftwareBrio AI Engineer Intern assignment. It takes a list of company domains and returns a two-sentence overview, target audience, public contact addresses, leadership details and a completeness score for each company.

[View the sample run](output.json) for Postman, Supabase and Vapi.

## Design choices

I used Playwright because some sites render their team and product pages in JavaScript. The crawler starts at the homepage and ranks links it finds there, giving priority to leadership, company and contact pages. I limited each domain to six page attempts to keep the run time manageable.

I split extraction between Python and the model. BeautifulSoup collects email addresses and LinkedIn links before removing navigation and footer text. I give extra space to passages around founder and executive titles, then cap each page at 2,400 characters. This keeps most of the HTML and repeated page furniture out of the prompt.

LangGraph runs a separate workflow for each domain. When the crawler finds text, LangChain asks Groq for a structured response using a Pydantic schema. I check leadership names against company or team page text and LinkedIn URLs against links found on the site. A missing profile stays null. These checks cannot independently confirm a person's title or ownership of a profile.

## Running locally

I tested the project on Windows using PowerShell. The setup requires Python 3.11 or newer and a Groq API key.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium --only-shell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `GROQ_API_KEY` in the local `.env` file. I used `openai/gpt-oss-20b` through Groq. The optional `GROQ_MODEL` setting selects another model that supports structured outputs. The extractor sends public page excerpts and profile links to Groq.

### Command line

```powershell
python cli.py postman.com supabase.com vapi.ai
```

Running `python cli.py` without arguments uses the same three domains. Each CLI run replaces `output.json` in the working directory. For other companies, pass one or more bare domains separated by spaces.

### FastAPI

```powershell
python -m uvicorn main:app
```

The [interactive API docs](http://127.0.0.1:8000/docs) expose `POST /api/v1/enrich`. The endpoint accepts 1–10 domains, removes duplicates and returns results directly without changing the sample file.

```json
{"domains": ["postman.com", "supabase.com", "vapi.ai"]}
```

### Tests

```powershell
python -m pytest -q
python -m pip check
```

The offline tests cover HTML cleanup, example email filtering, API validation, private DNS addresses and continuing a batch after a timeout. I use the CLI command above for the live browser and model check.

## Reading the results

A successful run can still have gaps. In the saved sample, Postman has two leadership profiles. Vapi has an overview and target audience, but the pages I retrieved yielded no qualifying emails or leadership records.

| Status | Meaning |
| --- | --- |
| `success` | Overview and audience returned with no recorded errors |
| `partial` | At least one page retrieved, with missing core fields or a recorded error |
| `failed` | No usable page result available |

I use `confidence_score` to measure field coverage. The overview contributes 0.30, audience 0.25, emails 0.15, leadership 0.20 and a LinkedIn link 0.10. A score of 1.0 means all five categories are present. I included `sources` so a reviewer can check the claims against the pages visited.

## Limitations

- I restrict navigation to HTTPS on the supplied host and its www variant. A company that moved to another domain may require its new address. A blocked page such as HTTP 403 appears in `errors`.
- I favor explicit email links and simple company-domain addresses in visible text. This can miss valid contacts. The pipeline does not verify inboxes or search external sites for missing profiles.
- Domains run sequentially with a 170-second deadline each. Page changes, browser timing and Groq quotas can affect repeat runs.
- I run the API locally with trusted inputs. DNS checks alone do not provide network isolation for a public crawling service.
