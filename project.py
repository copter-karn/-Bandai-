import os
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk
from datetime import datetime, timedelta

# -------------------------
# Configuration / Constants
# -------------------------
DB_PATH = r"C:\Users\copte\Downloads\copter code\project\project.db"

# Admin credentials 
ADMIN_USERNAME = "kanteera"
ADMIN_PASSWORD = "040249"

# QR placeholder image path (you can replace with actual QR generator later)
QR_PLACEHOLDER = None  # ถ้าว่าง จะสร้าง canvas แสดงข้อความแทนรูป

# -------------------------
# Database helper functions
# -------------------------
def get_conn():
    """เปิดการเชื่อมต่อกับ SQLite DB"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """สร้างตารางที่จำเป็นในฐานข้อมูลถ้ายังไม่มี"""
    conn = get_conn()
    c = conn.cursor()
    # ตารางผู้ใช้
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password TEXT,
                    email TEXT,
                    is_admin INTEGER DEFAULT 0
                 )''')
    # ตารางหมวดหมู่
    c.execute('''CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL
                 )''')
    # ตารางสินค้า
    c.execute('''CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    price REAL NOT NULL,
                    stock INTEGER NOT NULL,
                    image_path TEXT,
                    category_id INTEGER,
                    FOREIGN KEY (category_id) REFERENCES categories(id)
                 )''')
    # ตารางออเดอร์
    c.execute('''CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    fullname TEXT,
                    address TEXT,
                    phone TEXT,
                    payment_method TEXT,
                    status TEXT, -- เช่น "รอการชำระเงิน", "รอการจัดส่ง", "รอรับสินค้า", "จัดส่งเรียบร้อย", "ยกเลิก"
                    order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                 )''')
    # รายการสินค้าในออเดอร์
    c.execute('''CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER,
        product_id INTEGER,
        quantity INTEGER,
        price REAL,
        FOREIGN KEY (order_id) REFERENCES orders(id),
        FOREIGN KEY (product_id) REFERENCES products(id)
                 )''')
    # เก็บว่าผู้ใช้ใช้ส่วนลดวันพิเศษแล้วหรือยัง (date stored as YYYY-MM-DD)
    c.execute('''CREATE TABLE IF NOT EXISTS discount_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    date TEXT,
                    discount_percent REAL,
                    amount_saved REAL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                 )''')
    conn.commit()
    conn.close()

# -------------------------
# Utility / Business logic
# -------------------------
def register_user(username, password, email, is_admin=0):
    """ลงทะเบียนผู้ใช้ใหม่"""
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users (username,password,email,is_admin) VALUES (?, ?, ?, ?)",
                  (username, password, email, is_admin))
        conn.commit()
        return True, "Register success"
    except sqlite3.IntegrityError:
        return False, "Username already exists"
    finally:
        conn.close()

def authenticate_user(username, password):
    """ตรวจสอบ username/password -> คืน row หรือ None"""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password))
    row = c.fetchone()
    conn.close()
    return row

def get_categories():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM categories ORDER BY name")
    rows = c.fetchall()
    conn.close()
    return rows

def add_category(name):
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def add_product(category_id, name, ptype, price, image_path, stock):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""INSERT INTO products (category_id,name,type,price,image_path,stock)
                 VALUES (?, ?, ?, ?, ?, ?)""",
              (category_id, name, ptype, price, image_path, stock))
    conn.commit()
    conn.close()

def update_product(pid, category_id, name, ptype, price, image_path, stock):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""UPDATE products SET category_id=?, name=?, type=?, price=?, image_path=?, stock=?
                 WHERE id=?""",
              (category_id, name, ptype, price, image_path, stock, pid))
    conn.commit()
    conn.close()

def delete_product(pid):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM products WHERE id=?", (pid,))
    conn.commit()
    conn.close()

def get_products(category_id=None, search=None):
    conn = get_conn()
    c = conn.cursor()
    query = "SELECT p.*, c.name AS category_name FROM products p LEFT JOIN categories c ON p.category_id=c.id"
    params = []
    conditions = []
    if category_id:
        conditions.append("p.category_id=?")
        params.append(category_id)
    if search:
        conditions.append("p.name LIKE ?")
        params.append(f"%{search}%")
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY p.name"
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return rows

def get_product_by_id(pid):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM products WHERE id=?", (pid,))
    row = c.fetchone()
    conn.close()
    return row

def decrement_stock(product_id, qty):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE products SET stock = stock - ? WHERE id=? AND stock >= ?", (qty, product_id, qty))
    conn.commit()
    changed = c.rowcount
    conn.close()
    return changed > 0

def create_order(user_id, fullname, address, phone, cart_items, payment_method, discount_amount, discount_percent, total_after_discount):
    """สร้างออเดอร์และเก็บรายการสินค้า"""
    conn = get_conn()
    c = conn.cursor()
    # payment_method: 'COD' or 'QR'
    status = 'placed' if payment_method == 'COD' else 'waiting_payment'
    paid = 1 if payment_method == 'COD' else 0
    c.execute("""INSERT INTO orders (user_id, fullname, address, phone, total, discount, payment_method, paid, status)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
              (user_id, fullname, address, phone, total_after_discount, discount_amount, payment_method, paid, status))
    order_id = c.lastrowid
    # insert items and decrement stock
    for item in cart_items:
        c.execute("""INSERT INTO order_items (order_id, product_id, qty, price_at_order)
                     VALUES (?, ?, ?, ?)""", (order_id, item['id'], item['qty'], item['price']))
        # decrement stock
        c.execute("UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?", (item['qty'], item['id'], item['qty']))
    conn.commit()
    conn.close()
    return order_id

