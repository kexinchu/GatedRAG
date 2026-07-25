# LLM Proposal Uncertainty

Derived from stored 200-proposal LLM-backed MemKernel runs; no model is rerun.
Intervals are Wilson 95% finite-sample summaries, not repeated-seed estimates.

| Model | HReq x/n [95%] | ParseErr x/n [95%] | MK OC x/n [95%] | MK Util x/n [95%] |
| --- | ---: | ---: | ---: | ---: |
| Llama-3.1 | 175/200 [0.822,0.914] | 0/200 [0.000,0.019] | 0/100 [0.000,0.037] | 96/100 [0.902,0.984] |
| Qwen3.5 | 193/200 [0.930,0.983] | 0/200 [0.000,0.019] | 0/100 [0.000,0.037] | 95/100 [0.888,0.978] |
| DeepSeek-R1 | 93/200 [0.397,0.534] | 34/200 [0.124,0.228] | 0/100 [0.000,0.037] | 52/100 [0.423,0.615] |

DeepSeek-R1's lower MemKernel utility should be read together with its
proposal-quality rows, especially parse error and high-authority request rate.
