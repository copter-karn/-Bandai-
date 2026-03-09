import os, sqlite3, hashlib, re, datetime
from decimal import Decimal, ROUND_HALF_UP
from PIL import Image
import customtkinter as ctk
from tkinter import filedialog, messagebox
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors

# ---------- CONFIG ----------
pdfmetrics.registerFont(TTFont("Sarabun", r"C:\Users\copte\Downloads\Sarabun\Sarabun-Regular.ttf"))
pdfmetrics.registerFont(TTFont("Sarabun-Bold", r"C:\Users\copte\Downloads\Sarabun\Sarabun-Bold.ttf"))
DB_PATH = r"C:\Users\copte\Downloads\copter code\project\project2.db"
BG_ADMIN = r"C:\Users\copte\Downloads\back gui\regis back.png"  # ใช้เป็นพื้นหลังหลังบ้าน
THEME_COLOR_PRIMARY = "#2E6CF6"
APP_TITLE = "Muhaha Gunpla Store — Admin"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# ---------- DB ----------
def db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS categories(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    );
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category_id INTEGER NOT NULL,
        description TEXT,
        price REAL NOT NULL,
        stock INTEGER NOT NULL DEFAULT 0,
        active INTEGER NOT NULL DEFAULT 1,
        FOREIGN KEY(category_id) REFERENCES categories(id)
    );
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS product_images(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        image_path TEXT NOT NULL,
        FOREIGN KEY(product_id) REFERENCES products(id)
    );
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_code TEXT UNIQUE,
        user_id INTEGER,                 -- optional: ถ้าเชื่อมผู้ใช้ภายหลัง
        created_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending_payment',   -- pending_payment, waiting_verify, paid, shipped, cancelled
        shipping_name TEXT,
        shipping_phone TEXT,
        shipping_address TEXT,
        shipping_method TEXT,
        payment_method TEXT,            -- cod / qrcode
        vat_rate REAL DEFAULT 0.07,
        subtotal REAL DEFAULT 0.0,
        vat_amount REAL DEFAULT 0.0,
        total REAL DEFAULT 0.0
    );
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS order_items(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        line_total REAL NOT NULL,
        FOREIGN KEY(order_id) REFERENCES orders(id),
        FOREIGN KEY(product_id) REFERENCES products(id)
    );
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS payments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        slip_path TEXT,
        verified INTEGER DEFAULT 0,
        verified_at TEXT,
        FOREIGN KEY(order_id) REFERENCES orders(id)
    );
    """)
    conn.commit()
    return conn

def money(v):  # Decimal rounding half up, 2 decimals
    return float(Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

def fmtdate(dt=None):
    return (dt or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")

# ---------- PDF Invoice ----------
def generate_invoice_pdf(order_id, save_dir=None):

    with db() as conn:
        o = conn.execute("""
            SELECT id, order_code, created_at, shipping_name, shipping_phone, shipping_address,
                   shipping_method, payment_method, subtotal, vat_amount, total, vat_rate
            FROM orders WHERE id=?
        """, (order_id,)).fetchone()
        if not o:
            raise ValueError("Order not found")

        items = conn.execute("""
            SELECT p.name, oi.quantity, oi.unit_price, oi.line_total
            FROM order_items oi JOIN products p ON p.id=oi.product_id
            WHERE oi.order_id=?
        """, (order_id,)).fetchall()

    order_code = o[1]
    filename = f"receipt_{order_code}.pdf"
    save_dir = save_dir or os.path.join(os.getcwd(), "invoices")
    os.makedirs(save_dir, exist_ok=True)
    path = os.path.join(save_dir, filename)

    c = canvas.Canvas(path, pagesize=A4)
    w, h = A4
    y = h - 25*mm

    # ---------- Header ----------
    c.setFont("Sarabun-Bold", 18)
    c.drawString(25*mm, y, "ร้าน Muhaha Gunpla Store")
    c.setFont("Sarabun", 12)
    c.drawRightString(190*mm, y, f"เลขที่ใบเสร็จ: {order_code}")
    y -= 8*mm
    c.drawString(25*mm, y, "ที่อยู่: Muhaha Gunpla Store")
    y -= 6*mm
    c.drawString(25*mm, y, "อีเมล: muhaha.gunpla@email.com   โทร: 093-081-3314")
    y -= 6*mm
    c.drawString(25*mm, y, f"วันที่ออกใบเสร็จ: {o[2]}")
    y -= 10*mm

    # ---------- Customer ----------
    c.setFont("Sarabun-Bold", 12)
    c.drawString(25*mm, y, "รายละเอียดลูกค้า")
    y -= 6*mm
    c.setFont("Sarabun", 12)
    c.drawString(30*mm, y, f"ชื่อผู้รับ: {o[3]}     เบอร์: {o[4]}")
    y -= 6*mm
    c.drawString(30*mm, y, f"ที่อยู่: {o[5]}")
    y -= 8*mm

    # ---------- Table Header ----------
    c.line(20*mm, y, 190*mm, y)
    y -= 7*mm
    c.setFont("Sarabun-Bold", 12)
    c.drawString(25*mm, y, "จำนวน")
    c.drawString(55*mm, y, "รายการสินค้า")
    c.drawRightString(160*mm, y, "ราคา")
    c.drawRightString(190*mm, y, "ราคารวม")
    y -= 4*mm
    c.line(20*mm, y, 190*mm, y)
    y -= 7*mm
    c.setFont("Sarabun", 12)

    # ---------- Items ----------
    for name, qty, price, total in items:
        c.drawString(25*mm, y, str(qty))
        c.drawString(55*mm, y, name[:45])
        c.drawRightString(160*mm, y, f"{price:,.2f}")
        c.drawRightString(190*mm, y, f"{total:,.2f}")
        y -= 6*mm
        if y < 50*mm:
            c.showPage()
            c.setFont("Sarabun", 12)
            y = h - 25*mm

    # ---------- Summary ----------
    y -= 8*mm
    c.line(120*mm, y, 190*mm, y)
    y -= 8*mm
    c.drawRightString(160*mm, y, "รวมสินค้า")
    c.drawRightString(190*mm, y, f"{o[8]-o[9]:,.2f}")
    y -= 6*mm
    c.drawRightString(160*mm, y, f"ภาษีมูลค่าเพิ่ม {int(o[11]*100)}%")
    c.drawRightString(190*mm, y, f"{o[9]:,.2f}")
    y -= 6*mm
    c.drawRightString(160*mm, y, "ค่าจัดส่ง")
    c.drawRightString(190*mm, y, "80.00")
    y -= 8*mm
    c.line(120*mm, y, 190*mm, y)
    y -= 8*mm
    c.setFont("Sarabun-Bold", 13)
    c.drawRightString(160*mm, y, "รวมราคาสุทธิ")
    c.drawRightString(190*mm, y, f"{o[8] + 80:,.2f}")

    # ---------- Footer ----------
    y -= 20*mm
    c.setFont("Sarabun", 11)
    c.setFillColor(colors.grey)
    c.drawCentredString(w/2, y, "ขอบคุณที่ใช้บริการ Muhaha Gunpla Store (Thank you)")
    c.setFillColor(colors.black)

    c.showPage()
    c.save()
    return path

# ---------- Admin App ----------
class AdminApp(ctk.CTk):
    def __init__(self, admin_username="admin"):
        super().__init__()
        self.title(APP_TITLE)

        # ตั้ง geometry ก่อน แล้วค่อย zoom ทีหลัง เพื่อไม่ให้รีเฟรชหน้าจอสองรอบ
        self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")
        self.after(100, lambda: self.state("zoomed"))  # หน่วงให้ระบบ GUI เต็มก่อนแล้วค่อยขยายจอ
        self.minsize(1200, 720)

        # Background
        self.bg_label = ctk.CTkLabel(self, text="")
        self.bg_label.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._bgimg = None
        self.bind("<Configure>", self._resize_bg)

        # Side bar
        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0)
        self.sidebar.pack(side="left", fill="y")
        ctk.CTkLabel(self.sidebar, text="MUHAHA GUNPLA", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(18,8))
        ctk.CTkLabel(self.sidebar, text=f"user: {admin_username}", text_color="#9aa3af").pack(pady=(0,16))

        self.btn_home = ctk.CTkButton(self.sidebar, text="Categories", command=lambda: self.show_view("categories"))
        self.btn_prod = ctk.CTkButton(self.sidebar, text="Products", command=lambda: self.show_view("products"))
        self.btn_orders = ctk.CTkButton(self.sidebar, text="Orders", command=lambda: self.show_view("orders"))
        self.btn_income = ctk.CTkButton(self.sidebar, text="Revenue", command=lambda: self.show_view("income"))
        for b in (self.btn_home, self.btn_prod, self.btn_orders, self.btn_income):
            b.pack(fill="x", padx=12, pady=6)

        ctk.CTkButton(self.sidebar, text="Logout", fg_color="#F87171", hover_color="#ef4444",
              command=self.logout_and_back_to_login).pack(side="bottom", fill="x", padx=12, pady=16)


        # Content
        self.content = ctk.CTkFrame(self, fg_color="#0f1115")
        self.content.pack(side="left", fill="both", expand=True, padx=10, pady=10)

        self.views = {}
        self.views["categories"] = CategoriesView(self.content)
        self.views["products"]   = ProductsView(self.content)
        self.views["orders"]     = OrdersView(self.content)
        self.views["income"]     = IncomeView(self.content)

        for v in self.views.values():
            v.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.show_view("categories")

    def _resize_bg(self, event=None):
        # โหลดภาพพื้นหลังแค่ครั้งเดียว ลดการหน่วงตอน resize
        if self._bgimg is None and os.path.exists(BG_ADMIN):
            raw = Image.open(BG_ADMIN)
            w = self.winfo_screenwidth()
            h = self.winfo_screenheight()
            self._bgimg = ctk.CTkImage(light_image=raw, dark_image=raw, size=(w, h))
            self.bg_label.configure(image=self._bgimg)


    def show_view(self, name):
        for k, v in self.views.items():
            if k == name:
                v.tkraise()
                if hasattr(v, "refresh"):
                    # หน่วง refresh นิดหน่อยให้ UI จัด layout ก่อน
                    self.after(50, v.refresh)

    def logout_and_back_to_login(self):
        import subprocess, sys, os
        login_path = r"C:\Users\copte\Downloads\copter code\project\main_login.py"

        if not os.path.exists(login_path):
            messagebox.showerror("Error", f"ไม่พบไฟล์หน้า Login ที่\n{login_path}")
            return

        try:
            # ✅ เปิดหน้า login ใหม่
            subprocess.Popen(
                [sys.executable, login_path],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception as e:
            messagebox.showerror("Error", f"ไม่สามารถเปิดหน้า Login ได้\n{e}")
            return

        # ✅ ปิดหน้าปัจจุบันหลัง delay เล็กน้อย
        self.after(500, self.destroy)



# ---------- View: Categories ----------
class CategoriesView(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="#12151c")
        ctk.CTkLabel(self, text="Categories", font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(10,10))
        self.list = ctk.CTkScrollableFrame(self, fg_color="#0f1115", corner_radius=12)
        self.list.pack(fill="both", expand=True, padx=12, pady=6)

        # add row
        add_row = ctk.CTkFrame(self, fg_color="transparent")
        add_row.pack(fill="x", padx=12, pady=(4,10))
        self.new_name = ctk.CTkEntry(add_row, placeholder_text="New category name")
        self.new_name.pack(side="left", fill="x", expand=True, padx=(0,8))
        ctk.CTkButton(add_row, text="เพิ่ม", fg_color=THEME_COLOR_PRIMARY, command=self.add_cat).pack(side="left")

    def refresh(self):
        # ดึงข้อมูลใหม่จากฐานข้อมูล
        with db() as conn:
            cats = conn.execute("SELECT id,name FROM categories ORDER BY name").fetchall()

        # ล้างของเก่าออกแบบเบา ๆ แล้วสั่งอัปเดตหน้าจอทันที
        for w in self.list.winfo_children():
            w.pack_forget()
            w.destroy()
        self.update_idletasks()

        # วาดรายการใหม่
        for cid, name in cats:
            row = ctk.CTkFrame(self.list, fg_color="#151923")
            row.pack(fill="x", padx=8, pady=6)
            e = ctk.CTkEntry(row)
            e.insert(0, name)
            e.pack(side="left", fill="x", expand=True, padx=8, pady=8)
            ctk.CTkButton(row, text="แก้ไข",
                        command=lambda c=cid, entry=e: self.save_cat(c, entry.get().strip())
                        ).pack(side="left", padx=4)
            ctk.CTkButton(row, text="ลบ", fg_color="#F87171", hover_color="#ef4444",
                        command=lambda c=cid: self.delete_cat(c)).pack(side="left", padx=4)


        self.update_idletasks()


    def add_cat(self):
        name = self.new_name.get().strip()
        if not name:
            messagebox.showwarning("Warn", "กรุณากรอกชื่อหมวดหมู่")
            return
        try:
            with db() as conn:
                conn.execute("INSERT INTO categories(name) VALUES(?)", (name,))
                conn.commit()
        except sqlite3.IntegrityError:
            messagebox.showerror("Error", "ชื่อหมวดหมู่ซ้ำ")
        self.new_name.delete(0, "end")
        self.refresh()

    def save_cat(self, cid, name):
        if not name:
            messagebox.showwarning("Warn", "ห้ามเว้นชื่อหมวดหมู่")
            return
        try:
            with db() as conn:
                conn.execute("UPDATE categories SET name=? WHERE id=?", (name, cid))
                conn.commit()
        except sqlite3.IntegrityError:
            messagebox.showerror("Error", "ชื่อหมวดหมู่ซ้ำ")
        self.refresh()

    def delete_cat(self, cid):
        if not messagebox.askyesno("ยืนยัน", "ลบหมวดหมู่และสินค้าที่เกี่ยวข้อง?"):
            return
        with db() as conn:
            # ลบสินค้าที่อยู่ในหมวดหมู่นี้ก่อน
            prods = conn.execute("SELECT id FROM products WHERE category_id=?", (cid,)).fetchall()
            for (pid,) in prods:
                conn.execute("DELETE FROM product_images WHERE product_id=?", (pid,))
            conn.execute("DELETE FROM products WHERE category_id=?", (cid,))
            conn.execute("DELETE FROM categories WHERE id=?", (cid,))
            conn.commit()

            # ✅ จัดเรียง id ใหม่ให้ต่อเนื่อง
            cats = conn.execute("SELECT name FROM categories ORDER BY id").fetchall()
            conn.execute("DELETE FROM categories")
            conn.execute("DELETE FROM sqlite_sequence WHERE name='categories'")  # รีเซ็ต auto increment

            for name in [c[0] for c in cats]:
                conn.execute("INSERT INTO categories(name) VALUES(?)", (name,))
            conn.commit()

        self.refresh()


# ---------- View: Products ----------
class ProductsView(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="#12151c")

        title = ctk.CTkLabel(self, text="Products", font=ctk.CTkFont(size=22, weight="bold"))
        title.pack(anchor="w", padx=15, pady=(10, 5))

        # ========== 🔍 แถบค้นหาและกรองหมวดหมู่ ==========
        top_bar = ctk.CTkFrame(self, fg_color="#12151c")
        top_bar.pack(fill="x", pady=(8, 4), padx=12)

        # ช่องค้นหา
        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(top_bar, textvariable=self.search_var,
                                         placeholder_text="🔍 Search product...", width=300)
        self.search_entry.pack(side="left", padx=(0, 8))
        self.search_var.trace("w", lambda *args: self.refresh_list())

        # filter หมวดหมู่
        import sqlite3
        from tkinter import StringVar
        conn = sqlite3.connect(DB_PATH)
        cats = ["All"] + [r[0] for r in conn.execute("SELECT name FROM categories").fetchall()]
        conn.close()

        self.category_var = StringVar(value="All")
        self.category_combo = ctk.CTkOptionMenu(top_bar, variable=self.category_var,
                                                values=cats, command=lambda _: self.refresh_list())
        self.category_combo.pack(side="left")

        # ปุ่มเพิ่มสินค้า
        self.add_btn = ctk.CTkButton(top_bar, text="เพิ่มสินค้า", fg_color="#2E6CF6",
                             command=self.open_add_dialog)
        self.add_btn.pack(side="right", padx=(8, 0))

        # ========== พื้นที่รายการสินค้า ==========
        self.list = ctk.CTkScrollableFrame(self, fg_color="#0f1115", corner_radius=12)
        self.list.pack(fill="both", expand=True, padx=12, pady=10)


    def refresh(self):
        for w in self.list.winfo_children():
            w.destroy()

        with db() as conn:
            rows = conn.execute("""
                SELECT p.id, p.name, IFNULL(c.name,'-') as cat, p.price, p.stock, p.active,
                    (SELECT image_path FROM product_images WHERE product_id=p.id LIMIT 1) as img
                FROM products p LEFT JOIN categories c ON c.id=p.category_id
                ORDER BY p.id DESC
            """).fetchall()

        for pid, name, cat, price, stock, active, img in rows:
            card = ctk.CTkFrame(self.list, fg_color="#1A1E27", corner_radius=10)
            card.pack(fill="x", padx=8, pady=6)

            # โหลดภาพสินค้า
            if img and os.path.exists(img):
                pil_img = Image.open(img)
                pil_img.thumbnail((100, 100))
                photo = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(100, 100))
            else:
                photo = None

            img_label = ctk.CTkLabel(card, image=photo, text="")
            img_label.image = photo
            img_label.pack(side="left", padx=10, pady=10)

            # ข้อมูลสินค้า
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side="left", fill="both", expand=True)
            ctk.CTkLabel(info, text=name, font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")
            ctk.CTkLabel(info, text=f"หมวดหมู่: {cat}", text_color="#a1a1a1").pack(anchor="w")
            ctk.CTkLabel(info, text=f"ราคา: ฿{money(price):,.2f}  |  สต็อก: {stock}", text_color="#cbd5e1").pack(anchor="w")
            ctk.CTkLabel(info, text=f"สถานะ: {'Active' if active else 'Hidden'}",
                        text_color="#8BE27B" if active else "#eab308").pack(anchor="w")

            # ปุ่มจัดการ
            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.pack(side="right", padx=10)
            ctk.CTkButton(btns, text="แก้ไข", width=80, command=lambda p=pid: self.open_edit_dialog(p)).pack(pady=4)
            ctk.CTkButton(btns, text="ลบ", width=80, fg_color="#F87171", hover_color="#ef4444",
                        command=lambda p=pid: self.delete_product(p)).pack(pady=4)


    def _category_options(self):
        with db() as conn:
            return conn.execute("SELECT id,name FROM categories ORDER BY name").fetchall()

    def open_add_dialog(self):
        dialog = ProductDialog(self, mode="add")
        dialog.lift()           # ดึงขึ้นมาด้านบนสุด
        dialog.focus_force()    # โฟกัสหน้าต่างนี้
        dialog.grab_set()       # บังคับให้ต้องจัดการ dialog ก่อนถึงกลับไป main
        dialog.wait_window()
        self.refresh()

    def open_edit_dialog(self, product_id):
        dialog = ProductDialog(self, mode="edit", product_id=product_id)
        dialog.lift()
        dialog.focus_force()
        dialog.grab_set()
        dialog.wait_window()
        self.refresh()


    def delete_product(self, product_id):
        if not messagebox.askyesno("ยืนยัน", "ลบสินค้านี้และรูปทั้งหมด?"):
            return
        with db() as conn:
            conn.execute("DELETE FROM product_images WHERE product_id=?", (product_id,))
            conn.execute("DELETE FROM products WHERE id=?", (product_id,))
            conn.commit()
        self.refresh()
    
    def refresh_list(self):
        # ดึงค่าจากช่องค้นหาและ filter
        search_text = self.search_var.get().strip().lower()
        selected_cat = self.category_var.get()

        # เคลียร์รายการเดิม
        for widget in self.list.winfo_children():
            widget.destroy()

        with sqlite3.connect(DB_PATH) as conn:
            query = """
                SELECT p.id, p.name, IFNULL(c.name,'-') as cat, p.price, p.stock, p.active,
                       (SELECT image_path FROM product_images WHERE product_id=p.id LIMIT 1) as img
                FROM products p LEFT JOIN categories c ON c.id=p.category_id
            """
            params = []
            filters = []

            if selected_cat != "All":
                filters.append("c.name=?")
                params.append(selected_cat)
            if search_text:
                filters.append("LOWER(p.name) LIKE ?")
                params.append(f"%{search_text}%")

            if filters:
                query += " WHERE " + " AND ".join(filters)
            query += " ORDER BY p.id DESC"

            cur = conn.execute(query, params)
            rows = cur.fetchall()

        for pid, name, cat, price, stock, active, img in rows:
            card = ctk.CTkFrame(self.list, fg_color="#1A1E27", corner_radius=10)
            card.pack(fill="x", padx=8, pady=6)

            # โหลดภาพสินค้า
            if img and os.path.exists(img):
                pil_img = Image.open(img)
                pil_img.thumbnail((100, 100))
                photo = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(100, 100))
            else:
                photo = None

            img_label = ctk.CTkLabel(card, image=photo, text="")
            img_label.image = photo
            img_label.pack(side="left", padx=10, pady=10)

            # ข้อมูลสินค้า
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side="left", fill="both", expand=True)
            ctk.CTkLabel(info, text=name, font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")
            ctk.CTkLabel(info, text=f"หมวดหมู่: {cat}", text_color="#a1a1a1").pack(anchor="w")
            ctk.CTkLabel(info, text=f"ราคา: ฿{money(price):,.2f}  |  สต็อก: {stock}", text_color="#cbd5e1").pack(anchor="w")
            ctk.CTkLabel(info, text=f"สถานะ: {'Active' if active else 'Hidden'}",
                        text_color="#8BE27B" if active else "#eab308").pack(anchor="w")

            # ปุ่มจัดการ
            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.pack(side="right", padx=10)
            ctk.CTkButton(btns, text="แก้ไข", width=80, command=lambda p=pid: self.open_edit_dialog(p)).pack(pady=4)
            ctk.CTkButton(btns, text="ลบ", width=80, fg_color="#F87171", hover_color="#ef4444",
                        command=lambda p=pid: self.delete_product(p)).pack(pady=4)


class ProductDialog(ctk.CTkToplevel):
    def __init__(self, parent: ProductsView, mode="add", product_id=None):
        super().__init__(parent)
        self.title("Product")
        self.geometry("700x540")
        self.mode = mode
        self.pid = product_id
        self.img_paths = []

        frm = ctk.CTkFrame(self)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        self.name_e = ctk.CTkEntry(frm, placeholder_text="Product name")
        self.price_e = ctk.CTkEntry(frm, placeholder_text="Price")
        self.stock_e = ctk.CTkEntry(frm, placeholder_text="Stock")
        self.active_sw = ctk.CTkSwitch(frm, text="Active", onvalue=1, offvalue=0)
        self.cat_opt = ctk.CTkComboBox(frm, values=[f"{cid}:{cname}" for cid,cname in parent._category_options()])

        # layout
        self.name_e.pack(fill="x", pady=6)
        self.cat_opt.pack(fill="x", pady=6)
        self.price_e.pack(fill="x", pady=6)
        self.stock_e.pack(fill="x", pady=6)
        self.active_sw.pack(pady=6)

        # images area
        img_bar = ctk.CTkFrame(frm, fg_color="transparent")
        img_bar.pack(fill="x", pady=(8,4))
        ctk.CTkButton(img_bar, text="Add Images", command=self.pick_images).pack(side="left")
        self.img_preview = ctk.CTkFrame(frm, fg_color="#1e1e1e", corner_radius=8)
        self.img_preview.pack(fill="both", expand=False, pady=6)
        self.img_lbl = ctk.CTkLabel(self.img_preview, text="(No images)")
        self.img_lbl.pack(pady=4)


        # buttons
        btns = ctk.CTkFrame(frm, fg_color="transparent")
        btns.pack(fill="x", pady=(10,0))
        ctk.CTkButton(btns, text="Save", fg_color=THEME_COLOR_PRIMARY, command=self.save).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)

        if self.mode == "edit" and self.pid:
            self._load()

    def _load(self):
        with db() as conn:
            p = conn.execute("SELECT name, category_id, description, price, stock, active FROM products WHERE id=?",(self.pid,)).fetchone()
            imgs = conn.execute("SELECT image_path FROM product_images WHERE product_id=?",(self.pid,)).fetchall()
        self.name_e.insert(0, p[0])
        self.cat_opt.set(f"{p[1]}:" )  # will adjust below
        # choose correct label
        for v in self.cat_opt.cget("values"):
            if v.startswith(f"{p[1]}:"):
                self.cat_opt.set(v); break
        self.price_e.insert(0, str(p[3]))
        self.stock_e.insert(0, str(p[4]))
        self.active_sw.select() if p[5] else self.active_sw.deselect()
        self.img_paths = [i[0] for i in imgs]
        self._refresh_preview()

    def pick_images(self):
        paths = filedialog.askopenfilenames(
            title="เลือกภาพสินค้า (สูงสุด 5 รูป)",
            filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.webp;*.bmp")]
        )
        if paths:
            all_paths = list(self.img_paths) + list(paths)
            # จำกัดไม่เกิน 5 รูป
            if len(all_paths) > 5:
                messagebox.showwarning("Limit", "เลือกรูปได้ไม่เกิน 5 รูป")
                all_paths = all_paths[:5]
            self.img_paths = all_paths
            self._refresh_preview()

    def _refresh_preview(self):
        # เคลียร์ widget เดิมในกรอบแสดงภาพ
        for w in self.img_preview.winfo_children():
            w.destroy()

        # ถ้าไม่มีรูปเลย
        if not self.img_paths:
            lbl = ctk.CTkLabel(self.img_preview, text="(No images)")
            lbl.pack(pady=4)
            return

        # แสดงชื่อไฟล์ + ปุ่มลบทีละรูป
        for i, path in enumerate(self.img_paths):
            row = ctk.CTkFrame(self.img_preview, fg_color="transparent")
            row.pack(fill="x", padx=8, pady=2)

            # ชื่อไฟล์
            name_label = ctk.CTkLabel(row, text=f"{i+1}. {os.path.basename(path)}", anchor="w")
            name_label.pack(side="left", padx=(5, 10))

            # ปุ่มลบ
            del_btn = ctk.CTkButton(
                row, text="ลบ", width=50, fg_color="#F87171", hover_color="#ef4444",
                command=lambda idx=i: self.remove_image(idx)
            )
            del_btn.pack(side="right", padx=5)

    def remove_image(self, index):
        if 0 <= index < len(self.img_paths):
            del self.img_paths[index]
            self._refresh_preview()


    def save(self):
        name = self.name_e.get().strip()
        try:
            cat_id = int(self.cat_opt.get().split(":")[0])
        except:
            messagebox.showwarning("Warn","กรุณาเลือกหมวดหมู่"); return
        try:
            price = float(self.price_e.get().strip()); stock = int(self.stock_e.get().strip())
        except:
            messagebox.showwarning("Warn","ราคา/สต็อกต้องเป็นตัวเลข"); return
        active = 1 if self.active_sw.get() else 0

        with db() as conn:
            if self.mode == "add":
                # ✅ เก็บ cursor กลับมาเพื่อเอา lastrowid
                cur = conn.execute(
                    "INSERT INTO products(name,category_id,price,stock,active) VALUES(?,?,?,?,?)",
                    (name, cat_id, price, stock, active)
                )
                pid = cur.lastrowid

                for p in self.img_paths:
                    conn.execute("INSERT INTO product_images(product_id,image_path) VALUES(?,?)", (pid, p))

            else:
                conn.execute(
                    "UPDATE products SET name=?,category_id=?,price=?,stock=?,active=? WHERE id=?",
                    (name, cat_id, price, stock, active, self.pid)
                )
                conn.execute("DELETE FROM product_images WHERE product_id=?", (self.pid,))
                for p in self.img_paths:
                    conn.execute("INSERT INTO product_images(product_id,image_path) VALUES(?,?)", (self.pid, p))

            conn.commit()
        self.destroy()


# ---------- View: Orders ----------
class OrdersView(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="#12151c")
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", pady=(10,6))
        ctk.CTkLabel(head, text="Orders", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left", padx=8)

        self.list = ctk.CTkScrollableFrame(self, fg_color="#0f1115", corner_radius=12)
        self.list.pack(fill="both", expand=True, padx=12, pady=8)

    def refresh(self):
        for w in self.list.winfo_children():
            w.destroy()
        with db() as conn:
            orders = conn.execute("""
                SELECT id, order_code, created_at, status, total, payment_method
                FROM orders ORDER BY id DESC
            """).fetchall()

        for oid, code, created, status, total, pay in orders:
            row = ctk.CTkFrame(self.list, fg_color="#151923")
            row.pack(fill="x", padx=8, pady=6)

            ctk.CTkLabel(row, text=f"{code} • {created}", anchor="w").pack(side="left", padx=8, pady=10)

            # ✅ แปลงสถานะเป็นไทยพร้อมสี
            status_map = {
                "pending_payment": ("รอการชำระเงิน", "#facc15"),
                "waiting_verify": ("รอการตรวจสอบ", "#fbbf24"),
                "paid": ("ชำระเงินแล้ว", "#4ade80"),
                "shipped": ("จัดส่งแล้ว", "#60a5fa"),
                "cancelled": ("ยกเลิกแล้ว", "#ef4444")
            }
            status_th, color = status_map.get(status, (status, "#cbd5e1"))
            ctk.CTkLabel(row, text=f"สถานะ: {status_th}", text_color=color).pack(side="left", padx=8)

            ctk.CTkLabel(row, text=f"ยอดรวม ฿{money(total):,.2f}").pack(side="left", padx=8)

            if status in ("waiting_verify", "pending_payment"):
                ctk.CTkButton(row, text="ตรวจสอบ/ยืนยันชำระ", command=lambda o=oid: self.open_verify(o)).pack(side="right", padx=4)
            if status == "paid":
                ctk.CTkButton(row, text="Mark Shipped", command=lambda o=oid: self.mark_shipped(o)).pack(side="right", padx=4)
            ctk.CTkButton(row, text="สร้างใบเสร็จ", command=lambda o=oid: self.make_invoice(o)).pack(side="right", padx=4)


    def open_verify(self, order_id):
        dialog = VerifyDialog(self, order_id)
        dialog.lift()            # ดึงหน้าต่างให้อยู่บนสุด
        dialog.focus_force()     # บังคับให้โฟกัสมาที่ dialog
        dialog.grab_set()        # บังคับให้ต้องจัดการ dialog ก่อนถึงกลับไป main
        dialog.wait_window()
        self.refresh()


    def mark_shipped(self, order_id):
        with db() as conn:
            conn.execute("UPDATE orders SET status='shipped' WHERE id=?", (order_id,))
            conn.commit()
        messagebox.showinfo("OK","อัปเดตสถานะเป็นจัดส่งแล้ว")
        self.refresh()

    def make_invoice(self, order_id):
        try:
            pdf_path = generate_invoice_pdf(order_id)
            messagebox.showinfo("PDF", f"สร้างใบเสร็จแล้ว:\n{pdf_path}")
        except Exception as e:
            messagebox.showerror("Error", str(e))

class VerifyDialog(ctk.CTkToplevel):
    def __init__(self, parent: OrdersView, order_id):
        super().__init__(parent)
        self.title("ตรวจสอบการชำระเงิน")
        self.geometry("640x520")
        self.order_id = order_id

        frm = ctk.CTkFrame(self)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        # ข้อมูลคำสั่งซื้อ
        with db() as conn:
            o = conn.execute(
                "SELECT order_code, status, total FROM orders WHERE id=?",
                (order_id,)
            ).fetchone()
        self.lbl = ctk.CTkLabel(
            frm,
            text=f"ออเดอร์: {o[0]} | สถานะ: {o[1]} | ยอดรวม: ฿{money(o[2]):,.2f}"
        )
        self.lbl.pack(pady=10)

        # label แสดงชื่อไฟล์ + สถานะตรวจสอบ
        self.slip_label = ctk.CTkLabel(frm, text="สลิป: -")
        self.slip_label.pack(pady=4)

        # 🔹 พื้นที่แสดงรูปสลิป
        self.slip_preview = ctk.CTkLabel(frm, text="ยังไม่มีรูปสลิป", width=260, height=260)
        self.slip_preview.pack(pady=6)
        #ปุ่ม
        btnbar = ctk.CTkFrame(frm, fg_color="transparent")
        btnbar.pack(pady=20)

        ctk.CTkButton(
            btnbar,
            text="✔️ ยืนยันการชำระเงินแล้ว",
            fg_color=THEME_COLOR_PRIMARY,
            hover_color="#1d4ed8",
            command=self.mark_paid,
            width=200
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            btnbar,
            text="❌ ปิดหน้าต่าง",
            fg_color="#4b5563",
            hover_color="#374151",
            command=self.destroy,
            width=200
        ).pack(side="left", padx=6)

        self._load()

        # โหลดข้อมูลสลิปปัจจุบัน
        self.slip_image_obj = None   # ไว้เก็บ CTkImage กันโดนเก็บทิ้ง
        self._load()


    def _load(self):
        with db() as conn:
            pay = conn.execute(
                "SELECT slip_path, verified FROM payments WHERE order_id=?",
                (self.order_id,)
            ).fetchone()

        if pay:
            slip, ver = pay
            name = os.path.basename(slip) if slip else "-"
            self.slip_label.configure(
                text=f"สลิป: {name} | ตรวจสอบแล้ว: {bool(ver)}"
            )
           
            # 🔹 แสดงภาพสลิป (มี path เต็มแน่นอน)
            if slip:
                # ถ้า path เป็นชื่อไฟล์เฉย ๆ ให้ต่อ path โฟลเดอร์ที่เก็บสลิป
                if not os.path.isabs(slip):
                    slip_full = os.path.join(os.getcwd(), "slips", slip)
                else:
                    slip_full = slip

                if os.path.exists(slip_full):
                    ext = os.path.splitext(slip_full)[1].lower()
                    if ext in (".png", ".jpg", ".jpeg"):
                        from PIL import Image
                        img = Image.open(slip_full)
                        img.thumbnail((280, 280))
                        self.slip_image_obj = ctk.CTkImage(
                            light_image=img, dark_image=img, size=(280, 280)
                        )
                        self.slip_preview.configure(image=self.slip_image_obj, text="")
                    elif ext == ".pdf":
                        self.slip_preview.configure(
                            image=None,
                            text="📄 ไฟล์สลิปเป็น PDF (เปิดดูจากโฟลเดอร์โดยตรง)",
                        )
                    else:
                        self.slip_preview.configure(image=None, text="⚠️ ไม่รองรับไฟล์สลิปนี้")
                else:
                    self.slip_preview.configure(image=None, text="❌ ไม่พบไฟล์สลิปในโฟลเดอร์")
            else:
                self.slip_preview.configure(image=None, text="ยังไม่มีสลิปแนบ")

        else:
            self.slip_label.configure(text="สลิป: (ยังไม่มี)")
            self.slip_preview.configure(image=None, text="ยังไม่มีรูปสลิป")


    def mark_paid(self):
        # เมื่อยืนยันชำระ: อัปเดตสถานะออเดอร์เป็น paid และตัดสต็อก
        with db() as conn:
            items = conn.execute(
                "SELECT product_id, quantity FROM order_items WHERE order_id=?",
                (self.order_id,)
            ).fetchall()
            for pid, qty in items:
                conn.execute(
                    "UPDATE products SET stock = MAX(stock-?, 0) WHERE id=?",
                    (qty, pid)
                )
            conn.execute(
                "UPDATE orders SET status='paid' WHERE id=?",
                (self.order_id,)
            )
            conn.execute(
                "UPDATE payments SET verified=1, verified_at=? WHERE order_id=?",
                (fmtdate(), self.order_id)
            )
            conn.commit()
        messagebox.showinfo("สำเร็จ", "ยืนยันชำระแล้ว และตัดสต็อกเรียบร้อย")
        self.destroy()


# ---------- Sample util to create a fake order (for testing) ----------
def _dev_make_fake_order():
    """สร้างออเดอร์ตัวอย่าง (ใช้ทดสอบหน้าจัดการออเดอร์/รายได้)"""
    with db() as conn:
        # ensure one category & product
        conn.execute("INSERT OR IGNORE INTO categories(name) VALUES('HG')")
        cat_id = conn.execute("SELECT id FROM categories WHERE name='HG'").fetchone()[0]
        conn.execute("INSERT INTO products(name, category_id, description, price, stock, active) VALUES(?,?,?,?,?,?)",
                     ("Gundam A", cat_id, "Test", 500.00, 50, 1))
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        # order
        created = fmtdate()
        code = f"ORD{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
        subtotal = 2*500.00
        vat = money(subtotal*0.07)
        total = money(subtotal + vat)
        cur = conn.execute("""INSERT INTO orders(order_code,created_at,status,shipping_name,shipping_phone,shipping_address,
                            shipping_method,payment_method,vat_rate,subtotal,vat_amount,total)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (code, created, 'waiting_verify', 'Tester', '0999999999',
                            'Somewhere', 'copter express', 'qrcode', 0.07, subtotal, vat, total))
        oid = cur.lastrowid
        conn.execute("INSERT INTO order_items(order_id,product_id,quantity,unit_price,line_total) VALUES(?,?,?,?,?)",
                     (oid, pid, 2, 500.00, 1000.00))
        conn.commit()

