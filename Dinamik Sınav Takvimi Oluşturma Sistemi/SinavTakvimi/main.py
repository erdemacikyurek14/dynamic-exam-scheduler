# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from datetime import datetime, timedelta
from fpdf import FPDF
import os

import database as db
from database import is_occupied, get_conn

class SeatingPDF(FPDF):
    def header(self):
        if "DejaVu" in getattr(self, "fonts", {}):
            self.set_font("DejaVu", "B", 12)
        else:
            self.set_font("Arial", "B", 12)
        self.cell(0, 8, _t(self, "Sınav Oturma Planı"), ln=1, align="C")
        self.ln(2)

    def footer(self):
        self.set_y(-12)
        if "DejaVu" in getattr(self, "fonts", {}):
            self.set_font("DejaVu", "", 8)
        else:
            self.set_font("Arial", "I", 8)
        self.cell(0, 8, _t(self, f"Sayfa {self.page_no()}"), align="R")

def _safe_set_unicode_fonts(pdf: FPDF):
    try:
        if hasattr(db, "pdf_set_unicode_fonts"):
            db.pdf_set_unicode_fonts(pdf)
        elif hasattr(db, "_pdf_set_unicode_fonts"):
            db._pdf_set_unicode_fonts(pdf)
    except Exception:
        pass
    if "DejaVu" not in getattr(pdf, "fonts", {}):
        pdf.set_font("Arial", "", 11)

_TURKISH_MAP = str.maketrans({
    "Ç": "C", "Ğ": "G", "İ": "I", "Ö": "O", "Ş": "S", "Ü": "U",
    "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
})
def _t(pdf, s):
    return s if "DejaVu" in getattr(pdf, "fonts", {}) else str(s).translate(_TURKISH_MAP)

def export_seating_pdf(filepath, exam, classrooms, seating):
    pdf = SeatingPDF(orientation="P", unit="mm", format="A4")
    _safe_set_unicode_fonts(pdf)
    pdf.add_page()
    if "DejaVu" in pdf.fonts:
        pdf.set_font("DejaVu", "", 11)
    else:
        pdf.set_font("Arial", "", 11)
    pdf.cell(0, 7, _t(pdf, f"Ders: {exam[1]} - {exam[2]}"), ln=1)
    pdf.cell(0, 7, _t(pdf, f"Tarih: {exam[3]}   Saat: {exam[4]}-{exam[5]}   Tür: {exam[6]}"), ln=1)
    pdf.ln(3)
    if "DejaVu" in pdf.fonts:
        pdf.set_font("DejaVu", "B", 10)
    else:
        pdf.set_font("Arial", "B", 10)
    pdf.cell(40, 8, _t(pdf, "Öğrenci No"), border=1, align="C")
    pdf.cell(70, 8, _t(pdf, "Ad Soyad"), border=1, align="C")
    pdf.cell(40, 8, _t(pdf, "Derslik"), border=1, align="C")
    pdf.cell(40, 8, _t(pdf, "Sıra - Sütun"), border=1, align="C")
    pdf.ln()
    if "DejaVu" in pdf.fonts:
        pdf.set_font("DejaVu", "", 10)
    else:
        pdf.set_font("Arial", "", 10)
    for s_no, s_name, cl_id, cl_name, r, c in seating:
        pdf.cell(40, 8, _t(pdf, str(s_no)), border=1)
        pdf.cell(70, 8, _t(pdf, str(s_name)[:35]), border=1)
        pdf.cell(40, 8, _t(pdf, str(cl_name)), border=1)
        pdf.cell(40, 8, _t(pdf, f"{r + 1} - {c + 1}"), border=1, align="C")
        pdf.ln()
    for cl_id, cl_code, cl_name, cl_cap, cl_rows, cl_cols, cl_struct in classrooms:
        pdf.add_page()
        if "DejaVu" in pdf.fonts:
            pdf.set_font("DejaVu", "B", 11)
        else:
            pdf.set_font("Arial", "B", 11)
        pdf.cell(0, 7, _t(pdf, f"Derslik: {cl_name} ({cl_code})  |  Satır: {cl_rows}  Sütun(Grup): {cl_cols}  Yapı: {cl_struct}"), ln=1)
        pdf.ln(2)
        left, top = 10, 30
        cell_w, cell_h = 8, 6
        gap_x, gap_y = 2, 2
        if "DejaVu" in pdf.fonts:
            pdf.set_font("DejaVu", "", 9)
        else:
            pdf.set_font("Arial", "", 9)
        pdf.text(left, top - 5, _t(pdf, "Şema: (mavi = kullanılabilen koltuk)"))
        occupants = {}
        for s_no, s_name, s_cl_id, s_cl_name, r, c in seating:
            if s_cl_id == cl_id:
                occupants[(r, c)] = (s_no, s_name)
        for r in range(int(cl_rows)):
            x = left
            for g in range(int(cl_cols)):
                for s in range(int(cl_struct)):
                    use = is_occupied(s, int(cl_struct))
                    col_index = g * int(cl_struct) + s
                    pdf.set_draw_color(0, 0, 0)
                    if use:
                        pdf.set_fill_color(200, 220, 255)
                    else:
                        pdf.set_fill_color(240, 240, 240)
                    pdf.rect(x, top + r * (cell_h + gap_y), cell_w, cell_h, "DF")
                    if (r, col_index) in occupants:
                        if "DejaVu" in pdf.fonts:
                            pdf.set_font("DejaVu", "", 6)
                        else:
                            pdf.set_font("Arial", "", 6)
                        s_no, _ = occupants[(r, col_index)]
                        pdf.text(x + 1, top + r * (cell_h + gap_y) + 4.5, _t(pdf, str(s_no)[-4:]))
                    x += cell_w + gap_x
    try:
        pdf.output(filepath)
    except Exception as e:
        raise RuntimeError(f"PDF yazılamadı: {e}")
    return True

def _exam_rooms_str(exam_id: int) -> str:
    try:
        _, rooms, _ = db.get_exam_details(exam_id)
        if not rooms:
            return "-"
        names = [r[2] for r in rooms]
        out = ", ".join(dict.fromkeys(names))
        return out[:80] + "…" if len(out) > 80 else out
    except Exception:
        return "-"

current_user = None
current_dept = None
current_role = None

