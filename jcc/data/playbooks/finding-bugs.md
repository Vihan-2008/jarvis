# Finding and fixing a bug

1. **Make it happen.** Get the smallest steps that show it, and write them as a failing test if you can. If it cannot be made to happen, collect more (logs, versions, data, time of day) before changing code. Say so if that is where it ends.
2. **Read the message fully**, from the first error and not the last, down to the first line in the project's own code. Look at what it says, not at what you expect.
3. **Ask what changed.** `git log` for the files, new package versions, settings, data. If it worked before, `git bisect` with the failing test finds the change without guessing.
4. **Halve it.** Look at the values in the middle of the way: right or wrong there? Go on in that half. Print or log real values; do not assume them.
5. **One guess at a time**, written as "if this is the cause, then I will see X". Check X before fixing anything. After three wrong guesses, stop and list what you know for certain: usually one of the things you were sure of is false.
6. **Fix the cause.** An added null check, a wider `except`, a longer wait or a retry mostly hides it. Ask how the wrong value could come about at all, and look for the same mistake elsewhere: search for the pattern, and check every caller of what you change.
7. **Prove it.** The failing test passes, all others still do, and the first steps by hand give the right thing. Take the fix out once to see the test fail.

Frequent causes when nothing makes sense: you are running other code than you are reading (an old build, a cache, another copy, another environment); two things at once; time zones and month ends; empty, one, or repeated; text encoding, line endings and case in file names; floating point; a shared list changed by somebody else; an error swallowed further up.

It fails only sometimes: run it many times, note what differs, suspect order, time, shared state and the network. Make it fail reliably before you fix it.

Take out what you added for looking. Report the cause in one sentence, the fix, how it was proved, and anything similar you found and left.
