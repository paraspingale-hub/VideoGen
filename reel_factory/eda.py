"""Curated offline EDA example scripts. Illustrative values are calculated, not model inventions."""

import statistics

from .models import Batch, Claim, ReelSpec, Scene
from .research import research


def seed_batch():
    sources = research("eda")
    ids = [s.id for s in sources]

    def scene(template, title, narration, takeaway, labels, values=None, accent="cyan", flow_kind="linear"):
        return Scene(
            template=template,
            title=title,
            narration=narration,
            takeaway=takeaway,
            labels=labels,
            values=values or [],
            accent=accent,
            flow_kind=flow_kind,
        )

    def reel(title, objective, hook_type, scenes, claims, headline):
        return ReelSpec(
            title=title,
            topic="Exploratory Data Analysis",
            objective=objective,
            hook=scenes[0].narration,
            hook_type=hook_type,
            scenes=scenes,
            claims=[Claim(text=c, source_ids=ids) for c in claims],
            sources=sources,
            instagram_caption=f"{objective} A tiny example, one useful idea. Save for interviews. Example data is synthetic.",
            thumbnail_headline=headline,
            hashtags=["#EDA", "#DataScience", "#LearnWithMe", "#BackbenchBytes"],
        )

    a = reel(
        "Meet your data before your model",
        "Explain why EDA comes before modelling",
        "problem",
        [
            scene(
                "table",
                "SMART MODEL. MESSY DATA.",
                "Your model can be smart and still learn from nonsense. Before you train anything, meet the data. That's exploratory data analysis, or E D A.",
                "First: understand what you have",
                ["Person | Age | Score", "A | 21 | 82", "B | ? | 76", "B | ? | 76", "C | 999 | 91"],
            ),
            scene(
                "bars",
                "START WITH QUESTIONS",
                "Think of it like checking your exam paper before answering. What does each column mean? Which values are missing? Does anything look suspicious?",
                "Ask before you calculate",
                ["Valid", "Missing", "Unusual"],
                [8, 3, 1],
            ),
            scene(
                "scatter",
                "LET THE DATA SPEAK",
                "Summaries and simple charts reveal patterns. A histogram shows the shape. A scatter plot helps you explore how two numbers move together.",
                "Patterns become visible",
                ["Study time", "Score"],
                [2, 3, 2, 5, 6, 5, 8, 7],
            ),
            scene(
                "flow",
                "LOOK → QUESTION → CHECK",
                "Then investigate surprises instead of deleting them blindly. E D A helps you ask better questions. It doesn't magically prove your theory.",
                "Explore; don't jump to conclusions",
                ["Look", "Question", "Check"],
                accent="amber",
            ),
            scene(
                "analogy",
                "KNOW YOUR DATA FIRST",
                "Your takeaway: understand the data before trusting the model. Your future self will thank you. Save for interviews.",
                "Save for interviews",
                ["Understand", "Then model"],
                accent="green",
            ),
        ],
        ["EDA uses summaries and graphical techniques to explore data and discover structure."],
        "DATA BEFORE MODELS",
    )
    b = reel(
        "Missing does not mean zero",
        "Distinguish a missing observation from a measured zero",
        "myth",
        [
            scene(
                "table",
                "EMPTY ≠ ZERO",
                "An empty cell is not automatically a zero. Filling every blank with zero can change the story your data tells.",
                "Missing is unknown",
                ["Student | Score", "A | 80", "B | 90", "C | ?"],
                accent="amber",
            ),
            scene(
                "array",
                "THREE STUDENTS. ONE ABSENT.",
                "Imagine scores of eighty and ninety, plus one missing score. Ignoring the unknown gives an average of eighty five for the two observed scores.",
                "Observed average: 85",
                ["A", "B", "Unknown"],
                [80, 90, 0],
            ),
            scene(
                "bars",
                "ONE GUESS. BIG CHANGE.",
                "Replace that blank with zero and the average becomes about fifty seven. Same class, very different headline. The spreadsheet just invented a bad day.",
                "Zero-fill average: 56.7",
                ["Observed", "Zero-filled"],
                [85, 170 / 3],
                accent="coral",
            ),
            scene(
                "comparison",
                "CHOOSE WITH CONTEXT",
                "Check why the value is missing. Depending on context, keep it missing, use an appropriate estimate, or exclude it with care. There is no universal fix.",
                "Investigate before filling",
                ["Unknown", "Measured zero"],
                accent="violet",
            ),
            scene(
                "analogy",
                "UNKNOWN IS NOT A SCORE",
                "Remember: missing describes what you don't know. Zero is an actual value. Treat them differently. Save for interviews.",
                "Save for interviews",
                ["Missing ≠ zero"],
                accent="green",
            ),
        ],
        ["Missing observations and zeros are different; missing-value handling depends on context."],
        "DON'T FILL WITH ZERO",
    )
    incomes = [20, 22, 24, 26, 28]
    with_rich = incomes + [1000]
    c = reel(
        "When the average gets weird",
        "Show how an extreme value affects mean versus median",
        "challenge",
        [
            scene(
                "array",
                "THE AVERAGE GOT RICH",
                "One billionaire walks into your classroom. Did everyone suddenly become rich? The average might say so. Here's the trick hiding in that number.",
                "One value can change the story",
                ["A", "B", "C", "D", "E"],
                incomes,
                "coral",
            ),
            scene(
                "bars",
                "BEFORE THE BIG NUMBER",
                "Take five example incomes: twenty, twenty two, twenty four, twenty six, and twenty eight. Their mean is twenty four. Nice and balanced.",
                "Mean: 24 · Median: 24",
                ["A", "B", "C", "D", "E"],
                incomes,
            ),
            scene(
                "bars",
                "THEN ADD ONE THOUSAND",
                "Now add one income of a thousand. The mean jumps to about one hundred eighty seven. But most people still earn under thirty.",
                f"Mean: {statistics.mean(with_rich):.1f}",
                ["A", "B", "C", "D", "E", "New"],
                with_rich,
                "coral",
            ),
            scene(
                "comparison",
                "MEAN ≠ TYPICAL",
                "The median only moves to twenty five. That's why E D A looks beyond one summary number. Plot the data and investigate extreme values.",
                f"Median: {statistics.median(with_rich):.0f}",
                ["Mean 186.7", "Median 25"],
                accent="violet",
            ),
            scene(
                "analogy",
                "INVESTIGATE THE SURPRISE",
                "An outlier can be a mistake or a real observation. Check the context before removing it. Save for interviews.",
                "Save for interviews",
                ["Investigate", "Don't blindly delete"],
                accent="green",
            ),
        ],
        ["The mean is more sensitive to extreme values than the median; outliers require investigation."],
        "THE AVERAGE LIED?",
    )
    d = reel(
        "Together does not mean because",
        "Explain that correlation alone cannot establish causation",
        "interview",
        [
            scene(
                "scatter",
                "TOGETHER ≠ BECAUSE",
                "Ice cream sales and sunburn both rise in summer. Is your ice cream attacking your skin? Probably not. This is a classic data trap.",
                "A pattern needs an explanation",
                ["Ice cream", "Sunburn"],
                [1, 2, 2, 4, 3, 5, 5, 7],
            ),
            scene(
                "scatter",
                "SPOT THE PATTERN",
                "A scatter plot can show two variables moving together. That's association. Correlation measures particular kinds of association, like a linear relationship.",
                "Association: moving together",
                ["Variable A", "Variable B"],
                [1, 2, 2, 4, 3, 5, 5, 7],
            ),
            scene(
                "flow",
                "MEET THE THIRD VARIABLE",
                "But hot sunny weather can affect both ice cream buying and sunburn risk. A third variable can help explain the pattern you noticed.",
                "Weather can influence both",
                ["Hot weather", "Ice cream", "Sunburn"],
                flow_kind="fork",
                accent="amber",
            ),
            scene(
                "comparison",
                "A CLUE. NOT A VERDICT.",
                "Other explanations matter too. Reverse direction, selection effects, or chance. A neat line on a chart isn't a cause and effect certificate.",
                "Explore alternative explanations",
                ["Association", "Causation"],
                accent="violet",
            ),
            scene(
                "analogy",
                "CORRELATION IS A CLUE",
                "Use E D A to discover questions. Use stronger evidence to investigate causes. Your takeaway: together doesn't mean because. Save for interviews.",
                "Save for interviews",
                ["Together ≠ because"],
                accent="green",
            ),
        ],
        ["Exploratory association does not by itself establish causation."],
        "CORRELATION TRAP",
    )
    return Batch(reels=[a, b, c, d])
