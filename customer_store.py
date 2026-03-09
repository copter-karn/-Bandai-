import os
import sqlite3
import datetime
from decimal import Decimal, ROUND_HALF_UP
from PIL import Image
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import ImageOps
import threading
import io
import functools

# -------------------- CONFIG --------------------
DB_PATH = r"C:\Users\copte\Downloads\copter code\project\project2.db"

# พื้นหลังหน้าร้าน (ภาพโครง UI ตามที่เตรียมไว้)
BG_STORE = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\bg main.png"

# โลโก้ร้าน (มุมซ้ายบน)
LOGO_PATH = r"C:\Users\copte\Downloads\back gui\logo no back.png"

# ไอคอน filter
FILTER_ICON = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\fliter icon.png"

# about me
ABOUT_ICON = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\about me icon.png"
ABOUT_IMAGE = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\about me.png"

# ตะกร้า
BASKET_ICON = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\basket.png"

# โปรไฟล์
PROFILE_ICON = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\gundam icon.png"

# QR promptpay
QR_IMAGE = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\money.jpg"

banner_path = r"C:\Users\copte\Downloads\back gui\หน้าร้าน\สวยๆ.png"

APP_TITLE = "Muhaha Gunpla Store"
THEME_COLOR_PRIMARY = "#2E6CF6"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


