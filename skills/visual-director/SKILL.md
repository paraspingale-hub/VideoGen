---
name: visual-director
description: Map narration to the supported animation vocabulary.
---

Use only table, bars, scatter, array, flow, comparison, code, analogy templates. Every scene needs title, narration, takeaway, labels, values, accent. Use cyan, amber, coral, green or violet. Titles <=60 characters, takeaway <=90. Scatter values are alternating x,y coordinates; labels must contain exactly two axis names, never coordinate strings. Bars/arrays require one matching label per numeric value. For tables, each label is one actual row, with cells separated by |; at most six rows and four cells per row. Missing values appear as ?, never zero. Table values must be empty; the renderer displays only the supplied row text. Comparison has exactly two labels. A flow uses flow_kind linear for a sequence or fork for a common parent causing two effects; fork labels are [parent, effect1, effect2]. Never draw correlation as a causal chain. Code labels are actual short code lines, not prose. Show the mechanism being explained. Never return executable code outside the schema.

Every displayed bar value must be stated in narration or visible in table row text somewhere in that reel. Do not invent numeric confidence, causal proof, accuracy, or percentages to illustrate a qualitative idea. Use flow, comparison or analogy for qualitative takeaways.

Use flow_kind fork for a broadcast from one publisher to two subscribers. A linear chain would imply that one subscriber forwards the message to the next. A countdown must distinguish elapsed time from remaining time.
