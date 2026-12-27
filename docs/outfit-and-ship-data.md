# Outfit and ship data attributes

Outfits are defined in `outfits/*.mare`; ship classes are defined in `ships/*.mare`.

## Negative numeric attributes

Numeric outfit attributes may be negative. In particular, a negative `space` value frees that amount of fitting capacity instead of consuming it. This also applies to the numeric fitting properties and pricing parameters read from outfit data. Structural fields such as `install_limit` remain positive counts, and boolean fields remain booleans.

## Weekly running costs

Every outfit definition supports an optional top-level `costs` value, measured in gold per in-game week. Every ship class supports the same optional value inside its `stats` object. The project data includes `costs: 0` by default; omitted values are also treated as zero.

- A positive value is paid by the player each week.
- A negative value is income paid to the player each week.
- Outfit costs are multiplied by the number installed: each refit level, each installed customisation, and each cannon pair.
- Ship-class costs are charged once for each owned, afloat ship, including the flagship and personal escorts.
- A ship's installed-outfit costs are added to its ship-class cost.

Weekly charges are processed on the same in-game week boundary as crew wages. If the player cannot cover the net charge, the unpaid balance is saved as outfit/ship cost debt and retried the following week. Negative costs offset that balance first; any surplus is credited to the player's gold. Older saves without this debt field load with a zero balance.
