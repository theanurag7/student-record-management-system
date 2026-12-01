import sqlite3
import threading
import os

DB_FILE = "students.db"

# ── OS Concept: Mutex Lock ────────────────────────────────────────────────────
# Prevents two threads from writing to the DB simultaneously (data corruption).
db_lock = threading.Lock()


def _connect():
    """Open a DB connection with a timeout so we never hang forever."""
    return sqlite3.connect(DB_FILE, timeout=10)


# ══════════════════════════════════════════════════════════════════════════════
# SCHEMA SETUP
# ══════════════════════════════════════════════════════════════════════════════

def init_db():
    """
    Creates the 3 tables if they don't exist. Call once at server startup.

    Why 3 tables? — Normalisation (3NF):
      1NF : Every cell holds one atomic value (no lists in a cell).
      2NF : Every column depends on the full primary key.
      3NF : No transitive dependency.
            dept_name must NOT be stored in the students table.
            Reason: if "CSE" is renamed to "Computer Science",
            you'd need to update 500 student rows. With a separate
            departments table, it's ONE row update.

    Foreign Keys:
      students.dept_id  → departments.dept_id
      grades.student_id → students.student_id
    """
    conn = _connect()
    try:
        c = conn.cursor()
        c.executescript("""
            CREATE TABLE IF NOT EXISTS departments (
                dept_id   INTEGER PRIMARY KEY AUTOINCREMENT,
                dept_name TEXT    NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS students (
                student_id  INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT    NOT NULL,
                roll_number TEXT    NOT NULL UNIQUE,
                dept_id     INTEGER NOT NULL,
                year        INTEGER NOT NULL,
                FOREIGN KEY (dept_id) REFERENCES departments(dept_id)
            );

            CREATE TABLE IF NOT EXISTS grades (
                grade_id   INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject    TEXT    NOT NULL,
                marks      REAL    NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(student_id)
            );
        """)
        conn.commit()
    finally:
        conn.close()   # Always close, even if error occurs
    print("[DB] Tables ready.")


# ══════════════════════════════════════════════════════════════════════════════
# CREATE — Add a student
# ══════════════════════════════════════════════════════════════════════════════

def add_student(name, roll, dept_name, year):
    """
    Inserts a new student.

    Key concepts:
      - INSERT OR IGNORE: inserts dept; silently skips if it already exists (UNIQUE).
      - Parameterised query (?): never build SQL with f-strings → SQL injection risk.
      - UNIQUE on roll_number: the DB itself rejects duplicate rolls (IntegrityError).
      - finally block: guarantees conn.close() even if an exception is raised.
        Without this, an uncommitted transaction holds a write lock on SQLite,
        and the next query gets "database is locked".
    """
    conn = _connect()
    try:
        with db_lock:
            c = conn.cursor()

            # Get or create department (same connection, so no lock conflict)
            c.execute("INSERT OR IGNORE INTO departments (dept_name) VALUES (?)", (dept_name,))
            c.execute("SELECT dept_id FROM departments WHERE dept_name = ?", (dept_name,))
            dept_id = c.fetchone()[0]

            c.execute(
                "INSERT INTO students (name, roll_number, dept_id, year) VALUES (?, ?, ?, ?)",
                (name, roll, dept_id, int(year))
            )
            conn.commit()
            return f"SUCCESS: '{name}' added with roll {roll}."

    except sqlite3.IntegrityError:
        conn.rollback()   # Cancel the failed transaction cleanly
        return f"ERROR: Roll number '{roll}' already exists."
    finally:
        conn.close()      # Always runs — releases the SQLite write lock


# ══════════════════════════════════════════════════════════════════════════════
# READ — View all students
# ══════════════════════════════════════════════════════════════════════════════

def view_all():
    """
    SELECT with a JOIN.

    Why JOIN?
      students stores dept_id (just a number, e.g. 1).
      To display dept_name ("CSE"), we JOIN departments where dept_id matches.

    SQL:
        SELECT s.col, d.dept_name
        FROM   students s
        JOIN   departments d ON s.dept_id = d.dept_id

    's' and 'd' are table aliases — shorthand to avoid writing full table names.
    fetchall() returns a list of tuples: [(1, 'Anurag', '2341...', 'CSE', 2), ...]
    """
    conn = _connect()
    try:
        with db_lock:
            c = conn.cursor()
            c.execute("""
                SELECT s.student_id, s.name, s.roll_number, d.dept_name, s.year
                FROM   students s
                JOIN   departments d ON s.dept_id = d.dept_id
                ORDER  BY s.student_id
            """)
            rows = c.fetchall()
    finally:
        conn.close()

    if not rows:
        return "No students found."

    header  = f"{'ID':<5} {'Name':<20} {'Roll':<15} {'Dept':<15} {'Year'}"
    divider = "-" * 62
    lines   = [header, divider]
    for r in rows:
        lines.append(f"{r[0]:<5} {r[1]:<20} {r[2]:<15} {r[3]:<15} {r[4]}")
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# READ — Search one student by roll number
# ══════════════════════════════════════════════════════════════════════════════

def search_student(roll):
    """
    JOIN + WHERE to find a specific student.

    fetchone() returns ONE row (tuple) or None.
    Always check for None before accessing row fields.
    (roll,) → trailing comma makes it a tuple, required by sqlite3.
    """
    conn = _connect()
    try:
        with db_lock:
            c = conn.cursor()
            c.execute("""
                SELECT s.student_id, s.name, s.roll_number, d.dept_name, s.year
                FROM   students s
                JOIN   departments d ON s.dept_id = d.dept_id
                WHERE  s.roll_number = ?
            """, (roll,))
            row = c.fetchone()
    finally:
        conn.close()

    if not row:
        return f"ERROR: No student with roll '{roll}'."
    return (f"ID: {row[0]}  Name: {row[1]}  Roll: {row[2]}  "
            f"Dept: {row[3]}  Year: {row[4]}")


