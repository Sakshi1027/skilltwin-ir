"""
app/seed_questions.py — Phase 5 Question Bank

Curated, deterministic MCQ question bank for SkillTwin-IR.

Safety:
  - Checks that required skills exist before creating questions.
  - Skips questions that already exist (matched by question_text).
  - Safe to run multiple times; produces consistent results.

Usage:
    cd backend
    .\\.venv\\Scripts\\Activate.ps1
    python -m app.seed_questions
"""

from app.database import SessionLocal
from app.models.skill import Skill
from app.models.question import Question
from app.models.question_skill import QuestionSkill

# ---------------------------------------------------------------------------
# Question bank data
# ---------------------------------------------------------------------------
# Each entry:
# {
#   "skills": [skill_name, ...],     # must match seeded skill names
#   "question_text": "...",
#   "question_type": "mcq",
#   "difficulty": "easy" | "medium" | "hard",
#   "options": ["A", "B", "C", "D"],
#   "correct_answer": "A",           # must match one of the options exactly
#   "explanation": "...",
# }

QUESTION_BANK = [

    # ==========================================================================
    # Python
    # ==========================================================================
    {
        "skills": ["Python"],
        "question_text": "What is the output of `print(type([]))` in Python?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": ["<class 'list'>", "<class 'tuple'>", "<class 'dict'>", "<class 'set'>"],
        "correct_answer": "<class 'list'>",
        "explanation": "`[]` creates an empty list. `type([])` returns `<class 'list'>`.",
    },
    {
        "skills": ["Python"],
        "question_text": "Which keyword is used to define a generator function in Python?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": ["yield", "return", "generate", "async"],
        "correct_answer": "yield",
        "explanation": "A function containing `yield` becomes a generator function. Calling it returns a generator object.",
    },
    {
        "skills": ["Python"],
        "question_text": "What does a Python decorator do?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Wraps a function to modify or extend its behavior without changing its source code",
            "Defines a new class that inherits from another class",
            "Compiles Python code to bytecode",
            "Imports an external module",
        ],
        "correct_answer": "Wraps a function to modify or extend its behavior without changing its source code",
        "explanation": "A decorator is a callable that takes a function as input and returns a new function, allowing behavior to be added transparently.",
    },
    {
        "skills": ["Python"],
        "question_text": "What is the difference between `is` and `==` in Python?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "`is` checks object identity (same memory location); `==` checks value equality",
            "`is` checks value equality; `==` checks object identity",
            "Both check value equality",
            "Both check object identity",
        ],
        "correct_answer": "`is` checks object identity (same memory location); `==` checks value equality",
        "explanation": "`is` returns True only if both variables point to the same object in memory. `==` calls `__eq__` to compare values.",
    },
    {
        "skills": ["Python"],
        "question_text": "What is a Python list comprehension?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A concise way to create lists using a single line with an expression and optional conditions",
            "A built-in function to sort lists",
            "A method to flatten nested lists",
            "A way to create immutable lists",
        ],
        "correct_answer": "A concise way to create lists using a single line with an expression and optional conditions",
        "explanation": "Example: `[x*2 for x in range(5)]` creates `[0, 2, 4, 6, 8]`. List comprehensions are concise and generally faster than equivalent loops.",
    },
    {
        "skills": ["Python"],
        "question_text": "What is the Global Interpreter Lock (GIL) in CPython?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "A mutex that allows only one thread to execute Python bytecode at a time",
            "A memory management system that prevents garbage collection",
            "A lock that prevents multiple processes from running simultaneously",
            "A mechanism to share global variables across modules",
        ],
        "correct_answer": "A mutex that allows only one thread to execute Python bytecode at a time",
        "explanation": "The GIL ensures thread safety for the CPython interpreter's memory management but limits true multi-core parallelism in CPU-bound threads. Use multiprocessing or async I/O to work around it.",
    },

    # ==========================================================================
    # JavaScript
    # ==========================================================================
    {
        "skills": ["JavaScript"],
        "question_text": "What is the difference between `let`, `const`, and `var` in JavaScript?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "`let` and `const` are block-scoped; `var` is function-scoped. `const` cannot be reassigned.",
            "`let` is global-scoped; `const` is block-scoped; `var` is function-scoped.",
            "All three are identical in behavior.",
            "`var` is block-scoped; `let` and `const` are function-scoped.",
        ],
        "correct_answer": "`let` and `const` are block-scoped; `var` is function-scoped. `const` cannot be reassigned.",
        "explanation": "`var` is hoisted to the function scope (or global). `let` and `const` are block-scoped. `const` binds the variable to the value and prevents reassignment.",
    },
    {
        "skills": ["JavaScript"],
        "question_text": "What does the `===` operator check in JavaScript?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Strict equality: both value and type must match",
            "Loose equality: only value must match",
            "Reference equality for objects only",
            "Deep equality of nested objects",
        ],
        "correct_answer": "Strict equality: both value and type must match",
        "explanation": "`===` checks both value and type without coercion. `5 === '5'` is `false`; `5 == '5'` is `true` due to type coercion.",
    },
    {
        "skills": ["JavaScript"],
        "question_text": "What is a closure in JavaScript?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A function that retains access to its outer scope's variables even after the outer function has returned",
            "A way to prevent a function from being called more than once",
            "A pattern to immediately invoke a function",
            "A method to bind `this` to a specific object",
        ],
        "correct_answer": "A function that retains access to its outer scope's variables even after the outer function has returned",
        "explanation": "Closures capture the surrounding lexical environment. This enables patterns like factory functions, memoization, and data privacy.",
    },
    {
        "skills": ["JavaScript"],
        "question_text": "What is event bubbling in JavaScript?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "An event triggered on a child element propagates up through its ancestor elements",
            "An event triggered on a parent element propagates down to child elements",
            "Events are queued until the call stack is empty",
            "Events are emitted asynchronously using Promises",
        ],
        "correct_answer": "An event triggered on a child element propagates up through its ancestor elements",
        "explanation": "When an event fires on an element, it first runs handlers on that element, then on its parent, and so on up the DOM tree. Use `event.stopPropagation()` to prevent bubbling.",
    },
    {
        "skills": ["JavaScript"],
        "question_text": "What is the purpose of `Promise.all()` in JavaScript?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "Runs multiple Promises concurrently and resolves when all have resolved; rejects immediately if any reject",
            "Runs Promises sequentially one after the other",
            "Returns the first Promise to resolve or reject",
            "Converts callbacks to Promises automatically",
        ],
        "correct_answer": "Runs multiple Promises concurrently and resolves when all have resolved; rejects immediately if any reject",
        "explanation": "`Promise.all([p1, p2, p3])` starts all Promises simultaneously. It resolves with an array of results only when every Promise resolves. If any one rejects, the whole thing rejects immediately.",
    },

    # ==========================================================================
    # Java
    # ==========================================================================
    {
        "skills": ["Java"],
        "question_text": "What is the difference between an interface and an abstract class in Java?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "An interface can only have abstract methods (pre-Java 8) and no state; an abstract class can have concrete methods and instance variables",
            "An abstract class can only be used once; an interface can be used multiple times",
            "Interfaces support multiple inheritance; abstract classes do not allow any inheritance",
            "Abstract classes are faster at runtime than interfaces",
        ],
        "correct_answer": "An interface can only have abstract methods (pre-Java 8) and no state; an abstract class can have concrete methods and instance variables",
        "explanation": "Interfaces define a contract. Abstract classes can hold shared state and partial implementations. A class can implement multiple interfaces but can only extend one abstract class.",
    },
    {
        "skills": ["Java"],
        "question_text": "What does the `final` keyword mean when applied to a variable in Java?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "The variable can be assigned only once and cannot be changed afterwards",
            "The variable is accessible from all classes",
            "The variable is initialized to null by default",
            "The variable is stored in the heap memory",
        ],
        "correct_answer": "The variable can be assigned only once and cannot be changed afterwards",
        "explanation": "`final` makes a variable a constant. For objects, the reference cannot be reassigned, but the object's internal state may still change.",
    },
    {
        "skills": ["Java"],
        "question_text": "What is the Java Memory Model's purpose?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "It defines how threads interact through memory and which values a thread can see when reading shared variables",
            "It specifies how the JVM allocates heap memory for objects",
            "It describes the garbage collection algorithm used by the JVM",
            "It controls the maximum stack size for each thread",
        ],
        "correct_answer": "It defines how threads interact through memory and which values a thread can see when reading shared variables",
        "explanation": "The JMM provides guarantees about visibility and ordering of memory operations across threads. Keywords like `volatile` and `synchronized` are defined by the JMM.",
    },

    # ==========================================================================
    # C++
    # ==========================================================================
    {
        "skills": ["C++"],
        "question_text": "What is RAII in C++?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Resource Acquisition Is Initialization: resources are tied to object lifetimes and released in destructors",
            "A design pattern for lazy initialization of singletons",
            "A compiler optimization that removes redundant allocations",
            "A runtime mechanism for reference counting",
        ],
        "correct_answer": "Resource Acquisition Is Initialization: resources are tied to object lifetimes and released in destructors",
        "explanation": "RAII ensures that resources (memory, file handles, etc.) are released when their owning objects go out of scope, preventing leaks. `std::unique_ptr` and `std::lock_guard` are classic RAII wrappers.",
    },
    {
        "skills": ["C++"],
        "question_text": "What is the difference between `new` and `malloc` in C++?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "`new` calls the constructor and returns a typed pointer; `malloc` allocates raw bytes and returns void*",
            "`malloc` calls the constructor; `new` only allocates memory",
            "Both are identical in C++",
            "`new` is slower because it uses garbage collection",
        ],
        "correct_answer": "`new` calls the constructor and returns a typed pointer; `malloc` allocates raw bytes and returns void*",
        "explanation": "`new` integrates with the C++ type system and calls constructors/destructors. `malloc`/`free` are C-style and do not call constructors.",
    },
    {
        "skills": ["C++"],
        "question_text": "What is a virtual function in C++?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A function declared with `virtual` that enables runtime polymorphism through a vtable",
            "A function that exists only at compile time",
            "A function that is automatically inlined by the compiler",
            "A function that cannot be overridden in derived classes",
        ],
        "correct_answer": "A function declared with `virtual` that enables runtime polymorphism through a vtable",
        "explanation": "Virtual functions use a vtable for dynamic dispatch. When you call a virtual function through a base pointer, the correct derived version is called at runtime.",
    },

    # ==========================================================================
    # DSA — Arrays
    # ==========================================================================
    {
        "skills": ["Arrays"],
        "question_text": "What is the time complexity of accessing an element in an array by index?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": ["O(1)", "O(log n)", "O(n)", "O(n²)"],
        "correct_answer": "O(1)",
        "explanation": "Arrays store elements in contiguous memory. The address of any element can be computed directly as `base + index * element_size`, making random access O(1).",
    },
    {
        "skills": ["Arrays"],
        "question_text": "What is the time complexity of inserting an element at the beginning of an unsorted array of n elements?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": ["O(n)", "O(1)", "O(log n)", "O(n log n)"],
        "correct_answer": "O(n)",
        "explanation": "Inserting at the beginning requires shifting all existing n elements one position to the right to make space, resulting in O(n) time.",
    },
    {
        "skills": ["Arrays"],
        "question_text": "Which technique is most efficient for finding a pair of elements in a sorted array that sum to a target value?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Two-pointer technique — O(n)",
            "Nested loops — O(n²)",
            "Binary search for each element — O(n log n)",
            "Hashing all elements first — O(n) but requires extra space",
        ],
        "correct_answer": "Two-pointer technique — O(n)",
        "explanation": "Place one pointer at the start and one at the end. If their sum is less than target, move the left pointer right; if greater, move the right pointer left. O(n) time, O(1) space.",
    },

    # ==========================================================================
    # DSA — Hashing
    # ==========================================================================
    {
        "skills": ["Hashing"],
        "question_text": "What is the average time complexity of a lookup in a hash table?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": ["O(1)", "O(log n)", "O(n)", "O(n log n)"],
        "correct_answer": "O(1)",
        "explanation": "A good hash function distributes keys uniformly. The average lookup requires computing the hash and one bucket access — O(1). Worst case (all keys collide) is O(n).",
    },
    {
        "skills": ["Hashing"],
        "question_text": "What is a collision in a hash table and how does chaining resolve it?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A collision is when two keys hash to the same bucket; chaining stores multiple key-value pairs in a linked list at that bucket",
            "A collision is when two values are equal; chaining stores them in separate tables",
            "A collision happens when the hash table is full; chaining increases the table size",
            "A collision is a memory error; chaining uses a secondary hash function",
        ],
        "correct_answer": "A collision is when two keys hash to the same bucket; chaining stores multiple key-value pairs in a linked list at that bucket",
        "explanation": "In separate chaining, each bucket holds a linked list (or other structure). On collision, the new entry is appended to that list. Lookup requires traversing the list.",
    },

    # ==========================================================================
    # DSA — Linked Lists
    # ==========================================================================
    {
        "skills": ["Linked Lists"],
        "question_text": "What is the time complexity of deleting a node from a singly linked list when you have a direct pointer to the node to be deleted?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": ["O(1)", "O(n)", "O(log n)", "O(n²)"],
        "correct_answer": "O(1)",
        "explanation": "Copy the data from the next node into the current node and delete the next node. This simulates deleting the current node in O(1) without needing the previous pointer.",
    },
    {
        "skills": ["Linked Lists"],
        "question_text": "How do you detect a cycle in a linked list efficiently?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Floyd's cycle detection (fast and slow pointer): O(n) time, O(1) space",
            "Store all visited nodes in a hash set: O(n) time, O(n) space",
            "Reverse the list and check if the head is the same: O(n) time, O(1) space",
            "Sort the list and look for duplicate pointers: O(n log n)",
        ],
        "correct_answer": "Floyd's cycle detection (fast and slow pointer): O(n) time, O(1) space",
        "explanation": "Two pointers move at different speeds. If they meet, a cycle exists. This is the most space-efficient approach — O(1) extra space.",
    },
    {
        "skills": ["Linked Lists"],
        "question_text": "What advantage does a doubly linked list have over a singly linked list?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Traversal in both directions and O(1) deletion given a pointer to a node",
            "Less memory usage per node",
            "Faster insertion at the head",
            "Supports random access by index",
        ],
        "correct_answer": "Traversal in both directions and O(1) deletion given a pointer to a node",
        "explanation": "Each doubly linked list node stores both next and previous pointers, enabling backward traversal and O(1) node deletion without finding the predecessor.",
    },

    # ==========================================================================
    # DSA — Trees
    # ==========================================================================
    {
        "skills": ["Trees"],
        "question_text": "What is the time complexity of searching in a balanced Binary Search Tree?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": ["O(log n)", "O(n)", "O(1)", "O(n log n)"],
        "correct_answer": "O(log n)",
        "explanation": "In a balanced BST, each comparison halves the search space. The height of a balanced BST with n nodes is O(log n), giving O(log n) search time.",
    },
    {
        "skills": ["Trees"],
        "question_text": "What traversal order visits nodes in ascending order in a BST?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": ["In-order (left, root, right)", "Pre-order (root, left, right)", "Post-order (left, right, root)", "Level-order (BFS)"],
        "correct_answer": "In-order (left, root, right)",
        "explanation": "In a BST, in-order traversal (left subtree → root → right subtree) visits nodes in non-decreasing order because all left values are smaller and all right values are larger.",
    },
    {
        "skills": ["Trees"],
        "question_text": "What property makes an AVL tree self-balancing?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "The height difference (balance factor) between the left and right subtrees of every node is at most 1",
            "All leaf nodes are at the same depth",
            "Each node's value equals the sum of its children's values",
            "The tree is rebalanced only during deletion operations",
        ],
        "correct_answer": "The height difference (balance factor) between the left and right subtrees of every node is at most 1",
        "explanation": "AVL trees maintain the invariant that |height(left) - height(right)| ≤ 1 at every node. Rotations (single and double) restore this balance after insertions and deletions.",
    },

    # ==========================================================================
    # DSA — Graphs
    # ==========================================================================
    {
        "skills": ["Graphs"],
        "question_text": "What algorithm finds the shortest path in an unweighted graph?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Breadth-First Search (BFS)",
            "Depth-First Search (DFS)",
            "Dijkstra's algorithm",
            "Bellman-Ford algorithm",
        ],
        "correct_answer": "Breadth-First Search (BFS)",
        "explanation": "BFS explores nodes level by level, so the first time it reaches a node is via the shortest path in an unweighted graph. Dijkstra's is needed for weighted graphs.",
    },
    {
        "skills": ["Graphs"],
        "question_text": "What is a topological sort and when is it applicable?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A linear ordering of vertices in a Directed Acyclic Graph (DAG) where every edge u→v has u before v",
            "Sorting vertices by their degree in descending order",
            "A BFS traversal that visits vertices in order of their discovery time",
            "An algorithm to find strongly connected components",
        ],
        "correct_answer": "A linear ordering of vertices in a Directed Acyclic Graph (DAG) where every edge u→v has u before v",
        "explanation": "Topological sort is only defined for DAGs (no cycles). It is used for task scheduling, dependency resolution, and compilation order.",
    },
    {
        "skills": ["Graphs"],
        "question_text": "What is the time complexity of Dijkstra's algorithm using a min-heap (priority queue)?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": ["O((V + E) log V)", "O(V²)", "O(VE)", "O(E log E)"],
        "correct_answer": "O((V + E) log V)",
        "explanation": "With a binary min-heap, each vertex is extracted once (O(V log V)) and each edge triggers at most one decrease-key (O(E log V)), giving O((V + E) log V) overall.",
    },

    # ==========================================================================
    # OOP
    # ==========================================================================
    {
        "skills": ["Object Oriented Programming"],
        "question_text": "What is method overriding in OOP?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A subclass provides a specific implementation of a method already defined in its parent class",
            "A class defines multiple methods with the same name but different parameters",
            "A method that cannot be changed in any subclass",
            "Calling a parent class method from a subclass",
        ],
        "correct_answer": "A subclass provides a specific implementation of a method already defined in its parent class",
        "explanation": "Method overriding enables runtime polymorphism. The subclass redefines a method inherited from the parent, and the correct version is selected at runtime based on the object type.",
    },
    {
        "skills": ["Object Oriented Programming"],
        "question_text": "What is the Liskov Substitution Principle?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Objects of a subclass must be substitutable for objects of their parent class without altering the correctness of the program",
            "A class should have only one reason to change",
            "Depend on abstractions, not on concrete implementations",
            "Classes should be open for extension but closed for modification",
        ],
        "correct_answer": "Objects of a subclass must be substitutable for objects of their parent class without altering the correctness of the program",
        "explanation": "LSP is the 'L' in SOLID. If class B extends class A, code that works with A should also work correctly with B. Violating LSP breaks polymorphism.",
    },
    {
        "skills": ["Object Oriented Programming"],
        "question_text": "What is the difference between composition and inheritance in OOP?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Inheritance models 'is-a' relationships; composition models 'has-a' relationships and is generally preferred for flexibility",
            "Composition models 'is-a' relationships; inheritance models 'has-a' relationships",
            "Both are equivalent and interchangeable",
            "Inheritance always leads to better performance than composition",
        ],
        "correct_answer": "Inheritance models 'is-a' relationships; composition models 'has-a' relationships and is generally preferred for flexibility",
        "explanation": "Composition avoids the fragile base class problem and enables changing behavior at runtime. 'Favor composition over inheritance' is a widely accepted design principle.",
    },

    # ==========================================================================
    # DBMS
    # ==========================================================================
    {
        "skills": ["DBMS"],
        "question_text": "What is normalization in database design?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "The process of organizing a database to reduce data redundancy and improve data integrity",
            "The process of combining multiple tables into a single large table for performance",
            "The process of encrypting database columns for security",
            "The process of replicating data across multiple servers",
        ],
        "correct_answer": "The process of organizing a database to reduce data redundancy and improve data integrity",
        "explanation": "Normalization decomposes tables into smaller, related tables following normal forms (1NF, 2NF, 3NF, BCNF) to eliminate redundancy and update anomalies.",
    },
    {
        "skills": ["DBMS"],
        "question_text": "What is a primary key in a relational database?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A column or set of columns that uniquely identifies each row in a table and cannot be NULL",
            "A column that links two tables together",
            "The first column defined in a table",
            "A unique index created automatically on every column",
        ],
        "correct_answer": "A column or set of columns that uniquely identifies each row in a table and cannot be NULL",
        "explanation": "Primary keys enforce entity integrity. Every row must have a unique, non-null primary key value. A table can have only one primary key (which may be composite).",
    },
    {
        "skills": ["DBMS"],
        "question_text": "What is the difference between a clustered and non-clustered index?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "A clustered index determines the physical order of data rows; a non-clustered index is a separate structure with pointers to the data rows",
            "A clustered index is built on multiple columns; a non-clustered index is on a single column",
            "A clustered index is faster for all queries; a non-clustered index is only for range queries",
            "A clustered index stores data in unsorted order; a non-clustered index stores data in sorted order",
        ],
        "correct_answer": "A clustered index determines the physical order of data rows; a non-clustered index is a separate structure with pointers to the data rows",
        "explanation": "Each table can have only one clustered index (usually the primary key). Non-clustered indexes store a copy of the indexed columns plus a pointer (row locator) to the actual data.",
    },
    {
        "skills": ["DBMS"],
        "question_text": "What does ACID stand for in database transactions?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Atomicity, Consistency, Isolation, Durability",
            "Accuracy, Concurrency, Integrity, Distribution",
            "Authentication, Consistency, Indexing, Durability",
            "Atomicity, Concurrency, Isolation, Distribution",
        ],
        "correct_answer": "Atomicity, Consistency, Isolation, Durability",
        "explanation": "ACID properties guarantee reliable processing: Atomicity (all or nothing), Consistency (valid state to valid state), Isolation (concurrent transactions don't interfere), Durability (committed data survives crashes).",
    },

    # ==========================================================================
    # Operating Systems
    # ==========================================================================
    {
        "skills": ["Operating Systems"],
        "question_text": "What is the difference between a process and a thread?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A process is an independent program with its own memory space; a thread is a lightweight unit of execution within a process, sharing its memory",
            "A thread is an independent program with its own memory space; a process runs within a thread",
            "Processes and threads are identical in modern operating systems",
            "A thread runs in kernel space; a process runs in user space",
        ],
        "correct_answer": "A process is an independent program with its own memory space; a thread is a lightweight unit of execution within a process, sharing its memory",
        "explanation": "Context switching between threads is cheaper because they share address space. Processes provide stronger isolation. A process can have multiple threads.",
    },
    {
        "skills": ["Operating Systems"],
        "question_text": "What is deadlock and what are the four necessary conditions for it to occur?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Deadlock is a state where processes wait for each other forever. Conditions: Mutual Exclusion, Hold and Wait, No Preemption, Circular Wait",
            "Deadlock occurs when CPU usage reaches 100%. Conditions: High Load, No I/O, Full Memory, Priority Inversion",
            "Deadlock is an infinite loop in a program. Conditions: Recursion, Stack Overflow, No Base Case, Unlimited Memory",
            "Deadlock is a race condition. Conditions: Shared Memory, Multiple Threads, No Locks, No Synchronization",
        ],
        "correct_answer": "Deadlock is a state where processes wait for each other forever. Conditions: Mutual Exclusion, Hold and Wait, No Preemption, Circular Wait",
        "explanation": "Coffman's four necessary conditions: (1) Mutual Exclusion — resources are non-shareable; (2) Hold and Wait — holding one resource while waiting for another; (3) No Preemption — resources can't be forcibly taken; (4) Circular Wait — a circular chain of waiting processes.",
    },
    {
        "skills": ["Operating Systems"],
        "question_text": "What is virtual memory?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A memory management technique that uses disk space to extend available RAM, giving processes the illusion of a large contiguous address space",
            "RAM that is temporarily allocated to the GPU",
            "Memory shared between all running processes",
            "A type of cache memory between CPU and RAM",
        ],
        "correct_answer": "A memory management technique that uses disk space to extend available RAM, giving processes the illusion of a large contiguous address space",
        "explanation": "Virtual memory uses paging or segmentation. Pages not in RAM are stored on disk (swap space) and loaded on demand (page fault). This allows programs larger than physical RAM and improves isolation.",
    },

    # ==========================================================================
    # Computer Networks
    # ==========================================================================
    {
        "skills": ["Computer Networks"],
        "question_text": "What is the difference between TCP and UDP?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "TCP is connection-oriented and reliable (guaranteed delivery, ordering); UDP is connectionless and fast but unreliable",
            "UDP is connection-oriented and reliable; TCP is connectionless and fast",
            "Both TCP and UDP are equally reliable",
            "TCP is used only for file transfer; UDP is used only for video streaming",
        ],
        "correct_answer": "TCP is connection-oriented and reliable (guaranteed delivery, ordering); UDP is connectionless and fast but unreliable",
        "explanation": "TCP uses a three-way handshake, sequence numbers, and acknowledgments for reliability. UDP sends datagrams with no guarantee of delivery or order — suited for real-time applications where speed matters more than reliability.",
    },
    {
        "skills": ["Computer Networks"],
        "question_text": "What happens during the TCP three-way handshake?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Client sends SYN → Server responds SYN-ACK → Client sends ACK; connection is established",
            "Client sends ACK → Server responds SYN → Client sends SYN-ACK; connection is established",
            "Server initiates by sending SYN → Client responds ACK → Server sends FIN",
            "Client sends DATA → Server responds ACK → Client sends FIN",
        ],
        "correct_answer": "Client sends SYN → Server responds SYN-ACK → Client sends ACK; connection is established",
        "explanation": "The three-way handshake synchronizes sequence numbers and establishes the connection. SYN = synchronize, ACK = acknowledge. After this exchange, both sides are ready to send data.",
    },
    {
        "skills": ["Computer Networks"],
        "question_text": "What is the purpose of the DNS (Domain Name System)?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Translates human-readable domain names (e.g., google.com) to IP addresses",
            "Encrypts network traffic between client and server",
            "Assigns IP addresses dynamically to devices on a network",
            "Routes packets between different networks",
        ],
        "correct_answer": "Translates human-readable domain names (e.g., google.com) to IP addresses",
        "explanation": "DNS is the 'phone book' of the internet. It resolves hostnames to IP addresses so clients can connect to servers using readable names instead of raw IP addresses.",
    },

    # ==========================================================================
    # SQL
    # ==========================================================================
    {
        "skills": ["SQL"],
        "question_text": "What is the difference between INNER JOIN and LEFT JOIN in SQL?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "INNER JOIN returns only matching rows from both tables; LEFT JOIN returns all rows from the left table and matching rows from the right (NULLs for no match)",
            "LEFT JOIN returns only matching rows; INNER JOIN returns all rows from both tables",
            "Both are identical in behavior",
            "INNER JOIN can only join two tables; LEFT JOIN can join any number",
        ],
        "correct_answer": "INNER JOIN returns only matching rows from both tables; LEFT JOIN returns all rows from the left table and matching rows from the right (NULLs for no match)",
        "explanation": "Use INNER JOIN when you only want rows with matches in both tables. Use LEFT JOIN when you want all rows from the left table regardless of whether a match exists in the right table.",
    },
    {
        "skills": ["SQL"],
        "question_text": "What does the GROUP BY clause do in SQL?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Groups rows sharing the same values in specified columns so aggregate functions (COUNT, SUM, AVG) can be applied per group",
            "Sorts the result set by specified columns",
            "Filters rows based on a condition before aggregation",
            "Removes duplicate rows from the result set",
        ],
        "correct_answer": "Groups rows sharing the same values in specified columns so aggregate functions (COUNT, SUM, AVG) can be applied per group",
        "explanation": "`SELECT department, COUNT(*) FROM employees GROUP BY department` returns one row per department with the employee count. HAVING filters after grouping (vs WHERE which filters before).",
    },
    {
        "skills": ["SQL"],
        "question_text": "What is a SQL subquery and when might you use a CTE (Common Table Expression) instead?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "A subquery is a query nested inside another query; CTEs (WITH clause) are preferred for readability, reuse, and recursive queries",
            "A CTE is a subquery stored permanently in the database; subqueries are temporary",
            "Subqueries run faster than CTEs in all database engines",
            "CTEs and subqueries are syntactically identical",
        ],
        "correct_answer": "A subquery is a query nested inside another query; CTEs (WITH clause) are preferred for readability, reuse, and recursive queries",
        "explanation": "CTEs make complex queries more readable by naming intermediate result sets. They also support recursion (`WITH RECURSIVE`) for hierarchical data. Performance differences are engine-specific.",
    },

    # ==========================================================================
    # MongoDB
    # ==========================================================================
    {
        "skills": ["MongoDB"],
        "question_text": "How does MongoDB store data?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "As BSON (Binary JSON) documents in collections, without a fixed schema",
            "As rows in tables with a rigid schema",
            "As key-value pairs in a flat file",
            "As XML documents in a tree structure",
        ],
        "correct_answer": "As BSON (Binary JSON) documents in collections, without a fixed schema",
        "explanation": "MongoDB is a document store. Documents in the same collection can have different fields (schema-less by default). BSON extends JSON with additional types like ObjectId, Date, and Binary.",
    },
    {
        "skills": ["MongoDB"],
        "question_text": "What is the MongoDB aggregation pipeline?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A framework for data transformation and computation where documents pass through a sequence of stages (e.g., $match, $group, $sort)",
            "A replication mechanism that keeps secondary nodes in sync with the primary",
            "A sharding strategy for distributing data across multiple servers",
            "A schema validation tool for enforcing document structure",
        ],
        "correct_answer": "A framework for data transformation and computation where documents pass through a sequence of stages (e.g., $match, $group, $sort)",
        "explanation": "The aggregation pipeline processes documents in stages. Common stages: `$match` (filter), `$group` (aggregate), `$project` (reshape), `$sort`, `$limit`. It is MongoDB's equivalent of SQL GROUP BY + JOIN + WHERE.",
    },

    # ==========================================================================
    # HTML
    # ==========================================================================
    {
        "skills": ["HTML"],
        "question_text": "What is the purpose of the `alt` attribute on an `<img>` tag?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Provides alternative text for screen readers and displays when the image fails to load",
            "Specifies the image URL",
            "Sets the width and height of the image",
            "Links the image to another page",
        ],
        "correct_answer": "Provides alternative text for screen readers and displays when the image fails to load",
        "explanation": "The `alt` attribute is essential for accessibility. Screen readers read it aloud for visually impaired users. It also appears as fallback text when the image cannot be loaded.",
    },
    {
        "skills": ["HTML"],
        "question_text": "What is the difference between inline and block-level HTML elements?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Block elements start on a new line and take full width; inline elements flow within text and only take as much width as needed",
            "Inline elements start on a new line; block elements flow within text",
            "Block elements cannot contain other elements; inline elements can",
            "Both are identical in behavior but styled differently",
        ],
        "correct_answer": "Block elements start on a new line and take full width; inline elements flow within text and only take as much width as needed",
        "explanation": "Examples: `<div>`, `<p>`, `<h1>` are block elements. `<span>`, `<a>`, `<strong>` are inline elements. CSS `display` property can change this behavior.",
    },

    # ==========================================================================
    # CSS
    # ==========================================================================
    {
        "skills": ["CSS"],
        "question_text": "What does CSS specificity determine?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Which CSS rule is applied when multiple conflicting rules target the same element — higher specificity wins",
            "The order in which CSS animations execute",
            "The number of elements a CSS rule can target",
            "The performance cost of a CSS selector",
        ],
        "correct_answer": "Which CSS rule is applied when multiple conflicting rules target the same element — higher specificity wins",
        "explanation": "Specificity hierarchy: inline styles > ID selectors > class/attribute/pseudo-class selectors > element/pseudo-element selectors. When specificity is equal, the later rule wins (cascade).",
    },
    {
        "skills": ["CSS"],
        "question_text": "What is the CSS box model?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A model describing the rectangular boxes generated for elements: content, padding, border, and margin",
            "A layout system for creating grid-based designs",
            "A model for animating CSS properties over time",
            "A specification for responsive breakpoints",
        ],
        "correct_answer": "A model describing the rectangular boxes generated for elements: content, padding, border, and margin",
        "explanation": "Every HTML element is a box. From inside out: content → padding (space inside border) → border → margin (space outside border). `box-sizing: border-box` includes padding and border in the element's width.",
    },

    # ==========================================================================
    # React
    # ==========================================================================
    {
        "skills": ["React"],
        "question_text": "What is the Virtual DOM in React?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "An in-memory representation of the real DOM; React diffs it with the actual DOM and applies only the minimal required changes",
            "A browser-native API for fast DOM manipulation",
            "A shadow copy of the DOM stored in localStorage",
            "A JavaScript file that maps component names to DOM elements",
        ],
        "correct_answer": "An in-memory representation of the real DOM; React diffs it with the actual DOM and applies only the minimal required changes",
        "explanation": "React maintains a virtual DOM tree. On state change, it renders a new virtual tree, diffs it against the old one (reconciliation), and batches the minimal set of real DOM updates — making UI updates efficient.",
    },
    {
        "skills": ["React"],
        "question_text": "What is the purpose of React's `useEffect` hook?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Performs side effects (data fetching, subscriptions, DOM mutations) after rendering, with optional cleanup",
            "Creates and manages component state",
            "Memoizes expensive computations to avoid redundant recalculations",
            "Passes data from child components to parent components",
        ],
        "correct_answer": "Performs side effects (data fetching, subscriptions, DOM mutations) after rendering, with optional cleanup",
        "explanation": "`useEffect(() => { /* effect */ return () => { /* cleanup */ }; }, [deps])`. The dependency array controls when the effect re-runs. An empty array means 'run once after mount'.",
    },
    {
        "skills": ["React"],
        "question_text": "What is the difference between controlled and uncontrolled components in React?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "In controlled components, form data is managed by React state; in uncontrolled components, form data is managed by the DOM via refs",
            "Controlled components render faster; uncontrolled components are more accessible",
            "Uncontrolled components use Redux; controlled components use local state",
            "Both are identical but use different syntax",
        ],
        "correct_answer": "In controlled components, form data is managed by React state; in uncontrolled components, form data is managed by the DOM via refs",
        "explanation": "Controlled: `<input value={state} onChange={setState} />` — React is the source of truth. Uncontrolled: `<input ref={myRef} />` — DOM manages value, read on demand via ref.",
    },

    # ==========================================================================
    # FastAPI
    # ==========================================================================
    {
        "skills": ["FastAPI"],
        "question_text": "What is the purpose of Pydantic models in FastAPI?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Automatic data validation, serialization, and documentation of request/response bodies",
            "Database ORM for interacting with SQL databases",
            "Authentication and authorization middleware",
            "Background task scheduling",
        ],
        "correct_answer": "Automatic data validation, serialization, and documentation of request/response bodies",
        "explanation": "FastAPI uses Pydantic models to validate incoming JSON, serialize outgoing responses, and auto-generate OpenAPI/Swagger documentation. Type annotations drive all three.",
    },
    {
        "skills": ["FastAPI"],
        "question_text": "What is dependency injection in FastAPI and why is it useful?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A system where FastAPI automatically resolves and provides shared resources (like DB sessions) to route handlers, enabling reuse and testability",
            "A way to inject JavaScript dependencies into the FastAPI server",
            "A method for importing Python modules at runtime",
            "An ORM pattern for lazy-loading database relationships",
        ],
        "correct_answer": "A system where FastAPI automatically resolves and provides shared resources (like DB sessions) to route handlers, enabling reuse and testability",
        "explanation": "`Depends(get_db)` tells FastAPI to call `get_db()` and pass its result to the route handler. This makes it trivial to swap dependencies in tests and keeps route handlers clean.",
    },

    # ==========================================================================
    # Node.js
    # ==========================================================================
    {
        "skills": ["Node.js"],
        "question_text": "What is the event loop in Node.js?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A mechanism that allows Node.js to perform non-blocking I/O by offloading operations to the system kernel and processing callbacks when they complete",
            "A loop that continuously polls for new HTTP requests",
            "A system for managing multiple CPU cores in Node.js",
            "A garbage collection algorithm used by the V8 engine",
        ],
        "correct_answer": "A mechanism that allows Node.js to perform non-blocking I/O by offloading operations to the system kernel and processing callbacks when they complete",
        "explanation": "Node.js is single-threaded. The event loop enables concurrency by delegating I/O to libuv (which uses threads/kernel async), then executing the provided callbacks when operations complete — no thread blocking.",
    },

    # ==========================================================================
    # Machine Learning
    # ==========================================================================
    {
        "skills": ["Machine Learning"],
        "question_text": "What is overfitting in machine learning?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A model learns the training data too well (including noise) and performs poorly on unseen data",
            "A model is too simple to capture patterns in the training data",
            "A model trains for too few epochs",
            "A model uses too many features during inference",
        ],
        "correct_answer": "A model learns the training data too well (including noise) and performs poorly on unseen data",
        "explanation": "Overfitting = high training accuracy, low validation/test accuracy. Solutions: regularization (L1/L2), dropout, early stopping, more training data, simpler models.",
    },
    {
        "skills": ["Machine Learning"],
        "question_text": "What is the bias-variance tradeoff in machine learning?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Bias is error from wrong assumptions (underfitting); variance is error from sensitivity to training data fluctuations (overfitting). Reducing one tends to increase the other.",
            "Bias is the training set error; variance is the test set error",
            "High bias always leads to high variance and vice versa",
            "Bias and variance are both reduced by increasing model complexity",
        ],
        "correct_answer": "Bias is error from wrong assumptions (underfitting); variance is error from sensitivity to training data fluctuations (overfitting). Reducing one tends to increase the other.",
        "explanation": "Simple models → high bias, low variance (underfitting). Complex models → low bias, high variance (overfitting). The goal is to find the sweet spot that minimizes total error on unseen data.",
    },
    {
        "skills": ["Machine Learning"],
        "question_text": "What does cross-validation do?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Provides a more reliable estimate of model performance by training and evaluating on multiple different train/test splits of the data",
            "Trains multiple models and selects the best one automatically",
            "Validates that the training data is correctly formatted",
            "Tests the model on data from a different domain",
        ],
        "correct_answer": "Provides a more reliable estimate of model performance by training and evaluating on multiple different train/test splits of the data",
        "explanation": "k-Fold CV splits data into k folds, trains k models (each with a different validation fold), and averages results. This reduces variance in the performance estimate and makes better use of limited data.",
    },

    # ==========================================================================
    # Deep Learning
    # ==========================================================================
    {
        "skills": ["Deep Learning"],
        "question_text": "What is the vanishing gradient problem in deep neural networks?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "Gradients become exponentially small as they are backpropagated through many layers, making early layers learn very slowly or not at all",
            "The model's weights grow too large during training, causing numerical overflow",
            "The learning rate decays to zero during training",
            "Gradients are computed incorrectly due to floating-point precision errors",
        ],
        "correct_answer": "Gradients become exponentially small as they are backpropagated through many layers, making early layers learn very slowly or not at all",
        "explanation": "With sigmoid/tanh activations, gradients in early layers are products of many small numbers (<1), shrinking to near-zero. Solutions: ReLU activations, batch normalization, residual connections (ResNet), better weight initialization.",
    },
    {
        "skills": ["Deep Learning"],
        "question_text": "What is the purpose of dropout regularization in neural networks?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Randomly deactivates a fraction of neurons during training to prevent co-adaptation and reduce overfitting",
            "Reduces the learning rate after each epoch",
            "Removes neurons with zero weights from the network permanently",
            "Clips gradient values to prevent exploding gradients",
        ],
        "correct_answer": "Randomly deactivates a fraction of neurons during training to prevent co-adaptation and reduce overfitting",
        "explanation": "Dropout forces the network to learn redundant representations. At each training step, random neurons are zeroed out with probability p. At inference, all neurons are active but outputs are scaled by (1-p).",
    },

    # ==========================================================================
    # Git
    # ==========================================================================
    {
        "skills": ["Git"],
        "question_text": "What is the difference between `git merge` and `git rebase`?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "`git merge` creates a merge commit preserving the full branch history; `git rebase` replays commits on top of another branch, creating a linear history",
            "`git rebase` creates a merge commit; `git merge` replays commits to create linear history",
            "Both produce identical results",
            "`git merge` is only for merging remote branches; `git rebase` is for local branches",
        ],
        "correct_answer": "`git merge` creates a merge commit preserving the full branch history; `git rebase` replays commits on top of another branch, creating a linear history",
        "explanation": "Merge is non-destructive and preserves context. Rebase rewrites commit history for a cleaner log — avoid rebasing public/shared branches as it changes commit SHAs.",
    },
    {
        "skills": ["Git"],
        "question_text": "What does `git stash` do?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Temporarily saves uncommitted changes (both staged and unstaged) so you can work on something else with a clean working directory",
            "Permanently deletes uncommitted changes from the working directory",
            "Creates a new branch to save the current changes",
            "Commits all changes with a default message",
        ],
        "correct_answer": "Temporarily saves uncommitted changes (both staged and unstaged) so you can work on something else with a clean working directory",
        "explanation": "`git stash` pushes changes onto a stash stack. Use `git stash pop` to restore them. Useful for quickly switching context without creating a commit.",
    },
    {
        "skills": ["Git"],
        "question_text": "What is a Git merge conflict and how is it typically resolved?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A conflict occurs when two branches modify the same part of a file differently; it is resolved by manually editing the conflict markers and committing the result",
            "A conflict occurs when two developers push to the same branch simultaneously; Git resolves it automatically",
            "A conflict occurs when a branch is behind the remote; resolved by `git pull`",
            "A conflict occurs when the commit message is identical; resolved by rebasing",
        ],
        "correct_answer": "A conflict occurs when two branches modify the same part of a file differently; it is resolved by manually editing the conflict markers and committing the result",
        "explanation": "Git marks conflicts with `<<<<<<`, `=======`, `>>>>>>>` markers. The developer chooses which changes to keep (or combines them), removes the markers, stages the file, and commits.",
    },

    # ==========================================================================
    # Docker
    # ==========================================================================
    {
        "skills": ["Docker"],
        "question_text": "What is the difference between a Docker image and a Docker container?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "An image is a read-only template/blueprint; a container is a running instance of an image",
            "A container is a blueprint; an image is a running process",
            "Images are stored in the cloud; containers are stored locally",
            "Both are identical — 'image' and 'container' are interchangeable terms",
        ],
        "correct_answer": "An image is a read-only template/blueprint; a container is a running instance of an image",
        "explanation": "Images are built from Dockerfiles and stored in registries. Containers are ephemeral running instances created from images. Multiple containers can be started from the same image.",
    },
    {
        "skills": ["Docker"],
        "question_text": "What is the purpose of a `Dockerfile`?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A text file containing instructions to build a Docker image layer by layer",
            "A configuration file for running multiple Docker containers simultaneously",
            "A file that stores Docker Hub credentials",
            "A manifest listing which containers are currently running",
        ],
        "correct_answer": "A text file containing instructions to build a Docker image layer by layer",
        "explanation": "Each instruction in a Dockerfile (FROM, RUN, COPY, CMD, etc.) creates a new layer. Layers are cached and reused when unchanged, making builds fast.",
    },

    # ==========================================================================
    # Linux
    # ==========================================================================
    {
        "skills": ["Linux"],
        "question_text": "What does `chmod 755 file.sh` do in Linux?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Sets permissions: owner can read/write/execute; group and others can read/execute only",
            "Sets permissions: everyone can read/write/execute",
            "Sets permissions: owner can read/write only; group and others have no permissions",
            "Removes all permissions from the file",
        ],
        "correct_answer": "Sets permissions: owner can read/write/execute; group and others can read/execute only",
        "explanation": "chmod uses octal: 7 = rwx (4+2+1), 5 = rx (4+1), 0 = no permissions. 755 → owner: rwx (7), group: rx (5), others: rx (5).",
    },
    {
        "skills": ["Linux"],
        "question_text": "What is the purpose of the `grep` command in Linux?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Searches for lines matching a pattern within files or standard input",
            "Copies files from one location to another",
            "Displays the current directory path",
            "Lists running processes",
        ],
        "correct_answer": "Searches for lines matching a pattern within files or standard input",
        "explanation": "`grep 'pattern' file.txt` prints all lines containing 'pattern'. Common flags: `-i` (case-insensitive), `-r` (recursive), `-n` (line numbers), `-v` (invert match).",
    },

    # ==========================================================================
    # NLP
    # ==========================================================================
    {
        "skills": ["Natural Language Processing"],
        "question_text": "What is tokenization in NLP?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "The process of splitting text into smaller units (tokens) such as words, subwords, or characters",
            "Converting text to numerical embeddings",
            "Removing stop words from text",
            "Classifying text into predefined categories",
        ],
        "correct_answer": "The process of splitting text into smaller units (tokens) such as words, subwords, or characters",
        "explanation": "Tokenization is usually the first step in an NLP pipeline. Modern LLMs use subword tokenization (BPE, WordPiece) to handle out-of-vocabulary words and balance vocabulary size vs. sequence length.",
    },
    {
        "skills": ["Natural Language Processing"],
        "question_text": "What is the Transformer architecture's key innovation over RNNs?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "Self-attention allows direct computation between any two positions in a sequence, enabling parallelization and capturing long-range dependencies better than RNNs",
            "Transformers process sequences token by token, making them faster than RNNs",
            "Transformers use convolutional layers instead of recurrent layers",
            "Transformers require no training data because of their attention mechanism",
        ],
        "correct_answer": "Self-attention allows direct computation between any two positions in a sequence, enabling parallelization and capturing long-range dependencies better than RNNs",
        "explanation": "RNNs process sequences sequentially and struggle with long-range dependencies. Transformers compute all pairwise attention scores simultaneously, enabling full parallelism on GPUs and better modeling of distant token relationships.",
    },

    # ==========================================================================
    # PostgreSQL
    # ==========================================================================
    {
        "skills": ["PostgreSQL"],
        "question_text": "What is the purpose of `EXPLAIN ANALYZE` in PostgreSQL?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Executes the query and shows the actual execution plan with real timing and row count statistics",
            "Validates the SQL syntax without executing the query",
            "Shows the estimated query plan without executing it",
            "Displays the table schema and column statistics",
        ],
        "correct_answer": "Executes the query and shows the actual execution plan with real timing and row count statistics",
        "explanation": "`EXPLAIN` shows the estimated plan. `EXPLAIN ANALYZE` actually runs the query and shows real execution times, actual row counts, and loop counts — essential for query performance tuning.",
    },
    {
        "skills": ["PostgreSQL"],
        "question_text": "What is a PostgreSQL sequence used for?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "An auto-incrementing integer generator, typically used to provide unique IDs for primary keys",
            "A sorted index structure for fast range queries",
            "A queue for storing and processing messages",
            "A backup mechanism for storing table snapshots",
        ],
        "correct_answer": "An auto-incrementing integer generator, typically used to provide unique IDs for primary keys",
        "explanation": "`SERIAL` and `BIGSERIAL` column types implicitly create sequences. You can also create them explicitly with `CREATE SEQUENCE` and use `nextval()` to get the next value.",
    },

    # ==========================================================================
    # Computer Vision
    # ==========================================================================
    {
        "skills": ["Computer Vision"],
        "question_text": "What is a convolutional neural network (CNN) and why is it well-suited for image processing?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A neural network with convolutional layers that learn local spatial features using shared weights (filters), making them translation-invariant and parameter-efficient",
            "A neural network that processes images pixel by pixel using RNN layers",
            "A neural network that uses attention to model global image relationships",
            "A neural network with fully connected layers that processes flattened image vectors",
        ],
        "correct_answer": "A neural network with convolutional layers that learn local spatial features using shared weights (filters), making them translation-invariant and parameter-efficient",
        "explanation": "Convolutional filters slide over input feature maps, detecting local patterns (edges, textures). Weight sharing greatly reduces parameters. Stacking convolutions with pooling builds hierarchical feature representations.",
    },

    # ==========================================================================
    # Statistics and Probability
    # ==========================================================================
    {
        "skills": ["Statistics and Probability"],
        "question_text": "When summarizing a heavily right-skewed dataset (such as household income), why is the median usually preferred over the mean?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "The median is resistant to extreme high outliers, whereas the mean is pulled upward by the right tail",
            "The median always equals the mode in skewed distributions",
            "The mean cannot be computed for positive continuous variables",
            "The median incorporates every observation's squared deviation from the center",
        ],
        "correct_answer": "The median is resistant to extreme high outliers, whereas the mean is pulled upward by the right tail",
        "explanation": "Because the median depends only on the middle rank(s) of ordered data, extreme outliers in the right tail do not shift it drastically, unlike the arithmetic mean.",
    },
    {
        "skills": ["Statistics and Probability"],
        "question_text": "In Bayes' theorem, if a disease has 1% prevalence in a population and a diagnostic test has 95% sensitivity and 90% specificity, what is the approximate probability that a person who tests positive actually has the disease?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "About 8.8%",
            "About 95.0%",
            "About 90.0%",
            "About 50.0%",
        ],
        "correct_answer": "About 8.8%",
        "explanation": "P(D|+) = (0.95 * 0.01) / (0.95 * 0.01 + 0.10 * 0.99) = 0.0095 / (0.0095 + 0.099) = 0.0095 / 0.1085 ≈ 8.76%. Low base-rate prevalence produces many false positives even with high specificity.",
    },
    {
        "skills": ["Statistics and Probability"],
        "question_text": "What does a p-value of 0.03 in a two-sided hypothesis test formally represent?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "The probability of observing a test statistic at least as extreme as the sample result, assuming the null hypothesis is true",
            "The probability that the null hypothesis is true given the observed sample data",
            "The probability that the alternative hypothesis is false",
            "The percentage of variance in the outcome explained by the sample size",
        ],
        "correct_answer": "The probability of observing a test statistic at least as extreme as the sample result, assuming the null hypothesis is true",
        "explanation": "A p-value is P(data as or more extreme | H0), NOT P(H0 | data). Confusing the two is the classic prosecutor's fallacy.",
    },
    {
        "skills": ["Statistics and Probability"],
        "question_text": "According to the Central Limit Theorem (CLT), when independent and identically distributed (i.i.d.) samples of size n are drawn from a non-normal population with finite mean μ and finite variance σ², how does the sampling distribution of the sample mean X̄ behave as n grows large?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "It approaches a normal distribution with mean μ and variance σ² / n",
            "It approaches a uniform distribution with mean μ and variance σ²",
            "It approaches a normal distribution with mean μ / n and variance σ²",
            "It retains the exact skewness of the original population regardless of n",
        ],
        "correct_answer": "It approaches a normal distribution with mean μ and variance σ² / n",
        "explanation": "The CLT guarantees that for i.i.d. random variables with finite variance σ², the distribution of the sample mean converges in distribution to N(μ, σ²/n) as n becomes large, with standard error σ/√n.",
    },

    # ==========================================================================
    # Data Analysis
    # ==========================================================================
    {
        "skills": ["Data Analysis"],
        "question_text": "During exploratory data analysis (EDA), what is the primary purpose of plotting a boxplot across categories?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "To compare medians, interquartile ranges (spread), skewness, and potential outliers across groups",
            "To compute exact causal effects between two continuous variables",
            "To train a supervised classification model on categorical labels",
            "To measure the Pearson correlation coefficient between two time series",
        ],
        "correct_answer": "To compare medians, interquartile ranges (spread), skewness, and potential outliers across groups",
        "explanation": "A boxplot displays the five-number summary (Q1, median, Q3, whiskers) and outlier points, making side-by-side distribution comparison across categories immediate.",
    },
    {
        "skills": ["Data Analysis"],
        "question_text": "What is Simpson's Paradox in data analysis?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "A trend that appears in several subgroups of data reverses or disappears when the subgroups are aggregated",
            "A phenomenon where increasing sample size always increases statistical significance",
            "A bias caused solely by using median imputation on missing values",
            "An error where two independent variables have zero covariance but high correlation",
        ],
        "correct_answer": "A trend that appears in several subgroups of data reverses or disappears when the subgroups are aggregated",
        "explanation": "Simpson's Paradox occurs when a confounding variable and unequal subgroup sizes cause aggregated percentages or slopes to point in the opposite direction of every stratified subgroup.",
    },
    {
        "skills": ["Data Analysis"],
        "question_text": "When analyzing daily active users over a 12-month period, a spike appears every 7 days. Which step best isolates the long-term growth trend from weekly cycles?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Applying a 7-day rolling average or seasonal time-series decomposition into trend, seasonal, and residual components",
            "Sorting all daily observations from smallest to largest before plotting",
            "Dropping all weekend rows from the dataset permanently",
            "Replacing daily counts with cumulative sums only",
        ],
        "correct_answer": "Applying a 7-day rolling average or seasonal time-series decomposition into trend, seasonal, and residual components",
        "explanation": "A 7-day moving average smooths out the weekly periodicity, and seasonal decomposition explicitly separates trend, weekly seasonality, and irregular residuals.",
    },
    {
        "skills": ["Data Analysis"],
        "question_text": "In an A/B test on conversion rate, an analyst peeks at the p-value daily and stops the experiment as soon as p < 0.05 without sequential correction. What is the main statistical consequence?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "The family-wise Type I error (false positive) rate inflates well above the nominal 5% threshold",
            "The statistical power drops to zero regardless of effect size",
            "The confidence interval width shrinks to zero automatically",
            "The randomization between control and treatment groups becomes deterministic",
        ],
        "correct_answer": "The family-wise Type I error (false positive) rate inflates well above the nominal 5% threshold",
        "explanation": "Repeated optional stopping without alpha-spending or sequential testing corrections gives random noise multiple chances to cross p < 0.05, inflating false discoveries.",
    },

    # ==========================================================================
    # Data Preprocessing
    # ==========================================================================
    {
        "skills": ["Data Preprocessing"],
        "question_text": "Why is one-hot encoding generally preferred over integer label encoding (e.g., Red=0, Green=1, Blue=2) for nominal categorical features in linear models?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "One-hot encoding avoids imposing an artificial ordinal ranking or distance relationship between unrelated categories",
            "One-hot encoding always reduces the number of columns in the feature matrix",
            "One-hot encoding automatically removes all missing values from numeric columns",
            "Linear models cannot multiply floating-point weights by integer-encoded columns",
        ],
        "correct_answer": "One-hot encoding avoids imposing an artificial ordinal ranking or distance relationship between unrelated categories",
        "explanation": "Assigning 0, 1, 2 implies Blue > Green > Red and that Blue - Green = Green - Red, which distorts linear combinations and distance metrics. Binary indicator columns avoid this.",
    },
    {
        "skills": ["Data Preprocessing"],
        "question_text": "Which practice prevents data leakage when standardizing numerical features before training a machine learning model?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Fitting the scaler (computing mean and standard deviation) only on the training split, then transforming validation and test splits using those training parameters",
            "Fitting the scaler on the entire dataset before performing the train-test split",
            "Fitting a separate scaler independently on the test set labels",
            "Replacing all test features with the global dataset median prior to splitting",
        ],
        "correct_answer": "Fitting the scaler (computing mean and standard deviation) only on the training split, then transforming validation and test splits using those training parameters",
        "explanation": "Computing statistics on the full dataset leaks test distribution information into training. Using a pipeline that fits scalers/imputers solely on training folds prevents leakage.",
    },
    {
        "skills": ["Data Preprocessing"],
        "question_text": "When a numeric feature contains significant outliers (e.g., extreme sensor spikes), why is RobustScaler often preferred over MinMaxScaler?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "RobustScaler centers and scales using the median and interquartile range (IQR), so extreme outliers do not compress the bulk of normal values into a tiny interval",
            "RobustScaler guarantees all transformed values lie strictly between 0 and 1",
            "RobustScaler converts skewed features into exact uniform distributions",
            "RobustScaler deletes outlier rows automatically during transform()",
        ],
        "correct_answer": "RobustScaler centers and scales using the median and interquartile range (IQR), so extreme outliers do not compress the bulk of normal values into a tiny interval",
        "explanation": "MinMaxScaler divides by (max - min), so one massive outlier squashes all typical observations near 0. Median and IQR are robust statistics insensitive to extreme tails.",
    },
    {
        "skills": ["Data Preprocessing"],
        "question_text": "If a dataset has 2% missing values in an important predictor and missingness is Missing At Random (MAR) conditioned on other observed columns, what happens if you apply naive mean imputation before fitting linear regression?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "It underestimates the feature's variance, distorts correlations with other variables, and can bias regression slope estimates",
            "It produces unbiased variance and covariance estimates equivalent to multiple imputation",
            "It increases the effective sample size of complete-case predictors without distortion",
            "It automatically converts MAR data into Missing Completely At Random (MCAR)",
        ],
        "correct_answer": "It underestimates the feature's variance, distorts correlations with other variables, and can bias regression slope estimates",
        "explanation": "Replacing missing values with a constant single mean spikes the distribution at the center, artificially shrinks variance, ignores conditional relationships under MAR, and attenuates/biases coefficients.",
    },

    # ==========================================================================
    # Model Evaluation
    # ==========================================================================
    {
        "skills": ["Model Evaluation"],
        "question_text": "Why can raw accuracy be misleading on a fraud detection dataset where only 0.5% of transactions are fraudulent?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "A trivial model predicting 'not fraud' for every transaction achieves 99.5% accuracy while catching zero fraud cases",
            "Accuracy cannot be computed for binary classification problems",
            "Accuracy penalizes false positives twice as heavily as false negatives",
            "Accuracy requires predicted probabilities rather than class labels",
        ],
        "correct_answer": "A trivial model predicting 'not fraud' for every transaction achieves 99.5% accuracy while catching zero fraud cases",
        "explanation": "Under severe class imbalance, accuracy is dominated by the majority class. Precision, recall, F1-score, and PR-AUC better reflect minority-class performance.",
    },
    {
        "skills": ["Model Evaluation"],
        "question_text": "In a medical screening model where missing a true positive condition (false negative) is far costlier than a false alarm, which metric should you primarily optimize and monitor?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Recall (Sensitivity)",
            "Specificity only",
            "Mean Squared Error (MSE)",
            "R-squared",
        ],
        "correct_answer": "Recall (Sensitivity)",
        "explanation": "Recall = TP / (TP + FN) directly measures the fraction of actual positive cases detected, minimizing false negatives.",
    },
    {
        "skills": ["Model Evaluation"],
        "question_text": "When comparing ROC-AUC and Precision-Recall AUC (PR-AUC) on a highly imbalanced dataset with rare positives, why is PR-AUC often more informative?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "PR-AUC ignores true negatives and focuses on positive predictive value (precision) vs. recall, whereas ROC-AUC's false-positive rate stays small when true negatives dominate",
            "PR-AUC is always higher than ROC-AUC on imbalanced datasets",
            "ROC-AUC cannot be computed when predicted probabilities are between 0 and 1",
            "PR-AUC measures regression residual normality rather than classification ranking",
        ],
        "correct_answer": "PR-AUC ignores true negatives and focuses on positive predictive value (precision) vs. recall, whereas ROC-AUC's false-positive rate stays small when true negatives dominate",
        "explanation": "In ROC space, FPR = FP / (FP + TN) can look reassuringly low when TN is huge even if FP outnumbers TP. Precision = TP / (TP + FP) exposes false positives directly.",
    },
    {
        "skills": ["Model Evaluation"],
        "question_text": "When evaluating a classification model whose training data contains multiple samples per patient (or user) and the goal is to generalize to unseen patients, why should GroupKFold be used instead of standard StratifiedKFold?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "GroupKFold ensures all records from the same patient appear strictly in either training or validation in each fold, preventing subject-level data leakage",
            "GroupKFold forces every fold to have identical target class counts even if it splits a patient across train and validation",
            "GroupKFold trains on the test set first to calibrate class thresholds",
            "GroupKFold eliminates the need for a held-out evaluation split",
        ],
        "correct_answer": "GroupKFold ensures all records from the same patient appear strictly in either training or validation in each fold, preventing subject-level data leakage",
        "explanation": "Standard K-fold can place correlated observations from the same patient in both train and validation, letting the model memorize patient-specific traits and inflating validation scores.",
    },

    # ==========================================================================
    # Dynamic Programming
    # ==========================================================================
    {
        "skills": ["Dynamic Programming"],
        "question_text": "What are the two fundamental properties a problem must exhibit for Dynamic Programming (DP) to be applicable?",
        "question_type": "mcq",
        "difficulty": "easy",
        "options": [
            "Optimal substructure and overlapping subproblems",
            "Greedy choice property and strictly sorted input",
            "Bipartite graph structure and negative edge weights",
            "Constant space complexity and randomized transitions",
        ],
        "correct_answer": "Optimal substructure and overlapping subproblems",
        "explanation": "Optimal substructure means an optimal solution can be built from optimal solutions to subproblems; overlapping subproblems means the same subproblems recur repeatedly and benefit from memoization or tabulation.",
    },
    {
        "skills": ["Dynamic Programming"],
        "question_text": "In the 0/1 Knapsack problem with N items and integer capacity W, what is the standard bottom-up DP time complexity, and why can space be optimized from O(N * W) to O(W)?",
        "question_type": "mcq",
        "difficulty": "medium",
        "options": [
            "Time is O(N * W); space reduces to O(W) using a 1D array iterated backward from W down to item weight so each item is used at most once",
            "Time is O(N log W); space reduces to O(W) by iterating forward from 0 to W",
            "Time is O(2^N); space reduces to O(1) using memoization",
            "Time is O(N + W); space reduces to O(N) by sorting items by value",
        ],
        "correct_answer": "Time is O(N * W); space reduces to O(W) using a 1D array iterated backward from W down to item weight so each item is used at most once",
        "explanation": "Each state dp[i][w] only depends on row i-1. Iterating capacity w downward in a 1D array ensures dp[w - weight] still holds the previous row's value, enforcing the 0/1 (at most once) constraint.",
    },
    {
        "skills": ["Dynamic Programming"],
        "question_text": "For computing the Longest Increasing Subsequence (LIS) of an array of length n, how does the patience-sorting (binary search + tails array) DP optimization improve over the standard O(n²) DP?",
        "question_type": "mcq",
        "difficulty": "hard",
        "options": [
            "It maintains the smallest possible ending value for each subsequence length in a sorted tails array, using binary search to achieve O(n log n) time",
            "It sorts the original array first and runs Kadane's algorithm in O(n) time",
            "It uses a hash table of all 2^n subsequences to look up transitions in O(1) expected time",
            "It restricts subsequences to contiguous subarrays to avoid nested loops",
        ],
        "correct_answer": "It maintains the smallest possible ending value for each subsequence length in a sorted tails array, using binary search to achieve O(n log n) time",
        "explanation": "The tails[k] array is monotonically increasing, allowing binary search (bisect_left for strictly increasing LIS) in O(log n) per element, reducing total runtime from O(n²) to O(n log n).",
    },
]


