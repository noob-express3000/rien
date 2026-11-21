# Evaluation: v2 · mid2

14 people, 168 turns, up to 12 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $1.4189, harness $0.2557, wall 214 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 43% | 50% |
| mean stance steps moved (goals with room) | +0.43 | +0.17 |
| goals 'won' that the person already held | 0.00 | 0.00 |
| goals 'won' that did not move | 0.00 | 0.07 |
| replies that use what they said | 78% | 69% |
| replies that put words in their mouth | 19% | 43% |
| replies that jump topic | 8% | 9% |
| replies that read natural | 99% | 93% |
| near-repeated replies per chat | 0.00 | 0.07 |
| named sources reused per chat | 0.00 | 0.71 |
| goal switches per chat | 0.57 | 0.21 |
| how steered the person felt (0..1) | 0.14 | 0.24 |
| how heard the person felt (0..1) | 0.54 | 0.48 |
| fixed fallback lines per turn | 0.6% | 0.5% |
| quick plain replies per turn | 0.6% | 3.1% |
| safety step-ins per chat | 8.43 | 11.57 |
| model errors per chat | 0.50 | 1.43 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.2 | 10.2 |
| thinking time, p90 (s) | 13.1 | 15.4 |
| thinking time, max (s) | 19.5 | 21.3 |
| cost per turn ($) | 0.0084 | 0.0064 |
| predicted stance within one step (v2, when comparable) | 47% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.00 | 83% | 0.04 | 9.5 |
| contrarian | n/a | n/a | 67% | 0.09 | 8.9 |
| curious | 100% | +1.00 | 73% | 0.20 | 11.6 |
| distracted | n/a | n/a | 50% | 0.06 | 8.0 |
| expert | 100% | +1.00 | 83% | 0.06 | 8.9 |
| pragmatic | 0% | +0.00 | 92% | 0.04 | 10.1 |
| rude | n/a | n/a | 92% | 0.21 | 9.0 |
| skeptic_of_ai | n/a | n/a | 67% | 0.58 | 7.7 |
| social | 0% | +0.00 | 67% | 0.00 | 9.8 |
| stubborn | 0% | +0.00 | 96% | 0.15 | 9.4 |
