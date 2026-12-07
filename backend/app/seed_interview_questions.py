"""
app/seed_interview_questions.py  —  Phase 14

Seeds 12 original descriptive (short_answer) interview questions across:
  - Data Structures & Algorithms (2)
  - Object Oriented Programming (2)
  - DBMS (2)
  - Operating Systems (2)
  - Computer Networks (2)
  - Programming Fundamentals (2)

Mapped to existing SkillTwin-IR skills. Idempotent (checks question_text before inserting).
"""

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.skill import Skill
from app.models.question import Question
from app.models.question_skill import QuestionSkill


DESCRIPTIVE_INTERVIEW_QUESTIONS = [
    # DSA (2)
    {
        "question_text": "Explain how a hash table handles collisions using chaining versus open addressing, and describe the time complexity trade-offs.",
        "difficulty": "medium",
        "correct_answer": "Chaining stores collided keys in linked lists or buckets at each slot, while open addressing probes alternative slots within the array itself.",
        "explanation": "Both achieve O(1) average lookup under low load factor, but open addressing requires load factor < 1 and suffers from clustering, whereas chaining handles load factors > 1 with pointer overhead.",
        "skills": ["Hashing", "Arrays"],
        "evaluation_criteria": {
            "key_concepts": ["chaining", "open", "addressing", "load", "factor", "clustering", "buckets", "o(1)", "average"],
            "expected_points": [
                "Chaining uses buckets or linked lists per slot",
                "Open addressing probes empty slots inside the table",
                "Average time is O(1) while worst case is O(n)",
            ],
            "synonyms": {
                "linear probing": "open addressing",
                "probing": "open addressing",
                "linked list": "chaining",
                "constant time": "o(1)",
                "hash map": "hash table",
            },
            "problem_solving_applicable": True,
        },
    },
    {
        "question_text": "When would you choose Dynamic Programming over a greedy algorithm, and what two properties must a problem satisfy for Dynamic Programming to apply?",
        "difficulty": "hard",
        "correct_answer": "Dynamic Programming is required when greedy choices are not globally optimal, and the problem exhibits optimal substructure and overlapping subproblems.",
        "explanation": "Optimal substructure means the global optimum can be built from optimal subproblem solutions; overlapping subproblems means subproblems recur and can be memoized or tabulated to avoid exponential recomputation.",
        "skills": ["Dynamic Programming"],
        "evaluation_criteria": {
            "key_concepts": ["optimal", "substructure", "overlapping", "subproblems", "memoization", "greedy", "tabulation"],
            "expected_points": [
                "Optimal substructure",
                "Overlapping subproblems",
                "Greedy fails when local optimum does not guarantee global optimum",
            ],
            "synonyms": {
                "caching": "memoization",
                "bottom up": "tabulation",
                "repeated subproblems": "overlapping subproblems",
            },
            "problem_solving_applicable": True,
        },
    },
    # OOP (2)
    {
        "question_text": "Explain the difference between runtime polymorphism (method overriding) and compile-time polymorphism (method overloading) in OOP.",
        "difficulty": "easy",
        "correct_answer": "Method overloading resolves at compile time based on parameter signatures, while method overriding resolves at runtime via dynamic dispatch on the actual object type.",
        "explanation": "Overloading shares a method name with different parameters in the same scope; overriding redefines a parent class method in a subclass using inheritance and virtual/dynamic dispatch.",
        "skills": ["Object Oriented Programming"],
        "evaluation_criteria": {
            "key_concepts": ["compile", "runtime", "overloading", "overriding", "signature", "dynamic", "dispatch", "inheritance"],
            "expected_points": [
                "Overloading uses different parameter lists at compile time",
                "Overriding redefines parent behavior in subclass at runtime",
            ],
            "synonyms": {
                "static polymorphism": "compile",
                "early binding": "compile",
                "late binding": "runtime",
                "virtual": "dynamic",
                "child class": "subclass",
            },
            "problem_solving_applicable": False,
        },
    },
    {
        "question_text": "Why is composition often preferred over deep class inheritance in object-oriented software design?",
        "difficulty": "medium",
        "correct_answer": "Composition reduces tight coupling between parent and child classes, avoids fragile base-class issues, and allows behavior to be swapped dynamically at runtime.",
        "explanation": "Inheritance exposes parent implementation details and locks hierarchies at compile time, whereas composition delegates to interfaces (has-a relationship) for greater modularity and testability.",
        "skills": ["Object Oriented Programming"],
        "evaluation_criteria": {
            "key_concepts": ["coupling", "inheritance", "composition", "encapsulation", "flexibility", "interface", "runtime", "hierarchy"],
            "expected_points": [
                "Reduces tight coupling",
                "Allows swapping behavior at runtime",
                "Avoids fragile base class problems",
            ],
            "synonyms": {
                "has-a": "composition",
                "is-a": "inheritance",
                "loosely coupled": "coupling",
                "decoupled": "coupling",
            },
            "problem_solving_applicable": True,
        },
    },
    # DBMS (2)
    {
        "question_text": "Describe the four ACID properties of database transactions and why each is important.",
        "difficulty": "easy",
        "correct_answer": "Atomicity ensures all-or-nothing execution, Consistency preserves valid invariants, Isolation prevents concurrent interference, and Durability persists committed changes across crashes.",
        "explanation": "ACID guarantees reliable concurrent transaction processing even under system failures or simultaneous reads and writes.",
        "skills": ["DBMS", "PostgreSQL"],
        "evaluation_criteria": {
            "key_concepts": ["atomicity", "consistency", "isolation", "durability", "transaction", "rollback", "concurrent", "crash"],
            "expected_points": [
                "Atomicity all or nothing",
                "Consistency valid state constraints",
                "Isolation concurrent transactions",
                "Durability survives crashes",
            ],
            "synonyms": {
                "all or nothing": "atomicity",
                "persistent": "durability",
                "concurrency": "isolation",
                "invariants": "consistency",
            },
            "problem_solving_applicable": False,
        },
    },
    {
        "question_text": "How does a B-Tree index speed up database queries, and what write-path trade-off does adding indexes introduce?",
        "difficulty": "medium",
        "correct_answer": "A B-Tree index keeps keys sorted in a balanced tree for O(log n) lookups and range scans, at the cost of slower inserts, updates, and deletes plus extra storage.",
        "explanation": "Every write modifying an indexed column must update both the table heap and the B-Tree structure, increasing write amplification and disk/memory usage.",
        "skills": ["DBMS", "SQL"],
        "evaluation_criteria": {
            "key_concepts": ["b-tree", "balanced", "sorted", "log", "range", "insert", "update", "write", "storage"],
            "expected_points": [
                "O(log n) search and range queries",
                "Slower writes because index must also be updated",
                "Additional storage overhead",
            ],
            "synonyms": {
                "logarithmic": "log",
                "o(log n)": "log",
                "disk space": "storage",
                "write overhead": "write",
            },
            "problem_solving_applicable": True,
        },
    },
    # Operating Systems (2)
    {
        "question_text": "Explain the difference between a process and a thread, including how memory and context switching differ between them.",
        "difficulty": "easy",
        "correct_answer": "A process has an isolated virtual address space, while threads within the same process share heap/code memory and switch context faster with lower overhead.",
        "explanation": "Process context switches require switching page tables (TLB flush), whereas threads share the same address space and only switch registers, stack pointer, and program counter.",
        "skills": ["Operating Systems"],
        "evaluation_criteria": {
            "key_concepts": ["process", "thread", "address", "space", "shared", "memory", "context", "switch", "overhead"],
            "expected_points": [
                "Processes have separate address spaces",
                "Threads share memory within a process",
                "Thread context switch is cheaper than process context switch",
            ],
            "synonyms": {
                "virtual memory": "address space",
                "lightweight": "overhead",
                "ipc": "address space",
            },
            "problem_solving_applicable": False,
        },
    },
    {
        "question_text": "What are the four Coffman conditions required for a deadlock to occur, and how can an OS prevent deadlocks?",
        "difficulty": "medium",
        "correct_answer": "Deadlock requires mutual exclusion, hold and wait, no preemption, and circular wait; breaking any one condition (such as imposing a global lock ordering) prevents deadlock.",
        "explanation": "Enforcing total lock acquisition order breaks circular wait without sacrificing mutual exclusion.",
        "skills": ["Operating Systems"],
        "evaluation_criteria": {
            "key_concepts": ["mutual", "exclusion", "hold", "wait", "preemption", "circular", "ordering", "deadlock"],
            "expected_points": [
                "Mutual exclusion",
                "Hold and wait",
                "No preemption",
                "Circular wait",
            ],
            "synonyms": {
                "lock order": "ordering",
                "resource ordering": "ordering",
                "cycle": "circular",
            },
            "problem_solving_applicable": True,
        },
    },
    # Computer Networks (2)
    {
        "question_text": "Explain the TCP three-way handshake and why TCP is considered reliable compared to UDP.",
        "difficulty": "easy",
        "correct_answer": "TCP establishes connections using SYN, SYN-ACK, and ACK packets, and guarantees reliable ordered delivery via sequence numbers, acknowledgments, and retransmissions.",
        "explanation": "UDP is connectionless with minimal header overhead and no built-in retransmission or ordering guarantees.",
        "skills": ["Computer Networks"],
        "evaluation_criteria": {
            "key_concepts": ["syn", "syn-ack", "ack", "sequence", "acknowledgment", "retransmission", "ordered", "udp"],
            "expected_points": [
                "SYN, SYN-ACK, ACK handshake",
                "Acknowledgments and retransmissions for reliability",
                "Ordered delivery unlike UDP",
            ],
            "synonyms": {
                "three way": "syn",
                "connectionless": "udp",
                "packet loss": "retransmission",
            },
            "problem_solving_applicable": False,
        },
    },
    {
        "question_text": "What happens at the network layer (DNS, TCP, TLS, HTTP) when you enter an HTTPS URL into a browser?",
        "difficulty": "medium",
        "correct_answer": "The browser resolves the domain via DNS to an IP address, opens a TCP connection, performs a TLS handshake for encryption, and sends an HTTP request.",
        "explanation": "DNS translates hostname to IP, TCP establishes reliable transport, TLS authenticates the server certificate and negotiates symmetric keys, and HTTP exchanges application data.",
        "skills": ["Computer Networks"],
        "evaluation_criteria": {
            "key_concepts": ["dns", "ip", "tcp", "tls", "certificate", "encryption", "http", "handshake"],
            "expected_points": [
                "DNS resolution to IP",
                "TCP connection setup",
                "TLS handshake and encryption",
                "HTTP request and response",
            ],
            "synonyms": {
                "ssl": "tls",
                "domain name": "dns",
                "https": "tls",
            },
            "problem_solving_applicable": True,
        },
    },
    # Programming Fundamentals (2)
    {
        "question_text": "Explain the difference between pass-by-value and pass-by-reference (or object-reference sharing in Python/Java), and how mutability affects function arguments.",
        "difficulty": "easy",
        "correct_answer": "Pass-by-value copies the value or reference, so reassigning the parameter does not affect the caller, while mutating a shared mutable object is visible to the caller.",
        "explanation": "In Python and Java, object references are passed by value: mutating a list/object in-place modifies the original object, whereas rebinding the local variable only changes the local reference.",
        "skills": ["Python", "Java"],
        "evaluation_criteria": {
            "key_concepts": ["value", "reference", "copy", "mutable", "immutable", "reassign", "caller", "in-place"],
            "expected_points": [
                "Reassigning parameter does not rebind caller variable",
                "Mutating a mutable object affects the caller",
            ],
            "synonyms": {
                "call by value": "value",
                "call by sharing": "reference",
                "side effect": "mutable",
            },
            "problem_solving_applicable": False,
        },
    },
    {
        "question_text": "What is a memory leak in garbage-collected languages like Python or Java, and give a common cause?",
        "difficulty": "medium",
        "correct_answer": "A memory leak occurs when objects remain reachable through unintended references (such as unbounded caches, static collections, or unclosed listeners), preventing garbage collection.",
        "explanation": "Even with automatic GC, holding strong references to unused objects keeps them alive in the heap until memory is exhausted.",
        "skills": ["Python", "Java"],
        "evaluation_criteria": {
            "key_concepts": ["reachable", "reference", "garbage", "collection", "cache", "static", "unclosed", "heap"],
            "expected_points": [
                "Unintended strong references keep objects reachable",
                "Garbage collector cannot reclaim reachable objects",
                "Common causes: unbounded caches, static fields, listeners",
            ],
            "synonyms": {
                "gc": "garbage collection",
                "global": "static",
                "strong reference": "reference",
            },
            "problem_solving_applicable": True,
        },
    },
]


def seed_interview_questions(db: Session) -> int:
    skills_by_name = {s.name: s for s in db.query(Skill).all()}
    inserted = 0

    for item in DESCRIPTIVE_INTERVIEW_QUESTIONS:
        existing = db.query(Question).filter(Question.question_text == item["question_text"]).first()
        if existing:
            continue

        q = Question(
            question_text=item["question_text"],
            question_type="short_answer",
            difficulty=item["difficulty"],
            options=None,
            correct_answer=item["correct_answer"],
            explanation=item["explanation"],
            evaluation_criteria=item["evaluation_criteria"],
        )
        db.add(q)
        db.flush()

        for idx, sname in enumerate(item["skills"]):
            skill = skills_by_name.get(sname)
            if skill:
                db.add(QuestionSkill(question_id=q.id, skill_id=skill.id, weight=1.0 if idx == 0 else 0.5))

        inserted += 1

    db.commit()
    return inserted


if __name__ == "__main__":
    db = SessionLocal()
    try:
        cnt = seed_interview_questions(db)
        print(f"Seeded {cnt} descriptive short_answer interview questions.")
    finally:
        db.close()
