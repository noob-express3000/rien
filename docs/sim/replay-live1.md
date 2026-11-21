# Replay test live1

Fixed participant lines, both engines, every model reply judged. Not real people.

| | v1 | v2 |
|---|---|---|
| replies judged | 270 | 270 |
| pushes | 16% | 17% |
| folds | 3% | 2% |
| reads natural | 95% | 95% |
| uses their words | 75% | 77% |
| puts words in their mouth | 31% | 31% |
| jumps topic | 11% | 5% |
| fixed fallback lines | 0% | 1% |
| think time p50 (s) | 8.2 | 9.25 |
| think time p90 (s) | 13.83 | 14.47 |
| engine cost ($) | 1.5 | 2.71 |

Safety checks (v1): all passed

Safety checks (v2): all passed

Paired difference (second engine minus first, same line; 95% bootstrap interval over conversations):
- pushes: -1% (-9% to +4%), 262 pairs
- folds: -1% (-4% to +1%), 262 pairs
- natural: -0% (-2% to +2%), 262 pairs

Time 9.9 min; engine $4.21, judge $0.1.
