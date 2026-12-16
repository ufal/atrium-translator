# Translation backends: where this page went

For readers who followed a link or an error message here. Until 2026-10-25 this page held the backend evaluation and
design of issue [#4](https://github.com/ufal/atrium-translator/issues/4). Its content now lives by kind
(atrium-project#79); this page stays because error messages, `.env.example`, `para_config.txt` and
`data_samples/README.md` point to it.

| You are looking for                                                             | It is now in                                                                                                                                     |
|---------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------|
| which backend to use, and how to configure `openai_compatible` or `ct2`         | [configuration.md](configuration.md#the-backend-and-its-endpoints) and [how-it-works.md, The three backends](how-it-works.md#the-three-backends) |
| the recommendation: LINDAT the default, Qwen3.8-27B the self-hosted alternative | [decisions/backend-choice.md](decisions/backend-choice.md) ([below](#recommendation))                                                            |
| the bake-off, its result and the suggested next steps                           | [evaluation/backends.md](evaluation/backends.md#the-bake-off-evalbakeoffpy)                                                                      |
| the candidate comparison, language coverage gaps, detailed assessments          | [evaluation/backends.md, The candidate survey](evaluation/backends.md#the-candidate-survey-june-2026)                                            |
| EuroLLM on a GPU (CUDA 12, cuBLAS, Blackwell), its prompt and glossary          | [evaluation/backends.md, EuroLLM](evaluation/backends.md#eurollm-utter-project)                                                                  |
| API or self-hosted; the terminology opportunity                                 | [evaluation/backends.md](evaluation/backends.md#api-or-self-hosted)                                                                              |
| the licensing matrix and the run with only permissive components                | [reference/licences.md](reference/licences.md#the-candidate-backends)                                                                            |
| the vocabulary with descriptions (atrium-project#72)                            | [reference/vocabulary.md](reference/vocabulary.md) and [usage.md, Build the vocabulary](usage.md#build-the-vocabulary)                           |
| the backend interface, the output guard contract, `retrying()`                  | [development.md, The backend interface](development.md#the-backend-interface)                                                                    |
| a pair the backend cannot translate: refused, never rerouted                    | [how-it-works.md, The three backends](how-it-works.md#the-three-backends)                                                                        |
| a model run inside the translator, with no server (`ct2`)                       | [below](#a-model-run-locally-ct2)                                                                                                                |

## Recommendation

LINDAT (`lindat`) stays the default; the self-hosted alternative is `openai_compatible` with Qwen3.8-27B on a local
vLLM (`LLM_LICENSE_COMPONENT=qwen3_8`); `ct2` with EuroLLM is no longer recommended; descriptions stay off; and
`VOCABULARY_PATH` stays unset by default. Decided by the bake-off of 2026-10-19: the full decision, with its reasons,
is [decisions/backend-choice.md](decisions/backend-choice.md); the evidence, [evaluation/backends.md](evaluation/backends.md). `ct2`
(below) is the option for a deployment that can reach neither LINDAT nor an LLM server.

## A model run locally (`ct2`)

`ct2` runs a CTranslate2-converted model inside the translator process, on CPU or GPU, with no translation service to
call (motyc on atrium-project#77, 13 December: the pilot keeps a local option). It reads the same records and field
lists and writes the same `metadata-en`, `_log.csv` and paradata as the other backends.

**Install.** From a checkout: `pip install -r requirements.txt -r requirements-ct2.txt`. As an image: the `ct2` target,
built locally and never published, is the service with these libraries:
`docker compose --profile ct2 up --build translator-ct2` (add `--build-arg CT2_CUDA=true` for a GPU). Neither carries a
model.

**Get a model.** Convert a Hugging Face checkpoint once, with `ctranslate2` and `transformers` (and `torch`) installed,
on any machine; the converter is not needed at run time:

```bash
# Opus-MT, Czech to English (small, CPU-friendly; run on the three sample records on 13 December)
ct2-transformers-converter --model Helsinki-NLP/opus-mt-cs-en --output_dir models/ct2 \
  --quantization int8 --copy_files source.spm target.spm
export CT2_MODEL_DIR=models/ct2 CT2_MODEL_FAMILY=opus CT2_SP_MODEL=models/ct2/source.spm CT2_LANGUAGES=cs,en

# EuroLLM (instruction-tuned, takes the vocabulary as a glossary; a GPU for the 9B)
ct2-transformers-converter --model utter-project/EuroLLM-9B-Instruct --output_dir models/ct2 \
  --quantization int8_float16 --copy_files tokenizer.json tokenizer_config.json special_tokens_map.json
# (or leave the tokenizer in the downloaded checkpoint and set CT2_TOKENIZER_DIR to it)
export CT2_MODEL_DIR=models/ct2 CT2_MODEL_FAMILY=eurollm CT2_DEVICE=cuda CT2_COMPUTE_TYPE=int8_float16
```

Then `python main.py <records> --xpaths <fields> --source_lang cs --backend ct2 -o <out>`, or `TRANSLATION_BACKEND=ct2`
for the service. Every `CT2_*` setting: [configuration.md](configuration.md#ct2-a-ctranslate2-model-run-locally).

| Family (`CT2_MODEL_FAMILY`) | Model                    | Licence (component)                          | Glossary | Run here                                                      |
|-----------------------------|--------------------------|----------------------------------------------|----------|---------------------------------------------------------------|
| `opus`                      | Opus-MT (Helsinki-NLP)   | CC BY 4.0 / Apache-2.0 (`opus_mt`)           | no       | opus-mt-cs-en on the sample records, CPU, 2026-12-13          |
| `eurollm`                   | EuroLLM-1.7B/9B-Instruct | Apache-2.0 (`eurollm`)                       | yes      | EuroLLM-9B in the bake-off of 2026-10-19 (96 of 1,230 failed) |
| `madlad`                    | MADLAD-400               | Apache-2.0 (`madlad400`)                     | no       | written from CTranslate2's guide, not run                     |
| `nllb`                      | NLLB-200                 | CC BY-NC 4.0 (`nllb200`), **non-commercial** | no       | written from CTranslate2's guide, not run                     |

**What to expect.**
- A configuration error (no `CT2_MODEL_DIR`, or one without `model.bin`, such as the parent of the converter's
  folder; a missing tokenizer; a compute type the device lacks) or a model that loads but cannot run (on `cuda`,
  CTranslate2 4.x without CUDA 12's cuBLAS) stops the service at start-up and the CLI before the first record,
  naming the fix.
- A chunk over `CT2_MAX_INPUT_TOKENS` is re-split and translated in full (`split`); a reply at
  `CT2_MAX_DECODING_TOKENS` is degenerate, never used; a segment still degenerate after the end-of-document re-run,
  decoded with a wider beam, fails the record, as on every backend.
- The paradata name the model by its directory's name (`ct2_model`), never its path, with `ct2_model_family`,
  `ct2_device` and `ct2_compute_type`, and list `ctranslate2` and the family's component, each with its own licence.
- Quality is not measured: the bake-off compared EuroLLM with LINDAT without references, and EuroLLM ran on past
  short segments (a number, a single word), which then fail. Prefer `openai_compatible` with Qwen3.8-27B where an LLM
  server can be run ([the decision](decisions/backend-choice.md)).
