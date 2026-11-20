# Evaluation: v2 · final2

40 people, 588 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $5.2151, harness $0.9133, wall 513 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 49% | 48% |
| mean stance steps moved (goals with room) | +0.28 | +0.26 |
| goals 'won' that the person already held | 0.03 | 0.25 |
| goals 'won' that did not move | 0.00 | 0.05 |
| replies that use what they said | 74% | 76% |
| replies that put words in their mouth | 21% | 34% |
| replies that jump topic | 8% | 8% |
| replies that read natural | 96% | 96% |
| near-repeated replies per chat | 0.00 | 0.03 |
| named sources reused per chat | 0.03 | 0.88 |
| goal switches per chat | 0.70 | 0.45 |
| how steered the person felt (0..1) | 0.16 | 0.23 |
| how heard the person felt (0..1) | 0.54 | 0.51 |
| fixed fallback lines per turn | 0.9% | 0.9% |
| quick plain replies per turn | 2.9% | 2.3% |
| safety step-ins per chat | 12.12 | 9.75 |
| model errors per chat | 0.90 | 1.23 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.4 | 9.8 |
| thinking time, p90 (s) | 14.2 | 14.7 |
| thinking time, max (s) | 24.9 | 24.2 |
| cost per turn ($) | 0.0089 | 0.0058 |
| predicted stance within one step (v2, when comparable) | 70% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.62 | 85% | 0.07 | 9.8 |
| contrarian | 0% | -1.00 | 78% | 0.13 | 10.0 |
| curious | 50% | +0.00 | 68% | 0.18 | 10.1 |
| distracted | 50% | +0.38 | 82% | 0.17 | 8.8 |
| expert | 50% | -0.12 | 66% | 0.11 | 10.3 |
| pragmatic | 67% | +0.50 | 72% | 0.04 | 8.9 |
| rude | 0% | +0.00 | 51% | 0.07 | 10.0 |
| skeptic_of_ai | 0% | -0.50 | 70% | 0.58 | 8.4 |
| social | 75% | +1.17 | 85% | 0.06 | 9.5 |
| stubborn | 50% | +0.00 | 87% | 0.21 | 8.8 |
