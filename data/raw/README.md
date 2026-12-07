# Raw sources for ingestion (Phase 4)

One directory per source: `data/raw/<source-id>/source.yaml` (id, type, title, authors, year, venue, licence notes)
and `content.md` (text you are allowed to process). Then:

```bash
uv run aimkg ingest run --source <source-id>      # real LLM (remote gateway, needs .env)
uv run aimkg ingest run --source <source-id> --llm mock   # offline demo using the authoring convention below
```

Offline mock convention (any real text works with the real LLM):
`- **Label** (MetaClass): definition`, `RELATION: subject | predicate | object`,
`CLAIM: subject | mayImprove | object | condition; condition`.

Use public or synthetic material only (spec §2.3); never employer-confidential documents without authorization.
