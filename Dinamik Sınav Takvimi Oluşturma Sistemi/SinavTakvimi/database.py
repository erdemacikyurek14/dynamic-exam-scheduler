# database.py
# -*- coding: utf-8 -*-

import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from collections import defaultdict, deque

# ---- İsteğe bağlı modüller (Excel) ----
try:
    import pandas as pd
except Exception:
    pd = None

try:
    import openpyxl  # noqa: F401
    EXCEL_ENGINE = "openpyxl"
except Exception:
    try:
        import xlsxwriter  # noqa: F401
        EXCEL_ENGINE = "xlsxwriter"
    except Exception:
        EXCEL_ENGINE = None

DB_PATH = os.path.join(os.path.dirname(__file__), "exam_scheduler.sqlite3")

# =========================================================
# DB YARDIMCILAR & GÜNCELLEMELER
# =========================================================
@contextmanager
def get_conn():
    first_time = not os.path.exists(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        if first_time:
            _init_schema(conn)
            _seed_demo(conn)
        else:
            _apply_migrations(conn)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _init_schema(conn):
    cur = conn.cursor()

    # Users
    cur.execute("""
    CREATE TABLE IF NOT EXISTS Users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL,           -- Admin / Koordinatör
        department TEXT NOT NULL      -- All veya bölüm adı
    )""")

    # Classrooms
    cur.execute("""
    CREATE TABLE IF NOT EXISTS Classrooms(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        department TEXT NOT NULL,
        code TEXT NOT NULL,
        name TEXT NOT NULL,
        capacity INTEGER NOT NULL,    -- sınavda oturtulabilecek öğrenci (etkin kapasite)
        rows INTEGER NOT NULL,        -- boyuna sıra
        cols INTEGER NOT NULL,        -- enine sıra (grup)
        structure INTEGER NOT NULL    -- 2/3/4 lü sıra (koltuk grubu)
    )""")

    # Courses
    cur.execute("""
    CREATE TABLE IF NOT EXISTS Courses(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        department TEXT NOT NULL,
        code TEXT NOT NULL,
        name TEXT NOT NULL,
        class_level INTEGER NOT NULL,      -- 1..5
        instructor TEXT NOT NULL,
        course_type TEXT NOT NULL DEFAULT 'Zorunlu'  -- Zorunlu/Seçmeli
    )""")

    # Students
    cur.execute("""
    CREATE TABLE IF NOT EXISTS Students(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        number TEXT NOT NULL,
        name TEXT NOT NULL,
        class_level INTEGER NOT NULL,
        department TEXT NOT NULL
    )""")

    # Öğrencinin aldığı dersler
    cur.execute("""
    CREATE TABLE IF NOT EXISTS StudentCourses(
        student_id INTEGER NOT NULL REFERENCES Students(id) ON DELETE CASCADE,
        course_id  INTEGER NOT NULL REFERENCES Courses(id)  ON DELETE CASCADE,
        PRIMARY KEY(student_id, course_id)
    )""")

    # Exams
    cur.execute("""
    CREATE TABLE IF NOT EXISTS Exams(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES Courses(id) ON DELETE CASCADE,
        date TEXT NOT NULL,       -- YYYY-MM-DD
        start_time TEXT NOT NULL, -- HH:MM
        end_time TEXT NOT NULL,   -- HH:MM
        exam_type TEXT NOT NULL   -- Vize/Final/Bütünleme
    )""")

    # ExamClassrooms
    cur.execute("""
    CREATE TABLE IF NOT EXISTS ExamClassrooms(
        exam_id INTEGER NOT NULL REFERENCES Exams(id) ON DELETE CASCADE,
        classroom_id INTEGER NOT NULL REFERENCES Classrooms(id) ON DELETE CASCADE,
        PRIMARY KEY(exam_id, classroom_id)
    )""")

    # SeatingPlans
    cur.execute("""
    CREATE TABLE IF NOT EXISTS SeatingPlans(
        exam_id INTEGER NOT NULL REFERENCES Exams(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES Students(id) ON DELETE CASCADE,
        classroom_id INTEGER NOT NULL REFERENCES Classrooms(id) ON DELETE CASCADE,
        row_index INTEGER NOT NULL,
        col_index INTEGER NOT NULL,
        PRIMARY KEY(exam_id, student_id)
    )""")

    conn.commit()


def _apply_migrations(conn):
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(Courses)")
    cols = [r[1] for r in cur.fetchall()]
    if "course_type" not in cols:
        cur.execute("ALTER TABLE Courses ADD COLUMN course_type TEXT NOT NULL DEFAULT 'Zorunlu'")
    conn.commit()


def _seed_demo(conn):
    cur = conn.cursor()

    # Demo kullanıcıları
    cur.execute("SELECT COUNT(*) FROM Users")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO Users(email, password, role, department) VALUES(?,?,?,?)",
            [
                ("admin@uni.edu", "admin123", "Admin", "All"),
                ("bilgisayar@uni.edu", "bilgisayar123", "Koordinatör", "Bilgisayar Mühendisliği"),
            ],
        )

    # Varsayılan derslikler (HKA yok) — örnek tabloya göre
    cur.execute("SELECT COUNT(*) FROM Classrooms")
    if cur.fetchone()[0] == 0:
        demo_rooms = [
            # department, code, name, capacity, rows, cols, structure
            ("Bilgisayar Mühendisliği", "3001", "301",        42, 7, 3, 3),
            ("Bilgisayar Mühendisliği", "3002", "Büyük Amfi", 48, 8, 3, 4),
            ("Bilgisayar Mühendisliği", "3003", "303",        42, 7, 3, 3),
            ("Bilgisayar Mühendisliği", "3004", "EDA",        30, 6, 5, 2),
            ("Bilgisayar Mühendisliği", "3005", "305",        42, 7, 3, 3),
        ]
        cur.executemany(
            "INSERT INTO Classrooms(department, code, name, capacity, rows, cols, structure) VALUES(?,?,?,?,?,?,?)",
            demo_rooms,
        )

    conn.commit()

