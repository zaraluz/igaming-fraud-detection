# 🕵️‍♀️ Synthetic iGaming Fraud Detection Pipeline

![Architecture banner](docs/architecture_banner.svg)

A fraud detection system for iGaming sportsbook and casino data. Built entirely on synthetic data, with every fraud pattern injected on purpose, so each detection rule gets validated against ground truth I control.

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![dbt](https://img.shields.io/badge/dbt-1.12-FF694B?logo=dbt&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-1.5-FFF000?logo=duckdb&logoColor=black)
![Databricks](https://img.shields.io/badge/Databricks-Unity_Catalog-FF3621?logo=databricks&logoColor=white)
![NetworkX](https://img.shields.io/badge/NetworkX-graph_analysis-3776AB)
![pandas](https://img.shields.io/badge/pandas-3.0-150458?logo=pandas&logoColor=white)
![Status](https://img.shields.io/badge/status-complete-brightgreen)

## Table of Contents

- [Why this project exists](#why-this-project-exists)
- [Results at a glance](#results-at-a-glance)
- [Architecture](#architecture)
- [The 5 fraud patterns](#the-5-fraud-patterns)
- [Engineering highlights](#engineering-highlights)
- [Repository structure](#repository-structure)
- [Tech stack](#tech-stack)
- [Data dictionary](#data-dictionary-summary)
- [Testing](#testing)
- [Known limitations](#known-limitations)
- [Reproducing this project](#reproducing-this-project)
- [Roadmap](#roadmap)

## Why this project exists

I worked in iGaming before, on a BetConstruct-powered platform covering casino and sportsbook. That's where the domain vocabulary here comes from: bet statuses, game types, and payment methods are reverse-engineered from the structure of real platform exports, column names and business language only. No real customer data touches this codebase anywhere. Names, emails, IPs, financial history, all of it is generated with Faker and a seeded random generator.

The question I wanted to answer with this project: when a detection rule ships, has anyone actually checked it against real fraud, or does it just run cleanly and get merged? Most anomaly-detection demos never answer that, because they run against unlabeled real-world data with no way to verify the result. Here I control the ground truth. I injected the fraud myself, I know exactly which player triggered which pattern, and every rule in this repo gets measured against that before it ships.

That constraint shaped most of the decisions below: dbt over raw pandas, a proportion z-test over a fixed percentile cutoff, a graph library over a plain SQL join. Each one is a documented choice with a rejected alternative, not a default I reached for.

## Results at a glance

Final evaluation, 1,500 synthetic players, 60 fraudulent across 5 patterns, measured in `evaluation/evaluate.py` against ground truth:

| Metric | Value |
|---|---|
| Recall (overall) | 0.967 |
| False positive rate | 1.04% |
| Precision | 0.795 |
| F1-score | 0.872 |

| Fraud pattern | Recall | Detection mechanism |
|---|---|---|
| `linked_accounts` | 1.000 (21/21) | Device and IP fingerprint anomaly, confirmed relationally with a graph (`bridge_count = 2`) |
| `identity_fraud` | 1.000 (13/13) | CPF and bank-account mismatch rate, calibrated against the population's own distribution |
| `hedge_betting` | 1.000 (13/13) | Two players colliding on the same `(event_id, stake)`, a `GROUP BY`, no graph needed |
| `professionalized_botting` | 1.000 (7/7) | Timing entropy, stake entropy, and win rate beating the bet's own odds, all three required together |
| `live_casino_advantage` | 0.667 (4/6) | Win-rate proportion z-test and stake elevated on wins, both required |

Recall isn't 100% everywhere on purpose. See [Known limitations](#known-limitations) for why forcing it would make this a weaker project.

![Confusion matrix: detection results vs. ground truth by fraud type](evaluation/confusion_matrix.png)

## Architecture

```
data_generation/  →  processing/  →  detection/  →  graph_analysis/  →  databricks/  →  evaluation/
   (Phase 1)          (Phase 2)      (Phase 3)         (Phase 4)          (Phase 5)       (Phase 6)

  6 synthetic       dbt + DuckDB     Python:          NetworkX:         Same 13 dbt      evaluate.py:
  tables, fraud     medallion        Shannon          heterogeneous     models on        confusion
  injected with     bronze/silver/   entropy,         graph, con-       Unity Catalog    matrix,
  real mechanisms   gold, 13         percentile       nected_          via dbt-          error
  --------          models, 10/10   and z-test        components,      databricks,       analysis,
  event_id,         tests           rules, plus       bridge vs.        OAuth U2M         precision/
  ~104k bets,                       1 relational      footprint                          recall/F1
  ~599k rounds                      GROUP BY rule     separation
```

Each phase reads only from the one before it. No phase reaches backward. `player_features`, the final mart Phase 2 produces, is the single feature contract Phase 3 and Phase 6 both depend on. Ground truth (`is_fraud`, `fraud_type`) rides alongside it, never as a feature input.

## The 5 fraud patterns

| Pattern | What it models | Signal |
|---|---|---|
| `linked_accounts` | One operator running several "unrelated" accounts | Shared `device_id` and `ip_address` across accounts, both individually and as a graph relationship |
| `hedge_betting` | A syndicate betting opposite sides of the same event to extract promo value | Colliding `(event_id, stake)` between different players on a cashout bet |
| `identity_fraud` | Using a third party's bank account to bypass self-exclusion or launder funds | Elevated CPF mismatch rate |
| `professionalized_botting` | A script exploiting a statistical edge at scale | Mechanical timing, a fixed stake set, and a win rate above what the odds implied |
| `live_casino_advantage` | Transmission-delay exploitation or dealer collusion in live-dealer games | Win rate above baseline and stake elevated specifically on winning rounds |

Chip dumping is common in real iGaming fraud work and isn't modeled here. It needs a player-vs-player table, a shared table between colluding accounts, and this schema is player-vs-house throughout. See [Known limitations](#known-limitations).

## Engineering highlights

**Hedge betting went from 5.9% recall to 100% without a graph.** The individual-player signal, an elevated cashout rate, only caught 1 of 17 real cases. A single forced bet gets buried inside dozens of organic ones. The fix wasn't a better model. It was recognizing the pattern is relational, not individual: `flag_hedge_betting_rings()` groups the whole dataset by `(event_id, stake)` without knowing who's fraud beforehand. A continuous log-normal stake colliding between two players by chance is close enough to impossible that the coincidence itself becomes the proof. The whole detector is a `GROUP BY` on `(event_id, stake)`.

**Raw cluster size was the wrong metric.** The Phase 4 graph validation expected 12 clusters and found 16. Root cause: `ip_address` never persists between sessions, not even for legitimate players, so every organic player drags dozens of exclusive footprint nodes into the graph. When two unrelated players collide on one shared entity by chance, their whole footprints fuse into a single component. That's how a 94-node "cluster" turns out to be 2 people and 1 coincidence. The fix separates bridge nodes (degree 2 or higher, real connective tissue) from footprint nodes (degree 1, personal noise). `bridge_count = 2` turned out to be an exact, zero-false-positive signature of `linked_accounts`. See the [live interactive graph](https://zaraluz.github.io/igaming-fraud-detection/cluster_viz/all_clusters.html) for all 16 clusters side by side.

**Live Casino took 5 real iterations, each with its own root-cause diagnosis.** First attempt boosted payout magnitude and landed at 0.167 recall, the worst cost per catch in the whole project. Cause: the exponential payout distribution has a standard deviation about equal to its mean, so 25 winning rounds per player never converges to anything stable. Second attempt switched to win frequency, a Bernoulli proportion, and the dbt test passed clean, but a fixed percentile cutoff still cost 42 false positives. Third attempt used a proportion z-test weighted by each player's own sample size, with Yates' continuity correction, and false positives dropped to 7 at the same recall. Fourth attempt added a second, correlated signal, stake elevated specifically on wins, the real bet-spread behavior of an advantage player, combined with AND logic, and false positives hit zero, but recall dropped, because the two signals come from partly independent draws. Fifth attempt ran a grid search against ground truth and found a stable plateau: percentiles 0.70 through 0.80 gave the identical result. I calibrated to 0.75, the middle of that plateau.

**The same 13 dbt models run on Databricks too.** Phase 5 reuses the same 13 dbt models and their fraud-signal tests against Unity Catalog and a Databricks SQL Warehouse, connected through `dbt-databricks` with OAuth U2M. Real cross-engine bugs came up in the process and got fixed: a `date_diff` unit syntax mismatch, solved with dbt-core's own cross-database `dbt.datediff()` macro instead of a manual `if target.name` branch; a schema-naming collision, solved with a custom `generate_schema_name()` macro scoped to the Databricks target only.

**One rule got cut because it never earned its keep.** `hedge_betting_pattern`, a deliberately weak individual signal kept early on for comparison against the relational rule, turned out to catch zero hedge-betting players that the relational rule didn't already catch. Pure false-positive cost: 7 of 21 at the time. Removed from the score. Recall held at 0.967. False positive rate dropped.

## Repository structure

```
igaming-fraud-detection/
├── data_generation/       # Phase 1: synthetic data and fraud injection
│   ├── config.py            # tunable parameters, reproducibility seed
│   ├── generate_*.py         # one generator per table
│   ├── inject_fraud.py      # the 5 fraud-injection functions and orchestrator
│   └── run_pipeline.py      # runs everything, writes Parquet to ../data/
├── processing/             # Phase 2 and 5: dbt (DuckDB local, Databricks cloud)
│   ├── models/staging/       # 1:1 typed passthrough from raw sources
│   ├── models/marts/         # 6 feature groups plus player_features (final mart)
│   └── tests/                 # singular tests validating fraud signal against ground truth
├── detection/               # Phase 3: rule-based and statistical detection
│   ├── entropy.py             # Shannon entropy (timing and stake)
│   ├── risk_rules.py          # the 6 detection flags plus risk_score/risk_category
│   └── streaks.py             # exploratory signal, not integrated, documented dead end
├── graph_analysis/          # Phase 4: NetworkX heterogeneous graph
│   ├── build_graph.py, clusters.py, visualize.py
├── databricks/               # Phase 5: Unity Catalog landing script
├── evaluation/               # Phase 6: precision, recall, F1 against ground truth
│   └── evaluate.py
└── docs/cluster_viz/         # interactive pyvis visualizations, one per cluster
```

## Tech stack

Data generation runs on Python, pandas, and NumPy's `default_rng` with a fixed seed, plus Faker for realistic-looking categorical values. Transformation runs through dbt-core, on dbt-duckdb locally and dbt-databricks in the cloud, following a medallion architecture. Detection is plain Python: Shannon entropy, percentile calibration, proportion z-tests. Graph analysis runs on NetworkX for the structural work and pyvis for the interactive visualizations. The cloud target is Databricks Free Edition with Unity Catalog and OAuth U2M. Evaluation runs on pandas, matplotlib, and seaborn for the confusion matrix heatmap.

## Data dictionary (summary)

| Table | Grain | Key columns |
|---|---|---|
| `players` | 1 row per player | `player_id`, `registration_device_id`, `is_fraud`, `fraud_type` (ground truth, never a feature) |
| `sessions` | 1 row per session | `device_id`, `ip_address`, reused for `linked_accounts` |
| `events` | 1 row per sporting fixture | `event_id`, `sport`, `event_datetime`, real shared events for `hedge_betting` |
| `sportsbook_bets` | 1 row per bet | `event_id`, `stake`, `odds`, `status`, `payout` |
| `casino_rounds` | 1 row per round | `game_type`, `stake`, `payout`, `Live Casino` scoped separately for the 5th pattern |
| `transactions` | 1 row per transaction | `bank_account_cpf_match`, the `identity_fraud` signal |
| `player_features` | 1 row per player, final mart | around 35 columns, a LEFT JOIN of all 6 feature groups, ground truth appended last |

Full column-level documentation lives in `processing/models/marts/schema.yml`.

## Testing

Five layers, adapted from a standard data pipeline testing pyramid. Unit tests in pytest cover isolated generator functions. Integration tests run the full pipeline end to end and check the numbers reconcile from bronze through silver to gold. Data tests run pandas assertions on every generation run: uniqueness, not-null, dates inside the expected window. Detection evals live in `evaluation/evaluate.py`, versioned precision, recall, and F1 against ground truth. dbt tests sit at 10 of 10 passing. Several go past a standard not-null check and confirm the fraud signal itself survives aggregation. `assert_linked_accounts_single_device` and `assert_live_casino_advantage_elevated_win_rate` are two examples.

## Known limitations

**Chip dumping isn't modeled.** It requires a player-vs-player table, a shared table where colluding accounts play against each other directly, and this schema is player-vs-house from top to bottom.

**Crypto and blockchain wallet tracing isn't modeled either, for two different reasons.** Tracing a deposit address against known mixer or blocklisted wallets depends on external threat-intelligence infrastructure that can't be honestly simulated with synthetic data. There's no real source of truth to check against. Multi-account fraud through a shared wallet address is a different story: it's structurally identical to the `device_id`/`ip_address` pattern already proven twice in this project. That one is a documented, low-risk extension I haven't gotten to yet, not something blocked by any real difficulty.

**The project stays in a single currency, BRL.** Real Brazilian gambling regulation runs through the whole pipeline: CPF verification, self-exclusion through gov.br, the payment methods allowed by law. Supporting a second currency would mean replicating that compliance layer for another jurisdiction. I'd rather go deep on one market than thin across several.

**`live_casino_advantage` caps at 4 of 6 recall.** The remaining two fraudulent players don't have enough Live Casino rounds for any statistical test to separate signal from noise with confidence. Pushing past this would mean loosening the sample-size guard that exists specifically to keep small samples from generating false positives. That trade costs more than it's worth.

**A multi-dealer collusion ring for Live Casino stays out of scope.** Modeling a corrupt dealer favoring several coordinated accounts at once would need a new `dealer_id` entity the schema doesn't have today. That's real structural risk to code that's already validated, for a gain that wouldn't change what the project already proves.

**`streaks.py` documents a real negative result.** I built and tested an alternative signal, concentrated win streaks in Live Casino play, against ground truth. It underperformed the win-rate z-test at every threshold I tried. It stays in the repo, because a null result tested honestly is still worth keeping.

## Reproducing this project

```bash
git clone https://github.com/zaraluz/igaming-fraud-detection.git
cd igaming-fraud-detection
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Phase 1: generate synthetic data, deterministic, seed 42
python data_generation/run_pipeline.py

# Phase 2: transform (DuckDB, local)
cd processing && dbt run --profiles-dir . && dbt test --profiles-dir . && cd ..

# Phase 3: detect
python detection/risk_rules.py

# Phase 4: graph analysis
python graph_analysis/build_graph.py
python graph_analysis/clusters.py
python graph_analysis/visualize.py

# Phase 6: evaluate
python evaluation/evaluate.py
```

Phase 5, Databricks, needs a Databricks workspace and is documented separately. See `databricks/landing.sql` and the `databricks` target in `processing/profiles.yml`.

## Roadmap

- [ ] Live Casino multi-dealer collusion ring, needs a `dealer_id` entity, see Known limitations
- [ ] Crypto wallet-reuse signal, a low-risk generalization of the device/IP pattern
- [ ] A monitoring dashboard tracking detection rate and false-positive rate over time

---

Built by [Zara Louise](https://github.com/zaraluz). Every design decision, rejected alternative, and bug fixed along the way is logged in full in the project's build log.