# -------------------- DB UTILS --------------------
def db():
    """คืนค่า connection และ ensure schema หลักให้มี"""
    conn = sqlite3.connect(DB_PATH)

    # ensure tables ที่ใช้ในระบบหน้าร้าน (กันไว้เผื่อ run แยกจาก admin_panel)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        email TEXT,
        password_hash TEXT,
        address TEXT,
        phone TEXT,
        postcode TEXT,
        image_path TEXT
    );
    """)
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
        user_id INTEGER,
        created_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'waiting_verify',
        shipping_name TEXT,
        shipping_phone TEXT,
        shipping_address TEXT,
        shipping_method TEXT,
        payment_method TEXT,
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


def money(v):
    return float(Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def status_th(status_en: str) -> str:
    """แปลงสถานะภาษาอังกฤษใน DB ให้เป็นคำไทยสำหรับหน้าลูกค้า"""
    mapping = {
        "waiting_verify": "รอการตรวจสอบ",
        "pending_payment": "รอการชำระเงิน",
        "paid": "รอการจัดส่ง",
        "shipped": "จัดส่งเรียบร้อย",
        "cancelled": "ยกเลิกคำสั่งซื้อ",
    }
    return mapping.get(status_en, status_en)


# -------------------- MAIN CUSTOMER APP --------------------
class CustomerApp(ctk.CTk):
    def __init__(self, username: str):
        super().__init__()
        self.title(APP_TITLE)

        # เต็มหน้าจอ
        self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")
        try:
            self.after(100, lambda: self.state("zoomed"))
        except Exception:
            pass
        self.minsize(1200, 720)

        self.username = username
        self.user = self._load_user(username)
        if not self.user:
            messagebox.showerror("Error", f"ไม่พบบัญชีผู้ใช้ {username}")
            self.destroy()
            return

        self.user_id = self.user["id"]

        # data
        self.categories = []
        self.all_products = []
        self.filtered_products = []
        self.selected_cat_ids = set()
        self.cart = {}

        # background
        self._bg_img = None
        self.bg_label = ctk.CTkLabel(self, text="")
        self.bg_label.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.bind("<Configure>", self._resize_bg)

        # build UI
        self._build_header()
        self._build_product_area()

        # prepare variables ก่อนใช้ใน _apply_filters()
        self.search_delay_job = None
        self.image_cache = {}

        # load data
        self._load_categories()
        self._load_products()
        self._apply_filters()

        self.after(300, self._render_products)

    # ---------- load user ----------
    def _load_user(self, username):
        with db() as conn:
            row = conn.execute(
                "SELECT id, username, email, address, phone, postcode, image_path "
                "FROM users WHERE username=?",
                (username,),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "username": row[1],
            "email": row[2] or "",
            "address": row[3] or "",
            "phone": row[4] or "",
            "postcode": row[5] or "",
            "image_path": row[6] or "",
        }

    # ---------- UI header ----------
    def _build_header(self):
        self.header = ctk.CTkFrame(self, fg_color="transparent", height=70)
        self.header.pack(fill="x", side="top", pady=(2, 0))

        # โลโก้
        if os.path.exists(LOGO_PATH):
            logo_raw = Image.open(LOGO_PATH)
            self.logo_img = ctk.CTkImage(logo_raw, logo_raw, size=(56, 56))
        else:
            self.logo_img = None

        logo_lbl = ctk.CTkLabel(self.header, image=self.logo_img, text="")
        logo_lbl.pack(side="left", padx=(10, 8), pady=4)

        # search
        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(
            self.header,
            placeholder_text="Search Gunpla...",
            textvariable=self.search_var,
            height=40,
            width=420,
        )
        self.search_entry.pack(side="left", padx=(8, 4), pady=10)
        self.search_var.trace_add("write", lambda *a: self._on_search_change())

        # suggestion frame
        self.search_suggest = ctk.CTkFrame(
            self, fg_color="#111318", width=420, height=0, corner_radius=8
        )
        # วางใต้ search box (ตำแหน่งประมาณๆ)
        self.search_suggest.place(x=120, y=70)
        self.search_suggest.lift()   # ดึงขึ้นมาให้อยู่หน้าพื้นหลัง

        # filter icon
        if os.path.exists(FILTER_ICON):
            f_raw = Image.open(FILTER_ICON)
            self.filter_img = ctk.CTkImage(f_raw, f_raw, size=(40, 40))
        else:
            self.filter_img = None

        self.filter_btn = ctk.CTkButton(
            self.header,
            text="",
            image=self.filter_img,
            width=40,
            fg_color="transparent",
            hover_color="#1f2933",
            command=self._open_filter_dialog,
        )
        self.filter_btn.pack(side="left", padx=(4, 18))

        # about me icon
        if os.path.exists(ABOUT_ICON):
            a_raw = Image.open(ABOUT_ICON)
            self.about_img = ctk.CTkImage(a_raw, a_raw, size=(40, 40))
        else:
            self.about_img = None

        about_btn = ctk.CTkButton(
            self.header,
            text="",
            image=self.about_img,
            width=40,
            fg_color="transparent",
            hover_color="#1f2933",
            command=self._open_about_me,
        )
        about_btn.pack(side="right", padx=(0, 10), pady=6)

        # profile icon
        if os.path.exists(PROFILE_ICON):
            p_raw = Image.open(PROFILE_ICON)
            self.profile_img = ctk.CTkImage(p_raw, p_raw, size=(42, 42))
        else:
            self.profile_img = None

        profile_btn = ctk.CTkButton(
            self.header,
            text="",
            image=self.profile_img,
            width=40,
            fg_color="transparent",
            hover_color="#1f2933",
            command=self._open_profile_menu,
        )
        profile_btn.pack(side="right", padx=(4, 18), pady=6)

        # username text
        self.user_label = ctk.CTkLabel(
            self.header,
            text=f"{self.username}",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self.user_label.pack(side="right", padx=(0, 6))

        # basket icon
        if os.path.exists(BASKET_ICON):
            b_raw = Image.open(BASKET_ICON)
            self.basket_img = ctk.CTkImage(b_raw, b_raw, size=(40, 40))
        else:
            self.basket_img = None

        basket_btn = ctk.CTkButton(
            self.header,
            text="",
            image=self.basket_img,
            width=40,
            fg_color="transparent",
            hover_color="#1f2933",
            command=self._open_cart_window,
        )
        basket_btn.pack(side="right", padx=(4, 10), pady=6)

    def _build_product_area(self):
        """พื้นที่แสดงสินค้าและแบนเนอร์ให้เลื่อนไปพร้อมกัน"""
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, pady=(0, 0))

        # ✅ Canvas หลัก
        self.products_canvas = ctk.CTkCanvas(
            container, bg="#0f0f0f", highlightthickness=0, borderwidth=0
        )
        self.products_canvas.pack(side="left", fill="both", expand=True)

        scrollbar = ctk.CTkScrollbar(container, command=self.products_canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.products_canvas.configure(yscrollcommand=scrollbar.set)

        # ✅ Frame ภายใน Canvas สำหรับสินค้า
        self.products_inner = ctk.CTkFrame(self.products_canvas, fg_color="transparent")

        # ✅ โหลดแบนเนอร์
        banner_h = 0
        if os.path.exists(banner_path):
            banner_raw = Image.open(banner_path)
            screen_w = self.winfo_screenwidth()
            banner_h = int(screen_w * banner_raw.height / banner_raw.width)
            if banner_h > 400:
                banner_h = 400
            banner_img = ctk.CTkImage(banner_raw, banner_raw, size=(screen_w, banner_h))

            banner_frame = ctk.CTkFrame(self.products_canvas, fg_color="transparent", height=banner_h)
            banner_label = ctk.CTkLabel(banner_frame, image=banner_img, text="")
            banner_label.image = banner_img
            banner_label.pack(fill="both", expand=True)

            # ✅ ใส่แบนเนอร์ไว้ใน Canvas
            self.products_canvas.create_window((0, 0), window=banner_frame, anchor="nw")

            # ✅ ใส่สินค้าไว้ต่อจากแบนเนอร์
            self.products_window = self.products_canvas.create_window(
                (0, banner_h + 10), window=self.products_inner, anchor="nw"
            )
        else:
            # ไม่มีแบนเนอร์ก็เริ่มจากบนสุด
            self.products_window = self.products_canvas.create_window(
                (0, 0), window=self.products_inner, anchor="nw"
            )

        # ✅ อัปเดต scroll region ให้ canvas ขยับพอดี
        def update_scroll_region(event=None):
            bbox = self.products_canvas.bbox("all")
            if bbox:
                self.products_canvas.configure(scrollregion=bbox)

        self.products_inner.bind("<Configure>", update_scroll_region)

        # ✅ scroll mouse
        def _on_mousewheel(event):
            self._scrolling = True
            self.products_canvas.yview_scroll(-1 if event.delta>0 else 1, "units")
            self.after(200, lambda: setattr(self, "_scrolling", False))


        self.products_canvas.bind_all("<MouseWheel>", _on_mousewheel)






    # ---------- background ----------
    def _resize_bg(self, event=None):
        if getattr(self, "_scrolling", False):  # skip ตอน scroll
            return

        # ✅ ถ้ายังไม่มีภาพพื้นหลัง โหลดครั้งเดียว
        if not hasattr(self, "_bg_raw"):
            if not os.path.exists(BG_STORE):
                return
            self._bg_raw = Image.open(BG_STORE)

        # ✅ กำหนดขนาดจากหน้าจอจริง
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return

        resized = self._bg_raw.resize((w, h), Image.Resampling.LANCZOS)
        self._bg_img = ctk.CTkImage(resized, resized)
        self.bg_label.configure(image=self._bg_img)




    # ---------- load data ----------
    def _load_categories(self):
        with db() as conn:
            rows = conn.execute("SELECT id,name FROM categories ORDER BY name").fetchall()
        self.categories = [{"id": r[0], "name": r[1]} for r in rows]

    def _load_products(self):
        with db() as conn:
            rows = conn.execute(
                """
                SELECT p.id, p.name, p.description, p.price, p.stock,
                       IFNULL(c.name, '-') as cat
                FROM products p
                LEFT JOIN categories c ON c.id=p.category_id
                WHERE p.active=1
                ORDER BY p.id
                """
            ).fetchall()

            all_products = []
            for r in rows:
                pid = r[0]
                img_rows = conn.execute(
                    "SELECT image_path FROM product_images WHERE product_id=?",
                    (pid,),
                ).fetchall()
                imgs = [ir[0] for ir in img_rows]
                all_products.append(
                    {
                        "id": pid,
                        "name": r[1],
                        "description": r[2] or "",
                        "price": r[3],
                        "stock": r[4],
                        "category": r[5],
                        "images": imgs,
                    }
                )
        self.all_products = all_products
        self.after(500, self._preload_images)


    # ---------- search / filter ----------
    def _on_search_change(self, *args):
        # เพิ่ม delay 0.3 วิ ให้ไม่ render ทุก key
        if self.search_delay_job:
            self.after_cancel(self.search_delay_job)
        self.search_delay_job = self.after(300, self._apply_filters)

    def _on_select_suggest(self, name):
        self.search_var.set(name)
        self.search_suggest.configure(height=0)
        self._apply_filters()

    def _filter_ok(self, p):
        """ตรวจว่าผ่านการค้นหาหรือฟิลเตอร์ไหม"""
        text = self.search_var.get().strip().lower()
        match_text = (not text) or (text in p["name"].lower()) or (text in p["category"].lower())
        match_cat = (not self.selected_cat_ids) or any(
            c["id"] in self.selected_cat_ids for c in self.categories if c["name"] == p["category"]
        )
        return match_text and match_cat


    def _apply_filters(self):
        self.filtered_products = [p for p in self.all_products if self._filter_ok(p)]
        # ✅ ล้างหน้าจอเดิมก่อน render ใหม่
        for w in self.products_inner.winfo_children():
            w.destroy()
        self.products_canvas.yview_moveto(0)
        self.after_idle(self._render_products)



    @functools.lru_cache(maxsize=None)
    def _get_cached_image(self, path, size=(210, 230)):
        key = (path, size)
        if key in self.image_cache:
            return self.image_cache[key]

        try:
            with Image.open(path) as raw:
                raw = raw.convert("RGB")
                raw.thumbnail(size, Image.Resampling.LANCZOS)
                # ✅ แปลงเป็น bytes แล้ว cache เพื่อไม่โหลดไฟล์ใหม่
                buf = io.BytesIO()
                raw.save(buf, format="PNG")
                buf.seek(0)
                img = Image.open(buf)
                self.image_cache[key] = ctk.CTkImage(img, img, size=size)
        except Exception:
            blank = Image.new("RGB", size, (60, 60, 60))
            self.image_cache[key] = ctk.CTkImage(blank, blank, size=size)

        return self.image_cache[key]






    def _preload_images(self):
        def worker():
            for prod in self.all_products:
                for p in prod["images"][:1]:
                    if os.path.exists(p):
                        self._get_cached_image(p)
            print("✅ preload เสร็จทั้งหมด")

        # ✅ ใช้ thread แยก preload แต่ไม่แตะ UI
        threading.Thread(target=worker, daemon=True).start()







    # ---------- render products ----------
    def _render_products(self):
        """เริ่ม render สินค้าใหม่ (ไม่ block UI)"""
        for w in self.products_inner.winfo_children():
            w.destroy()

        self.loading_lbl = ctk.CTkLabel(
            self.products_inner,
            text="กำลังโหลดสินค้า...",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#9CA3AF"
        )
        if not self.filtered_products:
            ctk.CTkLabel(self.products_inner, text="ไม่พบสินค้า",
                        font=ctk.CTkFont(size=18)).pack(pady=30)
            return

        self._render_index = 0
        # ✅ โหลดเป็น chunk เพื่อไม่ให้ค้าง
        self.after(50, self._render_products_chunk)


    def _render_products_chunk(self):
        """โหลดสินค้าทีละชุดเพื่อให้ UI ไหลลื่น"""
        # ✅ ถ้ายังไม่พร้อม (Canvas ยังไม่รู้ขนาด) ให้รออีกนิด
        self.update_idletasks()
        container_width = self.products_canvas.winfo_width()
        if container_width <= 1:
            self.after(100, self._render_products_chunk)
            return

        step = 10  # โหลดทีละ 10 การ์ด (ปรับได้ 5–20 ตามสเปกเครื่อง)
        end = self._render_index + step
        chunk = self.filtered_products[self._render_index:end]

        card_width = 280
        cols = max(1, container_width // card_width)

        for idx, prod in enumerate(chunk, start=self._render_index):
            row = idx // cols
            col = idx % cols
            self._create_product_card(prod, row, col)

        # ปรับ column ให้เรียงสวย
        for i in range(cols):
            self.products_inner.grid_columnconfigure(i, weight=1, uniform="col")

        # อัปเดต scroll region และขนาด Canvas
        self.products_canvas.itemconfig(
            self.products_window, width=self.products_canvas.winfo_width()
        )

        self._render_index = end

        if self._render_index < len(self.filtered_products):
            # ✅ เร่งความเร็วขึ้นเล็กน้อย (20 ms ต่อรอบ)
            self.after(20, self._render_products_chunk)
        else:
            if hasattr(self, "loading_lbl") and self.loading_lbl.winfo_exists():
                self.loading_lbl.destroy()



    def _create_product_card(self, prod, row, col):
        card = ctk.CTkFrame(self.products_inner, fg_color="#111318", corner_radius=12)
        card.grid(row=row, column=col, padx=12, pady=18, sticky="nsew")

        # โหลดรูปภาพ
        img_paths = [p for p in prod["images"] if p and os.path.exists(p)]
        if img_paths:
            imgs = [self._get_cached_image(p) for p in img_paths]
        else:
            blank = Image.new("RGB", (400, 400), (50, 50, 50))
            imgs = [ctk.CTkImage(blank, blank, size=(210, 230))]

        img_label = ctk.CTkLabel(card, image=imgs[0], text="")
        img_label.image_list = imgs
        img_label.cur_index = 0
        img_label.pack(padx=12, pady=(12, 4))

        ctk.CTkLabel(card, text=prod["name"],
                    font=ctk.CTkFont(size=15, weight="bold"),
                    wraplength=230, justify="left").pack(padx=10, anchor="w")

        ctk.CTkLabel(card, text=f"หมวดหมู่: {prod['category']}",
                    text_color="#9CA3AF", font=ctk.CTkFont(size=12)).pack(padx=10, anchor="w")

        ctk.CTkLabel(card, text=f"ราคา: ฿{prod['price']:,.2f}",
                    font=ctk.CTkFont(size=13)).pack(padx=10, anchor="w")

        ctk.CTkLabel(card, text=f"คงเหลือ: {prod['stock']}",
                    text_color="#E5E7EB", font=ctk.CTkFont(size=12)).pack(padx=10, anchor="w", pady=(0, 4))

        # ปุ่มจำนวน
        q_frame = ctk.CTkFrame(card, fg_color="transparent")
        q_frame.pack(fill="x", padx=10, pady=(4, 10))
        qty = ctk.IntVar(value=1)
        ctk.CTkButton(q_frame, text="-", width=24,
                    command=lambda v=qty: v.set(max(1, v.get() - 1))).pack(side="left")
        ctk.CTkEntry(q_frame, textvariable=qty, width=46,
                    justify="center").pack(side="left", padx=4)
        ctk.CTkButton(q_frame, text="+", width=24,
                    command=lambda v=qty, m=prod["stock"]: v.set(min(m, v.get() + 1))).pack(side="left")

        # ปุ่มเพิ่มลงตะกร้า
        ctk.CTkButton(card, text="เพิ่มลงตะกร้า",
                    fg_color=THEME_COLOR_PRIMARY,
                    command=lambda p=prod, q=qty: self._add_to_cart(p, q.get())
                    ).pack(fill="x", padx=10, pady=(0, 12))








    def _change_img(self, label: ctk.CTkLabel, step: int):
        imgs = getattr(label, "image_list", None)
        if not imgs:
            return
        idx = (label.cur_index + step) % len(imgs)
        label.cur_index = idx
        label.configure(image=imgs[idx])

    # ---------- filter dialog ----------
    def _open_filter_dialog(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Filter by Categories")
        dlg.geometry("320x400")
        dlg.grab_set()

        ctk.CTkLabel(
            dlg,
            text="เลือกหมวดหมู่ (เลือกได้หลายอัน)\nคลิกซ้ำเพื่อยกเลิก",
            justify="center",
        ).pack(pady=10)

        frame = ctk.CTkScrollableFrame(dlg, fg_color="#0f172a")
        frame.pack(fill="both", expand=True, padx=10, pady=6)

        var_map = {}
        for c in self.categories:
            var = ctk.BooleanVar(value=(c["id"] in self.selected_cat_ids))
            chk = ctk.CTkCheckBox(
                frame,
                text=c["name"],
                variable=var,
                onvalue=True,
                offvalue=False,
            )
            chk.pack(anchor="w", padx=6, pady=2)
            var_map[c["id"]] = var

        def apply():
            self.selected_cat_ids = {cid for cid, v in var_map.items() if v.get()}
            self._apply_filters()
            dlg.destroy()

        def clear_all():
            for v in var_map.values():
                v.set(False)

        btn_bar = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_bar.pack(fill="x", padx=10, pady=(4, 10))
        ctk.CTkButton(btn_bar, text="ล้างทั้งหมด", command=clear_all).pack(
            side="left", padx=4
        )
        ctk.CTkButton(
            btn_bar, text="ตกลง", fg_color=THEME_COLOR_PRIMARY, command=apply
        ).pack(side="right", padx=4)

    # ---------- about me ----------
    def _open_about_me(self):
        if not os.path.exists(ABOUT_IMAGE):
            messagebox.showwarning("Warn", "ไม่พบไฟล์ about me.png")
            return

        top = ctk.CTkToplevel(self)
        top.title("About Me")
        top.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")

        try:
            top.state("zoomed")
        except Exception:
            pass

        # 🔹 ทำให้ About Me อยู่หน้าสุดเสมอ
        top.attributes("-topmost", True)
        top.focus_force()

        # โหลดภาพ about me
        img_raw = Image.open(ABOUT_IMAGE)
        img = ctk.CTkImage(
            img_raw, img_raw, size=(self.winfo_screenwidth(), self.winfo_screenheight())
        )
        lbl = ctk.CTkLabel(top, image=img, text="")
        lbl.image = img
        lbl.pack(fill="both", expand=True)

        # ปุ่มกลับหน้าหลัก
        def back_to_main():
            top.destroy()
            # 🔹 ดึงหน้าหลักกลับมาอยู่บนสุดอีกครั้ง
            self.after(100, lambda: (self.attributes("-topmost", True), self.focus_force(), self.attributes("-topmost", False)))

        back_btn = ctk.CTkButton(
            top,
            text="กลับหน้าหลัก",
            fg_color="#2E6CF6",
            hover_color="#1d4ed8",
            font=ctk.CTkFont(size=16, weight="bold"),
            width=160,
            height=40,
            command=back_to_main,
        )
        back_btn.place(relx=0.5, rely=0.9, anchor="center")



    # ---------- cart ----------
    def _add_to_cart(self, prod, qty):
        try:
            qty = int(qty)
        except Exception:
            qty = 1
        if qty <= 0:
            return
        if qty > prod["stock"]:
            qty = prod["stock"]

        pid = prod["id"]
        if pid in self.cart:
            new_qty = self.cart[pid]["qty"] + qty
            if new_qty > prod["stock"]:
                new_qty = prod["stock"]
            self.cart[pid]["qty"] = new_qty
        else:
            self.cart[pid] = {"product": prod, "qty": qty}

        messagebox.showinfo("Cart", f"เพิ่ม {prod['name']} x{qty} ลงตะกร้าแล้ว")

    def _open_cart_window(self):
        if not self.cart:
            messagebox.showinfo("Cart", "ยังไม่มีสินค้าในตะกร้า")
            return

        self.cart_win = ctk.CTkToplevel(self)
        self.cart_win.title("ตะกร้าสินค้า")
        self.cart_win.geometry("820x520")
        self.cart_win.grab_set()

        head = ctk.CTkLabel(
            self.cart_win,
            text="สินค้าในตะกร้า",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        head.pack(pady=8)

        self.cart_list = ctk.CTkScrollableFrame(
            self.cart_win, fg_color="#020617"
        )
        self.cart_list.pack(fill="both", expand=True, padx=10, pady=4)

        bottom = ctk.CTkFrame(self.cart_win, fg_color="transparent")
        bottom.pack(fill="x", padx=10, pady=10)

        self.cart_total_lbl = ctk.CTkLabel(
            bottom,
            text="รวมทั้งหมด: ฿0.00",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self.cart_total_lbl.pack(side="left")

        ctk.CTkButton(
            bottom,
            text="ยืนยันการสั่งซื้อ",
            fg_color=THEME_COLOR_PRIMARY,
            command=self._open_payment_window,
        ).pack(side="right", padx=4)

        ctk.CTkButton(
            bottom,
            text="ปิด",
            fg_color="#4b5563",
            command=self.cart_win.destroy,
        ).pack(side="right", padx=4)

        self._refresh_cart_view()

    def _refresh_cart_view(self):
        if not hasattr(self, "cart_list"):
            return
        for w in self.cart_list.winfo_children():
            w.destroy()

        total = 0.0
        for pid, item in list(self.cart.items()):
            prod = item["product"]
            qty = item["qty"]
            line_total = prod["price"] * qty
            total += line_total

            row = ctk.CTkFrame(
                self.cart_list, fg_color="#111827", corner_radius=8
            )
            row.pack(fill="x", padx=4, pady=4)

            ctk.CTkLabel(
                row,
                text=prod["name"],
                font=ctk.CTkFont(size=14, weight="bold"),
                wraplength=320,
                justify="left",
            ).pack(side="left", padx=10, pady=6)

            q_frame = ctk.CTkFrame(row, fg_color="transparent")
            q_frame.pack(side="left", padx=10)

            q_var = ctk.IntVar(value=qty)

            def dec(p=pid, v=q_var):
                cur = v.get()
                if cur > 1:
                    v.set(cur - 1)
                    self.cart[p]["qty"] = v.get()
                    self._refresh_cart_view()

            def inc(p=pid, v=q_var, max_stock=prod["stock"]):
                cur = v.get()
                if cur < max_stock:
                    v.set(cur + 1)
                    self.cart[p]["qty"] = v.get()
                    self._refresh_cart_view()

            ctk.CTkButton(q_frame, text="-", width=24, command=dec).pack(
                side="left", padx=2
            )
            ctk.CTkEntry(
                q_frame, textvariable=q_var, width=46, justify="center"
            ).pack(side="left", padx=2)
            ctk.CTkButton(q_frame, text="+", width=24, command=inc).pack(
                side="left", padx=2
            )

            ctk.CTkLabel(
                row,
                text=f"฿{money(prod['price']):,.2f} x{qty}\n= ฿{money(line_total):,.2f}",
                justify="left",
            ).pack(side="left", padx=10)

            ctk.CTkButton(
                row,
                text="ลบ",
                fg_color="#F97373",
                hover_color="#ef4444",
                width=60,
                command=lambda p=pid: self._remove_cart_item(p),
            ).pack(side="right", padx=10)

        self.cart_total_lbl.configure(text=f"รวมสินค้า: ฿{money(total):,.2f}")

    def _remove_cart_item(self, pid):
        if pid in self.cart:
            del self.cart[pid]
        if not self.cart:
            if hasattr(self, "cart_win"):
                self.cart_win.destroy()
            messagebox.showinfo("Cart", "ตะกร้าว่างแล้ว")
        else:
            self._refresh_cart_view()

    # ---------- payment / order ----------
    def _open_payment_window(self):
        if not self.cart:
            messagebox.showinfo("Cart", "ยังไม่มีสินค้าในตะกร้า")
            return

        if not self.user["address"] or not self.user["phone"]:
            messagebox.showwarning(
                "ข้อมูลไม่ครบ",
                "กรุณาไปแก้ไขโปรไฟล์แล้วกรอกที่อยู่และเบอร์โทรให้ครบก่อนสั่งซื้อ",
            )
            return

        subtotal = sum(
            item["product"]["price"] * item["qty"]
            for item in self.cart.values()
        )
        vat = money(subtotal * 0.07)
        total = money(subtotal + vat)

        self.pay_win = ctk.CTkToplevel(self)
        self.pay_win.title("ชำระเงิน (โอนผ่าน QR)")
        # ✅ ตั้งขนาดหน้าต่างแบบพอดีจอ (ประมาณ 70% ของขนาดจอ) และอยู่ตรงกลาง
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        win_w = int(screen_w * 0.65)
        win_h = int(screen_h * 0.75)
        x = (screen_w - win_w) // 2
        y = (screen_h - win_h) // 2
        self.pay_win.geometry(f"{win_w}x{win_h}+{x}+{y}")

        self.pay_win.grab_set()

        ctk.CTkLabel(
            self.pay_win,
            text="ชำระเงินด้วย QR",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=8)

        self.subtotal = subtotal
        self.vat_amount = vat
        self.pay_total_amount = total

        self.info_lbl = ctk.CTkLabel(
            self.pay_win,
            text=self._payment_summary_text(),
            justify="left",
        )
        self.info_lbl.pack(pady=(4, 10))

        if os.path.exists(QR_IMAGE):
            q_raw = Image.open(QR_IMAGE)
            self.qr_img = ctk.CTkImage(q_raw, q_raw, size=(260, 260))
            ctk.CTkLabel(self.pay_win, image=self.qr_img, text="").pack(pady=6)
        else:
            ctk.CTkLabel(
                self.pay_win,
                text="(ไม่พบไฟล์รูป QR)",
                text_color="#FCA5A5",
            ).pack()

        # shipping method
        ship_frame = ctk.CTkFrame(self.pay_win, fg_color="transparent")
        ship_frame.pack(pady=(6, 2))
        ctk.CTkLabel(ship_frame, text="วิธีจัดส่ง:").pack(side="left", padx=4)
        self.ship_method_var = ctk.StringVar(value="copter express")
        ctk.CTkOptionMenu(
            ship_frame,
            variable=self.ship_method_var,
            values=["copter express", "Flash Express", "J&T Express"],
        ).pack(side="left", padx=4)

        # upload slip
        self.slip_path = None
        up_frame = ctk.CTkFrame(self.pay_win, fg_color="transparent")
        up_frame.pack(pady=(10, 4))
        ctk.CTkButton(
            up_frame,
            text="อัปโหลดรูปสลิปโอนเงิน",
            command=self._choose_slip,
        ).pack(side="left", padx=4)
        self.slip_lbl = ctk.CTkLabel(self.pay_win, text="ยังไม่ได้อัปโหลดสลิป")
        self.slip_lbl.pack()
        # ช่องแสดงตัวอย่างสลิป
        self.slip_preview_label = ctk.CTkLabel(self.pay_win, text="")
        self.slip_preview_label.pack(pady=(6, 8))


        # buttons
        btn_bar = ctk.CTkFrame(self.pay_win, fg_color="transparent")
        btn_bar.pack(fill="x", padx=10, pady=14)
        ctk.CTkButton(
            btn_bar,
            text="ยืนยันการชำระ",
            fg_color=THEME_COLOR_PRIMARY,
            command=self._confirm_payment,
        ).pack(side="right", padx=4)
        ctk.CTkButton(
            btn_bar,
            text="ยกเลิก",
            fg_color="#4b5563",
            command=self.pay_win.destroy,
        ).pack(side="right", padx=4)

    def _payment_summary_text(self):
        return (
            f"ยอดรวมสินค้า: ฿{money(self.subtotal):,.2f}\n"
            f"VAT 7%: ฿{money(self.vat_amount):,.2f}\n"
            f"ยอดที่ต้องชำระทั้งหมด: ฿{money(self.pay_total_amount):,.2f}"
        )

    def _choose_slip(self):
        path = filedialog.askopenfilename(
            title="เลือกไฟล์สลิปโอนเงิน",
            filetypes=[
                ("Images", "*.png;*.jpg;*.jpeg;*.webp;*.bmp"),
                ("All", "*.*"),
            ],
        )
        if path:
            self.slip_path = path
            self.slip_lbl.configure(text=os.path.basename(path))

            # แสดงตัวอย่างภาพสลิป
            try:
                img = Image.open(path)
                img.thumbnail((260, 260))
                self.slip_preview_img = ctk.CTkImage(img, img, size=(260, 260))
                self.slip_preview_label.configure(image=self.slip_preview_img, text="")
            except Exception:
                self.slip_preview_label.configure(
                    image=None, text="ไม่สามารถแสดงตัวอย่างได้ (ไม่ใช่ไฟล์ภาพ)"
                )


    def _confirm_payment(self):
        try:
            if not self.slip_path:
                messagebox.showwarning("Warn", "กรุณาอัปโหลดสลิปก่อนยืนยันการชำระ")
                return

            subtotal = self.subtotal
            vat = self.vat_amount
            total = self.pay_total_amount

            now = datetime.datetime.now()
            order_code = f"ORD{now.strftime('%Y%m%d%H%M%S')}"

            with db() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO orders(order_code,user_id,created_at,status,
                                    shipping_name,shipping_phone,shipping_address,
                                    shipping_method,payment_method,
                                    vat_rate,subtotal,vat_amount,total)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        order_code,
                        self.user_id,
                        now.strftime("%Y-%m-%d %H:%M:%S"),
                        "waiting_verify",
                        self.username,
                        self.user["phone"],
                        self.user["address"],
                        self.ship_method_var.get(),
                        "qrcode",
                        0.07,
                        subtotal,
                        vat,
                        total,
                    ),
                )
                order_id = cur.lastrowid

                # เพิ่มสินค้าลง order_items
                for pid, item in self.cart.items():
                    prod = item["product"]
                    qty = item["qty"]
                    line_total = prod["price"] * qty
                    conn.execute(
                        """
                        INSERT INTO order_items(order_id,product_id,quantity,unit_price,line_total)
                        VALUES(?,?,?,?,?)
                        """,
                        (order_id, pid, qty, prod["price"], line_total),
                    )

                # เพิ่มข้อมูลการชำระเงิน
                conn.execute(
                        """
                        INSERT INTO payments(order_id, slip_path, verified)
                        VALUES(?, ?, 0)
                        """,
                        (order_id, self.slip_path),
                    )


                conn.commit()

            messagebox.showinfo(
                "สั่งซื้อสำเร็จ",
                "ส่งคำสั่งซื้อเรียบร้อยแล้ว!\nกรุณารอแอดมินตรวจสอบยอดชำระ",
            )

            # ล้างตะกร้าและปิดหน้าต่าง
            self.cart.clear()
            if hasattr(self, "cart_win"):
                self.cart_win.destroy()
            if hasattr(self, "pay_win"):
                self.pay_win.destroy()

        except Exception as e:
            messagebox.showerror("Error", f"เกิดข้อผิดพลาดขณะยืนยันการชำระ:\n{e}")
            print("ERROR in _confirm_payment:", e)


    # ---------- profile menu ----------
    def _open_profile_menu(self):
        top = ctk.CTkToplevel(self)
        top.title("Profile")
        top.geometry("260x210")
        top.grab_set()

        ctk.CTkLabel(
            top,
            text=f"{self.username}",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(pady=(10, 6))

        ctk.CTkButton(
            top,
            text="ประวัติการสั่งซื้อ",
            command=lambda t=top: (t.destroy(), self._open_order_history()),
        ).pack(fill="x", padx=14, pady=4)

        ctk.CTkButton(
            top,
            text="แก้ไขโปรไฟล์",
            command=lambda t=top: (t.destroy(), self._open_edit_profile()),
        ).pack(fill="x", padx=14, pady=4)

        def back_to_login():
            import subprocess, sys, os
            login_path = r"C:\Users\copte\Downloads\copter code\project\main_login.py"

            if not os.path.exists(login_path):
                from tkinter import messagebox
                messagebox.showerror("Error", f"ไม่พบไฟล์หน้า Login ที่ {login_path}")
                return

            # ✅ เปิดหน้า login ก่อน แล้วค่อยปิดหน้าร้าน
            try:
                subprocess.Popen(
                    [sys.executable, login_path],
                    creationflags=subprocess.CREATE_NO_WINDOW  # ซ่อน console window
                )
            except Exception as e:
                print("Error launching login:", e)
                from tkinter import messagebox
                messagebox.showerror("Error", f"ไม่สามารถเปิดหน้า Login ได้\n{e}")
                return

            # ✅ ใช้ after ให้ Tkinter ปิดตัวเองหลังเปิดหน้าใหม่แล้ว
            self.after(500, self.destroy)



        ctk.CTkButton(
            top,
            text="Log out",
            fg_color="#F97373",
            hover_color="#ef4444",
            command=back_to_login,
        ).pack(fill="x", padx=14, pady=10)


    # ---------- order history ----------
    def _open_order_history(self):
        top = ctk.CTkToplevel(self)
        top.title("ประวัติการสั่งซื้อ")
        top.geometry("860x520")
        top.grab_set()

        ctk.CTkLabel(
            top,
            text="ประวัติการสั่งซื้อ",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=8)

        list_frame = ctk.CTkScrollableFrame(top, fg_color="#020617")
        list_frame.pack(fill="both", expand=True, padx=10, pady=6)

        with db() as conn:
            rows = conn.execute(
                """
                SELECT id, order_code, created_at, status, total
                FROM orders
                WHERE user_id=?
                ORDER BY datetime(created_at) DESC
                """,
                (self.user_id,),
            ).fetchall()

        if not rows:
            ctk.CTkLabel(list_frame, text="ยังไม่มีประวัติการสั่งซื้อ").pack(
                pady=20
            )
            return

        for oid, code, created, status, total in rows:
            row = ctk.CTkFrame(
                list_frame, fg_color="#111827", corner_radius=8
            )
            row.pack(fill="x", padx=6, pady=4)

            ctk.CTkLabel(
                row,
                text=f"{code}",
                font=ctk.CTkFont(size=14, weight="bold"),
            ).pack(anchor="w", padx=10, pady=(6, 0))

            ctk.CTkLabel(
                row,
                text=f"เวลา: {created}   |   สถานะ: {status_th(status)}",
                text_color="#E5E7EB",
            ).pack(anchor="w", padx=10)

            ctk.CTkLabel(
                row,
                text=f"ยอดรวม: ฿{money(total):,.2f}",
                text_color="#FBBF24",
            ).pack(anchor="w", padx=10, pady=(0, 4))

            btn_bar = ctk.CTkFrame(row, fg_color="transparent")
            btn_bar.pack(anchor="e", padx=10, pady=(0, 8))

            ctk.CTkButton(
                btn_bar,
                text="ดูรายละเอียด",
                width=110,
                command=lambda o=oid: self._open_order_detail(o),
            ).pack(side="left", padx=4)

            # ✅ รองรับทั้งชื่อแบบ invoice_ และ receipt_
            paths = [
                os.path.join(os.getcwd(), "invoices", f"invoice_{code}.pdf"),
                os.path.join(os.getcwd(), "invoices", f"receipt_{code}.pdf"),
            ]
            for pdf_path in paths:
                if os.path.exists(pdf_path):
                    ctk.CTkButton(
                        btn_bar,
                        text="เปิดใบเสร็จ (PDF)",
                        width=140,
                        command=lambda p=pdf_path: os.startfile(p),
                    ).pack(side="left", padx=4)
                    break


    def _open_order_detail(self, order_id):
        top = ctk.CTkToplevel(self)
        top.title("รายละเอียดคำสั่งซื้อ")
        top.geometry("640x480")
        top.grab_set()

        info_lbl = ctk.CTkLabel(
            top,
            text="รายละเอียดสินค้าของออเดอร์",
            font=ctk.CTkFont(size=18, weight="bold"),
        )
        info_lbl.pack(pady=8)

        list_frame = ctk.CTkScrollableFrame(top, fg_color="#020617")
        list_frame.pack(fill="both", expand=True, padx=10, pady=6)

        with db() as conn:
            o = conn.execute(
                "SELECT order_code, created_at, status, total FROM orders WHERE id=?",
                (order_id,),
            ).fetchone()
            items = conn.execute(
                """
                SELECT p.name, oi.quantity, oi.unit_price, oi.line_total
                FROM order_items oi
                JOIN products p ON p.id=oi.product_id
                WHERE oi.order_id=?
                """,
                (order_id,),
            ).fetchall()

        if o:
            ctk.CTkLabel(
                list_frame,
                text=(
                    f"Order: {o[0]}   |   เวลา: {o[1]}   |   "
                    f"สถานะ: {status_th(o[2])}"
                ),
                wraplength=580,
                justify="left",
            ).pack(pady=(4, 8))

        if not items:
            ctk.CTkLabel(list_frame, text="ไม่พบสินค้าในออเดอร์นี้").pack(pady=30)
        else:
            for name, qty, price, total_line in items:
                row = ctk.CTkFrame(list_frame, fg_color="#111827")
                row.pack(fill="x", padx=4, pady=4)
                ctk.CTkLabel(
                    row,
                    text=name,
                    wraplength=400,
                    justify="left",
                ).pack(anchor="w", padx=8, pady=4)
                ctk.CTkLabel(
                    row,
                    text=(
                        f"{qty} x ฿{money(price):,.2f} "
                        f"= ฿{money(total_line):,.2f}"
                    ),
                ).pack(anchor="w", padx=8, pady=(0, 4))

            ctk.CTkLabel(
                list_frame,
                text=f"ยอดรวมทั้งสิ้น: ฿{money(o[3]):,.2f}",
                font=ctk.CTkFont(size=14, weight="bold"),
            ).pack(pady=8)

    # ---------- edit profile ----------
    def _open_edit_profile(self):
        top = ctk.CTkToplevel(self)
        top.title("แก้ไขโปรไฟล์")
        top.geometry("520x460")
        top.grab_set()

        ctk.CTkLabel(
            top,
            text="แก้ไขข้อมูลโปรไฟล์",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(pady=8)

        form = ctk.CTkFrame(top, fg_color="transparent")
        form.pack(fill="x", padx=18, pady=4)

        # preview รูปโปรไฟล์
        img_frame = ctk.CTkFrame(form, fg_color="transparent")
        img_frame.pack(fill="x", pady=(4, 12))

        ctk.CTkLabel(img_frame, text="รูปโปรไฟล์:", width=80).pack(
            side="left", padx=(0, 4)
        )

        # สร้างรูปเริ่มต้น
        if self.user["image_path"] and os.path.exists(
            self.user["image_path"]
        ):
            img_raw = Image.open(self.user["image_path"])
        else:
            img_raw = Image.new("RGB", (300, 300), (60, 60, 60))
        self.profile_preview_img = ctk.CTkImage(
            light_image=img_raw, dark_image=img_raw, size=(80, 80)
        )
        self.profile_preview_label = ctk.CTkLabel(
            img_frame, image=self.profile_preview_img, text=""
        )
        self.profile_preview_label.pack(side="left", padx=(0, 10))

        img_lbl_name = ctk.CTkLabel(
            img_frame,
            text=(
                os.path.basename(self.user["image_path"])
                if self.user["image_path"]
                else "(ยังไม่เลือก)"
            ),
        )
        img_lbl_name.pack(side="left")

        new_img_path = {"path": self.user["image_path"]}

        def choose_img():
            path = filedialog.askopenfilename(
                title="เลือกรูปโปรไฟล์ใหม่",
                filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.webp;*.bmp")],
            )
            if path:
                new_img_path["path"] = path
                img_lbl_name.configure(text=os.path.basename(path))
                img_raw2 = Image.open(path)
                self.profile_preview_img = ctk.CTkImage(
                    light_image=img_raw2,
                    dark_image=img_raw2,
                    size=(80, 80),
                )
                self.profile_preview_label.configure(
                    image=self.profile_preview_img
                )

        ctk.CTkButton(
            img_frame, text="เลือก...", command=choose_img
        ).pack(side="right")

        # address / phone / postcode
        ctk.CTkLabel(form, text="ที่อยู่:").pack(anchor="w")
        addr = ctk.CTkTextbox(form, height=80)
        addr.pack(fill="x", pady=(0, 6))
        addr.insert("1.0", self.user["address"])

        ctk.CTkLabel(form, text="เบอร์โทร:").pack(anchor="w")
        phone = ctk.CTkEntry(form)
        phone.pack(fill="x", pady=(0, 6))
        phone.insert(0, self.user["phone"])

        ctk.CTkLabel(form, text="รหัสไปรษณีย์:").pack(anchor="w")
        pc = ctk.CTkEntry(form)
        pc.pack(fill="x", pady=(0, 6))
        pc.insert(0, self.user["postcode"])

        btn_bar = ctk.CTkFrame(top, fg_color="transparent")
        btn_bar.pack(fill="x", padx=18, pady=10)

        def save():
            new_addr = addr.get("1.0", "end").strip()
            new_phone = phone.get().strip()
            new_pc = pc.get().strip()
            with db() as conn:
                conn.execute(
                    """
                    UPDATE users
                    SET address=?, phone=?, postcode=?, image_path=?
                    WHERE id=?
                    """,
                    (
                        new_addr,
                        new_phone,
                        new_pc,
                        new_img_path["path"],
                        self.user_id,
                    ),
                )
                conn.commit()

            self.user["address"] = new_addr
            self.user["phone"] = new_phone
            self.user["postcode"] = new_pc
            self.user["image_path"] = new_img_path["path"]
            messagebox.showinfo("OK", "บันทึกโปรไฟล์เรียบร้อยแล้ว")
            top.destroy()

        ctk.CTkButton(
            btn_bar,
            text="บันทึก",
            fg_color=THEME_COLOR_PRIMARY,
            command=save,
        ).pack(side="right", padx=4)
        ctk.CTkButton(
            btn_bar, text="ยกเลิก", fg_color="#4b5563", command=top.destroy
        ).pack(side="right", padx=4)


# -------------------- RUN DIRECTLY --------------------
"""if __name__ == "__main__":
    import sys

    username = sys.argv[1] if len(sys.argv) > 1 else None
    if not username:
        import tkinter.messagebox as mb

        mb.showerror("Error", "ไม่พบชื่อผู้ใช้จากระบบล็อกอิน")
    else:
        app = CustomerApp(username)
        app.mainloop() """

if __name__ == "__main__":
    # เวลา test เดี่ยว ให้แก้ชื่อ user ตรงนี้ให้มีอยู่จริงในตาราง users
    test_username = "copterkarnkup"
    app = CustomerApp(test_username)
    app.mainloop()

