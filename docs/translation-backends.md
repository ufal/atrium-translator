# Translation backends: where this page went

For readers who followed a link or an error message here. Until 2026-10-25 this page held the backend evaluation and
design of issue [#4](https://github.com/ufal/atrium-translator/issues/4). Its content now lives by kind
(atrium-project#79); this page stays because error messages, `.env.example`, `para_config.txt` and
`data_samples/README.md` point to it.

| You are looking for                                                             | It is now in                                                                                                                                 |
|---------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|
| which backend to use, and how to configure `openai_compatible`                  | [configuration.md](configuration.md#the-backend-and-its-endpoints) and [how-it-works.md, The two backends](how-it-works.md#the-two-backends) |
| the recommendation: LINDAT the default, Qwen3.8-27B the self-hosted alternative | [decisions/backend-choice.md](decisions/backend-choice.md) ([below](#recommendation))                                                        |
| the bake-off, the candidate survey, EuroLLM on a GPU, API or self-hosted        | [evaluation/backends.md](https://github.com/ufal/atrium-translator/blob/research/docs/evaluation/backends.md), on the `research` branch      |
| the licensing matrix and the run with only permissive components                | [reference/licences.md](reference/licences.md#the-candidate-backends)                                                                        |
| the vocabulary with descriptions (atrium-project#72)                            | [reference/vocabulary.md](reference/vocabulary.md) and [usage.md, Build the vocabulary](usage.md#build-the-vocabulary)                       |
| the backend interface and the output guard contract                             | [development.md, The backend interface](development.md#the-backend-interface)                                                                |
| a pair the backend cannot translate: refused, never rerouted                    | [how-it-works.md, The two backends](how-it-works.md#the-two-backends)                                                                        |

## Recommendation

LINDAT (`lindat`) stays the default; the self-hosted alternative is `openai_compatible` with Qwen3.8-27B on a local
vLLM (`LLM_LICENSE_COMPONENT=qwen3_8`); descriptions stay off; and `VOCABULARY_PATH` stays unset by default. Decided
by the bake-off of 2026-10-19: the full decision, with its reasons, is
[decisions/backend-choice.md](decisions/backend-choice.md); the evidence, [evaluation/backends.md](https://github.com/ufal/atrium-translator/blob/research/docs/evaluation/backends.md), is on the
`research` branch with the self-hosted CTranslate2 backend (`ct2`, EuroLLM), which is no longer in the tool.
