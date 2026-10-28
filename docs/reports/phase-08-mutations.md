# Phase 8 mutation check

Written by `python -m tests.acceptance.mutations --report`. One rule is broken at a
time in the pricing snapshot of every case (test-only hook) or by patching one
function; a mutation is caught when at least one acceptance case fails.

| Mutation | Cases that fail | Caught |
|---|---|---|
| Diesel band 1.600-1.650: 11.5 % -> 12 % | REQ-0001, REQ-0002, REQ-0003, REQ-0004, REQ-0005, REQ-0006, REQ-0007, REQ-0008, REQ-0009, REQ-0010, REQ-0011, REQ-0012, REQ-0013, REQ-0014, REQ-0015, REQ-0016, REQ-0017, REQ-0018, REQ-0019, REQ-0020, REQ-0021, REQ-0022, REQ-0023, REQ-0024, REQ-0025, REQ-0026, REQ-0028, REQ-0031, REQ-0032 (29) | yes |
| CBM_TO_KG 250 -> 300 kg per m3 | REQ-0007, REQ-0010 (2) | yes |
| Margin floor GROUPAGE 12 % -> 25 % | REQ-0001, REQ-0002, REQ-0005, REQ-0007, REQ-0008, REQ-0009, REQ-0010, REQ-0014, REQ-0015, REQ-0016, REQ-0017, REQ-0018, REQ-0019, REQ-0020, REQ-0021, REQ-0024, REQ-0025, REQ-0026, REQ-0028, REQ-0031 (20) | yes |
| Island surcharge removed | REQ-0015 (1) | yes |
| Guest gets an 8 % discount | REQ-0003, REQ-0013 (2) | yes |