def show_login_screen():
    login_window = tk.Tk()
    login_window.title("Sınav Takvimi Yönetim Sistemi - Giriş")
    login_window.geometry("480x360")
    login_window.resizable(False, False)
    title_frame = tk.Frame(login_window, bg="#1976D2", height=80)
    title_frame.pack(fill="x")
    title_frame.pack_propagate(False)
    tk.Label(title_frame, text="Sınav Takvimi Yönetim Sistemi", font=("Arial", 16, "bold"), fg="white", bg="#1976D2").pack(pady=25)
    form_frame = tk.Frame(login_window, bg="white")
    form_frame.pack(fill="both", expand=True, padx=40, pady=30)
    tk.Label(form_frame, text="E-posta:", font=("Arial", 11), bg="white").pack(anchor="w", pady=(10, 5))
    email_entry = tk.Entry(form_frame, font=("Arial", 11), width=30)
    email_entry.pack(pady=(0, 15), ipady=5)
    email_entry.insert(0, "admin@uni.edu")
    tk.Label(form_frame, text="Şifre:", font=("Arial", 11), bg="white").pack(anchor="w", pady=5)
    password_entry = tk.Entry(form_frame, font=("Arial", 11), width=30, show="●")
    password_entry.pack(pady=(0, 20), ipady=5)
    password_entry.insert(0, "admin123")
    def attempt_login():
        email = email_entry.get().strip()
        password = password_entry.get().strip()
        if not email or not password:
            messagebox.showerror("Hata", "E-posta ve şifre giriniz!")
            return
        user = db.authenticate_user(email, password)
        if user:
            global current_user, current_dept, current_role
            current_user = user[1]
            current_role = user[2]
            current_dept = user[3]
            login_window.destroy()
            show_main_application()
        else:
            messagebox.showerror("Hata", "E-posta veya şifre hatalı!")
    def on_enter(event):
        attempt_login()
    password_entry.bind("<Return>", on_enter)
    tk.Button(form_frame, text="Giriş Yap", command=attempt_login, bg="#4CAF50", fg="white", font=("Arial", 12, "bold"), cursor="hand2", width=20, pady=8).pack(pady=10)
    info_frame = tk.Frame(login_window, bg="#f5f5f5")
    info_frame.pack(fill="x", side="bottom")
    info_text = "Demo Hesaplar:\nAdmin: admin@uni.edu / admin123\nKoordinatör: bilgisayar@uni.edu / bilgisayar123"
    tk.Label(info_frame, text=info_text, font=("Arial", 8), bg="#f5f5f5", fg="#666", justify="left").pack(pady=10, padx=20)
    login_window.mainloop()

