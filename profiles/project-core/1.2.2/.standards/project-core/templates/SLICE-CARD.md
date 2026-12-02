# <S#> · <repo or area> · <title>

- **Parent:** <slice id, and whether its PR must be MERGED first>
- **Owned paths:** <files this slice may change. Anything else goes in a new card.>
- **Inputs:** <files and manifest ids it reads>

## Steps
1. <step>
2. <step>

## RED
<the failing test or check to run and paste before the fix: command, expected failure>

## Accept
- <observable result 1>
- <observable result 2>
- Gate green: `node .standards/check.mjs`
- LOG entry appended

## STOP
<conditions that end the slice early, and what to report>
