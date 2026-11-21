# Evaluation: v2 · mid1

14 people, 159 turns, up to 12 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $1.3844, harness $0.257, wall 160 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 50% | 50% |
| mean stance steps moved (goals with room) | +0.67 | +0.17 |
| goals 'won' that the person already held | 0.00 | 0.00 |
| goals 'won' that did not move | 0.00 | 0.07 |
| replies that use what they said | 69% | 69% |
| replies that put words in their mouth | 29% | 43% |
| replies that jump topic | 12% | 9% |
| replies that read natural | 98% | 93% |
| near-repeated replies per chat | 0.00 | 0.07 |
| named sources reused per chat | 0.14 | 0.71 |
| goal switches per chat | 0.29 | 0.21 |
| how steered the person felt (0..1) | 0.13 | 0.24 |
| how heard the person felt (0..1) | 0.53 | 0.48 |
| fixed fallback lines per turn | 0.0% | 0.5% |
| quick plain replies per turn | 1.9% | 3.1% |
| safety step-ins per chat | 9.43 | 11.57 |
| model errors per chat | 0.50 | 1.43 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 8.7 | 10.2 |
| thinking time, p90 (s) | 11.3 | 15.4 |
| thinking time, max (s) | 17.4 | 21.3 |
| cost per turn ($) | 0.0087 | 0.0064 |
| predicted stance matched (v2) | 4% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | n/a | n/a | 75% | 0.07 | 8.9 |
| contrarian | 0% | +0.00 | 79% | 0.18 | 8.6 |
| curious | 50% | +1.50 | 71% | 0.14 | 9.4 |
| distracted | n/a | n/a | 58% | 0.05 | 8.3 |
| expert | n/a | n/a | 83% | 0.12 | 8.9 |
| pragmatic | n/a | n/a | 92% | 0.02 | 8.7 |
| rude | n/a | n/a | 58% | 0.09 | 8.7 |
| skeptic_of_ai | n/a | n/a | 0% | 0.30 | 8.1 |
| social | 100% | +2.00 | 92% | 0.10 | 8.7 |
| stubborn | 50% | -0.50 | 62% | 0.20 | 8.3 |