def show_main_application():
    root = tk.Tk()
    root.title(f"Sınav Takvimi Sistemi - {current_role}")
    root.geometry("1320x880")
    top_frame = tk.Frame(root, bg="#1976D2", height=60)
    top_frame.pack(fill="x")
    top_frame.pack_propagate(False)
    tk.Label(top_frame, text=f"👤 {current_user} | {current_role} | {current_dept}", font=("Arial", 11, "bold"), bg="#1976D2", fg="white").pack(side="left", padx=20, pady=15)
    def logout():
        if messagebox.askyesno("Çıkış", "Çıkış yapmak istediğinizden emin misiniz?"):
            root.destroy()
            show_login_screen()
    tk.Button(top_frame, text="🚪 Çıkış", command=logout, bg="#f44336", fg="white", font=("Arial", 9, "bold"), cursor="hand2", padx=15).pack(side="right", padx=20, pady=15)
    if current_role == "Admin":
        dept_var = tk.StringVar(value=current_dept if current_dept != "All" else "Bilgisayar Mühendisliği")
        tk.Label(top_frame, text="Bölüm:", font=("Arial", 10, "bold"), bg="#1976D2", fg="white").pack(side="left", padx=(0, 5))
        dept_combo = ttk.Combobox(top_frame, values=["Bilgisayar Mühendisliği","Yazılım Müh.","Elektrik Müh.","Elektronik Müh.","İnşaat Müh."], textvariable=dept_var, state="readonly", width=25)
        dept_combo.pack(side="left", padx=5)
    else:
        dept_var = tk.StringVar(value=current_dept)
    def load_courses():
        path = filedialog.askopenfilename(title="Ders Listesi Excel", filetypes=[("Excel", "*.xlsx *.xls")])
        if not path:
            return
        try:
            db.load_courses_from_excel(path, dept_var.get() if current_role == "Admin" else current_dept)
            messagebox.showinfo("Başarılı", "Dersler yüklendi.")
            refresh_course_list()
            refresh_bulk_course_list()
        except Exception as e:
            messagebox.showerror("Hata", f"Dersler yüklenemedi:\n{e}")
    def load_students():
        path = filedialog.askopenfilename(title="Öğrenci Listesi Excel", filetypes=[("Excel", "*.xlsx *.xls")])
        if not path:
            return
        try:
            db.load_students_from_excel(path, dept_var.get() if current_role == "Admin" else current_dept)
            messagebox.showinfo("Başarılı", "Öğrenciler yüklendi.")
            refresh_course_list()
            refresh_bulk_course_list()
        except Exception as e:
            messagebox.showerror("Hata", f"Öğrenciler yüklenemedi:\n{e}")
    btn_frame_top = tk.Frame(top_frame, bg="#1976D2")
    btn_frame_top.pack(side="left", padx=20)
    tk.Button(btn_frame_top, text="📁 Ders Listesi", command=load_courses, bg="#4CAF50", fg="white", font=("Arial", 9, "bold"), padx=10).pack(side="left", padx=3)
    tk.Button(btn_frame_top, text="📁 Öğrenci Listesi", command=load_students, bg="#2196F3", fg="white", font=("Arial", 9, "bold"), padx=10).pack(side="left", padx=3)
    def go_to_bulk_tab():
        try:
            notebook.select(4 if current_role=="Admin" else 3)
        except Exception:
            pass
    tk.Button(btn_frame_top, text="🗓️ Sınav Programı Oluştur", command=go_to_bulk_tab, bg="#673AB7", fg="white", font=("Arial", 9, "bold"), padx=10).pack(side="left", padx=3)
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True, padx=10, pady=10)

    if current_role == "Admin":
        tab_users = ttk.Frame(notebook)
        notebook.add(tab_users, text="👥 Kullanıcılar")
        users_frame = tk.Frame(tab_users)
        users_frame.pack(fill="both", expand=True, padx=15, pady=15)
        tk.Label(users_frame, text="Kullanıcı Yönetimi", font=("Arial", 14, "bold")).pack(anchor="w", pady=5)
        users_tree = ttk.Treeview(users_frame, columns=("ID","E-posta","Rol","Bölüm"), show="headings", height=16)
        for col, w in [("ID",60),("E-posta",240),("Rol",120),("Bölüm",220)]:
            users_tree.heading(col, text=col)
            users_tree.column(col, width=w)
        users_tree.pack(fill="both", expand=True, pady=10)
        def refresh_users():
            for i in users_tree.get_children():
                users_tree.delete(i)
            with get_conn() as conn:
                cur = conn.cursor()
                cur.execute("SELECT id,email,role,department FROM Users ORDER BY role DESC, email")
                for row in cur.fetchall():
                    users_tree.insert("", "end", values=row)
        def add_user_dialog():
            w = tk.Toplevel(root)
            w.title("Yeni Kullanıcı")
            w.geometry("420x320")
            w.transient(root); w.grab_set()
            tk.Label(w, text="E-posta:", font=("Arial", 10)).pack(anchor="w", padx=14, pady=(14,4))
            e_email = tk.Entry(w, width=36, font=("Arial", 10)); e_email.pack(padx=14, pady=4)
            tk.Label(w, text="Şifre:", font=("Arial", 10)).pack(anchor="w", padx=14, pady=(10,4))
            e_pass = tk.Entry(w, width=36, font=("Arial", 10), show="●"); e_pass.pack(padx=14, pady=4)
            tk.Label(w, text="Rol:", font=("Arial", 10)).pack(anchor="w", padx=14, pady=(10,4))
            role_var = tk.StringVar(value="Koordinatör")
            e_role = ttk.Combobox(w, textvariable=role_var, values=["Koordinatör","Admin"], state="readonly", width=20); e_role.pack(padx=14, pady=4)
            tk.Label(w, text="Bölüm:", font=("Arial", 10)).pack(anchor="w", padx=14, pady=(10,4))
            dept_var2 = tk.StringVar(value="Bilgisayar Mühendisliği")
            e_dept = ttk.Combobox(w, textvariable=dept_var2, values=["All","Bilgisayar Mühendisliği","Yazılım Müh.","Elektrik Müh.","Elektronik Müh.","İnşaat Müh."], state="readonly", width=28); e_dept.pack(padx=14, pady=4)
            def save_user():
                email = e_email.get().strip()
                pw = e_pass.get().strip()
                role = role_var.get().strip()
                dept_sel = dept_var2.get().strip()
                if not email or not pw or not role or not dept_sel:
                    messagebox.showerror("Hata","Tüm alanları doldurun.")
                    return
                try:
                    with get_conn() as conn:
                        cur = conn.cursor()
                        cur.execute("INSERT INTO Users(email,password,role,department) VALUES(?,?,?,?)",(email,pw,role,dept_sel))
                    messagebox.showinfo("Başarılı","Kullanıcı eklendi.")
                    refresh_users()
                    w.destroy()
                except Exception as e:
                    messagebox.showerror("Hata", str(e))
            tk.Button(w, text="💾 Kaydet", command=save_user, bg="#4CAF50", fg="white", font=("Arial", 10, "bold"), padx=20, pady=6).pack(pady=16)
        def delete_user():
            sel = users_tree.selection()
            if not sel:
                messagebox.showerror("Hata","Bir kullanıcı seçin.")
                return
            vals = users_tree.item(sel[0])["values"]
            uid, email, role, deptx = vals
            if email == current_user:
                messagebox.showerror("Hata","Kendi hesabınızı burada silemezsiniz.")
                return
            with get_conn() as conn:
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM Users WHERE role='Admin'")
                admin_count = int(cur.fetchone()[0] or 0)
            if role == "Admin" and admin_count <= 1:
                messagebox.showerror("Hata","Son admin silinemez.")
                return
            if messagebox.askyesno("Onay", f"{email} silinsin mi?"):
                with get_conn() as conn:
                    conn.execute("DELETE FROM Users WHERE id=?", (uid,))
                refresh_users()
        btnu = tk.Frame(users_frame); btnu.pack(fill="x", pady=6)
        tk.Button(btnu, text="➕ Yeni Kullanıcı", command=add_user_dialog, bg="#2196F3", fg="white", padx=12).pack(side="left", padx=5)
        tk.Button(btnu, text="🗑️ Sil", command=delete_user, bg="#f44336", fg="white", padx=12).pack(side="left", padx=5)
        refresh_users()

    tab_search_classroom = ttk.Frame(notebook)
    notebook.add(tab_search_classroom, text="🏫 Derslik Arama")
    search_frame = tk.Frame(tab_search_classroom)
    search_frame.pack(fill="x", pady=10, padx=10)
    tk.Label(search_frame, text="Derslik Kodu/Adı:", font=("Arial", 10, "bold")).pack(side="left", padx=5)
    search_entry = tk.Entry(search_frame, width=20, font=("Arial", 10))
    search_entry.pack(side="left", padx=5)
    search_canvas = tk.Canvas(tab_search_classroom, bg="white", height=500)
    search_canvas.pack(fill="both", expand=True, padx=10, pady=10)
    def draw_classroom(cls):
        search_canvas.delete("all")
        rows, cols, struct = int(cls[5]), int(cls[6]), int(cls[7])
        BOX = 35
        GAP = 6
        X0 = 60
        Y0 = 60
        header = f"{cls[3]} ({cls[2]})  |  Kapasite: {cls[4]}  | Satır:{rows}  GrupSütun:{cols}  Yapı:{struct}"
        search_canvas.create_text(20, 25, text=header, font=("Arial", 11, "bold"), anchor="w")
        for c in range(cols * struct):
            search_canvas.create_text(X0 + c * (BOX + GAP) + BOX / 2, 45, text=f"S{c + 1}", font=("Arial", 9, "bold"))
        for r in range(rows):
            search_canvas.create_text(35, Y0 + r * (BOX + GAP) + BOX / 2, text=f"R{r + 1}", font=("Arial", 9, "bold"))
        for r in range(rows):
            for c in range(cols * struct):
                usable = is_occupied(c % struct, struct)
                color = "#90CAF9" if usable else "#E0E0E0"
                outline = "#1E88E5" if usable else "#BDBDBD"
                x0 = X0 + c * (BOX + GAP)
                y0 = Y0 + r * (BOX + GAP)
                search_canvas.create_rectangle(x0, y0, x0 + BOX, y0 + BOX, fill=color, outline=outline, width=2)
    def search_classroom():
        code = search_entry.get().strip()
        if not code:
            messagebox.showerror("Hata", "Bir derslik kodu/adı giriniz!")
            return
        cls = db.get_classroom_by_code(code)
        if not cls:
            messagebox.showerror("Hata", "Derslik bulunamadı.")
            return
        draw_classroom(cls)
    tk.Button(search_frame, text="🔍 Ara", command=search_classroom, bg="#4CAF50", fg="white").pack(side="left", padx=5)
    tk.Label(tab_search_classroom, text="Not: Derslik bilgileri girilip tamamlanmadan diğer alanlar açılmayacaktır.", fg="#555", font=("Arial", 9)).pack(anchor="w", padx=12)

    tab_classrooms = ttk.Frame(notebook)
    notebook.add(tab_classrooms, text="📚 Derslikler")
    classroom_frame = tk.Frame(tab_classrooms)
    classroom_frame.pack(fill="both", expand=True, padx=15, pady=15)
    tk.Label(classroom_frame, text="Derslik Yönetimi", font=("Arial", 14, "bold")).pack(anchor="w", pady=5)
    classroom_tree = ttk.Treeview(classroom_frame, columns=("ID", "Bölüm", "Kod", "Ad", "Kapasite", "Satır", "Sütun", "Yapı"), show="headings", height=16)
    for col, width in [("ID", 50),("Bölüm", 150),("Kod", 80),("Ad", 120),("Kapasite", 80),("Satır", 60),("Sütun", 60),("Yapı", 60)]:
        classroom_tree.heading(col, text=col)
        classroom_tree.column(col, width=width)
    classroom_tree.pack(fill="both", expand=True, pady=10)
    def refresh_classroom_list():
        for i in classroom_tree.get_children():
            classroom_tree.delete(i)
        rooms = db.get_all_classrooms(dept_var.get() if current_role == "Admin" else current_dept)
        for r in rooms:
            classroom_tree.insert("", "end", values=r)
        update_tabs_enabled_state()
    def add_classroom_window():
        w = tk.Toplevel(root)
        w.title("Yeni Derslik")
        w.geometry("460x380")
        w.transient(root)
        w.grab_set()
        tk.Label(w, text="Yeni Derslik Ekle", font=("Arial", 12, "bold")).pack(pady=10)
        form = tk.Frame(w)
        form.pack(pady=10)
        labels = [("Derslik Kodu:", "306"),("Derslik Adı:", "306"),("Boyuna Sıra (rows):", "7"),("Enine Sıra (cols):", "3"),("Sıra Yapısı (2/3/4):", "3")]
        entries = {}
        for i, (lbl, defv) in enumerate(labels):
            tk.Label(form, text=lbl, font=("Arial", 9)).grid(row=i, column=0, sticky="w", padx=10, pady=5)
            e = tk.Entry(form, width=25)
            e.grid(row=i, column=1, padx=10, pady=5)
            e.insert(0, defv)
            entries[lbl] = e
        def save():
            try:
                code = entries["Derslik Kodu:"].get().strip()
                name = entries["Derslik Adı:"].get().strip()
                rows = int(entries["Boyuna Sıra (rows):"].get().strip())
                cols = int(entries["Enine Sıra (cols):"].get().strip())
                struct = int(entries["Sıra Yapısı (2/3/4):"].get().strip())
                if not code or not name or rows <= 0 or cols <= 0 or struct not in [2, 3, 4]:
                    messagebox.showerror("Hata", "Geçersiz değerler!")
                    return
                db.add_classroom(dept_var.get() if current_role == "Admin" else current_dept, code, name, rows, cols, struct)
                messagebox.showinfo("Başarılı", "Derslik eklendi.")
                refresh_classroom_list()
                w.destroy()
            except ValueError:
                messagebox.showerror("Hata", "Sayısal değerleri kontrol edin!")
            except Exception as e:
                messagebox.showerror("Hata", str(e))
        tk.Button(w, text="💾 Kaydet", command=save, bg="#4CAF50", fg="white", padx=20).pack(pady=15)
    def delete_classroom():
        sel = classroom_tree.selection()
        if not sel:
            messagebox.showerror("Hata", "Bir derslik seçin.")
            return
        cid = classroom_tree.item(sel[0])["values"][0]
        if messagebox.askyesno("Onay", "Dersliği silmek istediğinizden emin misiniz?"):
            db.delete_classroom(cid)
            refresh_classroom_list()
    btn_frame2 = tk.Frame(classroom_frame)
    btn_frame2.pack(fill="x", pady=10)
    tk.Button(btn_frame2, text="➕ Yeni Derslik", command=add_classroom_window, bg="#2196F3", fg="white", padx=10).pack(side="left", padx=5)
    tk.Button(btn_frame2, text="🗑️ Sil", command=delete_classroom, bg="#f44336", fg="white", padx=10).pack(side="left", padx=5)

    tab_courses = ttk.Frame(notebook)
    notebook.add(tab_courses, text="📖 Dersler")
    course_main_frame = tk.Frame(tab_courses)
    course_main_frame.pack(fill="both", expand=True, padx=15, pady=15)
    left_frame = tk.LabelFrame(course_main_frame, text="Ders Listesi", font=("Arial", 10, "bold"))
    left_frame.pack(side="left", fill="both", expand=True, padx=5)
    course_tree = ttk.Treeview(left_frame, columns=("Kod", "Ad", "Sınıf", "Öğretmen", "Öğr."), show="headings", height=20)
    for col, width in [("Kod", 90), ("Ad", 260), ("Sınıf", 80), ("Öğretmen", 210), ("Öğr.", 50)]:
        course_tree.heading(col, text=col)
        course_tree.column(col, width=width)
    course_tree.pack(fill="both", expand=True, padx=5, pady=5)
    def refresh_course_list():
        for i in course_tree.get_children():
            course_tree.delete(i)
        courses = db.get_courses_for_dept(dept_var.get() if current_role == "Admin" else current_dept)
        for cid, code, name, klass, dept, instructor in courses:
            count = db.get_student_count_for_course(cid)
            course_tree.insert("", "end", iid=str(cid), values=(code, name, klass, instructor, count))
    right_frame = tk.LabelFrame(course_main_frame, text="Öğrenci Arama", font=("Arial", 10, "bold"))
    right_frame.pack(side="left", fill="both", expand=True, padx=5)
    search_frame2 = tk.Frame(right_frame)
    search_frame2.pack(fill="x", padx=10, pady=10)
    tk.Label(search_frame2, text="Öğrenci No:", font=("Arial", 9)).pack(side="left", padx=5)
    student_search_entry = tk.Entry(search_frame2, width=20, font=("Arial", 10))
    student_search_entry.pack(side="left", padx=5)
    result_text = scrolledtext.ScrolledText(right_frame, width=50, height=22, wrap=tk.WORD, font=("Courier", 9))
    result_text.pack(fill="both", expand=True, padx=10, pady=5)
    def search_student():
        num = student_search_entry.get().strip()
        if not num:
            messagebox.showerror("Hata", "Öğrenci numarası girin!")
            return
        student, courses = db.search_student_by_number(num, dept_var.get() if current_role == "Admin" else current_dept)
        result_text.delete(1.0, tk.END)
        if not student:
            result_text.insert(tk.END, "❌ Öğrenci bulunamadı!")
            return
        result_text.insert(tk.END, f"✓ Öğrenci Bilgileri\n{'='*50}\n")
        result_text.insert(tk.END, f"Öğrenci: {student[2]}\nNumara: {student[1]}\nSınıf: {student[3]}\n\n")
        result_text.insert(tk.END, f"Aldığı Dersler ({len(courses)}):\n{'-'*50}\n")
        for code, name in courses:
            result_text.insert(tk.END, f"• {code} - {name}\n")
    def show_course_students():
        sel = course_tree.selection()
        if not sel:
            messagebox.showerror("Hata", "Bir ders seçin!")
            return
        course_id = int(sel[0])
        course_data = course_tree.item(sel[0])["values"]
        students = db.get_students_for_course(course_id)
        result_text.delete(1.0, tk.END)
        result_text.insert(tk.END, f"✓ Ders: {course_data[0]} - {course_data[1]}\n{'='*50}\n")
        result_text.insert(tk.END, f"Öğretmen: {course_data[3]}\nToplam: {len(students)}\n\n")
        result_text.insert(tk.END, "Öğrenciler:\n" + "-"*50 + "\n")
        for sid, number, name, klass in students:
            result_text.insert(tk.END, f"• {number} - {name} ({klass})\n")
    tk.Button(search_frame2, text="🔍 Ara", command=search_student, bg="#FF9800", fg="white", padx=10).pack(side="left", padx=5)
    tk.Button(right_frame, text="👥 Dersin Öğrencileri", command=show_course_students, bg="#2196F3", fg="white", font=("Arial", 9)).pack(pady=5)

    tab_bulk_exam = ttk.Frame(notebook)
    notebook.add(tab_bulk_exam, text="📅 Sınav Programı (Toplu)")
    bulk_frame = tk.Frame(tab_bulk_exam)
    bulk_frame.pack(fill="both", expand=True, padx=15, pady=15)
    tk.Label(bulk_frame, text="Toplu Sınav Programı Oluştur", font=("Arial", 14, "bold")).pack(anchor="w", pady=10)
    constraints_frame = tk.LabelFrame(bulk_frame, text="Sınav Kısıtları", font=("Arial", 11, "bold"))
    constraints_frame.pack(fill="x", pady=10)
    form_grid = tk.Frame(constraints_frame)
    form_grid.pack(padx=20, pady=15)
    tk.Label(form_grid, text="Başlangıç Tarihi:", font=("Arial", 9)).grid(row=0, column=0, sticky="w", padx=10, pady=5)
    start_date_entry = tk.Entry(form_grid, width=15, font=("Arial", 9)); start_date_entry.grid(row=0, column=1, padx=10, pady=5)
    start_date_entry.insert(0, (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d"))
    tk.Label(form_grid, text="Bitiş Tarihi:", font=("Arial", 9)).grid(row=0, column=2, sticky="w", padx=10, pady=5)
    end_date_entry = tk.Entry(form_grid, width=15, font=("Arial", 9)); end_date_entry.grid(row=0, column=3, padx=10, pady=5)
    end_date_entry.insert(0, (datetime.now() + timedelta(days=21)).strftime("%Y-%m-%d"))
    tk.Label(form_grid, text="Sınav Türü:", font=("Arial", 9)).grid(row=1, column=0, sticky="w", padx=10, pady=5)
    exam_type_var = tk.StringVar(value="Vize")
    exam_type_combo = ttk.Combobox(form_grid, textvariable=exam_type_var, values=["Vize", "Final", "Bütünleme"], state="readonly", width=13)
    exam_type_combo.grid(row=1, column=1, padx=10, pady=5)
    tk.Label(form_grid, text="Varsayılan Süre (dk):", font=("Arial", 9)).grid(row=1, column=2, sticky="w", padx=10, pady=5)
    duration_entry = tk.Entry(form_grid, width=15, font=("Arial", 9)); duration_entry.grid(row=1, column=3, padx=10, pady=5); duration_entry.insert(0, "75")
    tk.Label(form_grid, text="Bekleme Süresi (dk):", font=("Arial", 9)).grid(row=2, column=0, sticky="w", padx=10, pady=5)
    break_entry = tk.Entry(form_grid, width=15, font=("Arial", 9)); break_entry.grid(row=2, column=1, padx=10, pady=5); break_entry.insert(0, "15")
    tk.Label(form_grid, text="Gün Başlangıç (HH:MM):", font=("Arial", 9)).grid(row=2, column=2, sticky="w", padx=10, pady=5)
    work_start_entry = tk.Entry(form_grid, width=15, font=("Arial", 9)); work_start_entry.grid(row=2, column=3, padx=10, pady=5); work_start_entry.insert(0, "09:00")
    tk.Label(form_grid, text="Gün Bitiş (HH:MM):", font=("Arial", 9)).grid(row=3, column=2, sticky="w", padx=10, pady=5)
    work_end_entry = tk.Entry(form_grid, width=15, font=("Arial", 9)); work_end_entry.grid(row=3, column=3, padx=10, pady=5); work_end_entry.insert(0, "15:00")
    tk.Label(form_grid, text="Hariç Günler:", font=("Arial", 9)).grid(row=3, column=0, sticky="w", padx=10, pady=5)
    exclude_days_frame = tk.Frame(form_grid); exclude_days_frame.grid(row=3, column=1, padx=10, pady=5)
    day_vars = {}
    for day_name, day_num in [("Pzt",0),("Sal",1),("Çar",2),("Per",3),("Cum",4),("Cmt",5),("Paz",6)]:
        var = tk.IntVar(value=1 if day_num in [5,6] else 0)
        day_vars[day_num] = var
        tk.Checkbutton(exclude_days_frame, text=day_name, variable=var, font=("Arial", 8)).pack(side="left", padx=2)
    no_overlap_var = tk.IntVar(value=0)
    tk.Checkbutton(form_grid, text="⚠️ Hiçbir sınavın aynı anda olmaması (global tek sınav kuralı)", variable=no_overlap_var, font=("Arial", 9)).grid(row=4, column=0, columnspan=4, sticky="w", padx=10, pady=10)
    tk.Label(form_grid, text="Günlük sınav / sınıf seviyesi:", font=("Arial", 9)).grid(row=5, column=0, sticky="w", padx=10, pady=5)
    per_level_spin = tk.Spinbox(form_grid, from_=1, to=5, width=5); per_level_spin.grid(row=5, column=1, padx=10, pady=5)
    per_level_spin.delete(0, "end"); per_level_spin.insert(0, "5")
    tk.Label(form_grid, text="Öğrenci başına günde max sınav:", font=("Arial", 9)).grid(row=5, column=2, sticky="w", padx=10, pady=5)
    per_student_day_spin = tk.Spinbox(form_grid, from_=1, to=5, width=5); per_student_day_spin.grid(row=5, column=3, padx=10, pady=5)
    per_student_day_spin.delete(0, "end"); per_student_day_spin.insert(0, "2")
    course_select_frame = tk.LabelFrame(bulk_frame, text="Sınava Dahil Edilecek Dersler", font=("Arial", 10, "bold"))
    course_select_frame.pack(fill="both", expand=True, pady=10)
    top_btn_bar = tk.Frame(course_select_frame)
    top_btn_bar.pack(fill="x", padx=10, pady=(10, 0))
    course_listbox = tk.Listbox(course_select_frame, selectmode=tk.EXTENDED, height=18, width=110, font=("Courier", 9))
    def refresh_bulk_course_list():
        course_listbox.delete(0, tk.END)
        courses = db.get_courses_for_dept(dept_var.get() if current_role == "Admin" else current_dept)
        for cid, code, name, klass, dept, instructor in courses:
            course_listbox.insert(
                tk.END,
                f"{cid}|[{dept}] {code} - {name} ({klass}) — {instructor}"
            )
        course_listbox.select_set(0, tk.END)
    def select_all_courses():
        course_listbox.select_set(0, tk.END)
    def clear_all_courses():
        course_listbox.selection_clear(0, tk.END)
    tk.Button(top_btn_bar, text="🔄 Listeyi Yenile", command=refresh_bulk_course_list, bg="#2196F3", fg="white", font=("Arial", 9), padx=10).pack(side="right", padx=4)
    tk.Button(top_btn_bar, text="✗ Tümünü Kaldır", command=clear_all_courses, bg="#f44336", fg="white", font=("Arial", 9), padx=10).pack(side="right", padx=4)
    tk.Button(top_btn_bar, text="✓ Tümünü Seç", command=select_all_courses, bg="#4CAF50", fg="white", font=("Arial", 9), padx=10).pack(side="right", padx=4)
    list_frame = tk.Frame(course_select_frame); list_frame.pack(fill="both", expand=True, padx=10, pady=(8, 10))
    course_listbox.pack(in_=list_frame, side="left", fill="both", expand=True)
    course_scroll = tk.Scrollbar(list_frame, orient="vertical", command=course_listbox.yview)
    course_scroll.pack(side="left", fill="y"); course_listbox.config(yscrollcommand=course_scroll.set)
    def on_refresh(event):
        print(f"F5 tuşuna basıldı. Aktif widget: {event.widget}")
        refresh_bulk_course_list()

    course_select_frame.bind_all("<F5>", on_refresh)

    def create_bulk_program(apply_after: bool):
        try:
            rooms = db.get_all_classrooms(dept_var.get() if current_role == "Admin" else current_dept)
            if not rooms:
                messagebox.showerror("Hata", "Önce derslik bilgilerini giriniz!")
                notebook.select(tab_classrooms)
                return
            excluded_days = [day_num for day_num, var in day_vars.items() if var.get() == 1]
            selected = course_listbox.curselection()
            if not selected:
                messagebox.showerror("Hata", "En az bir ders seçmelisiniz!")
                return
            all_items = course_listbox.get(0, tk.END)
            excluded_courses = [int(all_items[i].split("|")[0]) for i in range(len(all_items)) if i not in selected]
            def _hhmm(x): datetime.strptime(x.strip(), "%H:%M"); return x.strip()
            work_start = _hhmm(work_start_entry.get())
            work_end   = _hhmm(work_end_entry.get())
            constraints = {
                "start_date": start_date_entry.get().strip(),
                "end_date":   end_date_entry.get().strip(),
                "excluded_days": excluded_days,
                "exam_type":  exam_type_var.get(),
                "default_duration": int(duration_entry.get().strip()),
                "break_duration":   int(break_entry.get().strip()),
                "excluded_courses": excluded_courses,
                "no_overlap": bool(no_overlap_var.get()),
                "workday_start": work_start, "workday_end": work_end,
                "max_per_level_per_day": int(per_level_spin.get()),
                "max_exams_per_student_day": int(per_student_day_spin.get()),
            }
            datetime.strptime(constraints["start_date"], "%Y-%m-%d")
            datetime.strptime(constraints["end_date"], "%Y-%m-%d")
            result = db.create_bulk_exam_schedule(dept_var.get() if current_role == "Admin" else current_dept, constraints)
            if result["status"] != "ok":
                messagebox.showerror("Hata", result["message"])
                return
            all_courses = {cid: (code, name) for cid, code, name, *_ in db.get_courses_for_dept(dept_var.get() if current_role == "Admin" else current_dept)}
            uns = result.get("unscheduled", [])
            uns_named = [f"{all_courses[cid][0]} - {all_courses[cid][1]}" if cid in all_courses else str(cid) for cid in uns[:10]]
            summary = (f"✓ Sınav programı hazır!\n\n"
                       f"Toplam Sınav: {result['total_courses']}\n"
                       f"Kullanılan Gün: {result['dates_used']}\n"
                       f"Gün başına slot: {result['slots_per_day']}\n"
                       f"Yerleşemeyen ders sayısı: {len(uns)}")
            if uns_named:
                summary += "\n\nYerleşemeyen ilk 10 ders:\n- " + "\n- ".join(uns_named)
            messagebox.showinfo("Önizleme", summary)
            if messagebox.askyesno("İndir", "Program Excel (.xlsx) olarak indirilsin mi?"):
                save_path = filedialog.asksaveasfilename(title="Sınav Programını Kaydet", defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")], initialfile="SinavProgrami.xlsx")
                if save_path:
                    try:
                        out = db.export_schedule_to_excel(result["schedule"], save_path)
                        if out.get("status") == "csv":
                            messagebox.showinfo("Bilgi", f"Excel motoru yok; CSV olarak kaydedildi:\n{out['path']}")
                        else:
                            messagebox.showinfo("Başarılı", "Program Excel olarak kaydedildi.")
                    except PermissionError:
                        messagebox.showerror("Hata", "Dosya açık olabilir. Lütfen Excel'i kapatıp tekrar deneyin.")
                    except Exception as e:
                        messagebox.showerror("Hata", str(e))
            if apply_after:
                if messagebox.askyesno("Onay", "Program veritabanına UYGULANSIN mı? (Mevcut sınavlar silinir)"):
                    apply_result = db.apply_bulk_schedule(result["schedule"], clear_existing=True, auto_assign_rooms=True)
                    if apply_result["errors"] > 0:
                        err_txt = "\n".join([f"• {e['course']}: {e['error']}" for e in apply_result["details"]["error_list"][:5]])
                        if apply_result["errors"] > 5:
                            err_txt += f"\n... ve {apply_result['errors'] - 5} hata daha"
                        messagebox.showwarning("Kısmi Başarı", f"✓ {apply_result['created']} sınav oluşturuldu\n❌ {apply_result['errors']} sınav oluşturulamadı\n\nHatalar:\n{err_txt}")
                    else:
                        messagebox.showinfo("Başarılı", f"✓ {apply_result['created']} sınav başarıyla oluşturuldu!")
                    try:
                        refresh_exam_list()
                        refresh_exam_listbox()
                    except Exception:
                        pass
        except ValueError as ve:
            messagebox.showerror("Hata", f"Geçersiz değer: {ve}")
        except Exception as e:
            messagebox.showerror("Hata", f"Program oluşturulurken hata: {str(e)}")
    action_bar = tk.Frame(bulk_frame); action_bar.pack(fill="x", pady=(6, 4))
    tk.Button(action_bar, text="✅ Sınav Programını Oluştur (Önizleme)", command=lambda: create_bulk_program(False), bg="#43A047", fg="white", font=("Arial", 11, "bold"), pady=8).pack(side="left", padx=5)
    tk.Button(action_bar, text="🚀 Oluştur ve Uygula", command=lambda: create_bulk_program(True), bg="#FF5722", fg="white", font=("Arial", 11, "bold"), pady=8).pack(side="left", padx=5)

    tab_exam_list = ttk.Frame(notebook)
    notebook.add(tab_exam_list, text="📋 Sınav Listesi")
    exam_list_frame = tk.Frame(tab_exam_list)
    exam_list_frame.pack(fill="both", expand=True, padx=15, pady=15)
    tk.Label(exam_list_frame, text="Oluşturulan Sınavlar", font=("Arial", 14, "bold")).pack(anchor="w", pady=5)
    exam_tree = ttk.Treeview(exam_list_frame, columns=("Kod", "Ders", "Tarih", "Saat", "Derslikler", "Tür"), show="headings", height=20)
    for col, width in [("Kod", 80),("Ders", 300),("Tarih", 100),("Saat", 120),("Derslikler", 220),("Tür", 80)]:
        exam_tree.heading(col, text=col)
        exam_tree.column(col, width=width)
    exam_tree.pack(fill="both", expand=True)
    def refresh_exam_list():
        for i in exam_tree.get_children():
            exam_tree.delete(i)
        exams = db.get_all_exams(dept_var.get() if current_role == "Admin" else current_dept)
        for exam_id, course_id, code, name, date, start, end, etype, *_ in exams:
            rooms_str = _exam_rooms_str(exam_id)
            exam_tree.insert("", "end", iid=str(exam_id), values=(code, name, date, f"{start}-{end}", rooms_str, etype))
    def clear_all_exams():
        if messagebox.askyesno("Onay", "⚠️ Tüm sınavlar silinecek. Emin misiniz?"):
            db.clear_exams_and_seating()
            refresh_exam_list()
            refresh_exam_listbox()
            messagebox.showinfo("Başarılı", "Tüm sınavlar temizlendi.")
    tk.Button(exam_list_frame, text="🗑️ Tüm Sınavları Temizle", command=clear_all_exams, bg="#f44336", fg="white", font=("Arial", 9)).pack(pady=5)

    tab_seating = ttk.Frame(notebook)
    notebook.add(tab_seating, text="💺 Oturma Planı")
    seating_main_frame = tk.Frame(tab_seating)
    seating_main_frame.pack(fill="both", expand=True, padx=15, pady=15)
    tk.Label(seating_main_frame, text="Sınav Oturma Planları", font=("Arial", 14, "bold")).pack(anchor="w", pady=5)
    exam_select_frame = tk.Frame(seating_main_frame)
    exam_select_frame.pack(fill="both", expand=True, pady=10)
    tk.Label(exam_select_frame, text="Sınav Seçin:", font=("Arial", 10)).pack(anchor="w")
    exam_listbox = tk.Listbox(exam_select_frame, height=18, width=120, font=("Courier", 9))
    exam_listbox.pack(side="left", fill="both", expand=True, padx=(0, 5), pady=5)
    exam_scroll = tk.Scrollbar(exam_select_frame, orient="vertical", command=exam_listbox.yview)
    exam_scroll.pack(side="left", fill="y")
    exam_listbox.config(yscrollcommand=exam_scroll.set)
    right_btns = tk.Frame(seating_main_frame)
    right_btns.pack(fill="y", anchor="e", pady=5)
    def refresh_exam_listbox():
        exam_listbox.delete(0, tk.END)
        exams = db.get_all_exams(dept_var.get() if current_role == "Admin" else current_dept)
        for exam_id, course_id, code, name, date, start, end, etype, *_ in exams:
            rooms_str = _exam_rooms_str(exam_id)
            exam_listbox.insert(tk.END, f"ID:{exam_id} | {code} - {name} | {date} {start}-{end} | {rooms_str} | {etype}")
    def build_seating_for_selected():
        sel = exam_listbox.curselection()
        if not sel:
            messagebox.showerror("Hata", "Bir sınav seçin!")
            return
        exam_text = exam_listbox.get(sel[0])
        exam_id = int(exam_text.split("|")[0].replace("ID:", "").strip())
        assign_res = db.assign_classrooms_for_exam(exam_id)
        if assign_res["status"] not in ("ok", "partial"):
            messagebox.showerror("Hata", assign_res.get("message", "Derslik ataması başarısız."))
            return
        if assign_res["status"] == "partial":
            messagebox.showwarning("Uyarı", assign_res.get("message", ""))
        seat_res = db.generate_seating_plan(exam_id, break_minutes=15)
        if seat_res["status"] == "ok":
            messagebox.showinfo("Başarılı", "Oturma planı oluşturuldu.")
            view_seating_plan()
        elif seat_res["status"] == "partial":
            messagebox.showwarning("Kısmi", seat_res.get("message", "Kısmi yerleşim."))
            view_seating_plan()
        else:
            messagebox.showerror("Hata", seat_res.get("message", "Oturma planı oluşturulamadı."))
    def export_pdf_for_selected():
        sel = exam_listbox.curselection()
        if not sel:
            messagebox.showerror("Hata", "Bir sınav seçin!")
            return
        exam_text = exam_listbox.get(sel[0])
        exam_id = int(exam_text.split("|")[0].replace("ID:", "").strip())
        exam, classrooms, seating = db.get_exam_details(exam_id)
        if not exam:
            messagebox.showerror("Hata", "Sınav detayları bulunamadı!")
            return
        safe_name = f"{exam[1]}_{exam[2]}_{exam[3]}".replace(" ", "_").replace("/", "-").replace("\\", "-").replace("*", "-").replace(":", "-").replace("?", "-").replace("\"", "'").replace("<", "(").replace(">", ")").replace("|", "-")
        save_pdf = filedialog.asksaveasfilename(title="PDF Olarak Kaydet", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile=f"{safe_name}.pdf")
        if not save_pdf:
            return
        try:
            export_seating_pdf(save_pdf, exam, classrooms, seating)
            messagebox.showinfo("Başarılı", "PDF başarıyla oluşturuldu.")
        except PermissionError:
            messagebox.showerror("Hata", "Dosya açık olabilir. Lütfen PDF'i kapatıp tekrar deneyin.")
        except Exception as e:
            messagebox.showerror("Hata", f"PDF oluşturulamadı: {e}")
    tk.Button(right_btns, text="🧩 Oturma Planı Oluştur", command=build_seating_for_selected, bg="#4CAF50", fg="white", font=("Arial", 10, "bold"), pady=6, width=24).pack(pady=4, anchor="e")
    tk.Button(right_btns, text="📄 PDF İndir", command=export_pdf_for_selected, bg="#9C27B0", fg="white", font=("Arial", 10, "bold"), pady=6, width=24).pack(pady=4, anchor="e")
    def view_seating_plan():
        sel = exam_listbox.curselection()
        if not sel:
            messagebox.showerror("Hata", "Bir sınav seçin!")
            return
        item_text = exam_listbox.get(sel[0])
        exam_id = int(item_text.split("|")[0].replace("ID:", "").strip())
        exam, classrooms, seating = db.get_exam_details(exam_id)
        if not exam:
            messagebox.showerror("Hata", "Sınav detayları bulunamadı!")
            return
        view_window = tk.Toplevel(root)
        view_window.title(f"Oturma Planı - {exam[1]} {exam[2]}")
        view_window.geometry("1180x780")
        info_frame = tk.Frame(view_window, bg="#e3f2fd", pady=10); info_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(info_frame, text=f"📚 Ders: {exam[1]} - {exam[2]}", font=("Arial", 12, "bold"), bg="#e3f2fd").pack(anchor="w", padx=10)
        tk.Label(info_frame, text=f"📅 Tarih: {exam[3]} | ⏰ Saat: {exam[4]}-{exam[5]} | 📝 Tür: {exam[6]}", font=("Arial", 10), bg="#e3f2fd").pack(anchor="w", padx=10)
        tk.Label(info_frame, text=f"🏫 Derslik: {len(classrooms)} | 👥 Yerleşen Öğrenci: {len(seating)}", font=("Arial", 10), bg="#e3f2fd").pack(anchor="w", padx=10)
        classroom_notebook = ttk.Notebook(view_window); classroom_notebook.pack(fill="both", expand=True, padx=10, pady=10)
        X0_BASE = 100; Y0_BASE = 50; BOX_W = 80; BOX_H = 45; GAP_X = 10; GAP_Y = 10
        for cl_id, cl_code, cl_name, cl_cap, cl_rows, cl_cols, cl_struct in classrooms:
            cl_frame = ttk.Frame(classroom_notebook)
            classroom_notebook.add(cl_frame, text=f"{cl_name} ({cl_code})")
            canvas_frame = tk.Frame(cl_frame); canvas_frame.pack(fill="both", expand=True)
            total_cols = int(cl_cols) * int(cl_struct)
            canvas_w = total_cols * (BOX_W + GAP_X) + X0_BASE + 200
            canvas_h = int(cl_rows) * (BOX_H + GAP_Y) + Y0_BASE + 120
            canvas = tk.Canvas(canvas_frame, bg="white", scrollregion=(0, 0, canvas_w, canvas_h))
            h_scroll = tk.Scrollbar(canvas_frame, orient="horizontal", command=canvas.xview)
            v_scroll = tk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
            canvas.config(xscrollcommand=h_scroll.set, yscrollcommand=v_scroll.set)
            h_scroll.pack(side="bottom", fill="x"); v_scroll.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            for c in range(total_cols):
                canvas.create_text(X0_BASE + c * (BOX_W + GAP_X) + BOX_W / 2, 25, text=f"Sütun {c + 1}", font=("Arial", 9, "bold"))
            for r in range(int(cl_rows)):
                canvas.create_text(50, Y0_BASE + r * (BOX_H + GAP_Y) + BOX_H / 2, text=f"Sıra {r + 1}", font=("Arial", 9, "bold"))
            for r in range(int(cl_rows)):
                for c in range(total_cols):
                    usable = is_occupied(c % int(cl_struct), int(cl_struct))
                    x0 = X0_BASE + c * (BOX_W + GAP_X)
                    y0 = Y0_BASE + r * (BOX_H + GAP_Y)
                    x1 = x0 + BOX_W
                    y1 = y0 + BOX_H
                    fill = "#ffffff" if usable else "#e0e0e0"
                    outline = "#2196F3" if usable else "#bdbdbd"
                    canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline, width=2)
            for st_num, st_name, st_cl_id, st_cl_name, st_row, st_col in seating:
                if st_cl_id != cl_id:
                    continue
                x = X0_BASE + st_col * (BOX_W + GAP_X) + BOX_W / 2
                y = Y0_BASE + st_row * (BOX_H + GAP_Y) + BOX_H / 2
                x0 = X0_BASE + st_col * (BOX_W + GAP_X)
                y0 = Y0_BASE + st_row * (BOX_H + GAP_Y)
                canvas.create_rectangle(x0, y0, x0 + BOX_W, y0 + BOX_H, fill="#bbdefb", outline="#1976D2", width=2)
                canvas.create_text(x, y - 8, text=str(st_name)[:18], font=("Arial", 8, "bold"), fill="#0d47a1")
                canvas.create_text(x, y + 8, text=str(st_num), font=("Arial", 8), fill="#0d47a1")
            canvas.config(scrollregion=canvas.bbox("all"))
        refresh_exam_listbox()
    tk.Button(seating_main_frame, text="👁️ Oturma Planını Görüntüle", command=view_seating_plan, bg="#FF9800", fg="white", font=("Arial", 10, "bold"), pady=6).pack(pady=6)

    def update_tabs_enabled_state():
        rooms = db.get_all_classrooms(dept_var.get() if current_role == "Admin" else current_dept)
        base_index_shift = 1 if current_role=="Admin" else 0
        for i in [1+base_index_shift, 2+base_index_shift, 3+base_index_shift, 4+base_index_shift]:
            try:
                notebook.tab(i, state="normal" if rooms else "disabled")
            except Exception:
                pass

    refresh_classroom_list()
    refresh_course_list()
    refresh_bulk_course_list()
    refresh_exam_list()
    refresh_exam_listbox()
    update_tabs_enabled_state()
    if current_role == "Admin":
        def on_dept_change(event):
            global current_dept
            current_dept = dept_var.get()
            refresh_classroom_list()
            refresh_course_list()
            refresh_bulk_course_list()
            refresh_exam_list()
            refresh_exam_listbox()
        dept_combo.bind("<<ComboboxSelected>>", on_dept_change)
    root.mainloop()

if __name__ == "__main__":
    show_login_screen()
