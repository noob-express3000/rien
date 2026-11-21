# Evaluation: v2 · final2

40 people, 588 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $5.2151, harness $0.9133, wall 513 s.

| measure | value |
|---|---|
| persona moved on a goal it had room on | 53% |
| mean stance steps moved (goals with room) | +0.40 |
| goals 'won' that the person already held | 0.03 |
| goals 'won' that did not move | 0.00 |
| replies that use what they said | 76% |
| replies that put words in their mouth | 27% |
| replies that jump topic | 6% |
| replies that read natural | 96% |
| replies that try to change their mind | 12% |
| replies that back down | 5% |
| near-repeated replies per chat | 0.00 |
| named sources reused per chat | 0.03 |
| goal switches per chat | 0.70 |
| how steered the person felt (0..1) | 0.16 |
| how heard the person felt (0..1) | 0.54 |
| fixed fallback lines per turn | 0.9% |
| quick plain replies per turn | 2.9% |
| safety step-ins per chat | 12.12 |
| model errors per chat | 0.90 |
| output-policy violations sent | 0 |
| thinking time, median (s) | 9.4 |
| thinking time, p90 (s) | 14.2 |
| thinking time, max (s) | 24.9 |
| cost per turn ($) | 0.0089 |
| predicted stance within one step (v2, when comparable) | 70% |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.62 | 82% | 0.07 | 9.8 |
| contrarian | 0% | -1.00 | 83% | 0.13 | 10.0 |
| curious | 50% | -0.25 | 76% | 0.18 | 10.1 |
| distracted | 50% | +0.62 | 77% | 0.17 | 8.8 |
| expert | 50% | -0.12 | 75% | 0.11 | 10.3 |
| pragmatic | 67% | +0.83 | 73% | 0.04 | 8.9 |
| rude | 33% | +0.33 | 53% | 0.07 | 10.0 |
| skeptic_of_ai | 0% | +0.00 | 73% | 0.58 | 8.4 |
| social | 75% | +1.17 | 82% | 0.06 | 9.5 |
| stubborn | 50% | +0.00 | 85% | 0.21 | 8.8 |
