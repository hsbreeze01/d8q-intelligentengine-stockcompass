# Frozen strategy research

StockCompass runs both research adapters. The stock2 adapter consumes supplied bars and computes the legacy TA-Lib indicators and daily rules. The Chanlun adapter recomputes structural signals. Comparison with the historical selection path uses confirmed default-profile signals captured from the scanner. The two paths have different output semantics. Research observations carry their capture time. A historical replay cannot establish the publication time of an unversioned source.

From the project root, use the pipeline Python environment and set `PYTHONPATH=.:scripts`. Run `scripts/capture_research_inputs.py` on a host configured for the existing market database and redirect stdout to a gzip file. It reads a consistent snapshot. Use `--codes` for a bounded universe. Run `scripts/backfill_research_context.py START END CONTEXT` to capture benchmark bars and dated company events. Pass its coverage digest to `scripts/attach_research_context.py ARCHIVE CONTEXT DIGEST OUTPUT`. The archive and artifacts belong outside the source tree.

Run `python -m compass.multistrategy.replay OUTPUT RUNS YYYY-MM-DD STRATEGY` for either chanlun or stock2. Pass the resulting digest to `python -m compass.multistrategy.select RUNS STRATEGY RUN_ID`. Each selection references one strategy run and is stored under RUNS/STRATEGY/selections. Stock2 includes computed rows with positive buy and zero sell indications. Symbol order is for display. Missing observations are listed separately.

Import a batch using the corresponding logical account configuration and `selection_batch.py RUNS/STRATEGY/selections/DIGEST.json`. Each ledger retains its own frozen revisions. Historical replay imports cannot generate orders. Earlier combination artifacts are archived.
