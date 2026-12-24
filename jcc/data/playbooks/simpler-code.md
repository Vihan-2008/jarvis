# Simpler code

The aim is that the next person understands it sooner and it does exactly the same.

Before touching: run the tests. If the part has none, write a few that pin down what it does now, odd cases included. Look at the history of strange lines: some of them are fixes.

Look for, in this order:
1. **Not needed**: code nothing reaches, settings nobody sets, layers with one user, "for later" options, comments that repeat the line, handling for things that cannot happen. Before deleting, search for the name as text too: templates, configuration, reflection, other programs and public interfaces can use it.
2. **There already**: a helper in this project or the standard library that does it.
3. **Said twice**: join two copies only if they must always change together. Two things that merely look alike stay apart.
4. **Hard to follow**: deep nesting becomes early returns; a flag that makes a function do two things becomes two functions; a long function is cut where its purpose changes, not every ten lines; a clever line becomes two plain ones.
5. **Names**: what it is or does, in the project's own words. No `data`, `manager`, `helper2`.
6. **Shape of data**: often a table or a better structure removes a whole chain of conditions.

Do not:
- mix this with new behaviour or a formatting sweep;
- add an abstraction, a pattern or a package in the name of simplicity;
- keep a clumsy form only because it was there (`== True`, a wrapper that adds nothing);
- swallow errors, or drop checks at the edges where outside data comes in;
- change public names, stored formats, messages or the order of side effects;
- rewrite what is fine because you would have written it otherwise.

Work in small steps with the tests run after each. When finished, read the difference as a stranger: every changed line needs a reason. Fewer lines is a common result, not the goal.

Report what was removed and why it was safe, and what you left alone and why.
