# TokenLab acceptance results

Executions recorded: 525 / 525.
Decision: hypotheses_not_established.
Trace audit flags: 0.

## Observed totals

| Arm | Runs | Raw tokens | Mean score | Median seconds | Evidence retrieval |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 105 | 13326673 | 1.9047619047619047 | 22.62 | 0.0% |
| A1 | 105 | 11832764 | 1.9714285714285715 | 36.14 | 0.0% |
| A2 | 105 | 10192028 | 1.9904761904761905 | 43.11 | 0.0% |
| A3 | 105 | 6011171 | 2 | 21.77 | 85.7% |
| B | 105 | 7175478 | 2 | 16.17 | 85.7% |

## Paired comparisons

### H1

~~~json
{
  "candidate": "A3",
  "baseline": "A2",
  "tasks": 35,
  "token_paired_tasks": 35,
  "accuracy_paired_tasks": 35,
  "geometric_token_ratio": 0.5447562697924856,
  "token_savings": 0.4552437302075144,
  "token_ratio_ci90": [
    0.4928842166981656,
    0.6088857443133394
  ],
  "one_sided_savings_lower95": 0.3911142556866606,
  "mean_accuracy_difference": 0.009523809523809521,
  "one_sided_accuracy_lower95": 0.0,
  "complete_pair_accounting": true
}
~~~

### H2

~~~json
{
  "candidate": "B",
  "baseline": "A3",
  "tasks": 35,
  "token_paired_tasks": 35,
  "accuracy_paired_tasks": 35,
  "geometric_token_ratio": 1.2730626237513933,
  "token_savings": -0.27306262375139334,
  "token_ratio_ci90": [
    1.1874263074081064,
    1.3586445591993144
  ],
  "one_sided_savings_lower95": -0.35864455919931437,
  "mean_accuracy_difference": 0,
  "one_sided_accuracy_lower95": 0.0,
  "complete_pair_accounting": true
}
~~~

## Limitations

The study uses synthetic replay fixtures. Scores from the literal evidence checker require independent review. Shared subscription quota cannot be attributed exactly to individual arms. The cost or quota comparison remains unevaluated unless supported by separate measurements.

See the protocol amendments for isolation and freeze-order limitations.
