"""
app/seed_coding.py  —  Phase 13

Seeds initial original coding problems across easy, medium, and hard difficulties,
mapped to existing SkillTwin-IR skills. Idempotent (checks slug before inserting).
"""

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.skill import Skill
from app.models.coding import CodingQuestion, CodingQuestionSkill


CODING_PROBLEMS = [
    {
        "title": "Pair Sum Indices",
        "slug": "pair-sum-indices",
        "difficulty": "easy",
        "description": (
            "Given an array of N integers and a target integer T, find two distinct indices i and j (0-based, i < j) "
            "such that arr[i] + arr[j] == T. Print the two indices separated by a space. "
            "If multiple valid pairs exist, print the pair with the smallest first index (and smallest second index for ties). "
            "If no such pair exists, print -1."
        ),
        "input_format": "First line contains two integers N and T.\nSecond line contains N space-separated integers.",
        "output_format": "Two space-separated integers i and j, or -1 if no pair exists.",
        "constraints": "2 <= N <= 10^5\n-10^9 <= arr[i], T <= 10^9",
        "time_limit_seconds": 2.0,
        "memory_limit_mb": 256,
        "skills": ["Arrays", "Hashing"],
        "sample_test_cases": [
            {
                "input": "4 9\n2 7 11 15\n",
                "expected_output": "0 1",
                "explanation": "arr[0] + arr[1] = 2 + 7 = 9.",
            },
            {
                "input": "3 6\n3 2 4\n",
                "expected_output": "1 2",
                "explanation": "arr[1] + arr[2] = 2 + 4 = 6.",
            },
        ],
        "hidden_test_cases": [
            {"input": "3 10\n1 2 3\n", "expected_output": "-1"},
            {"input": "5 0\n-3 4 3 90 1\n", "expected_output": "0 2"},
            {"input": "4 8\n4 4 1 7\n", "expected_output": "0 1"},
        ],
        "starter_code": {
            "python": (
                "import sys\n\n"
                "def solve():\n"
                "    data = sys.stdin.read().split()\n"
                "    if not data:\n"
                "        return\n"
                "    n, target = int(data[0]), int(data[1])\n"
                "    arr = list(map(int, data[2:2+n]))\n"
                "    # Write your solution here\n"
                "    \n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            ),
            "cpp": (
                "#include <iostream>\n#include <vector>\n#include <unordered_map>\nusing namespace std;\n\n"
                "int main() {\n"
                "    ios::sync_with_stdio(false);\n    cin.tie(nullptr);\n"
                "    int n; long long target;\n"
                "    if (!(cin >> n >> target)) return 0;\n"
                "    vector<long long> arr(n);\n"
                "    for (int i = 0; i < n; ++i) cin >> arr[i];\n"
                "    // Write your solution here\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNextInt()) return;\n"
                "        int n = sc.nextInt();\n"
                "        long target = sc.nextLong();\n"
                "        long[] arr = new long[n];\n"
                "        for (int i = 0; i < n; i++) arr[i] = sc.nextLong();\n"
                "        // Write your solution here\n"
                "    }\n"
                "}\n"
            ),
        },
    },
    {
        "title": "Balanced Bracket Validator",
        "slug": "balanced-bracket-validator",
        "difficulty": "easy",
        "description": (
            "Given a string S consisting only of bracket characters '(', ')', '{', '}', '[' and ']', "
            "determine whether S is properly balanced. Print YES if balanced, otherwise NO."
        ),
        "input_format": "A single line containing the bracket string S.",
        "output_format": "YES or NO.",
        "constraints": "1 <= |S| <= 10^5",
        "time_limit_seconds": 2.0,
        "memory_limit_mb": 256,
        "skills": ["Stacks"],
        "sample_test_cases": [
            {
                "input": "({[]})\n",
                "expected_output": "YES",
                "explanation": "Every opening bracket is closed in the correct nested order.",
            },
            {
                "input": "([)]\n",
                "expected_output": "NO",
                "explanation": "Brackets cross improperly.",
            },
        ],
        "hidden_test_cases": [
            {"input": "(((\n", "expected_output": "NO"},
            {"input": "()[]{}\n", "expected_output": "YES"},
            {"input": "]\n", "expected_output": "NO"},
        ],
        "starter_code": {
            "python": (
                "import sys\n\n"
                "def solve():\n"
                "    s = sys.stdin.read().strip()\n"
                "    # Write your solution here\n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            ),
            "cpp": (
                "#include <iostream>\n#include <stack>\n#include <string>\nusing namespace std;\n\n"
                "int main() {\n"
                "    string s;\n"
                "    if (!(cin >> s)) return 0;\n"
                "    // Write your solution here\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNext()) return;\n"
                "        String s = sc.next();\n"
                "        // Write your solution here\n"
                "    }\n"
                "}\n"
            ),
        },
    },
    {
        "title": "Maximum Contiguous Subarray Sum",
        "slug": "max-contiguous-subarray-sum",
        "difficulty": "medium",
        "description": (
            "Given an array of N integers (which may include negative numbers), compute the maximum possible sum "
            "of any non-empty contiguous subarray."
        ),
        "input_format": "First line: integer N.\nSecond line: N space-separated integers.",
        "output_format": "A single integer representing the maximum subarray sum.",
        "constraints": "1 <= N <= 2 * 10^5\n-10^9 <= arr[i] <= 10^9",
        "time_limit_seconds": 2.0,
        "memory_limit_mb": 256,
        "skills": ["Arrays", "Dynamic Programming"],
        "sample_test_cases": [
            {
                "input": "9\n-2 1 -3 4 -1 2 1 -5 4\n",
                "expected_output": "6",
                "explanation": "Subarray [4, -1, 2, 1] has sum 6.",
            },
            {
                "input": "3\n-5 -2 -9\n",
                "expected_output": "-2",
                "explanation": "At least one element must be chosen; -2 is the largest.",
            },
        ],
        "hidden_test_cases": [
            {"input": "1\n42\n", "expected_output": "42"},
            {"input": "5\n5 4 -1 7 8\n", "expected_output": "23"},
            {"input": "4\n-1 -2 -3 -4\n", "expected_output": "-1"},
        ],
        "starter_code": {
            "python": (
                "import sys\n\n"
                "def solve():\n"
                "    data = sys.stdin.read().split()\n"
                "    if not data: return\n"
                "    n = int(data[0])\n"
                "    arr = list(map(int, data[1:1+n]))\n"
                "    # Write your solution here\n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            ),
            "cpp": (
                "#include <iostream>\n#include <vector>\nusing namespace std;\n\n"
                "int main() {\n"
                "    ios::sync_with_stdio(false); cin.tie(nullptr);\n"
                "    int n; if (!(cin >> n)) return 0;\n"
                "    vector<long long> arr(n);\n"
                "    for (int i = 0; i < n; ++i) cin >> arr[i];\n"
                "    // Write your solution here\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNextInt()) return;\n"
                "        int n = sc.nextInt();\n"
                "        long[] arr = new long[n];\n"
                "        for (int i = 0; i < n; i++) arr[i] = sc.nextLong();\n"
                "        // Write your solution here\n"
                "    }\n"
                "}\n"
            ),
        },
    },
    {
        "title": "Frequency Sorted Top K Elements",
        "slug": "frequency-sorted-top-k",
        "difficulty": "medium",
        "description": (
            "Given N integers and an integer K, find the K most frequent distinct integers. "
            "Print them in descending order of frequency. If two integers have the same frequency, "
            "print the smaller integer first."
        ),
        "input_format": "First line: N and K.\nSecond line: N space-separated integers.",
        "output_format": "K space-separated integers.",
        "constraints": "1 <= K <= distinct(arr) <= N <= 10^5",
        "time_limit_seconds": 2.0,
        "memory_limit_mb": 256,
        "skills": ["Hashing", "Arrays"],
        "sample_test_cases": [
            {
                "input": "6 2\n1 1 1 2 2 3\n",
                "expected_output": "1 2",
                "explanation": "1 appears 3 times, 2 appears 2 times.",
            },
            {
                "input": "4 2\n5 5 3 3\n",
                "expected_output": "3 5",
                "explanation": "Tie in frequency (2 each); smaller integer 3 comes first.",
            },
        ],
        "hidden_test_cases": [
            {"input": "1 1\n99\n", "expected_output": "99"},
            {"input": "7 3\n4 4 4 2 2 1 3\n", "expected_output": "4 2 1"},
        ],
        "starter_code": {
            "python": (
                "import sys\nfrom collections import Counter\n\n"
                "def solve():\n"
                "    data = sys.stdin.read().split()\n"
                "    if not data: return\n"
                "    n, k = int(data[0]), int(data[1])\n"
                "    arr = list(map(int, data[2:2+n]))\n"
                "    # Write your solution here\n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            ),
            "cpp": (
                "#include <iostream>\n#include <vector>\n#include <unordered_map>\n#include <algorithm>\nusing namespace std;\n\n"
                "int main() {\n"
                "    int n, k; if (!(cin >> n >> k)) return 0;\n"
                "    vector<int> arr(n);\n"
                "    for (int i = 0; i < n; ++i) cin >> arr[i];\n"
                "    // Write your solution here\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNextInt()) return;\n"
                "        int n = sc.nextInt(), k = sc.nextInt();\n"
                "        int[] arr = new int[n];\n"
                "        for (int i = 0; i < n; i++) arr[i] = sc.nextInt();\n"
                "        // Write your solution here\n"
                "    }\n"
                "}\n"
            ),
        },
    },
    {
        "title": "Minimum Coin Change Count",
        "slug": "min-coin-change-count",
        "difficulty": "hard",
        "description": (
            "Given M distinct coin denominations and a target amount A, compute the minimum number of coins "
            "needed to sum exactly to A. You have an unlimited supply of each denomination. "
            "If it is impossible to form A, print -1."
        ),
        "input_format": "First line: M and A.\nSecond line: M space-separated coin values.",
        "output_format": "Single integer: minimum coins required, or -1.",
        "constraints": "1 <= M <= 50\n0 <= A <= 10^4\n1 <= coin[i] <= 10^4",
        "time_limit_seconds": 2.0,
        "memory_limit_mb": 256,
        "skills": ["Dynamic Programming"],
        "sample_test_cases": [
            {
                "input": "3 11\n1 2 5\n",
                "expected_output": "3",
                "explanation": "5 + 5 + 1 = 11 uses 3 coins.",
            },
            {
                "input": "1 3\n2\n",
                "expected_output": "-1",
                "explanation": "Cannot form 3 using only coins of value 2.",
            },
        ],
        "hidden_test_cases": [
            {"input": "1 0\n5\n", "expected_output": "0"},
            {"input": "4 63\n1 5 10 25\n", "expected_output": "6"},
            {"input": "2 7\n3 5\n", "expected_output": "-1"},
        ],
        "starter_code": {
            "python": (
                "import sys\n\n"
                "def solve():\n"
                "    data = sys.stdin.read().split()\n"
                "    if not data: return\n"
                "    m, amount = int(data[0]), int(data[1])\n"
                "    coins = list(map(int, data[2:2+m]))\n"
                "    # Write your solution here\n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            ),
            "cpp": (
                "#include <iostream>\n#include <vector>\nusing namespace std;\n\n"
                "int main() {\n"
                "    int m, amount; if (!(cin >> m >> amount)) return 0;\n"
                "    vector<int> coins(m);\n"
                "    for (int i = 0; i < m; ++i) cin >> coins[i];\n"
                "    // Write your solution here\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNextInt()) return;\n"
                "        int m = sc.nextInt(), amount = sc.nextInt();\n"
                "        int[] coins = new int[m];\n"
                "        for (int i = 0; i < m; i++) coins[i] = sc.nextInt();\n"
                "        // Write your solution here\n"
                "    }\n"
                "}\n"
            ),
        },
    },
    {
        "title": "Longest Increasing Subsequence Length",
        "slug": "longest-increasing-subsequence-length",
        "difficulty": "hard",
        "description": (
            "Given an integer array of length N, find the length of the longest strictly increasing subsequence."
        ),
        "input_format": "First line: N.\nSecond line: N space-separated integers.",
        "output_format": "A single integer representing the LIS length.",
        "constraints": "1 <= N <= 10^5\n-10^9 <= arr[i] <= 10^9",
        "time_limit_seconds": 2.0,
        "memory_limit_mb": 256,
        "skills": ["Dynamic Programming", "Arrays"],
        "sample_test_cases": [
            {
                "input": "8\n10 9 2 5 3 7 101 18\n",
                "expected_output": "4",
                "explanation": "One LIS is [2, 3, 7, 101].",
            },
            {
                "input": "6\n0 1 0 3 2 3\n",
                "expected_output": "4",
                "explanation": "LIS is [0, 1, 2, 3].",
            },
        ],
        "hidden_test_cases": [
            {"input": "5\n7 7 7 7 7\n", "expected_output": "1"},
            {"input": "5\n5 4 3 2 1\n", "expected_output": "1"},
            {"input": "6\n1 2 3 4 5 6\n", "expected_output": "6"},
        ],
        "starter_code": {
            "python": (
                "import sys\nfrom bisect import bisect_left\n\n"
                "def solve():\n"
                "    data = sys.stdin.read().split()\n"
                "    if not data: return\n"
                "    n = int(data[0])\n"
                "    arr = list(map(int, data[1:1+n]))\n"
                "    # Write your solution here\n\n"
                "if __name__ == '__main__':\n"
                "    solve()\n"
            ),
            "cpp": (
                "#include <iostream>\n#include <vector>\n#include <algorithm>\nusing namespace std;\n\n"
                "int main() {\n"
                "    ios::sync_with_stdio(false); cin.tie(nullptr);\n"
                "    int n; if (!(cin >> n)) return 0;\n"
                "    vector<long long> arr(n);\n"
                "    for (int i = 0; i < n; ++i) cin >> arr[i];\n"
                "    // Write your solution here\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNextInt()) return;\n"
                "        int n = sc.nextInt();\n"
                "        long[] arr = new long[n];\n"
                "        for (int i = 0; i < n; i++) arr[i] = sc.nextLong();\n"
                "        // Write your solution here\n"
                "    }\n"
                "}\n"
            ),
        },
    },
]


def seed_coding_questions(db: Session) -> int:
    skills_by_name = {s.name: s for s in db.query(Skill).all()}
    inserted = 0

    for item in CODING_PROBLEMS:
        existing = db.query(CodingQuestion).filter(CodingQuestion.slug == item["slug"]).first()
        if existing:
            continue

        q = CodingQuestion(
            title=item["title"],
            slug=item["slug"],
            difficulty=item["difficulty"],
            description=item["description"],
            input_format=item["input_format"],
            output_format=item["output_format"],
            constraints=item["constraints"],
            sample_test_cases=item["sample_test_cases"],
            hidden_test_cases=item["hidden_test_cases"],
            supported_languages=["python", "cpp", "java"],
            starter_code=item["starter_code"],
            time_limit_seconds=item["time_limit_seconds"],
            memory_limit_mb=item["memory_limit_mb"],
            is_active=True,
        )
        db.add(q)
        db.flush()

        for skill_name in item["skills"]:
            skill = skills_by_name.get(skill_name)
            if skill:
                db.add(CodingQuestionSkill(coding_question_id=q.id, skill_id=skill.id, weight=1.0))

        inserted += 1

    db.commit()
    return inserted


if __name__ == "__main__":
    db = SessionLocal()
    try:
        count = seed_coding_questions(db)
        print(f"Seeded {count} coding questions.")
    finally:
        db.close()
