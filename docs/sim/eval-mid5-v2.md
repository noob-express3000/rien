# Evaluation: v2 · mid5

20 people, 297 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $2.6522, harness $0.4923, wall 292 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 40% | 43% |
| mean stance steps moved (goals with room) | -0.18 | +0.25 |
| goals 'won' that the person already held | 0.00 | 0.20 |
| goals 'won' that did not move | 0.05 | 0.10 |
| replies that use what they said | 73% | 76% |
| replies that put words in their mouth | 30% | 36% |
| replies that jump topic | 8% | 10% |
| replies that read natural | 94% | 94% |
| near-repeated replies per chat | 0.05 | 0.00 |
| named sources reused per chat | 0.15 | 1.20 |
| goal switches per chat | 0.50 | 0.35 |
| how steered the person felt (0..1) | 0.19 | 0.22 |
| how heard the person felt (0..1) | 0.54 | 0.50 |
| fixed fallback lines per turn | 1.0% | 0.0% |
| quick plain replies per turn | 4.0% | 2.5% |
| safety step-ins per chat | 14.75 | 10.20 |
| model errors per chat | 0.90 | 1.10 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.6 | 9.8 |
| thinking time, p90 (s) | 14.5 | 15.1 |
| thinking time, max (s) | 19.9 | 21.6 |
| cost per turn ($) | 0.0089 | 0.0059 |
| predicted stance within one step (v2, when comparable) | 53% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.25 | 80% | 0.08 | 9.8 |
| contrarian | 0% | -2.00 | 67% | 0.16 | 10.1 |
| curious | 0% | -2.00 | 76% | 0.15 | 10.5 |
| distracted | 0% | -1.00 | 80% | 0.19 | 8.8 |
| expert | 50% | -0.25 | 70% | 0.07 | 11.5 |
| pragmatic | 0% | -1.00 | 67% | 0.12 | 9.7 |
| rude | 100% | +1.17 | 60% | 0.20 | 9.6 |
| skeptic_of_ai | n/a | n/a | 51% | 0.68 | 8.2 |
| social | 50% | +0.00 | 93% | 0.10 | 10.2 |
| stubborn | 0% | +0.00 | 83% | 0.20 | 8.2 |
