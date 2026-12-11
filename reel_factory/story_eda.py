"""Authored EDA revisions: one continuous example and a visible payoff per reel."""

from .models import Batch, Claim, ReelSpec, Scene, StoryCue
from .profiles import validate_cues
from .research import research


def story_batch():
    sources = research("eda")

    def scene(title, narration, labels, accent="cyan", template="scorecards", values=None, takeaway=""):
        return Scene(
            template=template,
            title=title,
            narration=narration,
            labels=labels,
            values=values or [],
            accent=accent,
            takeaway=takeaway,
        )

    def reel(title, objective, scenes, claim, source_paths, headline, caption):
        return ReelSpec(
            title=title,
            topic="Exploratory Data Analysis",
            objective=objective,
            hook=scenes[0].narration,
            hook_type="problem",
            scenes=scenes,
            claims=[
                Claim(text=claim, source_ids=[s.id for s in sources if any(p in s.url for p in source_paths)])
            ],
            sources=sources,
            thumbnail_headline=headline,
            instagram_caption=caption + " Illustrative example, not a real dataset. Save for interviews.",
            hashtags=["#EDA", "#DataScience", "#InterviewPrep", "#BackbenchBytes"],
        )

    a = reel(
        "120 hours in one day?",
        "Explain why EDA comes before modelling",
        [
            scene(
                "120 HOURS… YESTERDAY?",
                "Your friend studied one hundred and twenty hours yesterday. Bro found extra days in the calendar.",
                ["Your friend|120 hours?!"],
                "amber",
            ),
            scene(
                "WAIT. CHECK THE UNITS.",
                "Hang on. He entered minutes. That's two hours. Another friend entered two, meaning hours. Same column, different units.",
                ["Friend A|120 minutes", "Friend B|2 hours", "Both studied|2 hours"],
                "cyan",
            ),
            scene(
                "SAME COLUMN. DIFFERENT MEANING.",
                "Now those numbers tell a misleading story. Before building a model, check what each column means. Look for blanks, unusual entries and patterns.",
                ["Study time|Minutes or hours?", "Before comparing|Check the meaning"],
                "amber",
            ),
            scene(
                "THAT FIRST INVESTIGATION? EDA.",
                "That first investigation is exploratory data analysis, or E D A. Here, we need consistent units before comparing study times. E D A helps us notice the problem; fixing it is the next decision.",
                ["Explore|Notice the mismatch", "Next decision|Use consistent units"],
                "violet",
            ),
            scene(
                "UNDERSTAND. THEN BUILD.",
                "First understand the data. Then build on it. Save for interviews.",
                ["Friend A|2 hours", "Friend B|2 hours"],
                "green",
                takeaway="Understand the data before trusting the model.",
            ),
        ],
        "EDA explores data to uncover structure, anomalies and assumptions before drawing conclusions.",
        ["eda11.htm"],
        "120 HOURS IN ONE DAY?",
        "One friend entered minutes. Another entered hours. EDA starts by asking what the numbers mean.",
    )
    b = reel(
        "The zero that invented a bad score",
        "Distinguish a missing observation from a measured zero",
        [
            scene(
                "YOUR MARK ISN'T ENTERED YET.",
                "Your friend's test mark hasn't been entered. Should that count as zero? Let's try it.",
                ["Friend A|80", "Friend B|90", "Your friend|?"],
                "amber",
            ),
            scene(
                "TWO RECORDED MARKS.",
                "Two recorded marks are eighty and ninety. Their average is eighty-five.",
                ["Friend A|80", "Friend B|90", "Recorded average|85"],
                "cyan",
            ),
            scene(
                "WE FILLED THE BLANK WITH ZERO.",
                "Now fill the blank with zero. The average drops to about fifty-six point seven. Nobody suddenly performed worse. We invented a score.",
                ["Your friend|? → 0", "Zero-filled average|56.7", "What changed?|An invented score"],
                "coral",
            ),
            scene(
                "UNKNOWN ≠ ZERO.",
                "A recorded zero is a value. A blank means the mark isn't available yet. That's the E D A lesson: investigate why a value is missing before choosing a treatment.",
                ["Recorded zero|A known value", "Blank|Not available yet"],
                "violet",
            ),
            scene(
                "DON'T INVENT THE SCORE.",
                "The right choice depends on the data and your question. If you don't know the score, don't make one up. Save for interviews.",
                ["Observed average|85 from 2 marks", "Unknown mark|Still unknown"],
                "green",
                takeaway="Investigate why it is missing before filling it.",
            ),
        ],
        "Missing data differs from observed zero; replacing it with zero changes summary calculations and needs context.",
        ["missing_data.html", "eda351.htm"],
        "A BLANK ISN'T ZERO",
        "80 and 90 average to 85. Manually replacing an unknown mark with 0 makes it 56.7. The blank was never a measured zero.",
    )
    c = reel(
        "Your food app's confusing average",
        "Show how an extreme value affects mean versus median",
        [
            scene(
                "AVERAGE ORDER: ₹300?!",
                "Your food app says your average order costs three hundred rupees. You usually spend a hundred. What happened?",
                ["App average|₹300", "Usual order|₹100"],
                "coral",
            ),
            scene(
                "FOUR MEALS. ONE PARTY.",
                "Look at your last five orders. Four cost one hundred each. One party order cost one thousand one hundred.",
                ["Meal", "Meal", "Meal", "Meal", "Party"],
                "amber",
                "receipts",
                [100, 100, 100, 100, 1100],
            ),
            scene(
                "MEAN: ADD, THEN DIVIDE.",
                "Add them: one thousand five hundred. Divide by five: the mean is three hundred.",
                ["All 5 orders|₹1,500 total", "₹1,500 ÷ 5|₹300 mean"],
                "cyan",
            ),
            scene(
                "MEDIAN: PICK THE MIDDLE.",
                "Now sort the bills and pick the middle one. One hundred. That's the median. That big party order pulled the mean upward. It wasn't automatically a mistake.",
                [
                    "Sorted|100, 100, 100, 100, 1100",
                    "Middle order|₹100 median",
                    "Party order|Real, not automatically wrong",
                ],
                "violet",
            ),
            scene(
                "WHICH QUESTION ARE YOU ASKING?",
                "For the middle-sized order, the median is useful. For average spending across all orders, the mean still matters. Ask what you're trying to describe. Save for interviews.",
                ["Middle-sized order|₹100 median", "Average spending|₹300 mean"],
                "green",
                takeaway="Choose the summary that answers your question.",
            ),
        ],
        "The mean is sensitive to extreme observations; the median describes the ordered middle and large values require context.",
        ["eda351.htm", "eda35h.htm"],
        "WHY DOES MY APP SAY ₹300?",
        "Orders: ₹100, ₹100, ₹100, ₹100, ₹1,100. Mean ₹300; median ₹100. Both describe something useful. Check your question before choosing a summary.",
    )
    d = reel(
        "Ice cream made you buy sunglasses?",
        "Explain that correlation alone cannot establish causation",
        [
            scene(
                "ICE CREAM → SUNGLASSES?",
                "Imagine ice cream sales and sunglasses sales climbing together. Does ice cream make people buy sunglasses?",
                ["Ice cream sales|↑", "Sunglasses sales|↑"],
                "amber",
            ),
            scene(
                "A HOT COLLEGE AFTERNOON.",
                "Picture a hot college afternoon. You grab an ice cream; your friend stops for sunglasses. The weather could be influencing both purchases. That's a possible shared explanation to investigate.",
                ["Hot weather?", "Ice cream", "Sunglasses"],
                "cyan",
                "hypothesis",
            ),
            scene(
                "MOVING TOGETHER = A RELATIONSHIP.",
                "Sales moving together like this shows a relationship, called correlation. The pattern alone doesn't prove the ice cream caused the sunglasses purchases.",
                ["Correlation|A relationship", "Cause and effect|Needs more evidence"],
                "violet",
            ),
            scene(
                "A CLUE STARTS A QUESTION.",
                "A chart is a starting clue. To argue cause and effect, you need more evidence. When two things rise together, ask what else could explain the pattern.",
                ["Observe|Sales rise together", "Investigate|What else could explain it?"],
                "amber",
            ),
            scene(
                "TOGETHER ≠ BECAUSE.",
                "Together doesn't automatically mean because. Save for interviews.",
                ["Same pattern|A clue", "Causation|Still to investigate"],
                "green",
                takeaway="A relationship alone cannot establish a cause.",
            ),
        ],
        "A scatter plot may show association but cannot by itself establish causation; other explanations must be investigated.",
        ["eda33q.htm"],
        "ICE CREAM CAUSED WHAT?",
        "In this imagined example, two sales trends rise together. Weather is a possible explanation to investigate, not a cause proven by the pattern.",
    )
    # Indexes target full labels. Anchors are exact, unique phrases in the same scene.
    raw_cues = [
        [
            (1, 0, "he entered minutes"),
            (1, 1, "Another friend"),
            (1, 2, "Same column"),
            (2, 1, "Before building"),
            (3, 1, "Here, we need"),
        ],
        [
            (1, 2, "eighty-five"),
            (2, 0, "zero"),
            (2, 1, "fifty-six point seven"),
            (2, 2, "We invented"),
            (3, 1, "A blank"),
        ],
        [
            (1, 4, "one thousand one hundred"),
            (2, 0, "one thousand five hundred"),
            (2, 1, "three hundred"),
            (3, 1, "One hundred"),
            (3, 2, "It wasn't"),
        ],
        [(1, 0, "The weather could"), (2, 1, "The pattern alone"), (3, 1, "ask what else")],
    ]
    cues = [
        [StoryCue(scene_index=i, label_index=j, anchor=anchor) for i, j, anchor in row] for row in raw_cues
    ]
    reels = [a, b, c, d]
    for spec, visual_cues in zip(reels, cues):
        validate_cues(spec, visual_cues)
    return Batch(reels=reels, story_cues=cues)