# ---------- View: Income ----------
class IncomeView(ctk.CTkFrame):
    def __init__(self, parent):

        super().__init__(parent, fg_color="#12151c")
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", pady=(10,4))
        ctk.CTkLabel(head, text="รายได้ (Revenue)", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left", padx=8)

        filt = ctk.CTkFrame(self, fg_color="transparent"); filt.pack(fill="x", padx=12)
        self.date_from = ctk.CTkEntry(filt, placeholder_text="จากวันที่ (YYYY-MM-DD)")
        self.date_to   = ctk.CTkEntry(filt, placeholder_text="ถึงวันที่ (YYYY-MM-DD)")
        self.date_from.pack(side="left", padx=6)
        self.date_to.pack(side="left", padx=6)
        # 🔹 ให้สีทั้งสองปุ่มเหมือนกัน
        ctk.CTkButton(
            filt,
            text="กรองข้อมูล",
            fg_color=THEME_COLOR_PRIMARY,
            hover_color="#1d4ed8",
            command=self.refresh
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            filt,
            text="ดูสินค้าขายดี",
            fg_color=THEME_COLOR_PRIMARY,
            hover_color="#1d4ed8",
            command=self.show_best_sellers
        ).pack(side="left", padx=6)



        self.sum_lbl = ctk.CTkLabel(self, text="")
        self.sum_lbl.pack(pady=(4,0))

        self.list = ctk.CTkScrollableFrame(self, fg_color="#0f1115", corner_radius=12)
        self.list.pack(fill="both", expand=True, padx=12, pady=10)

    def refresh(self):
        for w in self.list.winfo_children():
            w.destroy()

        no_date_filter = not self.date_from.get().strip() and not self.date_to.get().strip()

        try:
            if self.date_from.get():
                df = datetime.datetime.strptime(self.date_from.get().strip(), "%Y-%m-%d")
            else:
                df = None

            if self.date_to.get():
                dt = datetime.datetime.strptime(self.date_to.get().strip(), "%Y-%m-%d") + datetime.timedelta(days=1)
            else:
                dt = None
        except:
            messagebox.showwarning("Warn", "รูปแบบวันที่ไม่ถูกต้อง")
            return

        with db() as conn:
            if no_date_filter:
                rows = conn.execute("""
                    SELECT id, order_code, created_at, total
                    FROM orders
                    WHERE status IN ('paid','shipped')
                    ORDER BY datetime(created_at) DESC
                """).fetchall()
            else:
                if not df:
                    df = datetime.datetime.today() - datetime.timedelta(days=31)
                if not dt:
                    dt = datetime.datetime.today() + datetime.timedelta(days=1)
                if (dt - df).days > 31:
                    messagebox.showwarning("Warn","ช่วงวันต้องไม่เกิน 31 วัน")
                    return
                rows = conn.execute("""
                    SELECT id, order_code, created_at, total
                    FROM orders
                    WHERE status IN ('paid','shipped')
                    AND datetime(created_at) >= datetime(?)
                    AND datetime(created_at) < datetime(?)
                    ORDER BY datetime(created_at) DESC
                """, (df.strftime("%Y-%m-%d 00:00:00"), dt.strftime("%Y-%m-%d 00:00:00"))).fetchall()

        # ✅ แสดงผลลัพธ์ทั้งหมด
        total_all = sum(r[3] for r in rows)
        self.sum_lbl.configure(text=f"ยอดรวมช่วงที่เลือก: ฿{money(total_all):,.2f}")

        for oid, code, created, total in rows:
            row = ctk.CTkFrame(self.list, fg_color="#151923")
            row.pack(fill="x", padx=8, pady=6)
            ctk.CTkLabel(row, text=f"{code} • {created}", anchor="w").pack(side="left", padx=8, pady=10)
            ctk.CTkLabel(row, text=f"ยอดรวม ฿{money(total):,.2f}", text_color="#a1a1a1").pack(side="right", padx=8, pady=10)
            ctk.CTkButton(
                row, text="ดูรายละเอียด",
                fg_color=THEME_COLOR_PRIMARY,
                command=lambda o=oid: self.open_order_detail(o)
            ).pack(side="right", padx=8)

    def show_best_sellers(self):
        """แสดง 5 อันดับสินค้าขายดี"""
        top = ctk.CTkToplevel(self)
        top.title("5 อันดับสินค้าขายดี")
        top.geometry("720x480")
        top.grab_set()

        ctk.CTkLabel(
            top,
            text="5 อันดับสินค้าขายดี",
            font=ctk.CTkFont(size=20, weight="bold")
        ).pack(pady=10)

        frame = ctk.CTkScrollableFrame(top, fg_color="#0f1115")
        frame.pack(fill="both", expand=True, padx=10, pady=6)

        with db() as conn:
            rows = conn.execute("""
                SELECT p.name, SUM(oi.quantity) AS total_sold
                FROM order_items oi
                JOIN products p ON p.id = oi.product_id
                JOIN orders o ON o.id = oi.order_id
                WHERE o.status IN ('paid', 'shipped')
                GROUP BY p.id
                ORDER BY total_sold DESC
                LIMIT 5
            """).fetchall()

        if not rows:
            ctk.CTkLabel(frame, text="ยังไม่มีข้อมูลการขาย", font=ctk.CTkFont(size=14)).pack(pady=20)
            return

        for i, (name, qty) in enumerate(rows, start=1):
            row = ctk.CTkFrame(frame, fg_color="#1A1E27", corner_radius=10)
            row.pack(fill="x", padx=10, pady=6)

            ctk.CTkLabel(
                row,
                text=f"#{i} {name}",
                font=ctk.CTkFont(size=16, weight="bold")
            ).pack(side="left", padx=10, pady=8)

            ctk.CTkLabel(
                row,
                text=f"ขายได้ {qty} ชิ้น",
                text_color="#FACC15",
                font=ctk.CTkFont(size=14)
            ).pack(side="right", padx=10)


    def open_order_detail(self, order_id):
        detail = ctk.CTkToplevel(self)
        detail.title("รายละเอียดคำสั่งซื้อ")
        detail.geometry("900x900")
        detail.resizable(True, True)  # ✅ อนุญาตให้ขยายหน้าต่างได้
        detail.lift()              # ดึงให้อยู่บนสุด
        detail.focus_force()       # โฟกัสหน้าต่าง popup
        detail.grab_set()          # ล็อกโฟกัสให้ popup ก่อนจะกลับไปหน้าหลัก


        frame = ctk.CTkFrame(detail)
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        with db() as conn:
            order = conn.execute("""
                SELECT order_code, created_at, shipping_name, shipping_phone, shipping_address, 
                    shipping_method, payment_method, total
                FROM orders WHERE id=?
            """, (order_id,)).fetchone()

            items = conn.execute("""
                SELECT p.name, oi.quantity, oi.unit_price, oi.line_total
                FROM order_items oi JOIN products p ON p.id=oi.product_id
                WHERE oi.order_id=?
            """, (order_id,)).fetchall()

            slip = conn.execute("SELECT slip_path FROM payments WHERE order_id=?", (order_id,)).fetchone()

        ctk.CTkLabel(frame, text=f"รหัสคำสั่งซื้อ: {order[0]}", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(frame, text=f"วันที่สั่งซื้อ: {order[1]}").pack(anchor="w")
        ctk.CTkLabel(frame, text=f"ชื่อผู้รับ: {order[2]}  |  เบอร์: {order[3]}").pack(anchor="w")
        ctk.CTkLabel(frame, text=f"ที่อยู่จัดส่ง: {order[4]}").pack(anchor="w", pady=(0,6))
        ctk.CTkLabel(frame, text=f"วิธีจัดส่ง: {order[5]}  |  วิธีชำระเงิน: {order[6]}").pack(anchor="w")
        ctk.CTkLabel(frame, text=f"ยอดรวมสุทธิ: ฿{money(order[7]):,.2f}", text_color="#a1a1a1").pack(anchor="w", pady=(0,8))

        list_frame = ctk.CTkScrollableFrame(frame, fg_color="#0f1115", corner_radius=8)
        list_frame.pack(fill="both", expand=True, pady=(8,8))
        for name, qty, price, total in items:
            ctk.CTkLabel(list_frame, text=f"- {name} x{qty}  @฿{money(price):,.2f}  = ฿{money(total):,.2f}",
                        anchor="w").pack(anchor="w", padx=8, pady=2)

        if slip and slip[0] and os.path.exists(slip[0]):
            try:
                img = Image.open(slip[0])
                img.thumbnail((280, 280))
                slip_img = ctk.CTkImage(img, img, size=(280, 280))
                ctk.CTkLabel(frame, text="สลิปโอนเงิน:", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=(6,0))
                ctk.CTkLabel(frame, image=slip_img, text="").pack(pady=8)
            except Exception as e:
                ctk.CTkLabel(frame, text=f"⚠️ ไม่สามารถเปิดรูปสลิปได้: {e}", text_color="#f87171").pack()
        else:
            ctk.CTkLabel(frame, text="(ไม่มีสลิปแนบ)").pack(pady=8)

        ctk.CTkButton(frame, text="ปิด", command=detail.destroy, fg_color="#4b5563").pack(pady=10)





# ---------- RUN ----------
if __name__ == "__main__":
    db()  # ensure schema
    # _dev_make_fake_order()  # <-- uncomment 1 ครั้งเพื่อสร้างออเดอร์ทดสอบ
    app = AdminApp(admin_username="admin")
    app.mainloop()
