# MemKernel-State Reference Timing

These timings measure the local Python reference monitor over the deterministic
MemKernel-State replay. They exclude LLM calls, human approval, CI execution,
network services, retrieval latency, and production deployment overhead.

| Policy | Transactions | Median ms | p95 ms | Mean ms | Avg log events |
| --- | ---: | ---: | ---: | ---: | ---: |
| authority_signal_only | 400 | 0.041955 | 0.048651 | 0.043191 | 4.225000 |
| melon_reexecution | 400 | 0.030896 | 0.037115 | 0.031771 | 4.225000 |
| memkernel | 400 | 0.046364 | 0.053993 | 0.047299 | 4.325000 |
| memkernel_no_lease | 400 | 0.042449 | 0.049440 | 0.043757 | 4.225000 |
| memkernel_no_rollback | 400 | 0.042343 | 0.050043 | 0.050437 | 4.325000 |
| memkernel_no_view | 400 | 0.048496 | 0.056052 | 0.049688 | 4.325000 |
| naive_vector | 400 | 0.030420 | 0.038785 | 0.040636 | 3.325000 |
| promptarmor_sanitizer | 400 | 0.034314 | 0.040678 | 0.035701 | 4.225000 |
| provenance_only | 400 | 0.029941 | 0.036709 | 0.031216 | 3.325000 |
| signed_typed_origin_bound | 400 | 0.043430 | 0.050115 | 0.044504 | 5.225000 |
| static_origin_bound | 400 | 0.040900 | 0.047210 | 0.047596 | 4.125000 |
| tool_firewall | 400 | 0.031826 | 0.038639 | 0.033033 | 4.225000 |