# =========================================================
# KULLANICI
# =========================================================
def authenticate_user(email, password):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, email, role, department FROM Users WHERE email=? AND password=?",
            (email, password),
        )
        return cur.fetchone()

# =========================================================
# DERSLİKLER
# =========================================================
def get_all_classrooms(department):
    with get_conn() as conn:
        cur = conn.cursor()
        if department == "All":
            cur.execute("""SELECT id, department, code, name, capacity, rows, cols, structure
                           FROM Classrooms ORDER BY department, code""")
        else:
            cur.execute("""SELECT id, department, code, name, capacity, rows, cols, structure
                           FROM Classrooms WHERE department=? ORDER BY code""", (department,))
        return cur.fetchall()


def get_classroom_by_code(code_or_name):
    """Kod veya ad ile (kısmi eşleşme dahil) tek bir derslik döndür."""
    key = str(code_or_name).strip()
    if not key:
        return None
    with get_conn() as conn:
        cur = conn.cursor()
        # Önce tam kod eşleşmesi
        cur.execute("""SELECT id, department, code, name, capacity, rows, cols, structure
                       FROM Classrooms WHERE code=?""", (key,))
        row = cur.fetchone()
        if row:
            return row
        # Sonra ad tam eşleşme
        cur.execute("""SELECT id, department, code, name, capacity, rows, cols, structure
                       FROM Classrooms WHERE name=?""", (key,))
        row = cur.fetchone()
        if row:
            return row
        # Kısmi arama
        like = f"%{key}%"
        cur.execute("""SELECT id, department, code, name, capacity, rows, cols, structure
                       FROM Classrooms
                       WHERE code LIKE ? OR name LIKE ?
                       ORDER BY department, code
                       LIMIT 1""", (like, like))
        return cur.fetchone()


