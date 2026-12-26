# Figures that carry an argument

## Plan before plotting
Write in the task folder:

- the question the figure answers and the one sentence it must support
- what would overturn that sentence, and whether the figure would show it
- for each panel: its job, its comparison, its data file

Useful jobs: show the setup; the main effect; the comparison or control; what drives it; whether it holds in other groups or with another measure; where it fails. Two panels with the same job under different metrics are one panel and a supplement. Cover a panel with your hand: if the argument does not suffer, move it out.

Plan by claims, not by tables. Several tables that answer one question make one figure. When the comparison is within pairs, draw the pairs or their differences.

## What each chart must state

| Chart | It needs |
|---|---|
| Bars | Individual points when units are few; what the bar and the line on it are |
| Box | Centre, box, whiskers and how outliers are shown |
| Violin or density | The independent units, so that thousands of cells do not look like thousands of patients |
| Time course | Whether the same units are followed, and how many remain at each time |
| Survival | Number at risk, censoring marks, time origin |
| Heat map | Scaling, clustering method, how the rows were picked, colour range |
| Scatter with a line | Coefficient with interval, number of units, whether the line describes or predicts |
| Forest | Effect measure, direction of benefit, weights |
| Image | Scale bar, how it was chosen, what was adjusted, and the measurement over all samples |

## Legend
It must be understood without the text: a short title; what each panel shows; symbols and colours; n **and what one n is**; centre and spread; test, whether paired, correction, exact p or the thresholds behind any stars; where the source data are. Present tense for what is seen, past tense for what was done. Interpretation belongs in the text. Leave `[NEEDED: ...]` for a missing fact.

## Large data
Do not drop points to make a plot easier. Use density, bins or a raster layer, and state the rule. If anything is left out, note the counts before and after.

## Final check
Open the exported file at print size.
1. Text readable, nothing cut off or overlapping, panels aligned, letters in order
2. Same colour, name and order for the same thing in every figure
3. Axis units there; broken, log or double axes marked; nothing exaggerated by the range
4. Values read from the figure agree with the table and the text
5. Format, size and fonts follow the destination's current instructions, checked at its site
