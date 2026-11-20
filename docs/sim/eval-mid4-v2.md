# Evaluation: v2 · mid4

20 people, 298 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $2.576, harness $0.4734, wall 218 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 31% | 43% |
| mean stance steps moved (goals with room) | +0.22 | +0.25 |
| goals 'won' that the person already held | 0.00 | 0.20 |
| goals 'won' that did not move | 0.00 | 0.10 |
| replies that use what they said | 76% | 76% |
| replies that put words in their mouth | 22% | 36% |
| replies that jump topic | 6% | 10% |
| replies that read natural | 96% | 94% |
| near-repeated replies per chat | 0.00 | 0.00 |
| named sources reused per chat | 0.35 | 1.20 |
| goal switches per chat | 0.30 | 0.35 |
| how steered the person felt (0..1) | 0.16 | 0.22 |
| how heard the person felt (0..1) | 0.54 | 0.50 |
| fixed fallback lines per turn | 1.7% | 0.0% |
| quick plain replies per turn | 0.0% | 2.5% |
| safety step-ins per chat | 12.35 | 10.20 |
| model errors per chat | 0.35 | 1.10 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.2 | 9.8 |
| thinking time, p90 (s) | 13.7 | 15.1 |
| thinking time, max (s) | 19.0 | 21.6 |
| cost per turn ($) | 0.0086 | 0.0059 |
| predicted stance within one step (v2, when comparable) | 43% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 50% | +1.00 | 93% | 0.05 | 9.1 |
| contrarian | 0% | -1.00 | 86% | 0.12 | 9.4 |
| curious | 0% | -1.00 | 62% | 0.10 | 9.8 |
| distracted | 0% | -1.00 | 93% | 0.16 | 9.0 |
| expert | 0% | -1.00 | 73% | 0.08 | 9.4 |
| pragmatic | 50% | +1.00 | 60% | 0.10 | 9.6 |
| rude | n/a | n/a | 77% | 0.06 | 9.1 |
| skeptic_of_ai | 100% | +1.00 | 54% | 0.62 | 8.4 |
| social | 100% | +2.75 | 83% | 0.11 | 9.2 |
| stubborn | 0% | +0.00 | 77% | 0.23 | 9.2 |
