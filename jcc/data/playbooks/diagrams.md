# Diagrams

- One diagram answers one question. Write the question first ("What happens when a payment fails?"). Two questions, two diagrams.
- Choose the kind by the question: steps and decisions, a flowchart; who tells whom in what order, a sequence diagram; what is connected to what, boxes and lines; the life of one thing, a state diagram; tables and their links, an entity diagram; time, a timeline; parts of a whole, a tree.
- Five to nine boxes. More than about twelve: group them, or draw an overview and a detail.
- Boxes are things (nouns), arrows are what happens (verbs), and every arrow that is not obvious has a word on it. Each line style and colour means one thing, explained in the picture.
- Flow goes one way, left to right or top to bottom. The usual path is a straight line; exceptions branch off. Lines do not cross if moving a box avoids it.
- Put in only what you know. Draw what the code or the user says, not how such systems usually are. Mark guesses with a dashed line and a question mark.
- Colour for one thing worth noticing, the rest neutral. Never colour alone: also a word or a shape.
- A sentence above it says what to see.
- In a chat, use a Mermaid code block, unless you have a way to draw or the user wants a file. Keep Mermaid simple so that it draws: short ids without spaces, labels in quotes, no brackets or semicolons inside unquoted labels, and never `end` as an id. Offer an SVG if it must look finished.

## In a project
- For a finished picture, SVG with real text, on an 8-pixel grid, equal gaps, one or two type sizes (at least 12 px at the size it is shown), `viewBox` set, colours that work on light and dark, `role="img"` and a title.
- Lines end at the edge of a box and never run through words. Route them at right angles, or straight, not both.
- Render it and look: overlapping words, cut-off labels, arrows that point at nothing, at full and at half size.
- A diagram kept in a project belongs beside the code as text (Mermaid or D2), named after the question, with the date or version it shows.

## In a chat
- Draw it in a Mermaid code block: short ids without spaces, labels in double quotes, no `end` as an id.
- One question, the usual path straight down, about 6 to 12 boxes for a flow. For a mind map: 4 to 6 branches with 2 to 5 real, specific entries each, not general words.
- Every branch reaches an end or goes back: no dead ends. A word on each arrow that leaves a decision.
- Only true things; at most one sentence outside the drawing.

## In brief
Draw one thing only, with five to nine boxes. Use a short Mermaid flowchart: simple ids without spaces, labels in quotes. Put in only what the user told you.