# ══════════════════════════════════════════════════════════════════════════════
# UPDATE — Add or update a grade
# ══════════════════════════════════════════════════════════════════════════════

def update_grade(roll, subject, marks):
    """
    Manual UPSERT (Update + Insert):
      1. Find student_id from roll number.
      2. Check if a grade for this subject already exists.
         - Exists → UPDATE marks.
         - Not exists → INSERT new grade row.

    All done in ONE connection + ONE lock block.
    Opening a second connection while a lock is held → "database is locked".
    """
    conn = _connect()
    try:
        with db_lock:
            c = conn.cursor()

            c.execute("SELECT student_id FROM students WHERE roll_number = ?", (roll,))
            result = c.fetchone()
            if not result:
                return f"ERROR: No student with roll '{roll}'."
            student_id = result[0]

            c.execute(
                "SELECT grade_id FROM grades WHERE student_id = ? AND subject = ?",
                (student_id, subject)
            )
            existing = c.fetchone()

            if existing:
                c.execute(
                    "UPDATE grades SET marks = ? WHERE grade_id = ?",
                    (float(marks), existing[0])
                )
            else:
                c.execute(
                    "INSERT INTO grades (student_id, subject, marks) VALUES (?, ?, ?)",
                    (student_id, subject, float(marks))
                )

            conn.commit()
            return f"SUCCESS: {subject} = {marks} recorded for roll {roll}."
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# DELETE — Remove a student and their grades
# ══════════════════════════════════════════════════════════════════════════════

def delete_student(roll):
    """
    Delete order matters due to FOREIGN KEY constraint:
      grades.student_id references students.student_id.
      Delete the CHILD rows (grades) BEFORE the PARENT row (student).
      Reverse order → FK violation → error.

    Reason: you can't delete a department that still has students in it.
    """
    conn = _connect()
    try:
        with db_lock:
            c = conn.cursor()

            c.execute("SELECT student_id, name FROM students WHERE roll_number = ?", (roll,))
            result = c.fetchone()
            if not result:
                return f"ERROR: No student with roll '{roll}'."

            student_id, name = result
            c.execute("DELETE FROM grades   WHERE student_id = ?", (student_id,))
            c.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
            conn.commit()
            return f"SUCCESS: '{name}' (roll {roll}) and all their grades deleted."
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# READ — View grades + average
# ══════════════════════════════════════════════════════════════════════════════

def view_grades(roll):
    """
    Uses AVG() — an aggregate function.

    Aggregate functions reduce many rows to one value:
      AVG(marks)  = sum of all marks / count of rows
      COUNT(*)    = number of rows
      SUM / MAX / MIN work the same way.

    AVG returns None if there are no rows — handle that case.
    """
    conn = _connect()
    try:
        with db_lock:
            c = conn.cursor()

            c.execute("SELECT student_id, name FROM students WHERE roll_number = ?", (roll,))
            student = c.fetchone()
            if not student:
                return f"ERROR: No student with roll '{roll}'."

            student_id, name = student

            c.execute(
                "SELECT subject, marks FROM grades WHERE student_id = ? ORDER BY subject",
                (student_id,)
            )
            rows = c.fetchall()

            c.execute("SELECT AVG(marks) FROM grades WHERE student_id = ?", (student_id,))
            avg = c.fetchone()[0]
    finally:
        conn.close()

    if not rows:
        return f"No grades recorded for {name} (roll {roll})."

    lines = [f"Grades for {name} (roll {roll}):",
             f"{'Subject':<20} {'Marks'}", "-" * 32]
    for subject, marks in rows:
        lines.append(f"{subject:<20} {marks:.1f}")
    lines.append("-" * 32)
    lines.append(f"Average: {avg:.2f}")
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# TEST BLOCK — run: python database.py
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)
        print("[TEST] Old DB removed for clean run.\n")

    init_db()

    print("\n── ADD STUDENTS ──")
    print(add_student("Anurag Pati",  "2341016227", "CSE", 2))
    print(add_student("Gyana Ranjan Sahoo", "2341016228", "IT",  2))
    print(add_student("Jayant Kumar",  "2341016229", "CSE", 3))
    print(add_student("Anurag Pati",  "2341016227", "CSE", 2))  # Duplicate → ERROR

    print("\n── VIEW ALL ──")
    print(view_all())

    print("\n── SEARCH ──")
    print(search_student("2341016228"))
    print(search_student("9999999999"))  # Not found → ERROR

    print("\n── UPDATE GRADES ──")
    print(update_grade("2341016227", "Mathematics", 88.5))
    print(update_grade("2341016227", "Networks",    91.0))
    print(update_grade("2341016227", "OS",          76.0))
    print(update_grade("2341016227", "Mathematics", 95.0))  # Update existing → 95

    print("\n── VIEW GRADES ──")
    print(view_grades("2341016227"))
    print()
    print(view_grades("2341016228"))  # No grades yet

    print("\n── DELETE ──")
    print(delete_student("2341016229"))
    print(delete_student("2341016229"))  # Already gone → ERROR

    print("\n── VIEW ALL AFTER DELETE ──")
    print(view_all())