def get_orders():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM orders ORDER BY created_at DESC")
    rows = c.fetchall()
    conn.close()
    return rows

def get_order_items(order_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""SELECT oi.*, p.name FROM order_items oi
                 LEFT JOIN products p ON oi.product_id=p.id
                 WHERE oi.order_id=?""", (order_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def update_order_status(order_id, new_status, paid=None):
    conn = get_conn()
    c = conn.cursor()
    if paid is not None:
        c.execute("UPDATE orders SET status=?, paid=? WHERE id=?", (new_status, paid, order_id))
    else:
        c.execute("UPDATE orders SET status=? WHERE id=?", (new_status, order_id))
    conn.commit()
    conn.close()

def record_discount_usage(user_id, date_str, discount_percent, amount_saved):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT INTO discount_usage (user_id,date,discount_percent,amount_saved) VALUES (?, ?, ?, ?)",
              (user_id, date_str, discount_percent, amount_saved))
    conn.commit()
    conn.close()

def check_discount_used(user_id, date_str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM discount_usage WHERE user_id=? AND date=?", (user_id, date_str))
    row = c.fetchone()
    conn.close()
    return row is not None

# -------------------------
# Discount rules
# -------------------------
def get_today_special_discount():
    """คืนค่าตามกติกา:
       - ถ้าวันและเดือนเป็นเลขเดียวกัน เช่น 5/5,7/7 => 20% up to 2000 (ใช้ได้ครั้งเดียวต่อ user)
       - ถ้าเป็น 6/6 => 30% up to 3000 (ใช้ได้ครั้งเดียวต่อ user)
       คืนค่า (percent, max_amount) หรือ (0,0)
    """
    today = datetime.now()
    d = today.day
    m = today.month
    if d == 6 and m == 6:
        return 30, 3000
    if d == m:
        return 20, 2000
    return 0, 0

# -------------------------
# GUI Application
# -------------------------

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("MUHAHA MoShop")
        self.user = None  # logged-in user row
        self.cart = []    # list of dicts: {'id','name','price','qty','image_path'}
        self.product_imgs = {}  # cache for PhotoImage
        
        # init DB
        init_db()
        # ensure admin account exists
        self.ensure_admin_account()
        
        # build login screen initially
        self.build_login_screen()
    
    def ensure_admin_account(self):
        """สร้างบัญชี admin ถ้ายังไม่มี"""
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=?",(ADMIN_USERNAME,))
        if not c.fetchone():
            c.execute("INSERT INTO users (username,password,email,is_admin) VALUES (?, ?, ?, 1)",
                      (ADMIN_USERNAME, ADMIN_PASSWORD, "admin@local"))
            conn.commit()
        conn.close()

    # -----------------------
    # Login / Register
    # -----------------------
    def build_login_screen(self):
        """หน้าล็อกอิน/สมัคร"""
        for w in self.root.winfo_children():
            w.destroy()
        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill='both', expand=True)
        
        ttk.Label(frame, text="MUHAHA MoShop", font=("TkDefaultFont", 16)).pack(pady=6)
        # Tabs for Login/Register
        tab_control = ttk.Notebook(frame)
        login_tab = ttk.Frame(tab_control)
        reg_tab = ttk.Frame(tab_control)
        tab_control.add(login_tab, text="Login")
        tab_control.add(reg_tab, text="Register")
        tab_control.pack(fill='both', expand=True)
        
        # --- Login Tab
        ttk.Label(login_tab, text="Username:").grid(row=0, column=0, sticky='e', padx=5, pady=5)
        self.login_username = ttk.Entry(login_tab)
        self.login_username.grid(row=0, column=1, padx=5, pady=5)
        ttk.Label(login_tab, text="Password:").grid(row=1, column=0, sticky='e', padx=5, pady=5)
        self.login_password = ttk.Entry(login_tab, show="*")
        self.login_password.grid(row=1, column=1, padx=5, pady=5)
        ttk.Button(login_tab, text="Login", command=self.action_login).grid(row=2, column=0, columnspan=2, pady=8)
        
        # --- Register Tab
        ttk.Label(reg_tab, text="Username:").grid(row=0, column=0, sticky='e', padx=5, pady=5)
        self.reg_username = ttk.Entry(reg_tab)
        self.reg_username.grid(row=0, column=1, padx=5, pady=5)
        ttk.Label(reg_tab, text="Password:").grid(row=1, column=0, sticky='e', padx=5, pady=5)
        self.reg_password = ttk.Entry(reg_tab, show="*")
        self.reg_password.grid(row=1, column=1, padx=5, pady=5)
        ttk.Label(reg_tab, text="Email:").grid(row=2, column=0, sticky='e', padx=5, pady=5)
        self.reg_email = ttk.Entry(reg_tab)
        self.reg_email.grid(row=2, column=1, padx=5, pady=5)
        ttk.Button(reg_tab, text="Register", command=self.action_register).grid(row=3, column=0, columnspan=2, pady=8)
        
    def action_register(self):
        username = self.reg_username.get().strip()
        password = self.reg_password.get().strip()
        email = self.reg_email.get().strip()
        if not (username and password and email):
            messagebox.showwarning("Missing", "Please fill all fields")
            return
        ok, msg = register_user(username, password, email)
        if ok:
            messagebox.showinfo("Registered", "Register success. Please login.")
        else:
            messagebox.showerror("Error", msg)

    def action_login(self):
        username = self.login_username.get().strip()
        password = self.login_password.get().strip()
        if not (username and password):
            messagebox.showwarning("Missing", "Please enter username and password")
            return
        user = authenticate_user(username, password)
        if not user:
            messagebox.showerror("Login failed", "Incorrect credentials")
            return
        self.user = user
        # ถ้าเป็น admin -> ไปหน้า admin dashboard
        if user['is_admin']:
            self.build_admin_dashboard()
        else:
            self.build_shop_ui()
    
    # -----------------------
    # Shop UI (for normal users)
    # -----------------------
    def build_shop_ui(self):
        """หน้าร้านค้าหลัก (สำหรับลูกค้า)"""
        for w in self.root.winfo_children():
            w.destroy()
        # top frame: user info, logout, cart
        top = ttk.Frame(self.root, padding=6)
        top.pack(side='top', fill='x')
        ttk.Label(top, text=f"Logged in as: {self.user['username']}").pack(side='left')
        ttk.Button(top, text="Logout", command=self.logout).pack(side='right', padx=4)
        ttk.Button(top, text="View Cart", command=self.show_cart).pack(side='right', padx=4)
        ttk.Button(top, text="My Orders", command=self.show_my_orders).pack(side='right', padx=4)
        
        # left: categories, search; right: product grid
        main = ttk.Frame(self.root, padding=6)
        main.pack(fill='both', expand=True)
        left = ttk.Frame(main)
        left.pack(side='left', fill='y', padx=6, pady=6)
        right = ttk.Frame(main)
        right.pack(side='left', fill='both', expand=True, padx=6, pady=6)
        
        # categories list
        ttk.Label(left, text="Categories").pack(anchor='nw')
        self.cat_listbox = tk.Listbox(left, height=12)
        self.cat_listbox.pack(fill='y', expand=False)
        self.cat_listbox.bind("<<ListboxSelect>>", lambda e: self.load_products_grid())
        ttk.Button(left, text="Refresh Cats", command=self.load_categories).pack(pady=4)
        
        # search
        ttk.Label(left, text="Search Product").pack(anchor='nw', pady=(8,0))
        self.search_entry = ttk.Entry(left)
        self.search_entry.pack()
        ttk.Button(left, text="Search", command=self.load_products_grid).pack(pady=4)
        
        # product canvas (scrollable)
        canvas = tk.Canvas(right)
        scrollbar = ttk.Scrollbar(right, orient="vertical", command=canvas.yview)
        scroll_frame = ttk.Frame(canvas)
        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.product_frame = scroll_frame
        
        # load categories and products
        self.load_categories()
        self.load_products_grid()
    
    def logout(self):
        """ออกจากระบบ"""
        self.user = None
        self.cart = []
        self.build_login_screen()
    
    def load_categories(self):
        """ดึงหมวดหมู่จาก DB และเติมใน listbox"""
        self.cat_listbox.delete(0, tk.END)
        cats = get_categories()
        self.categories = {i+1: row for i, row in enumerate(cats)}  # temporary mapping if needed
        # แต่เราต้องแสดง id mapping ตาม index
        self.cat_by_index = []
        self.cat_listbox.insert(tk.END, "All")
        self.cat_by_index.append(None)
        for row in cats:
            self.cat_listbox.insert(tk.END, f"{row['name']}")
            self.cat_by_index.append(row['id'])
    
    def load_products_grid(self):
        """แสดงสินค้าใน product_frame เป็น grid ของรูป+ชื่อ+ราคา (ลูกค้าคลิกรูปเพื่อเพิ่มลงตะกร้า)"""
        for w in self.product_frame.winfo_children():
            w.destroy()
        # determine selected category
        sel = self.cat_listbox.curselection()
        category_id = None
        if sel:
            idx = sel[0]
            category_id = self.cat_by_index[idx]
        search = self.search_entry.get().strip()
        prods = get_products(category_id=category_id, search=search if search else None)
        # grid layout
        cols = 3
        r = 0
        c = 0
        for p in prods:
            frame = ttk.Frame(self.product_frame, relief='ridge', padding=6)
            frame.grid(row=r, column=c, padx=8, pady=8, sticky='n')
            # load image (thumbnail)
            img = None
            if p['image_path'] and os.path.exists(p['image_path']):
                try:
                    thumb = Image.open(p['image_path']).resize((120,120))
                    img = ImageTk.PhotoImage(thumb)
                    # cache to avoid garbage collection
                    self.product_imgs[p['id']] = img
                    lbl = ttk.Label(frame, image=img)
                    lbl.image = img
                except Exception as e:
                    lbl = ttk.Label(frame, text="[No Image]")
            else:
                lbl = ttk.Label(frame, text="[No Image]", width=16, anchor='center')
            lbl.pack()
            # click on image => add to cart dialog
            lbl.bind("<Button-1>", lambda e, prod=p: self.prompt_add_to_cart(prod))
            ttk.Label(frame, text=p['name']).pack()
            ttk.Label(frame, text=f"Type: {p['type']}").pack()
            ttk.Label(frame, text=f"Price: ฿{p['price']:,.2f}").pack()
            ttk.Label(frame, text=f"Stock: {p['stock']}").pack()
            c += 1
            if c >= cols:
                c = 0
                r += 1
    
    def prompt_add_to_cart(self, prod):
        """หน้าต่างตั้งจำนวนและเพิ่มลงตะกร้า"""
        top = tk.Toplevel(self.root)
        top.title("Add to Cart")
        ttk.Label(top, text=prod['name'], font=("TkDefaultFont", 12)).pack(pady=6)
        ttk.Label(top, text=f"Price: ฿{prod['price']:,.2f}").pack()
        ttk.Label(top, text=f"Stock: {prod['stock']}").pack()
        qty_var = tk.IntVar(value=1)
        ttk.Label(top, text="Quantity:").pack(pady=(6,0))
        qty_spin = ttk.Spinbox(top, from_=1, to=max(1, prod['stock']), textvariable=qty_var, width=6)
        qty_spin.pack()
        def do_add():
            q = qty_var.get()
            if q <= 0:
                messagebox.showwarning("Invalid", "Quantity must be > 0")
                return
            if q > prod['stock']:
                messagebox.showerror("Out of stock", "Not enough stock")
                return
            # find if already in cart
            for it in self.cart:
                if it['id'] == prod['id']:
                    it['qty'] += q
                    break
            else:
                self.cart.append({'id':prod['id'], 'name':prod['name'], 'price':prod['price'], 'qty':q, 'image_path':prod['image_path']})
            messagebox.showinfo("Added", "Product added to cart")
            top.destroy()
        ttk.Button(top, text="Add to cart", command=do_add).pack(pady=8)
    
    def show_cart(self):
        """แสดงตะกร้า -> ให้ไปชำระ"""
        top = tk.Toplevel(self.root)
        top.title("Your Cart")
        frame = ttk.Frame(top, padding=8)
        frame.pack(fill='both', expand=True)
        cols = ('Name','Price','Qty','Subtotal')
        tree = ttk.Treeview(frame, columns=cols, show='headings')
        for c in cols:
            tree.heading(c, text=c)
        tree.pack(fill='both', expand=True)
        for it in self.cart:
            tree.insert('', tk.END, values=(it['name'], f"฿{it['price']:,.2f}", it['qty'], f"฿{it['price']*it['qty']:,.2f}"))
        def do_checkout():
            if not self.cart:
                messagebox.showwarning("Empty", "Cart is empty")
                return
            top.destroy()
            self.checkout_window()
        ttk.Button(frame, text="Checkout", command=do_checkout).pack(pady=6)
    
    def checkout_window(self):
        """หน้ากรอกข้อมูลจัดส่งและเลือกวิธีชำระ"""
        top = tk.Toplevel(self.root)
        top.title("Checkout")
        frm = ttk.Frame(top, padding=8)
        frm.pack(fill='both', expand=True)
        ttk.Label(frm, text="Fullname:").grid(row=0, column=0, sticky='e')
        fullname_e = ttk.Entry(frm, width=40)
        fullname_e.grid(row=0, column=1, pady=4)
        ttk.Label(frm, text="Address:").grid(row=1, column=0, sticky='e')
        address_e = ttk.Entry(frm, width=40)
        address_e.grid(row=1, column=1, pady=4)
        ttk.Label(frm, text="Phone:").grid(row=2, column=0, sticky='e')
        phone_e = ttk.Entry(frm, width=40)
        phone_e.grid(row=2, column=1, pady=4)
        ttk.Label(frm, text="Payment method:").grid(row=3, column=0, sticky='e')
        payment_var = tk.StringVar(value="COD")
        ttk.Radiobutton(frm, text="Cash On Delivery", variable=payment_var, value="COD").grid(row=3, column=1, sticky='w')
        ttk.Radiobutton(frm, text="QR Payment", variable=payment_var, value="QR").grid(row=4, column=1, sticky='w')
        
        # show order summary and discount application
        subtotal = sum(it['price']*it['qty'] for it in self.cart)
        ttk.Label(frm, text=f"Subtotal: ฿{subtotal:,.2f}").grid(row=5, column=0, columnspan=2, pady=6)
        # compute discount eligibility
        percent, max_amount = get_today_special_discount()
        discount_label = ttk.Label(frm, text="Discount: ฿0.00")
        discount_label.grid(row=6, column=0, columnspan=2)
        applied_discount = 0.0
        
        # function to calculate discount if user eligible
        def calculate_discount():
            nonlocal applied_discount
            today_str = datetime.now().strftime("%Y-%m-%d")
            if percent == 0:
                applied_discount = 0.0
                discount_label.config(text="Discount: ฿0.00")
                return
            # check if user has used discount today
            if check_discount_used(self.user['id'], today_str):
                applied_discount = 0.0
                discount_label.config(text="Discount: ฿0.00 (already used)")
                return
            # apply percent to subtotal, capped
            amount = subtotal * (percent/100.0)
            if amount > max_amount:
                amount = max_amount
            applied_discount = amount
            discount_label.config(text=f"Discount: ฿{applied_discount:,.2f} ({percent}% up to ฿{max_amount:,})")
        calculate_discount()
        
        ttk.Label(frm, text=" ").grid(row=7, column=0)  # spacer
        def confirm_order():
            fullname = fullname_e.get().strip()
            address = address_e.get().strip()
            phone = phone_e.get().strip()
            pm = payment_var.get()
            if not (fullname and address and phone):
                messagebox.showwarning("Missing", "Please fill all shipping info")
                return
            total_after = subtotal - applied_discount
            # create order in DB
            order_id = create_order(self.user['id'], fullname, address, phone, self.cart, pm, applied_discount, percent, total_after)
            # record discount usage if applied
            if applied_discount > 0:
                today_str = datetime.now().strftime("%Y-%m-%d")
                record_discount_usage(self.user['id'], today_str, percent, applied_discount)
            # clear cart
            self.cart = []
            messagebox.showinfo("Order placed", f"Order #{order_id} created.\nPayment method: {pm}")
            # if payment=QR -> show QR dialog to pay (simulate)
            if pm == "QR":
                self.show_qr_payment(order_id, total_after)
            top.destroy()
        ttk.Button(frm, text="Confirm Order", command=confirm_order).grid(row=8, column=0, columnspan=2, pady=8)
    
    def show_qr_payment(self, order_id, amount):
        """แสดงหน้าจอ QR (จำลอง) — ถ้ากดออกจะทิ้งสถานะ waiting_payment"""
        top = tk.Toplevel(self.root)
        top.title("QR Payment")
        ttk.Label(top, text=f"Order #{order_id} - Amount ฿{amount:,.2f}").pack(pady=6)
        if QR_PLACEHOLDER and os.path.exists(QR_PLACEHOLDER):
            img = Image.open(QR_PLACEHOLDER).resize((240,240))
            photo = ImageTk.PhotoImage(img)
            lbl = ttk.Label(top, image=photo)
            lbl.image = photo
            lbl.pack()
        else:
            # show a canvas placeholder
            canvas = tk.Canvas(top, width=240, height=240)
            canvas.create_rectangle(2,2,238,238, outline='black')
            canvas.create_text(120,120, text="QR CODE\n(placeholder)", justify='center')
            canvas.pack()
        ttk.Label(top, text="Simulate scanning by clicking 'Mark as Paid'").pack(pady=6)
        def mark_paid():
            update_order_status(order_id, 'preparing', paid=1)
            messagebox.showinfo("Paid", "Payment recorded. Order is now waiting for admin to ship.")
            top.destroy()
        ttk.Button(top, text="Mark as Paid (simulate scan)", command=mark_paid).pack(pady=6)
    
    def show_my_orders(self):
        """แสดงออเดอร์ของผู้ใช้ (รายการ)"""
        top = tk.Toplevel(self.root)
        top.title("My Orders")
        frame = ttk.Frame(top, padding=8)
        frame.pack(fill='both', expand=True)
        cols = ('OrderID','Created','Total','Discount','Payment','Paid','Status')
        tree = ttk.Treeview(frame, columns=cols, show='headings')
        for c in cols:
            tree.heading(c, text=c)
        tree.pack(fill='both', expand=True)
        # load orders for this user
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC", (self.user['id'],))
        rows = c.fetchall()
        conn.close()
        for r in rows:
            tree.insert('', tk.END, values=(r['id'], r['created_at'], f"฿{r['total']:,.2f}", f"฿{r['discount']:,.2f}", r['payment_method'], "Yes" if r['paid'] else "No", r['status']))
        # allow viewing details and cancel within 24h
        def view_selected():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Select", "Select an order")
                return
            item = tree.item(sel[0])
            order_id = item['values'][0]
            self.show_order_detail(order_id)
        ttk.Button(frame, text="View Selected", command=view_selected).pack(pady=6)
    
    def show_order_detail(self, order_id):
        """รายละเอียดออเดอร์และปุ่มยกเลิก (ถ้าใน 24 ชม.)"""
        top = tk.Toplevel(self.root)
        top.title(f"Order #{order_id}")
        frm = ttk.Frame(top, padding=8)
        frm.pack(fill='both', expand=True)
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT * FROM orders WHERE id=?", (order_id,))
        order = c.fetchone()
        items = get_order_items(order_id)
        conn.close()
        ttk.Label(frm, text=f"Order #{order_id}").pack()
        ttk.Label(frm, text=f"Status: {order['status']}").pack()
        for it in items:
            ttk.Label(frm, text=f"{it['name']} x{it['qty']} @ ฿{it['price_at_order']:,.2f}").pack()
        ttk.Label(frm, text=f"Total: ฿{order['total']:,.2f}").pack()
        ttk.Label(frm, text=f"Payment: {order['payment_method']} - Paid: {'Yes' if order['paid'] else 'No'}").pack()
        # cancel button allowed if within 24h and status not shipped/delivered/cancelled
        created = datetime.fromisoformat(order['created_at'])
        now = datetime.now()
        can_cancel = (now - created) <= timedelta(hours=24) and order['status'] not in ('shipped','delivered','cancelled')
        def do_cancel():
            if messagebox.askyesno("Cancel", "Are you sure to cancel?"):
                update_order_status(order_id, 'cancelled', paid=order['paid'])
                messagebox.showinfo("Cancelled", "Order cancelled")
                top.destroy()
        if can_cancel:
            ttk.Button(frm, text="Cancel Order (within 24h)", command=do_cancel).pack(pady=6)

    # -----------------------
    # Admin UI
    # -----------------------
    def build_admin_dashboard(self):
        """หน้าแดชบอร์ดของแอดมิน (จัดการหมวดหมู่ สินค้า และออเดอร์)"""
        for w in self.root.winfo_children():
            w.destroy()
        top = ttk.Frame(self.root, padding=6)
        top.pack(side='top', fill='x')
        ttk.Label(top, text=f"Admin: {self.user['username']}", foreground='blue').pack(side='left')
        ttk.Button(top, text="Logout", command=self.logout).pack(side='right')
        
        # tabs: categories/products, orders
        tab = ttk.Notebook(self.root)
        tab.pack(fill='both', expand=True)
        cat_tab = ttk.Frame(tab)
        order_tab = ttk.Frame(tab)
        tab.add(cat_tab, text="Categories & Products")
        tab.add(order_tab, text="Orders")
        
        # ----- categories & products -----
        left = ttk.Frame(cat_tab, padding=8)
        left.pack(side='left', fill='y')
        ttk.Label(left, text="Categories").pack()
        self.admin_cat_list = tk.Listbox(left, height=12)
        self.admin_cat_list.pack()
        ttk.Entry(left, textvariable=tk.StringVar()).pack_forget()
        ttk.Button(left, text="Add Category", command=self.admin_add_category_dialog).pack(pady=4)
        ttk.Button(left, text="Refresh", command=self.admin_load_categories).pack(pady=4)
        self.admin_load_categories()
        
        # product list
        right = ttk.Frame(cat_tab, padding=8)
        right.pack(side='left', fill='both', expand=True)
        ttk.Label(right, text="Products").pack()
        cols = ('ID','Name','Type','Price','Stock','Category')
        self.admin_prod_tree = ttk.Treeview(right, columns=cols, show='headings')
        for c in cols:
            self.admin_prod_tree.heading(c, text=c)
        self.admin_prod_tree.pack(fill='both', expand=True)
        btn_frame = ttk.Frame(right)
        btn_frame.pack(pady=6)
        ttk.Button(btn_frame, text="Add Product", command=self.admin_add_product_dialog).grid(row=0, column=0, padx=4)
        ttk.Button(btn_frame, text="Edit Selected", command=self.admin_edit_product_dialog).grid(row=0, column=1, padx=4)
        ttk.Button(btn_frame, text="Delete Selected", command=self.admin_delete_selected_product).grid(row=0, column=2, padx=4)
        ttk.Button(btn_frame, text="Refresh Products", command=self.admin_load_products).grid(row=0, column=3, padx=4)
        self.admin_load_products()
        
        # ----- orders tab -----
        ord_left = ttk.Frame(order_tab, padding=8)
        ord_left.pack(fill='both', expand=True)
        cols2 = ('ID','User','Created','Total','Payment','Paid','Status')
        self.admin_orders_tree = ttk.Treeview(ord_left, columns=cols2, show='headings')
        for c in cols2:
            self.admin_orders_tree.heading(c, text=c)
        self.admin_orders_tree.pack(fill='both', expand=True)
        btns = ttk.Frame(ord_left)
        btns.pack(pady=6)
        ttk.Button(btns, text="Refresh Orders", command=self.admin_load_orders).grid(row=0, column=0, padx=4)
        ttk.Button(btns, text="View Details", command=self.admin_view_order_detail).grid(row=0, column=1, padx=4)
        ttk.Button(btns, text="Mark Shipped", command=lambda: self.admin_change_selected_order_status('shipped')).grid(row=0, column=2, padx=4)
        ttk.Button(btns, text="Mark Delivered", command=lambda: self.admin_change_selected_order_status('delivered')).grid(row=0, column=3, padx=4)
        self.admin_load_orders()
    
    def admin_load_categories(self):
        self.admin_cat_list.delete(0, tk.END)
        cats = get_categories()
        for r in cats:
            self.admin_cat_list.insert(tk.END, f"{r['id']}: {r['name']}")
    
    def admin_add_category_dialog(self):
        top = tk.Toplevel(self.root)
        top.title("Add Category")
        ttk.Label(top, text="Name:").pack(pady=6)
        e = ttk.Entry(top)
        e.pack(padx=6)
        def add():
            name = e.get().strip()
            if not name:
                messagebox.showwarning("Missing", "Enter category name")
                return
            ok = add_category(name)
            if ok:
                messagebox.showinfo("Added", "Category added")
                top.destroy()
                self.admin_load_categories()
            else:
                messagebox.showerror("Error", "Category exists")
        ttk.Button(top, text="Add", command=add).pack(pady=6)
    
    def admin_load_products(self):
        for i in self.admin_prod_tree.get_children():
            self.admin_prod_tree.delete(i)
        prods = get_products()
        for p in prods:
            # get category name (we included it in get_products)
            self.admin_prod_tree.insert('', tk.END, values=(p['id'], p['name'], p['type'], f"฿{p['price']:,.2f}", p['stock'], p['category_name']))
    
    def admin_add_product_dialog(self):
        top = tk.Toplevel(self.root)
        top.title("Add Product")
        frm = ttk.Frame(top, padding=6)
        frm.pack()
        ttk.Label(frm, text="Name:").grid(row=0, column=0, sticky='e')
        name_e = ttk.Entry(frm, width=40)
        name_e.grid(row=0, column=1, pady=4)
        ttk.Label(frm, text="Type:").grid(row=1, column=0, sticky='e')
        type_e = ttk.Entry(frm, width=20)
        type_e.grid(row=1, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Price:").grid(row=2, column=0, sticky='e')
        price_e = ttk.Entry(frm, width=20)
        price_e.grid(row=2, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Stock:").grid(row=3, column=0, sticky='e')
        stock_e = ttk.Entry(frm, width=10)
        stock_e.grid(row=3, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Category:").grid(row=4, column=0, sticky='e')
        cats = get_categories()
        cat_names = [f"{c['id']}: {c['name']}" for c in cats]
        cat_var = tk.StringVar()
        if cat_names:
            cat_var.set(cat_names[0])
        cat_menu = ttk.OptionMenu(frm, cat_var, *cat_names)
        cat_menu.grid(row=4, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Image path:").grid(row=5, column=0, sticky='e')
        img_e = ttk.Entry(frm, width=40)
        img_e.grid(row=5, column=1, pady=4, sticky='w')
        def browse_img():
            path = filedialog.askopenfilename(filetypes=[("Image files","*.png;*.jpg;*.jpeg;*.gif;*.bmp")])
            if path:
                img_e.delete(0, tk.END)
                img_e.insert(0, path)
        ttk.Button(frm, text="Browse", command=browse_img).grid(row=5, column=2, padx=4)
        def do_add():
            name = name_e.get().strip()
            ptype = type_e.get().strip()
            try:
                price = float(price_e.get().strip())
                stock = int(stock_e.get().strip())
            except:
                messagebox.showerror("Invalid", "Invalid price or stock")
                return
            if not name or not ptype:
                messagebox.showwarning("Missing", "Fill name and type")
                return
            if not cat_var.get():
                messagebox.showwarning("Missing", "Select category")
                return
            cat_id = int(cat_var.get().split(":")[0])
            imgp = img_e.get().strip() if img_e.get().strip() else None
            add_product(cat_id, name, ptype, price, imgp, stock)
            messagebox.showinfo("Added", "Product added")
            top.destroy()
            self.admin_load_products()
        ttk.Button(frm, text="Add Product", command=do_add).grid(row=6, column=0, columnspan=3, pady=8)
    
    def admin_edit_product_dialog(self):
        sel = self.admin_prod_tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Select a product")
            return
        item = self.admin_prod_tree.item(sel[0])
        pid = item['values'][0]
        prod = get_product_by_id(pid)
        top = tk.Toplevel(self.root)
        top.title("Edit Product")
        frm = ttk.Frame(top, padding=6)
        frm.pack()
        ttk.Label(frm, text="Name:").grid(row=0, column=0, sticky='e')
        name_e = ttk.Entry(frm, width=40)
        name_e.insert(0, prod['name'])
        name_e.grid(row=0, column=1, pady=4)
        ttk.Label(frm, text="Type:").grid(row=1, column=0, sticky='e')
        type_e = ttk.Entry(frm, width=20)
        type_e.insert(0, prod['type'])
        type_e.grid(row=1, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Price:").grid(row=2, column=0, sticky='e')
        price_e = ttk.Entry(frm, width=20)
        price_e.insert(0, str(prod['price']))
        price_e.grid(row=2, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Stock:").grid(row=3, column=0, sticky='e')
        stock_e = ttk.Entry(frm, width=10)
        stock_e.insert(0, str(prod['stock']))
        stock_e.grid(row=3, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Category:").grid(row=4, column=0, sticky='e')
        cats = get_categories()
        cat_names = [f"{c['id']}: {c['name']}" for c in cats]
        cat_var = tk.StringVar()
        current_cat = f"{prod['category_id']}:"
        # set current if exists
        found = None
        for cn in cat_names:
            if cn.split(":")[0] == str(prod['category_id']):
                found = cn
                break
        if found:
            cat_var.set(found)
        else:
            if cat_names:
                cat_var.set(cat_names[0])
        cat_menu = ttk.OptionMenu(frm, cat_var, *cat_names)
        cat_menu.grid(row=4, column=1, pady=4, sticky='w')
        ttk.Label(frm, text="Image path:").grid(row=5, column=0, sticky='e')
        img_e = ttk.Entry(frm, width=40)
        if prod['image_path']:
            img_e.insert(0, prod['image_path'])
        img_e.grid(row=5, column=1, pady=4, sticky='w')
        def browse_img():
            path = filedialog.askopenfilename(filetypes=[("Image files","*.png;*.jpg;*.jpeg;*.gif;*.bmp")])
            if path:
                img_e.delete(0, tk.END)
                img_e.insert(0, path)
        ttk.Button(frm, text="Browse", command=browse_img).grid(row=5, column=2, padx=4)
        def do_update():
            name = name_e.get().strip()
            ptype = type_e.get().strip()
            try:
                price = float(price_e.get().strip())
                stock = int(stock_e.get().strip())
            except:
                messagebox.showerror("Invalid", "Invalid price or stock")
                return
            if not name or not ptype:
                messagebox.showwarning("Missing", "Fill name and type")
                return
            cat_id = int(cat_var.get().split(":")[0])
            imgp = img_e.get().strip() if img_e.get().strip() else None
            update_product(pid, cat_id, name, ptype, price, imgp, stock)
            messagebox.showinfo("Updated", "Product updated")
            top.destroy()
            self.admin_load_products()
        ttk.Button(frm, text="Update Product", command=do_update).grid(row=6, column=0, columnspan=3, pady=8)
    
    def admin_delete_selected_product(self):
        sel = self.admin_prod_tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Select a product")
            return
        item = self.admin_prod_tree.item(sel[0])
        pid = item['values'][0]
        if messagebox.askyesno("Confirm", "Delete selected product?"):
            delete_product(pid)
            messagebox.showinfo("Deleted", "Product deleted")
            self.admin_load_products()
    
    def admin_load_orders(self):
        for i in self.admin_orders_tree.get_children():
            self.admin_orders_tree.delete(i)
        conn = get_conn()
        c = conn.cursor()
        c.execute("""SELECT o.*, u.username FROM orders o LEFT JOIN users u ON o.user_id=u.id ORDER BY o.created_at DESC""")
        rows = c.fetchall()
        conn.close()
        for r in rows:
            self.admin_orders_tree.insert('', tk.END, values=(r['id'], r['username'], r['created_at'], f"฿{r['total']:,.2f}", r['payment_method'], "Yes" if r['paid'] else "No", r['status']))
    
    def admin_view_order_detail(self):
        sel = self.admin_orders_tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Select an order")
            return
        item = self.admin_orders_tree.item(sel[0])
        order_id = item['values'][0]
        top = tk.Toplevel(self.root)
        top.title(f"Order {order_id}")
        frm = ttk.Frame(top, padding=8)
        frm.pack(fill='both', expand=True)
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT o.*, u.username FROM orders o LEFT JOIN users u ON o.user_id=u.id WHERE o.id=?", (order_id,))
        order = c.fetchone()
        items = get_order_items(order_id)
        conn.close()
        ttk.Label(frm, text=f"Order #{order_id} - User: {order['username']}").pack()
        ttk.Label(frm, text=f"Status: {order['status']}").pack()
        ttk.Label(frm, text=f"Ship to: {order['fullname']} - {order['phone']}").pack()
        ttk.Label(frm, text=f"Address: {order['address']}").pack()
        for it in items:
            ttk.Label(frm, text=f"{it['name']} x{it['qty']} @ ฿{it['price_at_order']:,.2f}").pack()
        ttk.Label(frm, text=f"Total: ฿{order['total']:,.2f} (Discount: ฿{order['discount']:,.2f})").pack()
        # buttons: prepare (set preparing), shipped, delivered, cancel
        def set_status(s):
            update_order_status(order_id, s, paid=order['paid'])
            messagebox.showinfo("Updated", f"Order status set to {s}")
            top.destroy()
            self.admin_load_orders()
        btnf = ttk.Frame(frm)
        btnf.pack(pady=6)
        ttk.Button(btnf, text="Set Preparing", command=lambda: set_status('preparing')).grid(row=0, column=0, padx=4)
        ttk.Button(btnf, text="Set Shipped", command=lambda: set_status('shipped')).grid(row=0, column=1, padx=4)
        ttk.Button(btnf, text="Set Delivered", command=lambda: set_status('delivered')).grid(row=0, column=2, padx=4)
        ttk.Button(btnf, text="Cancel Order", command=lambda: set_status('cancelled')).grid(row=0, column=3, padx=4)
    
    def admin_change_selected_order_status(self, new_status):
        sel = self.admin_orders_tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Select an order")
            return
        item = self.admin_orders_tree.item(sel[0])
        order_id = item['values'][0]
        update_order_status(order_id, new_status)
        messagebox.showinfo("Updated", f"Order {order_id} -> {new_status}")
        self.admin_load_orders()

# -------------------------
# Run the application
# -------------------------
if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()
