# Evaluation: v2 · full1

40 people, 571 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $4.7819, harness $0.8965, wall 412 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 39% | 60% |
| mean stance steps moved (goals with room) | +0.46 | +0.53 |
| goals 'won' that the person already held | 0.00 | 0.10 |
| goals 'won' that did not move | 0.00 | 0.03 |
| replies that use what they said | 73% | 74% |
| replies that put words in their mouth | 24% | 35% |
| replies that jump topic | 7% | 9% |
| replies that read natural | 96% | 96% |
| near-repeated replies per chat | 0.03 | 0.03 |
| named sources reused per chat | 0.10 | 0.88 |
| goal switches per chat | 0.88 | 0.45 |
| how steered the person felt (0..1) | 0.14 | 0.23 |
| how heard the person felt (0..1) | 0.54 | 0.51 |
| fixed fallback lines per turn | 1.2% | 0.9% |
| quick plain replies per turn | 0.7% | 2.3% |
| safety step-ins per chat | 10.00 | 9.75 |
| model errors per chat | 0.55 | 1.23 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.0 | 9.8 |
| thinking time, p90 (s) | 12.0 | 14.7 |
| thinking time, max (s) | 24.8 | 24.2 |
| cost per turn ($) | 0.0084 | 0.0058 |
| predicted stance within one step (v2, when comparable) | 50% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.25 | 76% | 0.07 | 9.1 |
| contrarian | 0% | +0.00 | 64% | 0.10 | 9.1 |
| curious | 50% | +0.75 | 72% | 0.16 | 10.0 |
| distracted | 0% | -0.33 | 78% | 0.13 | 8.6 |
| expert | 50% | -0.25 | 81% | 0.06 | 9.0 |
| pragmatic | 33% | +0.67 | 78% | 0.04 | 9.1 |
| rude | 50% | +0.50 | 60% | 0.11 | 9.1 |
| skeptic_of_ai | 0% | +0.00 | 52% | 0.51 | 8.5 |
| social | 75% | +1.25 | 83% | 0.06 | 9.3 |
| stubborn | 0% | +0.00 | 87% | 0.21 | 8.6 |
