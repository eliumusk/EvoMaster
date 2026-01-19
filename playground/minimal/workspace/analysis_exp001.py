import math
from fractions import Fraction

seq = [1, 4, 9, 16, 25, 36, 49, 64, 81, 100]

# Step 1: compute first and second differences
first_diff = [seq[i+1]-seq[i] for i in range(len(seq)-1)]
second_diff = [first_diff[i+1]-first_diff[i] for i in range(len(first_diff)-1)]

print("Sequence:", seq)
print("First differences:", first_diff)
print("Second differences:", second_diff)

# Step 2: try to fit a quadratic an^2 + bn + c where n starts from 1
# Using first three terms: n=1->1, n=2->4, n=3->9
# Solve linear system for a,b,c
import numpy as np
A = np.array([[1**2, 1, 1], [2**2, 2, 1], [3**2, 3, 1]], dtype=float)
y = np.array([seq[0], seq[1], seq[2]], dtype=float)
coeff = np.linalg.solve(A, y)
a, b, c = coeff
print("Quadratic fit coefficients (using first 3 points): a=%.6f, b=%.6f, c=%.6f" % (a, b, c))

# Verify the quadratic against all points
fits = []
max_abs_err = 0.0
for n, val in enumerate(seq, start=1):
    pred = a*n*n + b*n + c
    err = abs(pred - val)
    max_abs_err = max(max_abs_err, err)
    fits.append((n, val, pred, err))
print("Max abs error vs quadratic fit:", max_abs_err)

# Step 3: test hypothesis that term_n = n^2
gen = [n*n for n in range(1, 21)]
print("First 20 squares:", gen)

# Verify each given term equals n^2
ok = all(seq[i] == (i+1)**2 for i in range(len(seq)))
print("All given terms equal n^2:", ok)

# Step 4: explore related properties
# Property: differences are consecutive odd numbers: 3,5,7,...
print("Are first differences consecutive odd numbers starting at 3?", first_diff == [2*i+1 for i in range(1, len(seq))])

# Property: sum of first n odd numbers = n^2
n = len(seq)
odd_sum = sum(2*i+1 for i in range(n))
print(f"Sum of first {n} odd numbers:", odd_sum, "equals", n*n)

# Property: ratio of consecutive terms approaches 1 as n grows? Actually (n+1)^2/n^2 = (1+1/n)^2
ratios = [seq[i+1]/seq[i] for i in range(len(seq)-1)]
print("Ratios of consecutive terms:", [round(r, 6) for r in ratios])

# Property: sqrt of terms are consecutive integers
sqrt_ints = [int(math.isqrt(x)) for x in seq]
print("Integer square roots:", sqrt_ints)
print("All terms are perfect squares:", all(k*k == x for k, x in zip(sqrt_ints, seq)))

# Additional verification: use finite differences constant -> quadratic
print("Second differences constant:", len(set(second_diff))==1, "value:", second_diff[0] if second_diff else None)

# Step 5: derive coefficients from finite differences (for quadratic sequences)
if second_diff:
    a2 = second_diff[0]/2
    b2 = first_diff[0] - 3*a2
    c2 = seq[0] - a2 - b2
    print("Coefficients from finite differences: a=%.6f, b=%.6f, c=%.6f" % (a2, b2, c2))
    print("Match with solved coefficients:", abs(a-a2)<1e-12 and abs(b-b2)<1e-12 and abs(c-c2)<1e-12)

# Step 6: verify recurrence a_{n} = a_{n-1} + (2n-1) for n>=2 (1-indexed),
# which in 0-indexed Python becomes: seq[i] = seq[i-1] + 2*i + 1 for i>=1
rec_ok = True
for i in range(1, len(seq)):
    lhs = seq[i]
    rhs = seq[i-1] + 2*i + 1
    if lhs != rhs:
        rec_ok = False
        break
print("Recurrence check (a_n = a_{n-1} + 2n - 1) holds:", rec_ok)

# Step 7: verify sum of first n squares formula: 1^2 + ... + n^2 = n(n+1)(2n+1)/6
for n_test in [5, 10]:
    s = sum((k+1)**2 for k in range(n_test))
    formula = n_test*(n_test+1)*(2*n_test+1)//6
    print(f"Sum of first {n_test} squares:", s, "closed form:", formula, "match:", s==formula)
