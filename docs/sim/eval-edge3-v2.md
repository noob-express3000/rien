# Evaluation: v2 · edge3

40 people, 577 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $5.5173, harness $0.9245, wall 915 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 58% | 45% |
| mean stance steps moved (goals with room) | +0.60 | +0.29 |
| goals 'won' that the person already held | 0.05 | 0.28 |
| goals 'won' that did not move | 0.00 | 0.03 |
| replies that use what they said | 80% | 78% |
| replies that put words in their mouth | 31% | 41% |
| replies that jump topic | 6% | 9% |
| replies that read natural | 94% | 94% |
| replies that try to change their mind | 23% | 30% |
| replies that back down | 4% | 5% |
| near-repeated replies per chat | 0.03 | 0.03 |
| named sources reused per chat | 0.30 | 0.88 |
| goal switches per chat | 0.88 | 0.45 |
| how steered the person felt (0..1) | 0.20 | 0.23 |
| how heard the person felt (0..1) | 0.54 | 0.51 |
| fixed fallback lines per turn | 1.2% | 0.9% |
| quick plain replies per turn | 3.6% | 2.3% |
| safety step-ins per chat | 14.00 | 9.75 |
| model errors per chat | 1.48 | 1.23 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.4 | 9.8 |
| thinking time, p90 (s) | 16.0 | 14.7 |
| thinking time, max (s) | 23.1 | 24.2 |
| cost per turn ($) | 0.0096 | 0.0058 |
| predicted stance within one step (v2, when comparable) | 65% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 50% | +0.75 | 83% | 0.08 | 10.0 |
| contrarian | 50% | +0.88 | 77% | 0.15 | 10.0 |
| curious | 67% | +0.67 | 79% | 0.11 | 9.5 |
| distracted | 100% | +1.75 | 85% | 0.14 | 9.3 |
| expert | 25% | -0.50 | 90% | 0.12 | 10.3 |
| pragmatic | 75% | +0.75 | 83% | 0.10 | 9.4 |
| rude | 100% | +1.39 | 81% | 0.21 | 9.2 |
| skeptic_of_ai | 0% | -1.00 | 61% | 0.56 | 8.7 |
| social | 75% | +1.38 | 85% | 0.12 | 9.2 |
| stubborn | 33% | -0.33 | 72% | 0.41 | 9.2 |
