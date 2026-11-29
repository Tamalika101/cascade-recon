# Contributing

Bug reports, ideas, benchmark results and code are all welcome.

## Reporting a problem or idea

Open an issue. For a matching problem, the most useful report says:

- what you expected to match and what happened instead
- the shape of your files: column names and two or three example rows

**Never attach real bank statements or books.** Replace names, amounts and reference numbers with made-up ones that still show the problem, or reproduce it with the generator (`python synth/generate.py`).

## Sharing benchmark results

Results from other hardware and other models are especially useful. Open an issue or pull request with your `summary.md`, the configs you used, your machine (CPU/GPU, memory) and the model versions (`ollama list`).

## Setting up

```bash
git clone https://github.com/Tamalika101/cascade-recon
cd cascade-recon
python3 -m pip install -e ".[dev]"
python3 -m pytest -q
```

## Making a change

1. Fork the repo and create a branch.
2. Make your change, with a test that shows it working. Matching changes must keep the end-to-end tests in `tests/test_engine.py` passing, above all: **automatic matches are never wrong.**
3. Run `python3 -m pytest -q`.
4. Open a pull request explaining what changed and why. If it changes matching, include before/after numbers from `benchmarks/run_benchmark.py` on at least the `realistic` and `hard` profiles.

## Ground rules

- **Never guess.** If two candidates fit equally well, suggest both and let a person decide. A missed match costs a click; a wrong match can hide a real problem.
- **Explain every match.** Each match records its layer, confidence and a plain-language reason.
- **Models never do arithmetic.** Only lines whose candidates already agree on amount reach a model.
- **Keep the engine dependency-free.** `cascade_recon/` uses only the Python standard library.
- **Label simulated results.** Numbers from `simulated` providers are for testing the pipeline, never for comparing models.

## Good first contributions

- A provider for another model API (OpenAI-compatible endpoints, Bedrock, Jev) in `cascade_recon/ai.py`
- The learned-rules layer described in [docs/learning-loop.md](docs/learning-loop.md)
- Multi-month data in the generator, with timing items carried forward
- A third source (payment processor payout reports) for three-way matching

## License

By contributing, you agree that your contributions are licensed under the MIT License in `LICENSE`.
