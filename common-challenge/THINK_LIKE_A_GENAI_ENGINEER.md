# Think Like a GenAI Engineer — Reliability Plan

We have an LLM app using external retrieval that's acting flaky in five ways: confident hallucinations, irrelevant chunks, broken output formats, slow/failing APIs, and inconsistent answers on identical queries. Here's how I'd fix it without overcomplicating things.

---

## 1. Root Causes
- **Confident hallucinations:** The retriever missed the answer (or only got half of it), and the model filled the gap from memory instead of admitting it doesn't know.
- **Irrelevant retrieval:** Chunking cuts mid-thought, pure vector search misses exact keywords/IDs, and `top_k` forces the system to return *something* even when nothing actually matches.
- **Broken format:** Relying on *"return JSON"* in the prompt instead of API JSON mode + code-level schema validation.
- **Slow/failing APIs:** Blocking calls with no timeouts, no retries on `429`/`503`, and no fallback or cache.
- **Different results for the same query:** Non-zero `temperature` sampling, plus chunks arriving in slightly different order.

---

## 2. How I'd Debug It
1. **Log everything per request (`trace_id`):** Save the query, retrieved chunks + scores, prompt, raw output, and timing per step.
2. **Isolate retrieval from the LLM:** Look at the retrieved chunks first. If the answer isn't there, it's a retrieval bug—no prompt tweak will fix it.
3. **Replay with `temperature=0`:** Feed the exact logged chunks back in to see if the LLM itself is breaking format or hallucinating.
4. **Check score cutoffs:** Compare scores of good vs. bad answers to find where noise starts.

---

## 3. Proposed Pipeline

```mermaid
flowchart TD
    Q["User Query"] --> CACHE{"Cache Hit?"}
    CACHE -->|Yes| OUT["Return Verified Answer"]
    CACHE -->|No| RET["Hybrid Search (Vector + BM25)"]
    RET --> RERANK["Reranker (Top K)"]
    RERANK --> GATE{"Score >= Cutoff?"}
    GATE -->|No| ABSTAIN["Say 'Not enough info' / Clarify"]
    GATE -->|Yes| PROMPT["Grounded Prompt + Citations\n(temp=0, JSON Mode)"]
    PROMPT --> GUARD["LLM Gateway\n(Timeout + Retry + Fallback)"]
    GUARD -->|All Down| DEGRADE["Return snippets + retry note"]
    GUARD -->|OK| VAL["Pydantic + Citation Check"]
    VAL -->|Fail| REPAIR["1 Repair Retry or Abstain"]
    VAL -->|Pass| OUT
```

---

## 4. How I'd Validate Quality
Build a 50–100 query test suite (normal queries, tricky ones, and **unanswerable queries** that should trigger refusal), then track:
- **Retrieval:** `Recall@k` and `MRR`.
- **Generation:** Citation faithfulness, **Abstention Accuracy** on unanswerable queries, and `100%` JSON schema pass rate.
- **Reliability:** `p95` latency, fallback rate, and running the same query 5 times to confirm identical output.

---

## 5. What Solves What
- **Hallucinations:** Prompt (`cite [C1]`, don't guess) + cutoff threshold + Python check verifying citations exist in context.
- **Irrelevant retrieval:** Structure-aware chunking + Hybrid Search (Vector + BM25) + Reranker.
- **Bad format:** API `json` mode + Pydantic validation + 1 bounded repair retry.
- **API failures / latency:** Timeouts, backoff retries on `429`/`503`, fallback provider (e.g., local Ollama), and caching.
- **Inconsistency:** `temperature=0`, fixed `seed`, deterministic chunk sorting, and caching.

---

## 6. When Confidence Is Low
Never guess. Tell the user clearly what's missing, ask a quick clarifying question if the prompt is vague, or show the closest source snippets marked as low-confidence.

---

## 7. Trade-offs
- **Hybrid Search + Reranking:** Higher accuracy, *but* adds ~100–400ms latency and extra cost.
- **Validation + Repair Retries:** Kills broken JSON and catches hallucinations, *but* doubles latency/tokens whenever a retry fires.
- **Fallback Provider:** Keeps the app up during cloud outages, *but* means maintaining prompt compatibility across two models.
- **`temperature=0` + Caching:** Fast and repeatable, *but* less creative phrasing and needs cache invalidation when docs change.
