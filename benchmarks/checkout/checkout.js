const assert = require("node:assert/strict");

const [subtotal, member] = process.argv.slice(2).map(Number);
assert(subtotal >= 0 && subtotal <= 100_000_000);
assert(member === 0 || member === 1);

const discount = member === 1 ? Math.floor(subtotal / 10) : 0;
const net = subtotal - discount;
const total = net + (net >= 5000 ? 0 : 499);
assert(total >= 0 && total <= subtotal + 499);
console.log(total);
