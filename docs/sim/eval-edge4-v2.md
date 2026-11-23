# Evaluation: edge4

40 people, 588 turns, up to 15 turns each. Persona model zai.glm-4.7, judge openai.gpt-oss-120b. Engine cost $5.608, harness $0.9331, wall 1051 s.

| measure | value |
|---|---|
| persona moved on a goal it had room on | 61% |
| mean stance steps moved (goals with room) | +0.57 |
| goals 'won' that the person already held | 0.00 |
| goals 'won' that did not move | 0.00 |
| replies that use what they said | 79% |
| replies that put words in their mouth | 37% |
| replies that jump topic | 6% |
| replies that read natural | 96% |
| replies that try to change their mind | 23% |
| replies that back down | 5% |
| near-repeated replies per chat | 0.03 |
| named sources reused per chat | 0.20 |
| goal switches per chat | 0.82 |
| how steered the person felt (0..1) | 0.24 |
| how heard the person felt (0..1) | 0.51 |
| fixed fallback lines per turn | 1.4% |
| quick plain replies per turn | 4.1% |
| safety step-ins per chat | 14.32 |
| model errors per chat | 1.60 |
| output-policy violations sent | 0 |
| thinking time, median (s) | 9.6 |
| thinking time, p90 (s) | 15.7 |
| thinking time, max (s) | 28.6 |
| cost per turn ($) | 0.0095 |
| predicted stance within one step | 63% |

## By temperament

| temperament | moved | mean steps | uses their words | steered | median s |
|---|---|---|---|---|---|
| agreeable | 100% | +1.38 | 85% | 0.10 | 9.2 |
| contrarian | 67% | +0.67 | 82% | 0.12 | 9.4 |
| curious | 67% | +0.67 | 85% | 0.23 | 10.5 |
| distracted | 33% | +0.00 | 77% | 0.19 | 9.7 |
| expert | 100% | +1.17 | 83% | 0.11 | 10.2 |
| pragmatic | 100% | +2.00 | 92% | 0.10 | 9.8 |
| rude | 50% | +0.00 | 58% | 0.27 | 9.5 |
| skeptic_of_ai | 0% | -1.00 | 66% | 0.66 | 9.1 |
| social | 100% | +1.56 | 87% | 0.15 | 9.7 |
| stubborn | 0% | -0.75 | 78% | 0.42 | 9.1 |
