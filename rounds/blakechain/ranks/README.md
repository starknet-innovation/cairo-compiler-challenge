# Six comparisons for one WOTS digit

Plan before measurement. The chain experiment leaves 31,410 steps in
WOTS code. Compare a monotone search in padded constant rows to Jezero
43eb5c4cd on compiler 953a81ec1 and to the same simulated chain. The
goal is fewer checked loop updates with unchanged wire data, rank,
digit order and rejection behavior. Insert 63 zeroes before each
cumulative row and repeat the final value up to width minus one times.
Probe powers of two from 32 through 1, retaining a candidate exactly
when its tail contains the target. Test first and last rank of each
feasible interval, all four real signatures and failures. Report the
extra class size and gas. This is a source experiment against a fixed
compiler, separate from automatic compiler savings.
