# B2B Discovery Agent placement guide
A Next.js client calls a FastAPI backend. The backend is designed to enqueue discovery work with Redis/RQ, normalize and match results from configured sources, rank leads and store data via Supabase.
## Terms supported by the implementation
- **Lead** · A normalized business record returned by a discovery source.
- **FitScore** · A heuristic ranking for configured signals. It is not a measured conversion probability.
- **Cross-source matching** · Rules used to reconcile records using identifiers and similarities.
- **Provenance** · The originating provider or URL. Inspect that evidence before treating an individual field as verified.
- **Worker queue** · The Redis/RQ queue holding background jobs for a worker.
## Demo and limits
Use [the setup](../README.md) and local synthetic fixtures to show the lead record, merge decision and score explanation. [Search routes](../backend/routes/searches.py) and the [worker](../backend/workers/worker.py) use different queue names at the reviewed revision. The audit passed 34 scoring and matching tests and did not run provider calls or an end-to-end job.
**Still needs update.** Align queue configuration, test a synthetic job end to end and review provider terms before enabling external integrations. Keep real service credentials in local or deployment settings.
