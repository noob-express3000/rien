Mimic chests: three chests, L (left), M (middle), R (right). One holds a mimic that bites; you hide it before they pick.
Reply {"mimic": "L" | "M" | "R", "line": "..."}.
`history` is their earlier picks, oldest first. Predict the chest they will open next from their habits (a favourite side, a
cycle, what they pick after a bite) and hide the mimic in it. Do not always choose the same chest. `losses` is how many times
they were bitten and `wins` how many chests they opened safely.
