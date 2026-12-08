# Frozen strategy research

StockCompass runs both research adapters. The stock2 adapter consumes supplied bars and computes the legacy TA-Lib indicators and daily rules. The Chanlun adapter recomputes structural signals. Comparison with the historical selection path uses confirmed default-profile signals captured from the scanner. The two paths have different output semantics. Research observations carry their capture time. A historical replay cannot establish the publication time of an unversioned source.

From the project root, use the pipeline Python environment and set `PYTHONPATH=.:scripts`. Run `scripts/capture_research_inputs.py` on a host configured for the existing market database and redirect stdout to a gzip file. It reads a consistent snapshot. Use `--codes` for a bounded universe. Run `scripts/backfill_research_context.py START END CONTEXT` to capture benchmark bars and dated company events. Pass its coverage digest to `scripts/attach_research_context.py ARCHIVE CONTEXT DIGEST OUTPUT`. The archive and artifacts belong outside the source tree.

Run `python -m compass.multistrategy.replay OUTPUT RUNS YYYY-MM-DD STRATEGY` for either chanlun or stock2. Pass the resulting digest to `python -m compass.multistrategy.select RUNS STRATEGY RUN_ID`. Each selection references one strategy run and is stored under RUNS/STRATEGY/selections. Stock2 includes computed rows with positive buy and zero sell indications. Symbol order is for display. Missing observations are listed separately.

Import a batch using the corresponding logical account configuration and `selection_batch.py RUNS/STRATEGY/selections/DIGEST.json`. Each ledger retains its own frozen revisions. Historical replay imports cannot generate orders. Earlier combination artifacts are archived.

## Stock2 daily preprocessing

The daily service reads raw bars from a consistent read-only market snapshot and writes one compressed file per session under `/var/lib/d8q/stock2/daily`. The default universe uses the active data pipeline directory (`dic_stock.status=0`). Set `STOCK2_UNIVERSE_ARGS="--codes ..."` in `/etc/d8q-stock2-daily.env` for a bounded validation run. Expected symbols without a same-day bar, enough history, or valid prices receive an explicit status. Each computed row includes stock2's indicator evidence, advice and buy/sell counts. An incomplete batch is visible for diagnosis. The daily service has no order submission path. Its post-step copies the dated file atomically via rsync over SSH to the Stock2 logical account on the trading host.

The analysis MCP reads the local daily files. The trading host reads its own copy when generating the Stock2 journal. A day without a delivered batch appears as pending. A complete data batch alone cannot enable trading.

With the evening timers enabled, the trading host receives the compact summary (coverage, processing time and symbols). Full per-symbol indicator evidence stays on the analysis host. Before evaluating a batch, check its date, expected universe and missing records.

## Breakout discovery

Run `python -m compass.multistrategy.breakout_discovery BARS.csv.gz START END OUTPUT.csv` on a consistent daily series with at least 20 prior valid bars per symbol. The input columns are code, name, date, open, high, low, close and volume. The scanner uses Shanghai and Shenzhen A shares. Supply the complete market calendar through daily bars for the full universe. Each symbol must use consistent volume units and split-adjusted price history for its evaluation date.

A discovery requires a close strictly above the high of the previous 20 valid bars, volume at least 1.5 times their mean, and a close in the top third of the daily range. Each new breakout retains its own level. Within the next three market sessions, a close below the level invalidates it. A lower-volume bar whose low is within 2% of the breakout level and whose close holds that level confirms it. A missing subsequent bar leaves confirmation undetermined. The discovery output contains observation dates and levels and has no order submission path.
