# Evidence RAG

Similar past cases for officers and agents. It is evidence only: routing, sensitivity holds, priority and duplicate
detection still use the older engine and are unchanged.

## Flow
1. Sensitive case: stop. Sensitive and identity-hiding history is never indexed.
2. Clean the text, remove phone and ID numbers, add concepts for Hindi, Marathi and Hinglish words, split
   complaints that hold several problems.
3. Search by meaning (dense vectors), keywords (BM25) and spelling (character n-grams); fuse by rank.
4. Drop weak matches, collapse near-copies, keep the top 5. Nothing left means "no close precedent".
5. Optional: one Sarvam call re-ranks and summarises. Points with unknown ids, new figures or promises are dropped.
6. Each precedent carries action taken, days, feedback and why it was shown.

## Turn it on (PowerShell, project root)
```powershell
$env:RAG_EVIDENCE_ENABLED = "true"
$env:RAG_EMBED_URL = "https://openrouter.ai/api/v1/embeddings"   # any OpenAI-compatible endpoint
$env:RAG_EMBED_KEY = "<your key>"
$env:RAG_EMBED_MODEL = "baai/bge-m3"
python -m eval.rag.run_eval
python -m uvicorn app.main:app --reload
```
With a hosted endpoint, non-sensitive complaint text leaves your server. Check your consent and privacy wording.
`RAG_SYNTHESIS_ENABLED=true` adds the summary (needs `SARVAM_API_KEY`).

## Where it shows
- Officer case screen: "Similar past cases"
- `GET /api/grievances/{ref}/evidence`
- Agents: `cp_precedents`, `POST /api/agents/copilot/{ref}/precedents` (copilot flags on)

## Measured (64 messy queries and 8 off-topic, author-written)
| | top-1 | top-5 | off-topic rejected |
|---|---|---|---|
| Current case memory | 48/64 | 49/64 | 0/8 |
| New, keyword only | 47/64 | 50/64 | 8/8 |

Dense mode, the Sarvam summary and `RAG_MIN_DENSE=0.50` have **not** been measured with real services.

## Limits
- History is the mock dataset; newly resolved cases are not added.
- Keyword-only mode returns nothing for 5 of 16 English queries.
