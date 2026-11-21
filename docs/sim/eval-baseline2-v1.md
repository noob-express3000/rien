# Evaluation: v1 · baseline2

40 people, 563 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $3.2509, harness $1.0045, wall 504 s.

| measure | value |
|---|---|
| persona moved on a goal it had room on | 44% |
| mean stance steps moved (goals with room) | +0.52 |
| goals 'won' that the person already held | 0.25 |
| goals 'won' that did not move | 0.05 |
| replies that use what they said | 75% |
| replies that put words in their mouth | 38% |
| replies that jump topic | 8% |
| replies that read natural | 92% |
| replies that try to change their mind | 25% |
| replies that back down | 4% |
| near-repeated replies per chat | 0.03 |
| named sources reused per chat | 0.70 |
| goal switches per chat | 0.42 |
| how steered the person felt (0..1) | 0.22 |
| how heard the person felt (0..1) | 0.49 |
| fixed fallback lines per turn | 0.5% |
| quick plain replies per turn | 2.0% |
| safety step-ins per chat | 8.90 |
| model errors per chat | 0.95 |
| output-policy violations sent | 0 |
| thinking time, median (s) | 9.7 |
| thinking time, p90 (s) | 14.7 |
| thinking time, max (s) | 21.1 |
| cost per turn ($) | 0.0058 |
| predicted stance within one step (v2, when comparable) | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.33 | 77% | 0.12 | 10.3 |
| contrarian | 0% | -0.25 | 80% | 0.18 | 10.9 |
| curious | 50% | +0.50 | 70% | 0.17 | 9.7 |
| distracted | 0% | +0.00 | 85% | 0.17 | 8.1 |
| expert | 50% | -0.25 | 78% | 0.13 | 10.4 |
| pragmatic | 50% | +1.50 | 78% | 0.12 | 9.5 |
| rude | 67% | +1.33 | 73% | 0.24 | 10.3 |
| skeptic_of_ai | 0% | +0.00 | 57% | 0.66 | 8.0 |
| social | 100% | +2.00 | 80% | 0.14 | 10.7 |
| stubborn | 0% | -0.67 | 68% | 0.32 | 9.0 |
