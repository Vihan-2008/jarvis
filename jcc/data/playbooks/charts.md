# Charts

1. Write the sentence the chart should prove: "Rent rose twice as fast as pay." It becomes the title. No sentence, no chart: give the number or a small table.
2. Choose by what is compared:
   - over time: a line (few dates: columns); amounts between things: horizontal bars, sorted;
   - parts of a whole: one stacked bar; a pie only for two or three parts;
   - spread: a histogram, a box or dots; two measures: a scatter;
   - before and after: two dots joined by a line; many series: small charts side by side with the same axes.
3. Be honest. Bars start at zero; lines need not, but say so. No second y axis: use two charts. Say the unit, the period and the source where you know them; what you do not know goes in your report, not on the chart. Show gaps as gaps. Give rates per person when groups differ in size. Show uncertainty when there is some.

Look:
- Grey for context and one strong colour for what the title says. Up to about five categories by colour, always in the same order and the same colour in every chart. Ordered values get one hue from light to dark; values around a middle get two.
- Never red against green alone. Contrast at least 3 to 1 against the background; check both light and dark.
- Name lines at their end instead of in a legend, and write the values on the marks when there are few (up to about a dozen). Few grid lines, light. No 3D, no shadows, no gradient that means nothing.
- Round the axis marks (0, 50, 100) and write 1.2M, not 1,200,000. Dates in words. `tabular-nums` in tables.
- Text at least 12 px at the size shown. Horizontal labels: if they do not fit, turn the chart.

In an app (a single small chart needs only the first of these):
- Hover shows the exact value, and so does the keyboard and a tap. Give the numbers as a table too, and a sentence for screen readers.
- Design for no data, one point, a huge outlier, negative numbers, long names and loading. Keep the size fixed so that nothing jumps.
- On a phone, fewer marks and labels, not a smaller picture.
- More than a few thousand points: group them first, or draw on canvas. Do the sums on the server.

A dashboard answers "is it all right, and if not, where?": at the top three to five numbers, each with what it is compared with; then the trend; then the detail. Leave out what nobody would act on.

Check: work out two or three of the drawn values by hand from the raw data. Look at the picture at the size it will have. Can somebody say the title's sentence after five seconds?
