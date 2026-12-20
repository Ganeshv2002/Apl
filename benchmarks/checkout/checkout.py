import sys

subtotal, member = map(int, sys.argv[1:])
assert 0 <= subtotal <= 100_000_000
assert member in (0, 1)

discount = subtotal // 10 if member == 1 else 0
net = subtotal - discount
total = net + (0 if net >= 5000 else 499)
assert 0 <= total <= subtotal + 499
print(total)
