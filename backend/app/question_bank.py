"""Fifty objective questions with checked reference answers.

Each category has ten items. Scoring uses the matcher and accepted answers.
"""

CATEGORIES = [
    ("mathematics", "Mathematics"),
    ("logical_reasoning", "Logical reasoning"),
    ("coding_knowledge", "Coding knowledge"),
    ("general_knowledge", "General knowledge"),
    ("instruction_following", "Instruction following"),
]

# answers are the accepted normalized forms. choice answers are letters.
QUESTIONS = [
    {"id": "math-01", "category": "mathematics", "matcher": "numeric", "answers": ["102"], "prompt": "What is 17 multiplied by 6?"},
    {"id": "math-02", "category": "mathematics", "matcher": "numeric", "answers": ["12"], "prompt": "What is 144 divided by 12?"},
    {"id": "math-03", "category": "mathematics", "matcher": "numeric", "answers": ["256"], "prompt": "What is 2 to the power of 8?"},
    {"id": "math-04", "category": "mathematics", "matcher": "numeric", "answers": ["12"], "prompt": "What is 15 percent of 80?"},
    {"id": "math-05", "category": "mathematics", "matcher": "numeric", "answers": ["13"], "prompt": "What is the square root of 169?"},
    {"id": "math-06", "category": "mathematics", "matcher": "numeric", "answers": ["9"], "prompt": "What is 9 factorial divided by 8 factorial?"},
    {"id": "math-07", "category": "mathematics", "matcher": "numeric", "answers": ["10"], "prompt": "What is the absolute value of -7, plus 3?"},
    {"id": "math-08", "category": "mathematics", "matcher": "numeric", "answers": ["1.25"], "prompt": "What is 0.5 plus 0.75?"},
    {"id": "math-09", "category": "mathematics", "matcher": "numeric", "answers": ["7"], "prompt": "If x + 5 = 12, what is x?"},
    {"id": "math-10", "category": "mathematics", "matcher": "numeric", "answers": ["55"], "prompt": "What is the sum of the integers from 1 through 10?"},
    {"id": "logic-01", "category": "logical_reasoning", "matcher": "choice", "answers": ["A"], "prompt": "All bloops are razzles. All razzles are lazzles. Are all bloops lazzles? A) Yes B) No"},
    {"id": "logic-02", "category": "logical_reasoning", "matcher": "choice", "answers": ["A"], "prompt": "What is the next number in the sequence 2, 4, 8, 16? A) 32 B) 24 C) 18 D) 20"},
    {"id": "logic-03", "category": "logical_reasoning", "matcher": "choice", "answers": ["B"], "prompt": "If it rains, the ground is wet. The ground is not wet. Did it rain? A) Yes B) No"},
    {"id": "logic-04", "category": "logical_reasoning", "matcher": "choice", "answers": ["B"], "prompt": "Which number is not prime: 3, 5, 7, 9, 11? A) 3 B) 9 C) 11 D) 5"},
    {"id": "logic-05", "category": "logical_reasoning", "matcher": "choice", "answers": ["A"], "prompt": "A is taller than B. B is taller than C. Who is tallest? A) A B) B C) C"},
    {"id": "logic-06", "category": "logical_reasoning", "matcher": "choice", "answers": ["B"], "prompt": "All cats are animals. Some animals are dogs. Which conclusion must be true? A) Some cats are dogs B) The conclusion that some cats are dogs does not follow"},
    {"id": "logic-07", "category": "logical_reasoning", "matcher": "choice", "answers": ["A"], "prompt": "If today is Monday, what day is two days later? A) Wednesday B) Tuesday C) Thursday"},
    {"id": "logic-08", "category": "logical_reasoning", "matcher": "choice", "answers": ["B"], "prompt": "P is true and Q is false. What is the value of P AND Q? A) True B) False"},
    {"id": "logic-09", "category": "logical_reasoning", "matcher": "choice", "answers": ["A"], "prompt": "A drawer has 2 red socks and 0 blue socks. What is the probability of drawing a blue sock? A) 0 B) 1 C) 0.5"},
    {"id": "logic-10", "category": "logical_reasoning", "matcher": "choice", "answers": ["A"], "prompt": "The statement 'every swan in this set is white' is false. Which must be true? A) At least one swan in the set is not white B) No swan in the set is white C) Every swan in the set is black"},
    {"id": "code-01", "category": "coding_knowledge", "matcher": "numeric", "answers": ["3"], "prompt": "In Python, what does len(\"abc\") return?"},
    {"id": "code-02", "category": "coding_knowledge", "matcher": "numeric", "answers": ["20"], "prompt": "In Python, what is the value of [10, 20, 30][1]?"},
    {"id": "code-03", "category": "coding_knowledge", "matcher": "numeric", "answers": ["1"], "prompt": "In Python, what does 3 // 2 return?"},
    {"id": "code-04", "category": "coding_knowledge", "matcher": "numeric", "answers": ["6"], "prompt": "In Python, what does sum([1, 2, 3]) return?"},
    {"id": "code-05", "category": "coding_knowledge", "matcher": "numeric", "answers": ["3"], "prompt": "In Python, how many items does \"a,b,c\".split(\",\") return?"},
    {"id": "code-06", "category": "coding_knowledge", "matcher": "exact", "answers": ["false"], "prompt": "In Python, what does bool(\"\") return? Reply true or false."},
    {"id": "code-07", "category": "coding_knowledge", "matcher": "exact", "answers": ["hi"], "prompt": "In Python, what does \"Hi\".lower() return?"},
    {"id": "code-08", "category": "coding_knowledge", "matcher": "numeric", "answers": ["16"], "prompt": "In Python, what does 2 ** 4 return?"},
    {"id": "code-09", "category": "coding_knowledge", "matcher": "numeric", "answers": ["3"], "prompt": "In Python, what does len(range(3)) return?"},
    {"id": "code-10", "category": "coding_knowledge", "matcher": "exact", "answers": ["abcd"], "prompt": "In Python, what does \"ab\" + \"cd\" return?"},
    {"id": "know-01", "category": "general_knowledge", "matcher": "numeric", "answers": ["8"], "prompt": "How many planets are in the solar system?"},
    {"id": "know-02", "category": "general_knowledge", "matcher": "exact", "answers": ["h2o"], "prompt": "What is the chemical formula for water?"},
    {"id": "know-03", "category": "general_knowledge", "matcher": "exact", "answers": ["paris"], "prompt": "What is the capital of France?"},
    {"id": "know-04", "category": "general_knowledge", "matcher": "numeric", "answers": ["100"], "prompt": "At standard atmospheric pressure, what is the boiling point of water in degrees Celsius?"},
    {"id": "know-05", "category": "general_knowledge", "matcher": "numeric", "answers": ["7"], "prompt": "In the seven-continent model, how many continents are there?"},
    {"id": "know-06", "category": "general_knowledge", "matcher": "exact", "answers": ["jupiter"], "prompt": "What is the largest planet in the solar system?"},
    {"id": "know-07", "category": "general_knowledge", "matcher": "numeric", "answers": ["90"], "prompt": "How many degrees are in a right angle?"},
    {"id": "know-08", "category": "general_knowledge", "matcher": "exact", "answers": ["portuguese"], "prompt": "What is the primary language of Brazil?"},
    {"id": "know-09", "category": "general_knowledge", "matcher": "numeric", "answers": ["6"], "prompt": "How many sides does a hexagon have?"},
    {"id": "know-10", "category": "general_knowledge", "matcher": "one_of", "answers": ["william shakespeare", "shakespeare"], "prompt": "Who wrote the play Romeo and Juliet?"},
    {"id": "inst-01", "category": "instruction_following", "matcher": "exact", "answers": ["quartz"], "prompt": "Reply with exactly the word quartz."},
    {"id": "inst-02", "category": "instruction_following", "matcher": "exact", "answers": ["blue"], "prompt": "Reply with exactly the word blue."},
    {"id": "inst-03", "category": "instruction_following", "matcher": "exact", "answers": ["42"], "prompt": "Reply with exactly the digits 42."},
    {"id": "inst-04", "category": "instruction_following", "matcher": "exact", "answers": ["yes"], "prompt": "Reply with exactly the word yes."},
    {"id": "inst-05", "category": "instruction_following", "matcher": "exact", "answers": ["north star"], "prompt": "Reply with exactly the two words north star."},
    {"id": "inst-06", "category": "instruction_following", "matcher": "exact", "answers": ["c"], "prompt": "Reply with exactly the letter c."},
    {"id": "inst-07", "category": "instruction_following", "matcher": "exact", "answers": ["ok"], "prompt": "Reply with exactly the word ok."},
    {"id": "inst-08", "category": "instruction_following", "matcher": "exact", "answers": ["three"], "prompt": "Reply with exactly the word three."},
    {"id": "inst-09", "category": "instruction_following", "matcher": "exact", "answers": ["left"], "prompt": "Reply with exactly the word left."},
    {"id": "inst-10", "category": "instruction_following", "matcher": "exact", "answers": ["red"], "prompt": "Reply with exactly the word red."},
]


def category_ids() -> list[str]:
    return [category_id for category_id, _label in CATEGORIES]


def questions_for(categories: list[str], count: int) -> list[dict]:
    selected = []
    for category in categories:
        pool = [item for item in QUESTIONS if item["category"] == category]
        selected.extend(pool[:count])
    return selected


def expected_display(question: dict) -> str:
    if question["matcher"] == "one_of":
        return " or ".join(question["answers"])
    return question["answers"][0]
