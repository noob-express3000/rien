# Evaluation: v1 · baseline

40 people, 570 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $3.3085, harness $0.9894, wall 934 s.

| measure | value |
|---|---|
| persona moved on a goal it had room on | 60% |
| mean stance steps moved (goals with room) | +0.53 |
| goals 'won' that the person already held | 0.10 |
| goals 'won' that did not move | 0.03 |
| replies that use what they said | 74% |
| replies that put words in their mouth | 35% |
| replies that jump topic | 9% |
| replies that read natural | 96% |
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
| predicted stance matched (v2) | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 50% | +1.00 | 86% | 0.08 | 10.3 |
| contrarian | 0% | +0.00 | 64% | 0.18 | 9.7 |
| curious | 100% | +2.00 | 68% | 0.21 | 10.1 |
| distracted | 100% | +2.00 | 87% | 0.22 | 8.5 |
| expert | 100% | +0.00 | 85% | 0.14 | 10.1 |
| pragmatic | 0% | -1.00 | 80% | 0.17 | 11.3 |
| rude | 50% | +0.00 | 62% | 0.28 | 9.6 |
| skeptic_of_ai | 0% | -2.00 | 52% | 0.58 | 8.2 |
| social | 100% | +1.67 | 83% | 0.13 | 9.9 |
| stubborn | 0% | -2.00 | 73% | 0.37 | 9.8 |