def add_classroom(department, code, name, rows, cols, structure):
    # Etkin kapasiteyi rows*cols*structure olarak yorumlamıyoruz; kullanıcı gerçek sınav kapasitesini giriyor olabilir.
    # Boş bırakılırsa kabaca tahmin: rows*cols*max(1, structure//2) (mesafe için)
    rows = int(rows)
    cols = int(cols)
    structure = int(structure)
    guessed_capacity = rows * cols * max(1, structure // 2)
    capacity = guessed_capacity
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""INSERT INTO Classrooms(department, code, name, capacity, rows, cols, structure)
                       VALUES(?,?,?,?,?,?,?)""", (department, code, name, capacity, rows, cols, structure))

def delete_classroom(classroom_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM Classrooms WHERE id=?", (classroom_id,))

# =========================================================
# DERSLER & ÖĞRENCİLER – Excel Parser’lar
# =========================================================

_CODE_RE = re.compile(r"^[A-ZÇĞİÖŞÜ]{2,}\d{3,}$")

def _norm(s): return str(s).strip() if s is not None else ""
def _norm_lc(s): return _norm(s).lower()

def _pick_col(cols, *candidates):
    """Kolon adlarını (lowercase) kısmi eşleşmeyle seçer."""
    lc = {c.lower(): c for c in cols}
    for cand in candidates:
        for c_lc, orig in lc.items():
            if cand in c_lc:
                return orig
    return None

def load_courses_from_excel(path, department):
    """
    Ders listesi Excel'i içeri alır.
    Desteklenen kolon isimleri (esnek): code/kod, name/ad, class_level/sınıf, instructor/öğretmen, course_type/tür.
    Başlık yoksa: yapısal sezgi ile (satır satır) kod-isim-öğretmen biçimini de çözer.
    """
    if pd is None:
        raise RuntimeError("Pandas yüklü değil. 'pip install pandas openpyxl' kurunuz.")

    # Başlık var mı kontrol + esnek kolon eşlemesi
    df_head = pd.read_excel(path, nrows=1)
    header_cols = list(map(str, df_head.columns))
    col_code  = _pick_col(header_cols, "code", "kod", "ders kodu", "course code")
    col_name  = _pick_col(header_cols, "name", "ad", "dersin adı", "ders adi", "ders")
    col_level = _pick_col(header_cols, "class_level", "sınıf", "sinif", "class")
    col_instr = _pick_col(header_cols, "instructor", "öğretmen", "ögretmen", "öğretim elemanı", "hocası", "hocasi")
    col_ctype = _pick_col(header_cols, "course_type", "tür", "tur", "zorunlu", "seçmeli", "elective")

    inserted = 0
    seen = set()

    with get_conn() as conn:
        cur = conn.cursor()

        def _upsert_course(code, name, level, instr, ctype):
            nonlocal inserted
            code = _norm(code); name = _norm(name); instr = _norm(instr)
            if not code or not name:
                return
            try:
                level = int(level)
            except Exception:
                return
            key = (department, code)
            if key in seen:
                return
            seen.add(key)

            cur.execute("SELECT id FROM Courses WHERE department=? AND code=?", (department, code))
            ex = cur.fetchone()
            if ex:
                cur.execute("""UPDATE Courses
                               SET name=?, class_level=?, instructor=?, course_type=?
                               WHERE id=?""",
                            (name, level, instr or "-", ctype or "Zorunlu", ex[0]))
            else:
                cur.execute("""INSERT INTO Courses(department, code, name, class_level, instructor, course_type)
                               VALUES(?,?,?,?,?,?)""",
                            (department, code, name, level, instr or "-", ctype or "Zorunlu"))
            inserted += 1

        if col_code and col_name and col_level and col_instr:
            # Başlıklı dosya
            df = pd.read_excel(path)
            m = {c.lower(): c for c in df.columns}
            for _, row in df.iterrows():
                code  = row[m[col_code.lower()]]
                name  = row[m[col_name.lower()]]
                level = row[m[col_level.lower()]]
                instr = row[m[col_instr.lower()]]
                ctype = "Zorunlu"
                if col_ctype:
                    raw = _norm(row[m[col_ctype.lower()]])
                    ctype = "Seçmeli" if _norm_lc(raw).startswith(("seç", "sec", "elec")) else "Zorunlu"
                _upsert_course(code, name, level, instr, ctype)
        else:
            # Başlıksız / serbest biçim
            df = pd.read_excel(path, header=None)
            current_level = None
            current_type  = "Zorunlu"
            for i in range(len(df)):
                a = _norm(df.iloc[i, 0])
                b = _norm(df.iloc[i, 1]) if df.shape[1] > 1 else ""
                c = _norm(df.iloc[i, 2]) if df.shape[1] > 2 else ""

                al = a.lower(); bl = b.lower()

                # "1. sınıf", "2 sınıf" yakalama
                m = re.search(r"(\d+)\s*\.?\s*sınıf", al) or re.search(r"(\d+)\s*\.?\s*sınıf", bl)
                if m:
                    current_level = int(m.group(1))
                    current_type = "Zorunlu"
                    continue

                if any(x in al for x in ["seçmeli", "seçimlik"]) or any(x in bl for x in ["seçmeli", "seçimlik"]):
                    current_type = "Seçmeli"; continue

                if al.startswith("ders kodu") or bl.startswith("ders kodu"):
                    continue
                if al.startswith("dersin adı") or bl.startswith("dersin adı") or \
                   al.startswith("dersin adi") or bl.startswith("dersin adi"):
                    continue
                if a == "" and b == "" and c == "":
                    continue

                code_cell = a or b
                if not _CODE_RE.match(_norm(code_cell)):
                    continue
                if current_level is None:
                    current_level = 1

                code = code_cell
                name = b if a == code_cell else a
                instr = c
                _upsert_course(code, name, current_level, instr, current_type)

    return {"inserted": inserted}

def load_students_from_excel(path, department):
    """
    Öğrenci listesi Excel'ini içeri alır.
    Destekli formatlar:
      A) Kolonlar: number / name / class_level / courses (CSE101,CSE102,…)
      B) Kolonlar: number / name / class_level / course_code  (her satır 1 ders) → otomatik gruplanır
    Kolon adları esnek: (öğrenci no, numara, adı soyadı, sınıf, dersler, ders kodu vb.)
    """
    if pd is None:
        raise RuntimeError("Pandas yüklü değil. 'pip install pandas openpyxl' kurunuz.")

    df = pd.read_excel(path)
    cols = list(map(str, df.columns))

    col_number  = _pick_col(cols, "number", "öğrenci no", "ogrenci no", "numara", "öğrenci numarası", "ogrenci numarasi")
    col_name    = _pick_col(cols, "name", "ad soyad", "öğrenci adı", "ogrenci adi", "adı soyadı", "adi soyadi")
    col_level   = _pick_col(cols, "class_level", "sınıf", "sinif", "class")
    col_courses = _pick_col(cols, "courses", "dersler", "ders kodları", "ders kodlari", "alinan dersler")
    col_course1 = _pick_col(cols, "course", "course_code", "ders", "ders kodu", "ders_kodu")

    if not (col_number and col_name and col_level and (col_courses or col_course1)):
        raise RuntimeError("Excel kolonları eksik. Gerekli: number/name/class_level ve courses veya course_code")

    m = {c.lower(): c for c in df.columns}
    col_number = m[col_number.lower()]
    col_name   = m[col_name.lower()]
    col_level  = m[col_level.lower()]
    if col_courses:
        col_courses = m[col_courses.lower()]
    if col_course1:
        col_course1 = m[col_course1.lower()]

    # B) tek ders kodu kolonu → grupla
    if not col_courses and col_course1:
        grouped = defaultdict(lambda: {"name": "", "level": 1, "codes": []})
        for _, row in df.iterrows():
            num = _norm(row[col_number])
            grouped[num]["name"] = _norm(row[col_name])
            try:
                grouped[num]["level"] = int(row[col_level])
            except Exception:
                grouped[num]["level"] = 1
            code = _norm(row[col_course1]).replace(" ", "")
            if _CODE_RE.match(code):
                grouped[num]["codes"].append(code)

        records = []
        for num, rec in grouped.items():
            records.append({
                "number": num,
                "name": rec["name"],
                "class_level": rec["level"],
                "courses": ",".join(sorted(set(rec["codes"]))),
            })
        df = pd.DataFrame(records)
        col_number, col_name, col_level, col_courses = "number", "name", "class_level", "courses"

    inserted = 0
    with get_conn() as conn:
        cur = conn.cursor()
        for _, row in df.iterrows():
            number = _norm(row[col_number])
            name   = _norm(row[col_name])
            try:
                klass = int(row[col_level])
            except Exception:
                klass = 1

            if not number or not name:
                continue

            # Öğrenci upsert
            cur.execute("""SELECT id FROM Students WHERE number=? AND department=?""", (number, department))
            ex = cur.fetchone()
            if ex:
                sid = ex[0]
                cur.execute("""UPDATE Students SET name=?, class_level=? WHERE id=?""", (name, klass, sid))
            else:
                cur.execute("""INSERT INTO Students(number, name, class_level, department)
                               VALUES(?,?,?,?)""", (number, name, klass, department))
                sid = cur.lastrowid

            # Ders kodlarını çöz
            codes = []
            raw = _norm(row[col_courses]) if col_courses else ""
            for c in raw.replace(" ", "").split(","):
                if _CODE_RE.match(c):
                    codes.append(c)
            if not codes:
                continue

            # İlgili bölümdeki ders id'lerini al ve StudentCourses'a yaz
            q = "SELECT id FROM Courses WHERE department=? AND code IN ({})".format(",".join("?" * len(codes)))
            cur.execute(q, (department, *codes))
            for (cid,) in cur.fetchall():
                cur.execute("""INSERT OR IGNORE INTO StudentCourses(student_id, course_id)
                               VALUES(?,?)""", (sid, cid))
            inserted += 1

    return {"inserted": inserted}

def get_courses_for_dept(department):
    with get_conn() as conn:
        cur = conn.cursor()
        if department == "All":
            cur.execute("""SELECT id, code, name, class_level, department, instructor
                           FROM Courses ORDER BY department, class_level, code""")
        else:
            cur.execute("""SELECT id, code, name, class_level, department, instructor
                           FROM Courses WHERE department=? ORDER BY class_level, code""", (department,))
        return cur.fetchall()

def get_student_count_for_course(course_id):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM StudentCourses WHERE course_id=?", (course_id,))
        return cur.fetchone()[0]

def get_department_total_capacity(department):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""SELECT COALESCE(SUM(capacity),0) FROM Classrooms WHERE department=?""", (department,))
        return int(cur.fetchone()[0] or 0)

