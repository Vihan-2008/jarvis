# Making something faster

1. Say what is slow for a person, and measure that: the time from the press to the result, on real amounts of data, several times. Write down the middle value and the slow ones (95th percentile). Without a number before there is no result after.
2. Find where the time goes with a profiler or timestamps, not by reading. Time is nearly always waiting: the network, the database, the disk, a lock. Only then the processor.
3. Fix the largest part. Something that takes 3% of the time cannot make it faster by more than 3%.

In the order that usually pays:
- **Do not do it**: work nobody sees, the same thing twice, fields nobody uses, a check on every keystroke.
- **Do it once for all**: a query inside a loop becomes one query with a join or `IN`; many small requests become one.
- **Index** the columns that slow queries filter, join and sort by. Look at `EXPLAIN` before and after. An unused index slows writing.
- **At the same time**: independent waits run together, with a limit on how many.
- **Later**: what the person need not wait for goes to the background; show the first part at once.
- **Keep the answer**: only for what is asked often and changes seldom, with a stated moment when it is thrown away, a size limit, and the person's identity in the key if the answer is theirs. A cache without these is a future bug.
- **A better method**: a set instead of searching a list, a heap instead of sorting everything.
- **Small tricks in the language** last, only in the hot loop, only if measured.

On a page: the largest picture too big or loaded late; script that blocks the first view; work over 50 ms during a press; layout read and written in turns; everything drawn again for one change; long lists drawn in full. Test with a slowed processor and network.

Starting up: load heavy modules when first needed, not at the top; do not wait for the network before showing something.

Memory: watch it over many repeats. If it only grows, look for listeners, timers, caches and closed screens that are still held.

4. Measure again in the same way. Keep the change only if the difference is larger than the usual spread and the code is still clear. Undo what did not help.
5. Check the answer is still the same, also with nothing, with one, with very many and with two at once.

Report: before, after, how measured, what changed, and what it costs (memory, staleness, complexity).
