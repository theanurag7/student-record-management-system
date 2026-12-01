# Student Record Management System (SRMS)

A multi-client, client-server application for managing student records and grades. Built in Python using **TCP sockets**, **multithreading**, and a **normalised (3NF) SQLite database**.

The project ties together three core CS subjects in one working system:

| Subject | Where it shows up |
|---|---|
| **Computer Networks** | TCP client-server communication over sockets with a custom text protocol |
| **Operating Systems** | One thread per client, a mutex lock guarding database access |
| **DBMS** | 3NF schema, foreign keys, JOINs, aggregate functions, parameterised queries |

---

## Features

- Add, search, view, and delete students
- Add or update grades per subject (upsert logic)
- View a student's grades with the computed average
- Multiple clients can connect and work at the same time
- Input validation: duplicate roll numbers and non-numeric year/marks return clean errors instead of crashing
- Graceful handling of client exit and server shutdown

---

## Architecture

```
 ┌──────────┐        TCP (127.0.0.1:65432)         ┌─────────────────────────┐
 │ client.py│  ───────────────────────────────▶   │        server.py         │
 │  (menu)  │  ◀───────────────────────────────   │  one thread per client   │
 └──────────┘        text commands / replies       └───────────┬─────────────┘
 ┌──────────┐                                                  │
 │ client.py│  ────────────────────────────────────────────────┤
 └──────────┘                                                  ▼
                                                  ┌─────────────────────────┐
                                                  │       database.py       │
                                                  │  mutex lock + SQLite    │
                                                  └───────────┬─────────────┘
                                                              ▼
                                                         students.db
```

### Files

| File | Role |
|---|---|
| `server.py` | Accepts connections, spawns a thread per client, parses commands, calls the database layer |
| `client.py` | Console menu; sends commands and prints server responses |
| `database.py` | All SQL logic, schema creation, and the mutex lock |

---

## Database Design (3NF)

Three tables, normalised so that department names are stored once:

```
departments (dept_id PK, dept_name UNIQUE)
      ▲
      │ FK
students (student_id PK, name, roll_number UNIQUE, dept_id FK, year)
      ▲
      │ FK
grades (grade_id PK, student_id FK, subject, marks)
```

- **Why a separate `departments` table?** Renaming "CSE" to "Computer Science" is one row update instead of one per student (removes a transitive dependency).
- **Parameterised queries** (`?`) are used everywhere to prevent SQL injection.
- `roll_number` is `UNIQUE`, so the database itself rejects duplicates.
- Deleting a student removes their grades first (child rows before parent row).

---

## OS Concepts Used

- **Threads:** the server starts a new `threading.Thread` for every connected client, so clients do not block each other.
- **Mutex lock:** a shared `threading.Lock` in `database.py` ensures only one thread touches the database at a time, preventing race conditions and "database is locked" errors.
- **Resource cleanup:** every connection is closed in a `finally` block so locks and sockets are always released.

---

## Network Protocol

Commands are plain text, fields separated by `|`, each message ending with a newline.

| Command | Format | Example |
|---|---|---|
| Add student | `ADD\|name\|roll\|dept\|year` | `ADD\|Test User\|1001\|CSE\|2` |
| View all | `VIEW_ALL` | `VIEW_ALL` |
| Search | `SEARCH\|roll` | `SEARCH\|1001` |
| Add/update grade | `UPDATE_GRADE\|roll\|subject\|marks` | `UPDATE_GRADE\|1001\|Maths\|90` |
| View grades | `VIEW_GRADES\|roll` | `VIEW_GRADES\|1001` |
| Delete | `DELETE\|roll` | `DELETE\|1001` |
| Disconnect | `EXIT` | `EXIT` |

Server replies start with `SUCCESS:` or `ERROR:`.

> Note: because `|` is the field separator, it cannot be used inside names or subjects.

---

## Getting Started

**Requirements:** Python 3.8+ (uses only the standard library, nothing to install).

```bash
git clone https://github.com/theanurag7/student-record-management-system.git
cd student-record-management-system
```

**1. Start the server** (terminal 1):
```bash
python server.py
```

**2. Start one or more clients** (separate terminals):
```bash
python client.py
```

**Optional:** test the database layer on its own (this resets `students.db`):
```bash
python database.py
```

---

## Sample Session

```
===== Student Record Management System =====
1. Add Student
2. View All Students
3. Search Student
4. Update / Add Grade
5. View Grades
6. Delete Student
0. Exit
Choose: 5
Roll: 2341016227
Grades for Anurag Pati (roll 2341016227):
Subject              Marks
--------------------------------
Mathematics          95.0
Networks             91.0
OS                   76.0
--------------------------------
Average: 87.33
```

---

## Known Limitations

- Runs on `127.0.0.1` only (local machine). Change `HOST` in both `server.py` and `client.py` to use it across a network.
- No authentication or encryption; intended as a learning project.
- Very large `VIEW_ALL` responses (over 4096 bytes) may be read in pieces by the client.
- Foreign key enforcement is not switched on in SQLite (`PRAGMA foreign_keys = ON`).

## Possible Improvements

- Length-prefixed messages for reliable framing
- User login with role-based access
- GUI or web front end
- Connection pooling instead of one connection per query

---

## Author

**Anurag**, B.Tech CSE, ITER, Siksha 'O' Anusandhan University
GitHub: [@theanurag7](https://github.com/theanurag7)