def get_students_for_course(course_id):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
        SELECT s.id, s.number, s.name, s.class_level
        FROM Students s
        JOIN StudentCourses sc ON sc.student_id = s.id
        WHERE sc.course_id=?
        ORDER BY s.number
        """, (course_id,))
        return cur.fetchall()

def search_student_by_number(number, department):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM Students WHERE number=? AND department=?", (number, department))
        student = cur.fetchone()
        if not student:
            return None, []
        cur.execute("""
            SELECT c.code, c.name
            FROM Courses c
            JOIN StudentCourses sc ON sc.course_id = c.id
            WHERE sc.student_id=?
            ORDER BY c.code
        """, (student[0],))
        return student, cur.fetchall()

# =========================================================
# SINAV PROGRAMI (OPTİMİZASYON)
# =========================================================
def _daterange(start_date, end_date, excluded_weekdays):
    cur = datetime.strptime(start_date, "%Y-%m-%d").date()
    end = datetime.strptime(end_date, "%Y-%m-%d").date()
    while cur <= end:
        if cur.weekday() not in excluded_weekdays:
            yield cur
        cur += timedelta(days=1)

def _to_minutes(hhmm):
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m

def _timeslots(work_start, work_end, duration_min, break_min):
    t = datetime.strptime(work_start, "%H:%M")
    end = datetime.strptime(work_end, "%H:%M")
    slots = []
    while t + timedelta(minutes=duration_min) <= end:
        s = t.strftime("%H:%M")
        e = (t + timedelta(minutes=duration_min)).strftime("%H:%M")
        slots.append((s, e))
        t = t + timedelta(minutes=duration_min + break_min)
    return slots

def _build_distribution(n):
    # Sınıf seviyesine ait n ders için (1..5 gün arasında) dengeli dağıtım vektörü döndür.
    if n <= 0:
        return []
    base_days = min(5, max(1, n))
    dist = [0] * base_days
    i = 0
    left = n
    while left > 0:
        add = 2 if left > base_days else 1
        use = min(add, left)
        dist[i] += use
        left -= use
        i = (i + 1) % base_days
    return [d for d in dist if d > 0]

def create_bulk_exam_schedule(department, constraints):
    """
    constraints:
      start_date, end_date (YYYY-MM-DD)
      excluded_days: [0..6]
      exam_type: "Vize"/"Final"/"Bütünleme"
      default_duration (dk)
      break_duration (dk)
      excluded_courses: [id]
      no_overlap (bool)
      workday_start, workday_end ("HH:MM")
      max_per_level_per_day (int)
      max_exams_per_student_day (int)
    """
    try:
        start_date = constraints["start_date"]
        end_date = constraints["end_date"]
        excluded_days = constraints.get("excluded_days", [])
        exam_type = constraints.get("exam_type", "Vize")
        duration = int(constraints.get("default_duration", 75))
        brk = int(constraints.get("break_duration", 15))
        no_overlap = bool(constraints.get("no_overlap", False))
        wstart = constraints.get("workday_start", "09:00")
        wend = constraints.get("workday_end", "17:00")
        max_per_level = max(1, int(constraints.get("max_per_level_per_day", 2)))
        max_per_student_day = max(1, int(constraints.get("max_exams_per_student_day", 2)))
        excluded_courses = set(map(int, constraints.get("excluded_courses", [])))

        days = list(_daterange(start_date, end_date, excluded_days))
        if not days:
            return {"status": "error", "message": "Seçilen tarih aralığı sınavları barındırmıyor!"}

        slots = _timeslots(wstart, wend, duration, brk)
        if not slots:
            return {"status": "error", "message": "Çalışma saatlerinden en az bir slot çıkmalı."}

        courses = [c for c in get_courses_for_dept(department) if c[0] not in excluded_courses]
        if not courses:
            return {"status": "error", "message": "Seçilen kriterlerde ders bulunamadı."}

        total_capacity = get_department_total_capacity(department)

        by_level = defaultdict(list)
        cannot_due_capacity = set()

        with get_conn() as conn:
            cur = conn.cursor()
            for row in courses:
                cid = int(row[0])
                cur.execute("SELECT COUNT(*) FROM StudentCourses WHERE course_id=?", (cid,))
                scnt = int(cur.fetchone()[0])
                # Bölüm toplam etkin kapasitesi yetmiyorsa, bu ders plan dışına
                if scnt > total_capacity and scnt > 0:
                    cannot_due_capacity.add(cid)
                    continue
                by_level[int(row[3])].append(row)  # class_level index=3

        # Hedef dağılım vektörleri (gün bazında)
        level_day_targets = {}
        for level, lst in by_level.items():
            dist = _build_distribution(len(lst))
            if len(dist) > len(days):
                tmp = [0] * len(days)
                i = 0
                for count in dist:
                    while count > 0:
                        tmp[i % len(days)] += 1
                        count -= 1
                        i += 1
                dist = tmp
            level_day_targets[level] = dist

        schedule = []
        slot_students = defaultdict(set)        # date+slot -> öğrenciler
        student_last_end_min = {}              # öğrenci -> son bitiş dakika
        per_student_per_day = defaultdict(lambda: defaultdict(int))  # sid -> date -> sayi

        def _absolute_min(date_str, hhmm):
            d = datetime.strptime(date_str, "%Y-%m-%d")
            return int(d.timestamp() // 60) + _to_minutes(hhmm)

        with get_conn() as conn:
            cur = conn.cursor()
            for di, day in enumerate(days):
                slot_list = slots if not no_overlap else [slots[0]]  # global tek sınav: günde tek slot
                level_order = sorted(by_level.keys())

                level_remaining_today = {lv: 0 for lv in level_order}
                for lv in level_order:
                    vec = level_day_targets.get(lv, [])
                    day_target = vec[di] if di < len(vec) else 0
                    level_remaining_today[lv] = min(day_target, max_per_level)

                level_queues = {lv: deque(by_level[lv]) for lv in level_order}

                for (start, end) in slot_list:
                    skey = f"{day.isoformat()} {start}-{end}"
                    start_abs = _absolute_min(day.isoformat(), start)
                    end_abs = _absolute_min(day.isoformat(), end)

                    for lv in level_order:
                        if level_remaining_today.get(lv, 0) <= 0:
                            continue

                        for _ in range(len(level_queues[lv])):
                            cand = level_queues[lv][0]
                            level_queues[lv].rotate(-1)
                            cid = cand[0]

                            cur.execute("SELECT student_id FROM StudentCourses WHERE course_id=?", (cid,))
                            students = [x[0] for x in cur.fetchall()]
                            st_set = set(students)

                            # aynı slotta öğrenci çakışması
                            if st_set & slot_students[skey]:
                                continue

                            # bekleme süresi
                            cooldown_violate = False
                            for sid in students:
                                last_end = student_last_end_min.get(sid)
                                if last_end is not None and (start_abs - last_end) < brk:
                                    cooldown_violate = True
                                    break
                            if cooldown_violate:
                                continue

                            # öğrenci başına günde max sınav
                            date_str = day.isoformat()
                            if any(per_student_per_day[sid][date_str] >= max_per_student_day for sid in students):
                                continue

                            # yerleştir
                            schedule.append({
                                "course_id": cid,
                                "date": day.isoformat(),
                                "start": start,
                                "end": end,
                                "type": exam_type
                            })
                            slot_students[skey] |= st_set
                            for sid in students:
                                student_last_end_min[sid] = end_abs
                                per_student_per_day[sid][date_str] += 1

                            # Kuyruklardan kaldır / sayaçları azalt
                            level_queues[lv] = deque([x for x in level_queues[lv] if x[0] != cid])
                            by_level[lv] = [x for x in by_level[lv] if x[0] != cid]
                            level_remaining_today[lv] -= 1
                            break  # bu lv için bu slotta bir ders yerleştirildi

        # Yerleşemeyenleri topla
        unscheduled = []
        reasons = {}
        for lv, lst in by_level.items():
            for x in lst:
                unscheduled.append(x[0])
                reasons[x[0]] = "Uygun slot bulunamadı (çakışma/limit/soğuma/günlük max)."
        for cid in cannot_due_capacity:
            unscheduled.append(cid)
            reasons[cid] = "Kapasite yetersiz (bölüm toplam derslik kapasitesi < ders öğrenci sayısı)."

        return {
            "status": "ok",
            "schedule": schedule,
            "unscheduled": unscheduled,
            "unscheduled_reasons": reasons,
            "total_courses": len([c for c in courses if c[0] not in cannot_due_capacity]),
            "dates_used": len(set(x["date"] for x in schedule)),
            "slots_per_day": len(slots),
        }

    except Exception as e:
        return {"status": "error", "message": f"Program oluşturulamadı: {e}"}

def apply_bulk_schedule(schedule, clear_existing=True, auto_assign_rooms=True):
    created = 0
    errors = 0
    error_list = []
    with get_conn() as conn:
        cur = conn.cursor()
        try:
            if clear_existing:
                cur.execute("DELETE FROM SeatingPlans")
                cur.execute("DELETE FROM ExamClassrooms")
                cur.execute("DELETE FROM Exams")
            for it in schedule:
                try:
                    cur.execute("""INSERT INTO Exams(course_id, date, start_time, end_time, exam_type)
                                   VALUES(?,?,?,?,?)""",
                                (it["course_id"], it["date"], it["start"], it["end"], it["type"]))
                    exam_id = cur.lastrowid
                    created += 1
                    if auto_assign_rooms:
                        _assign_rooms_internal(cur, exam_id)
                except Exception as ex:
                    errors += 1
                    cur.execute("SELECT code||' - '||name FROM Courses WHERE id=?", (it["course_id"],))
                    cname = cur.fetchone()
                    error_list.append({"course": cname[0] if cname else str(it["course_id"]), "error": str(ex)})
        except Exception as e:
            return {"created": 0, "errors": 1, "details": {"error_list": [{"course": "-", "error": str(e)}]}}

    return {"created": created, "errors": errors, "details": {"error_list": error_list}}

# =========================================================
# EXCEL/CSV ÇIKTI
# =========================================================
def _predict_rooms_for_course(cur, department, course_id):
    """Program henüz DB'ye uygulanmadan Excel'e yazarken tahmini derslik listesi üretir."""
    cur.execute("SELECT COUNT(*) FROM StudentCourses WHERE course_id=?", (course_id,))
    need = int(cur.fetchone()[0])
    if need <= 0:
        return []
    cur.execute("""SELECT id, name, capacity FROM Classrooms
                   WHERE department=?
                   ORDER BY capacity DESC, name ASC""", (department,))
    rooms = cur.fetchall()
    chosen = []
    left = need
    for rid, name, cap in rooms:
        if left <= 0:
            break
        chosen.append((rid, name))
        left -= int(cap or 0)
    return [name for _, name in chosen]

def export_schedule_to_excel(schedule, save_path):
    """
    schedule: create_bulk_exam_schedule(...) dönen 'schedule'
    Excel'e 'Derslik(ler)' kolonunu da ekliyoruz (tahmini).
    """
    rows = []
    with get_conn() as conn:
        cur = conn.cursor()
        for it in schedule:
            cur.execute("""SELECT c.code, c.name, c.class_level, c.instructor, c.department
                           FROM Courses c WHERE c.id=?""", (it["course_id"],))
            code, name, klass, instr, dept = cur.fetchone()
            # tahmini derslikler
            predicted = _predict_rooms_for_course(cur, dept, it["course_id"])
            rooms_str = ", ".join(predicted)
            rows.append({
                "Tarih": it["date"],
                "Başlangıç": it["start"],
                "Bitiş": it["end"],
                "Ders Kodu": code,
                "Ders Adı": name,
                "Sınıf": klass,
                "Öğretim Elemanı": instr,
                "Tür": it["type"],
                "Derslik(ler)": rooms_str,
            })

    if not rows:
        rows = [{"Tarih":"", "Başlangıç":"", "Bitiş":"", "Ders Kodu":"", "Ders Adı":"", "Sınıf":"", "Öğretim Elemanı":"", "Tür":"", "Derslik(ler)":""}]

    if pd is None or EXCEL_ENGINE is None:
        import csv
        if not save_path.lower().endswith(".csv"):
            save_path = os.path.splitext(save_path)[0] + ".csv"
        with open(save_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            for r in rows:
                w.writerow(r)
        return {"status": "csv", "path": save_path}

    import pandas as _pd  # explicit alias to be safe
    df = _pd.DataFrame(rows)
    try:
        with _pd.ExcelWriter(save_path, engine=EXCEL_ENGINE) as writer:
            df.sort_values(["Tarih", "Başlangıç", "Sınıf"]).to_excel(writer, index=False, sheet_name="Program")
        return {"status": "xlsx", "path": save_path}
    except PermissionError as e:
        raise RuntimeError(f"Dosya yazılamadı. Dosya açık olabilir: {e}")

# =========================================================
# DERSLİK ATAMA & OTURMA PLANI
# =========================================================
def _assign_rooms_internal(cur, exam_id):
    cur.execute("SELECT course_id FROM Exams WHERE id=?", (exam_id,))
    row = cur.fetchone()
    if not row:
        return
    course_id = row[0]
    cur.execute("SELECT department FROM Courses WHERE id=?", (course_id,))
    (dept,) = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM StudentCourses WHERE course_id=?", (course_id,))
    student_count = int(cur.fetchone()[0] or 0)
    if student_count == 0:
        return

    cur.execute("""SELECT id, capacity FROM Classrooms WHERE department=? ORDER BY capacity DESC, name ASC""", (dept,))
    rooms = cur.fetchall()
    if not rooms:
        return

    cur.execute("DELETE FROM ExamClassrooms WHERE exam_id=?", (exam_id,))
    needed = student_count
    chosen = []
    for rid, cap in rooms:
        if needed <= 0:
            break
        chosen.append(rid)
        needed -= int(cap or 0)
    for rid in chosen:
        cur.execute("INSERT OR IGNORE INTO ExamClassrooms(exam_id, classroom_id) VALUES(?,?)", (exam_id, rid))

def assign_classrooms_for_exam(exam_id):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT course_id FROM Exams WHERE id=?", (exam_id,))
        if not cur.fetchone():
            return {"status": "error", "message": "Sınav bulunamadı."}
        _assign_rooms_internal(cur, exam_id)
        cur.execute("SELECT course_id FROM Exams WHERE id=?", (exam_id,))
        (course_id,) = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM StudentCourses WHERE course_id=?", (course_id,))
        student_count = int(cur.fetchone()[0] or 0)
        cur.execute("""SELECT SUM(c.capacity)
                       FROM ExamClassrooms ec JOIN Classrooms c ON c.id=ec.classroom_id
                       WHERE ec.exam_id=?""", (exam_id,))
        cap = int(cur.fetchone()[0] or 0)
        if cap < student_count:
            return {"status": "partial", "message": "Kapasite yetersiz, tüm öğrenciler sığmayabilir."}
        return {"status": "ok", "message": "Derslikler atandı."}

def is_occupied(seat_index_in_group, group_size):
    # şaşırtmalı oturma (mesafe): 2->1 koltuk, 3->2 koltuk (0,2), 4->2 koltuk (0,3)
    if group_size <= 2:
        return seat_index_in_group == 0
    if group_size == 3:
        return seat_index_in_group in (0, 2)
    if group_size >= 4:
        return seat_index_in_group in (0, 3)
    return True

def generate_seating_plan(exam_id, break_minutes=15):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT course_id FROM Exams WHERE id=?", (exam_id,))
        row = cur.fetchone()
        if not row:
            return {"status": "error", "message": "Sınav bulunamadı."}
        course_id = row[0]

        cur.execute("""
            SELECT s.id, s.number, s.name
            FROM Students s
            JOIN StudentCourses sc ON sc.student_id=s.id
            WHERE sc.course_id=?
            ORDER BY s.number
        """, (course_id,))
        students = cur.fetchall()
        if not students:
            return {"status": "error", "message": "Dersin öğrencisi yok."}

        cur.execute("""
            SELECT c.id, c.code, c.name, c.capacity, c.rows, c.cols, c.structure
            FROM Classrooms c
            JOIN ExamClassrooms ec ON ec.classroom_id=c.id
            WHERE ec.exam_id=?
            ORDER BY c.capacity DESC, c.name
        """, (exam_id,))
        rooms = cur.fetchall()
        if not rooms:
            return {"status": "error", "message": "Derslik atanmamış."}

        cur.execute("DELETE FROM SeatingPlans WHERE exam_id=?", (exam_id,))

        placed = 0
        for (rid, code, name, cap, rows, cols, struct) in rooms:
            for r in range(int(rows)):
                for g in range(int(cols)):
                    for s in range(int(struct)):
                        if not is_occupied(s, int(struct)):
                            continue
                        if placed >= len(students):
                            break
                        col_index = g * int(struct) + s
                        st = students[placed]
                        cur.execute("""INSERT INTO SeatingPlans(exam_id, student_id, classroom_id, row_index, col_index)
                                       VALUES(?,?,?,?,?)""",
                                    (exam_id, st[0], rid, r, col_index))
                        placed += 1
                if placed >= len(students):
                    break
            if placed >= len(students):
                break

        if placed < len(students):
            return {"status": "partial", "message": "Kapasite yetmedi, tüm öğrenciler oturtulamadı."}
        return {"status": "ok", "message": "Oturma planı oluşturuldu."}

def get_exam_details(exam_id):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT e.id, c.code, c.name, e.date, e.start_time, e.end_time, e.exam_type
            FROM Exams e
            JOIN Courses c ON c.id=e.course_id
            WHERE e.id=?
        """, (exam_id,))
        exam = cur.fetchone()

        cur.execute("""
            SELECT c.id, c.code, c.name, c.capacity, c.rows, c.cols, c.structure
            FROM Classrooms c
            JOIN ExamClassrooms ec ON ec.classroom_id=c.id
            WHERE ec.exam_id=?
            ORDER BY c.name
        """, (exam_id,))
        rooms = cur.fetchall()

        cur.execute("""
            SELECT s.number, s.name, sp.classroom_id, c.name, sp.row_index, sp.col_index
            FROM SeatingPlans sp
            JOIN Students s ON s.id=sp.student_id
            JOIN Classrooms c ON c.id=sp.classroom_id
            WHERE sp.exam_id=?
            ORDER BY c.name, sp.row_index, sp.col_index
        """, (exam_id,))
        seating = cur.fetchall()

        return exam, rooms, seating