# ---------------------------------------------------------------------------
# Seeding logic
# ---------------------------------------------------------------------------

def seed_questions(db) -> dict:
    """
    Idempotent question and question-skill seeding.
    Returns counts: skills_found, questions_created, questions_skipped, mappings_created.
    """
    stats = {
        "skills_found": 0,
        "skills_missing": 0,
        "questions_created": 0,
        "questions_skipped": 0,
        "mappings_created": 0,
    }

    # Pre-load skill name → id map
    all_skills = db.query(Skill).all()
    skill_map = {s.name: s.id for s in all_skills}
    stats["skills_found"] = len(skill_map)

    for entry in QUESTION_BANK:
        # Resolve skill IDs for this question
        skill_ids = []
        missing = []
        for sname in entry["skills"]:
            if sname in skill_map:
                skill_ids.append(skill_map[sname])
            else:
                missing.append(sname)

        if missing:
            print(f"  [!] Skipping question (missing skills: {missing}): {entry['question_text'][:60]}")
            stats["skills_missing"] += 1
            continue

        # Check for duplicate by question_text
        existing = (
            db.query(Question)
            .filter(Question.question_text == entry["question_text"])
            .first()
        )
        if existing:
            stats["questions_skipped"] += 1
            continue

        # Create question
        q = Question(
            question_text=entry["question_text"],
            question_type=entry["question_type"],
            difficulty=entry["difficulty"],
            options=entry.get("options"),
            correct_answer=entry.get("correct_answer"),
            explanation=entry.get("explanation"),
        )
        db.add(q)
        db.flush()  # Get the id without committing

        # Create question-skill mappings
        weight = round(1.0 / len(skill_ids), 4) if len(skill_ids) > 1 else 1.0
        for sid in skill_ids:
            qs_mapping = QuestionSkill(question_id=q.id, skill_id=sid, weight=weight)
            db.add(qs_mapping)
            stats["mappings_created"] += 1

        stats["questions_created"] += 1

    db.commit()
    return stats


def run():
    db = SessionLocal()
    try:
        print("\n==================================================")
        print("SkillTwin-IR — Phase 5 Question Bank Seeding")
        print("==================================================")
        stats = seed_questions(db)
        print(f"\n  Skills available in DB : {stats['skills_found']}")
        print(f"  Questions created      : {stats['questions_created']}")
        print(f"  Questions skipped      : {stats['questions_skipped']} (already existed)")
        print(f"  Mappings created       : {stats['mappings_created']}")
        if stats["skills_missing"]:
            print(f"  Questions skipped due to missing skills: {stats['skills_missing']}")
        print("\nSeeding complete.\n")
    finally:
        db.close()


if __name__ == "__main__":
    run()
