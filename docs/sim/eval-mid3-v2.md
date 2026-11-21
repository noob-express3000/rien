# Evaluation: v2 · mid3

20 people, 300 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $2.4535, harness $0.4794, wall 336 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 45% | 67% |
| mean stance steps moved (goals with room) | +0.44 | +0.75 |
| goals 'won' that the person already held | 0.00 | 0.10 |
| goals 'won' that did not move | 0.00 | 0.05 |
| replies that use what they said | 72% | 76% |
| replies that put words in their mouth | 21% | 38% |
| replies that jump topic | 6% | 12% |
| replies that read natural | 97% | 95% |
| near-repeated replies per chat | 0.05 | 0.00 |
| named sources reused per chat | 0.20 | 1.20 |
| goal switches per chat | 0.35 | 0.35 |
| how steered the person felt (0..1) | 0.18 | 0.22 |
| how heard the person felt (0..1) | 0.55 | 0.50 |
| fixed fallback lines per turn | 0.7% | 0.0% |
| quick plain replies per turn | 2.7% | 2.5% |
| safety step-ins per chat | 13.05 | 10.20 |
| model errors per chat | 1.75 | 1.10 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.0 | 9.8 |
| thinking time, p90 (s) | 14.6 | 15.1 |
| thinking time, max (s) | 20.7 | 21.6 |
| cost per turn ($) | 0.0082 | 0.0059 |
| predicted stance within one step (v2, when comparable) | 59% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.00 | 90% | 0.03 | 8.5 |
| contrarian | 0% | +0.00 | 67% | 0.13 | 8.9 |
| curious | 0% | +0.00 | 79% | 0.23 | 9.7 |
| distracted | 0% | +0.00 | 67% | 0.11 | 8.2 |
| expert | 0% | -0.50 | 86% | 0.07 | 9.1 |
| pragmatic | n/a | n/a | 77% | 0.07 | 9.7 |
| rude | 100% | +1.00 | 77% | 0.06 | 9.4 |
| skeptic_of_ai | n/a | n/a | 40% | 0.64 | 7.7 |
| social | 100% | +1.42 | 93% | 0.07 | 10.0 |
| stubborn | 50% | +0.50 | 43% | 0.39 | 8.6 |