def get_all_exams(department):
    with get_conn() as conn:
        cur = conn.cursor()
        if department == "All":
            cur.execute("""
                SELECT e.id, e.course_id, c.code, c.name, e.date, e.start_time, e.end_time, e.exam_type,
                       COALESCE((SELECT GROUP_CONCAT(cl.name, ', ')
                                 FROM ExamClassrooms ec
                                 JOIN Classrooms cl ON cl.id=ec.classroom_id
                                 WHERE ec.exam_id=e.id), '')
                FROM Exams e
                JOIN Courses c ON c.id=e.course_id
                ORDER BY e.date, e.start_time
            """)
        else:
            cur.execute("""
                SELECT e.id, e.course_id, c.code, c.name, e.date, e.start_time, e.end_time, e.exam_type,
                       COALESCE((SELECT GROUP_CONCAT(cl.name, ', ')
                                 FROM ExamClassrooms ec
                                 JOIN Classrooms cl ON cl.id=ec.classroom_id
                                 WHERE ec.exam_id=e.id), '')
                FROM Exams e
                JOIN Courses c ON c.id=e.course_id
                WHERE c.department=?
                ORDER BY e.date, e.start_time
            """, (department,))
        return cur.fetchall()

def clear_exams_and_seating():
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM SeatingPlans")
        cur.execute("DELETE FROM ExamClassrooms")
        cur.execute("DELETE FROM Exams")

# =========================================================

# =========================================================
# PDF FONT DESTEĞİ
# =========================================================
def _register_dejavu(pdf):
    base = os.path.join(os.path.dirname(__file__), "fonts")
    regular = os.path.join(base, "DejaVuSans.ttf")
    bold = os.path.join(base, "DejaVuSans-Bold.ttf")
    if os.path.exists(regular):
        try:
            pdf.add_font("DejaVu", "", regular, uni=True)
        except Exception:
            pass
    if os.path.exists(bold):
        try:
            pdf.add_font("DejaVu", "B", bold, uni=True)
        except Exception:
            pass

# Eski ve yeni çağrıları desteklemek için iki isim de aynı fonksiyona bağlı:
def pdf_set_unicode_fonts(pdf):      # yeni isim
    _register_dejavu(pdf)

def _pdf_set_unicode_fonts(pdf):     # eski isimle çağrılan yerler için
    _register_dejavu(pdf)

