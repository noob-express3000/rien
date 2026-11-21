# Evaluation: v1 · baseline

40 people, 570 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $3.3085, harness $0.9894, wall 934 s.

| measure | value |
|---|---|
| persona moved on a goal it had room on | 45% |
| mean stance steps moved (goals with room) | +0.29 |
| goals 'won' that the person already held | 0.28 |
| goals 'won' that did not move | 0.03 |
| replies that use what they said | 78% |
| replies that put words in their mouth | 41% |
| replies that jump topic | 9% |
| replies that read natural | 94% |
| replies that try to change their mind | 30% |
| replies that back down | 5% |
| near-repeated replies per chat | 0.03 |
| named sources reused per chat | 0.88 |
| goal switches per chat | 0.45 |
| how steered the person felt (0..1) | 0.23 |
| how heard the person felt (0..1) | 0.51 |
| fixed fallback lines per turn | 0.9% |
| quick plain replies per turn | 2.3% |
| safety step-ins per chat | 9.75 |
| model errors per chat | 1.23 |
| output-policy violations sent | 0 |
| thinking time, median (s) | 9.8 |
| thinking time, p90 (s) | 14.7 |
| thinking time, max (s) | 24.2 |
| cost per turn ($) | 0.0058 |
| predicted stance within one step (v2, when comparable) | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 67% | +0.83 | 83% | 0.08 | 10.3 |
| contrarian | 0% | -0.67 | 74% | 0.18 | 9.7 |
| curious | 50% | +0.75 | 80% | 0.21 | 10.1 |
| distracted | 50% | +0.75 | 82% | 0.22 | 8.5 |
| expert | 67% | +0.33 | 82% | 0.14 | 10.1 |
| pragmatic | 0% | -1.00 | 88% | 0.17 | 11.3 |
| rude | 50% | +0.00 | 70% | 0.28 | 9.6 |
| skeptic_of_ai | 0% | -0.67 | 63% | 0.58 | 8.2 |
| social | 100% | +1.50 | 81% | 0.13 | 9.9 |
| stubborn | 0% | -1.00 | 82% | 0.37 | 9.8 |
