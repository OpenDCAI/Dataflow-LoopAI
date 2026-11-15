# Pipeline examples

[Return to skill](../SKILL.md)

Examples illustrate composition; read the selected native operator references before
using their APIs. Current planning constraints take precedence over historical prompts.

## Examples

See `../examples/` folder for complete workflows:

1. **[basic_generate_and_filter.md](../examples/basic_generate_and_filter.md)** — `PromptedGenerator` + `PromptedFilter` (simplest pattern)
2. **[multifield_scoring.md](../examples/multifield_scoring.md)** — `FormatStrPromptedGenerator` with multi-field scoring
3. **[multi_stage_pipeline.md](../examples/multi_stage_pipeline.md)** — Multiple `PromptedGenerator` stages + `GeneralFilter`
4. **[reasoning_math_pipeline.md](../examples/reasoning_math_pipeline.md)** — High-quality math reasoning workflow using native question screening/synthesis, difficulty and category evaluation, `ReasoningAnswerGenerator`, and format/length/ground-truth/ngram validation
5. **[reasoning_general_pipeline.md](../examples/reasoning_general_pipeline.md)** — General or mixed-domain reasoning generation with reference-aware model judging and n-gram filtering
6. **[reasoning_math_fusion_pipeline.md](../examples/reasoning_math_fusion_pipeline.md)** — Embedding-grounded sequential, parallel, and condition fusion for synthesizing harder math questions, followed by solvability evaluation
7. **[reasoning_pretrain_pipeline.md](../examples/reasoning_pretrain_pipeline.md)** — Math reasoning generation and filtering followed by explicit SFT-to-pretraining `text` conversion
8. **[reasoning_diy_pipeline.md](../examples/reasoning_diy_pipeline.md)** — Native reasoning operators with custom vertical-domain filter, synthesis, and answer prompt contracts
9. **[reasoning_cpu_clean_pipeline.md](../examples/reasoning_cpu_clean_pipeline.md)** — CPU-only format, mathematical ground-truth, and n-gram cleaning for existing reasoning answers
10. **[agentic_rag_text_pipeline.md](../examples/agentic_rag_text_pipeline.md)** — Atomic and verified multi-hop QA over retrieved text, including grounding, shortcut, reasoning, and final-answer checks
11. **[code_text_pipelines.md](../examples/code_text_pipelines.md)** — Code-to-SFT and seed-to-code generation with quality scoring and sandbox execution, plus CPU code-text cleaning
12. **[chemistry_smiles_text_pipeline.md](../examples/chemistry_smiles_text_pipeline.md)** — Chemistry-text SMILES extraction followed by molecular-equivalence evaluation
13. **[function_call_text_pipeline.md](../examples/function_call_text_pipeline.md)** — Scenario, task, function-schema, multi-turn tool-conversation synthesis and evaluation
14. **[text2qa_pipeline.md](../examples/text2qa_pipeline.md)** — Diversity-aware text selection, QA generation, and multidimensional QA evaluation
15. **[text2sql_text_pipelines.md](../examples/text2sql_text_pipelines.md)** — Executable Text-to-SQL generation, refinement, VectorSQL construction, CoT voting, and difficulty classification
16. **[text_synthesis_and_quality_pipelines.md](../examples/text_synthesis_and_quality_pipelines.md)** — Conversation, SFT, and PT text synthesis plus deterministic and learned quality-filtering chains
17. **[text_benchmark_eval_pipelines.md](../examples/text_benchmark_eval_pipelines.md)** — Direct and question-aware semantic or deterministic answer evaluation

These are strategy guidance, not templates to copy blindly. Generated code must follow standard pipeline structure.
