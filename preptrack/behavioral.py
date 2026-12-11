"""Common behavioral interview themes and the questions companies ask for each.

These come up at almost every company (big tech, startups, finance), under different names:
Amazon calls them Leadership Principles, Google "Googleyness", others "core values".
One good STAR story usually answers several questions, so stories are tagged with themes.
"""

THEMES: dict[str, tuple[str, ...]] = {
    "Teamwork": (
        "Tell me about a time you worked with a team to deliver something.",
        "Describe a time a teammate wasn't pulling their weight. What did you do?",
    ),
    "Conflict": (
        "Tell me about a time you disagreed with a teammate or manager.",
        "Describe a conflict on a team and how you resolved it.",
    ),
    "Leadership": (
        "Tell me about a time you led a project or a group.",
        "Describe a time you convinced others to follow your idea without having authority.",
    ),
    "Ownership": (
        "Tell me about a time you went beyond what was asked of you.",
        "Describe a problem you noticed and fixed without being told to.",
    ),
    "Failure": (
        "Tell me about a time you failed.",
        "Describe a mistake you made and what you learned from it.",
    ),
    "Problem solving": (
        "Tell me about the hardest technical problem you've solved.",
        "Describe a time you had to dig deep to find the root cause of a problem.",
    ),
    "Deadlines": (
        "Tell me about a time you had to meet a tight deadline.",
        "How did you prioritize when you had several things due at once?",
    ),
    "Ambiguity": (
        "Tell me about a time the requirements were unclear. How did you move forward?",
        "Describe a decision you made without having all the information.",
    ),
    "Learning": (
        "Tell me about a time you had to learn something new quickly.",
        "Describe a time you picked up an unfamiliar technology for a project.",
    ),
    "Feedback": (
        "Tell me about a time you received critical feedback. What did you do with it?",
        "Describe a time you gave someone difficult feedback.",
    ),
    "Helping users": (
        "Tell me about a time you went out of your way to help a user or customer.",
        "Describe a time you changed your work based on what a user needed.",
    ),
    "Impact": (
        "Tell me about the project you're most proud of.",
        "Describe a time you improved a process or result. How did you measure it?",
    ),
    "Communication": (
        "Tell me about a time you explained something technical to a non-technical person.",
        "Describe a time a miscommunication caused a problem and how you fixed it.",
    ),
    "Adaptability": (
        "Tell me about a time plans changed suddenly. How did you adjust?",
        "Describe a time you had to work in a way that was new or uncomfortable for you.",
    ),
}
