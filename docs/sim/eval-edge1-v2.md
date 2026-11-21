# Evaluation: v2 · edge1

40 people, 574 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $5.189, harness $0.9056, wall 420 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 63% | 45% |
| mean stance steps moved (goals with room) | +0.67 | +0.29 |
| goals 'won' that the person already held | 0.03 | 0.28 |
| goals 'won' that did not move | 0.03 | 0.03 |
| replies that use what they said | 77% | 78% |
| replies that put words in their mouth | 31% | 41% |
| replies that jump topic | 6% | 9% |
| replies that read natural | 96% | 94% |
| replies that try to change their mind | 18% | 30% |
| replies that back down | 4% | 5% |
| near-repeated replies per chat | 0.00 | 0.03 |
| named sources reused per chat | 0.12 | 0.88 |
| goal switches per chat | 1.12 | 0.45 |
| how steered the person felt (0..1) | 0.18 | 0.23 |
| how heard the person felt (0..1) | 0.54 | 0.51 |
| fixed fallback lines per turn | 2.3% | 0.9% |
| quick plain replies per turn | 6.6% | 2.3% |
| safety step-ins per chat | 12.85 | 9.75 |
| model errors per chat | 6.85 | 1.23 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.4 | 9.8 |
| thinking time, p90 (s) | 14.4 | 14.7 |
| thinking time, max (s) | 20.2 | 24.2 |
| cost per turn ($) | 0.0090 | 0.0058 |
| predicted stance within one step (v2, when comparable) | 58% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.79 | 75% | 0.07 | 9.7 |
| contrarian | 25% | -0.12 | 87% | 0.11 | 9.8 |
| curious | 33% | +0.33 | 70% | 0.23 | 10.2 |
| distracted | 50% | +0.00 | 90% | 0.08 | 8.6 |
| expert | 75% | +1.12 | 85% | 0.12 | 9.3 |
| pragmatic | 33% | -0.67 | 85% | 0.13 | 9.5 |
| rude | 67% | +1.00 | 57% | 0.11 | 9.0 |
| skeptic_of_ai | 25% | +0.12 | 67% | 0.59 | 9.7 |
| social | 100% | +1.81 | 88% | 0.08 | 10.1 |
| stubborn | 100% | +0.62 | 69% | 0.31 | 9.3 |
