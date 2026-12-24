# Any app as a panel: what the trial found (24 December 2026)

Windows 11, both screens at 100 %, on a desktop nobody sees. JARVIS's real window (ad5566e) with a stand-in service. `Editor.cs` is the app that is held,
`hold.py` holds it, `bench.py` has the crash cases, `tries.py` the rest, `rights.py` the rights test. Nothing here is part of JARVIS.

| | A: kept over the frame | O: A, with JARVIS as owner | B: made a child | C: live picture |
|---|---|---|---|---|
| JARVIS's window program killed | safe, as it was | safe, as it was | **window destroyed, text lost** | safe; a maximised one came back off the screen |
| everything killed, keeper first | safe, reachable, panel's size until put back | **hidden, out of reach** if the panel was hidden or JARVIS minimised | **destroyed** | **off the screen** |
| JARVIS's window closed | as it was | as it was | as it was | a maximised one off the screen |
| follows a move, middle / slowest of 60 | 3 / 14 ms | 2.5 / 7 ms | at once | at once |
| menu and dialog | in place | in place | in place | menu came at the corner of the screen, not in the panel |
| click and typing (posted) | right | right | right | click one letter off (the border), typing right |
| JARVIS brought up | app above again in 1 to 3 ms | **stays buried** (as built here) | - | not tried |
| app hangs for 15 s | JARVIS goes on | goes on | goes on | goes on |

- charmap, Chrome and Edge (fresh profiles): found, held to the pixel, moved, hidden, given back as they were, in A, O and B. A second Chrome window belongs
  to the first Chrome's process, so the window has to be found by comparing before and after, not by process.
- One-window app: a second start brings no new window; the one there has to be found by its program.
- More rights (`rights.py`): with fewer rights than the app, every change is refused with error 5; reading its place works, so JARVIS can tell beforehand.
- The frame measured in the page times devicePixelRatio fits at 1.25, 1.5 and 2 (JARVIS's page scaled, not Windows).
- Windows' invisible border leaves 8 pixels empty left, right and below: the full version has to allow for it.

Not tried: a Store app (it could open on the real screen), a real administrator app, a real change of the screen's scale and sharpness, two screens with
different scales, coming to the front by a real click or Alt+Tab, how the lag looks to the eye, real mouse and keyboard, any Mac.
