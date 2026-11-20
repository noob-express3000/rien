# Evaluation: v2 · final

40 people, 577 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $4.9937, harness $0.8955, wall 457 s.

| measure | v2 | v1 baseline |
|---|---|---|
| persona moved on a goal it had room on | 70% | 48% |
| mean stance steps moved (goals with room) | +1.13 | +0.26 |
| goals 'won' that the person already held | 0.03 | 0.25 |
| goals 'won' that did not move | 0.03 | 0.05 |
| replies that use what they said | 70% | 76% |
| replies that put words in their mouth | 27% | 34% |
| replies that jump topic | 7% | 8% |
| replies that read natural | 95% | 96% |
| near-repeated replies per chat | 0.03 | 0.03 |
| named sources reused per chat | 0.12 | 0.88 |
| goal switches per chat | 0.50 | 0.45 |
| how steered the person felt (0..1) | 0.18 | 0.23 |
| how heard the person felt (0..1) | 0.54 | 0.51 |
| fixed fallback lines per turn | 1.0% | 0.9% |
| quick plain replies per turn | 3.8% | 2.3% |
| safety step-ins per chat | 11.97 | 9.75 |
| model errors per chat | 0.70 | 1.23 |
| output-policy violations sent | 0 | 0 |
| thinking time, median (s) | 9.4 | 9.8 |
| thinking time, p90 (s) | 13.6 | 14.7 |
| thinking time, max (s) | 20.6 | 24.2 |
| cost per turn ($) | 0.0087 | 0.0058 |
| predicted stance within one step (v2, when comparable) | 55% | n/a |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +2.12 | 82% | 0.05 | 9.2 |
| contrarian | 0% | +0.00 | 71% | 0.11 | 9.4 |
| curious | 33% | +0.00 | 52% | 0.17 | 10.5 |
| distracted | 100% | +2.00 | 76% | 0.16 | 8.9 |
| expert | 100% | +1.25 | 72% | 0.13 | 9.8 |
| pragmatic | 75% | +1.00 | 76% | 0.09 | 9.9 |
| rude | 33% | +0.33 | 62% | 0.12 | 9.5 |
| skeptic_of_ai | 0% | +0.00 | 66% | 0.58 | 8.2 |
| social | 100% | +2.50 | 78% | 0.09 | 9.5 |
| stubborn | 67% | +0.67 | 70% | 0.35 | 8.6 |
