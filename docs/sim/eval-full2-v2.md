# Evaluation: v2 · full2

40 people, 560 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $4.7177, harness $0.8718, wall 468 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 50% | 48% |
| mean stance steps moved (goals with room) | +0.48 | +0.26 |
| goals 'won' that the person already held | 0.05 | 0.25 |
| goals 'won' that did not move | 0.00 | 0.05 |
| replies that use what they said | 74% | 76% |
| replies that put words in their mouth | 29% | 34% |
| replies that jump topic | 5% | 8% |
| replies that read natural | 96% | 96% |
| near-repeated replies per chat | 0.03 | 0.03 |
| named sources reused per chat | 0.15 | 0.88 |
| goal switches per chat | 0.53 | 0.45 |
| how steered the person felt (0..1) | 0.18 | 0.23 |
| how heard the person felt (0..1) | 0.53 | 0.51 |
| fixed fallback lines per turn | 0.7% | 0.9% |
| quick plain replies per turn | 2.0% | 2.3% |
| safety step-ins per chat | 10.95 | 9.75 |
| model errors per chat | 0.42 | 1.23 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.3 | 9.8 |
| thinking time, p90 (s) | 13.0 | 14.7 |
| thinking time, max (s) | 22.1 | 24.2 |
| cost per turn ($) | 0.0084 | 0.0058 |
| predicted stance within one step (v2, when comparable) | 65% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.39 | 76% | 0.06 | 9.1 |
| contrarian | 33% | +0.67 | 62% | 0.12 | 9.2 |
| curious | 0% | -2.00 | 75% | 0.22 | 9.7 |
| distracted | 50% | +0.75 | 88% | 0.06 | 8.3 |
| expert | 0% | -0.67 | 70% | 0.09 | 9.9 |
| pragmatic | 67% | +1.33 | 78% | 0.08 | 9.2 |
| rude | 67% | +0.67 | 65% | 0.22 | 9.0 |
| skeptic_of_ai | 50% | +1.00 | 59% | 0.51 | 8.2 |
| social | 100% | +1.08 | 90% | 0.07 | 9.4 |
| stubborn | 0% | -0.75 | 72% | 0.41 | 9.3 |
