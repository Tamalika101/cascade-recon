# Running it yourself

Everything runs on your own machine: a laptop, a server, or a cloud VM such as EC2. Nothing is sent anywhere unless you configure a hosted model.

## 1. Install

Python 3.10 or later. The engine uses only the standard library.

```bash
git clone https://github.com/Tamalika101/cascade-recon
cd cascade-recon
python3 -m pip install -e ".[dev]"     # adds the cascade-recon command and pytest
python3 -m pytest -q                   # all tests should pass
```

## 2. Try it with rules only (no models needed)

```bash
cascade-recon run \
  --bank examples/sample/bank.csv --ledger examples/sample/ledger.csv \
  --truth examples/sample/truth.csv --out results/
```

`results/` gets `matches.csv`, `exceptions.csv`, `suggestions.json`, `summary.json`, and `evaluation.json` when you pass `--truth`.

### Your own files

Column names differ between banks and accounting tools, so each source has a small mapping file. Copy `mappings/bank_default.json` or `mappings/ledger_default.json`, change the column names, and pass it with `--bank-mapping` / `--ledger-mapping`. Mappings support a single signed amount column or separate debit and credit columns, any date format, and optional reference columns.

**Never commit real financial data to a public repo.** `results/` is in `.gitignore`.

## 3. Add the models

### On a laptop (Ollama)

Tested on an Apple-silicon Mac with 16 GB of memory.

1. Install [Ollama](https://ollama.com) 0.40 or later and open it once.
2. Download the models (about 2 GB and 6 GB):
   ```bash
   ollama pull strands-decider
   ollama pull qwen3.5:9b
   ```
   If your Qwen tag differs, change `"model"` in the configs that use it.
3. Run the full cascade:
   ```bash
   cascade-recon run \
     --bank examples/sample/bank.csv --ledger examples/sample/ledger.csv \
     --truth examples/sample/truth.csv --out results/ \
     --funnel benchmarks/configs/rules_decider_llm_local.json
   ```

If a run fails with a timeout, test the model on its own first (it should answer in a few seconds):

```bash
time curl -s http://localhost:11434/api/chat -d '{"model":"qwen3.5:9b","stream":false,"format":"json","think":false,"options":{"num_predict":200,"temperature":0},"messages":[{"role":"user","content":"Reply with JSON: {\"choice\":\"A\",\"confidence\":\"high\",\"reason\":\"test\"}"}]}'
```

With 16 GB of memory, Ollama swaps the two models in and out, so a run that uses both is slower than either alone. 32 GB holds both.

### On a server or EC2

Run Ollama (or any compatible server) on the machine with the GPU, then point the stages at it with `base_url` in the funnel config:

```json
{"kind": "decider", "provider": "ollama", "model": "strands-decider",
 "base_url": "http://10.0.1.20:11434", "threshold": 0.9}
```

Keep that port private (a security group or VPN): Ollama has no authentication.

### Hosted Claude

Set `ANTHROPIC_API_KEY` and use `benchmarks/configs/rules_llm_claude.json`. It caps calls and spend per run (`max_calls`, `max_cost_usd`). Only the shortlisted lines, never the whole file, are sent to the API.

### Other models

A provider is a small class in `cascade_recon/ai.py` that turns a question into a choice. Adding an OpenAI-compatible endpoint, Bedrock or another decision model (such as TypeSafe's Jev) means adding one class and one name in `make_provider`.

## 4. Funnel config reference

```json
{
  "name": "rules + decider + LLM (local)",
  "rules": {"auto_accept": 90},
  "stages": [
    {"kind": "decider", "provider": "ollama", "model": "strands-decider",
     "threshold": 0.9, "max_candidates": 4,
     "price_in_per_mtok": 0.05, "price_out_per_mtok": 0.05},
    {"kind": "llm", "provider": "ollama", "model": "qwen3.5:9b",
     "accept_confidence": ["high"], "max_calls": 2000,
     "price_in_per_mtok": 0.10, "price_out_per_mtok": 0.40,
     "timeout_s": 120, "max_tokens": 200}
  ]
}
```

| Key | Applies to | Meaning |
|---|---|---|
| `rules` | all | Overrides of the rule settings: date windows, thresholds, weights |
| `kind` | stage | `decider` or `llm` |
| `provider` | stage | `ollama`, `anthropic` or `simulated` |
| `model` | stage | Model name at that provider |
| `threshold` | decider | Minimum probability to accept a pick |
| `accept_confidence` | llm | Confidence levels to accept: any of `high`, `medium`, `low` |
| `max_candidates` | stage | Options shown per question |
| `max_calls`, `max_cost_usd` | stage | Budget per run; anything beyond it goes to a person |
| `skip_indistinguishable`, `indistinguishable_margin` | stage | Send lines whose candidates the evidence can't tell apart straight to a person (default on, margin 0.15) |
| `max_consecutive_errors` | stage | Stop the stage after this many failed calls in a row |
| `price_in_per_mtok`, `price_out_per_mtok` | stage | Dollars per million tokens, used for cost figures |
| `name` | stage | Label in results; needed if two stages share a kind |
| `base_url`, `timeout_s`, `think` | stage | Provider settings. A call that takes longer than `timeout_s` counts as an error |
| `max_tokens` | llm | Longest reply allowed (default 200). Keeps a model from rambling, or emitting endless whitespace in JSON mode, until it times out |

Keys starting with `_` are comments.

**Cost figures for local runs.** Local models cost nothing per token. The configured prices let the report show what the same run would cost on a hosted model. Replace them with your provider's current rates before publishing numbers.

**Simulated providers** (`sim_*.json`) answer from the ground truth at a set accuracy, to test budgets and reports without any model. Never report their numbers as model results.
