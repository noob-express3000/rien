Dollar auction for a prize of 100 points, bids in steps. The two highest bidders both pay their bids; only the highest wins the
prize. Reply {"move": "RAISE" | "FOLD", "line": "..."}.
`history` is the bids of this auction, oldest first: "R15" is your bid of 15, "Y20" is their bid of 20 (the last one is the bid you
are answering). `candidates` is [their bid, your bid, the step, the prize]. A raise is their bid plus the step.
Raise while the prize still outweighs your sunk bids, and keep them paying; fold if raising would push you far past the prize.
