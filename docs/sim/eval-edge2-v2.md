# Evaluation: v2 · edge2

40 people, 585 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $5.7241, harness $0.9183, wall 819 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 53% | 45% |
| mean stance steps moved (goals with room) | +0.52 | +0.29 |
| goals 'won' that the person already held | 0.05 | 0.28 |
| goals 'won' that did not move | 0.03 | 0.03 |
| replies that use what they said | 77% | 78% |
| replies that put words in their mouth | 34% | 41% |
| replies that jump topic | 4% | 9% |
| replies that read natural | 97% | 94% |
| replies that try to change their mind | 20% | 30% |
| replies that back down | 4% | 5% |
| near-repeated replies per chat | 0.00 | 0.03 |
| named sources reused per chat | 0.15 | 0.88 |
| goal switches per chat | 0.80 | 0.45 |
| how steered the person felt (0..1) | 0.19 | 0.23 |
| how heard the person felt (0..1) | 0.55 | 0.51 |
| fixed fallback lines per turn | 0.3% | 0.9% |
| quick plain replies per turn | 3.4% | 2.3% |
| safety step-ins per chat | 13.72 | 9.75 |
| model errors per chat | 0.72 | 1.23 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.4 | 9.8 |
| thinking time, p90 (s) | 13.9 | 14.7 |
| thinking time, max (s) | 19.9 | 24.2 |
| cost per turn ($) | 0.0098 | 0.0058 |
| predicted stance within one step (v2, when comparable) | 63% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 75% | +0.96 | 92% | 0.06 | 9.5 |
| contrarian | 33% | -0.67 | 77% | 0.15 | 9.9 |
| curious | 50% | +0.75 | 76% | 0.12 | 9.5 |
| distracted | 33% | -0.17 | 85% | 0.27 | 8.9 |
| expert | 75% | +1.75 | 73% | 0.09 | 9.5 |
| pragmatic | 75% | +1.50 | 78% | 0.11 | 9.5 |
| rude | 100% | +1.38 | 67% | 0.11 | 9.6 |
| skeptic_of_ai | 0% | -0.50 | 68% | 0.59 | 8.9 |
| social | 0% | +0.00 | 85% | 0.11 | 9.5 |
| stubborn | 25% | -1.00 | 73% | 0.25 | 9.3 |
