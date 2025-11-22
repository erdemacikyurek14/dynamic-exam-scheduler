import pandas as pd

def parse_courses_excel(file_path):
    df = pd.read_excel(file_path, header=None)
    courses = []
    current_class = ""
    for index, row in df.iterrows():
        if pd.isna(row[1]):  # Sınıf başlığı
            current_class = row[0]
        elif any(str(col).upper() == "DERS KODU" for col in row):  # Başlık atla
            continue
        else:
            # Dinamik kolon algıla (forum gereği)
            code = next((x for x in row if isinstance(x, str) and len(str(x)) < 10), row[0])
            name = next((x for x in row if isinstance(x, str) and len(str(x)) > 5), row[1])
            instructor = next((x for x in row if isinstance(x, str) and "Öğr." in str(x)), row[2])
            course_type = "Zorunlu" if "SEÇMELİ" not in str(row) else "Seçmeli"
            courses.append((code, name, instructor, current_class, course_type))
    return courses

def parse_students_excel(file_path):
    df = pd.read_excel(file_path, header=None)
    students = {}
    for index, row in df.iterrows():
        if any(str(col).upper() == "ÖĞRENCİ NO" for col in row):  # Başlık atla
            continue
        else:
            num = next((x for x in row if isinstance(x, (int, str)) and len(str(x)) < 10), row[0])
            name = next((x for x in row if isinstance(x, str) and " " in str(x)), row[1])
            class_level = next((x for x in row if isinstance(x, str) and "." in str(x)), row[2])
            course_code = next((x for x in row if isinstance(x, str) and len(str(x)) < 10), row[3])
            if num not in students:
                students[num] = {"name": name, "class": class_level, "courses": []}
            students[num]["courses"].append(course_code)
    return students