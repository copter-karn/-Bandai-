import os
import re
import sqlite3
import hashlib
from PIL import Image
import customtkinter as ctk
from tkinter import filedialog  # ใช้จาก tk ที่ customtkinter export ให้ (ไม่ใช้ ttk/tkinter widgets โดยตรง)
import cv2
from datetime import datetime

# -------------------- CONFIG --------------------
DB_PATH = r"C:\Users\copte\Downloads\copter code\project\project2.db"
BG_LOGIN_PATH   = r"C:\Users\copte\Downloads\back gui\พื้นหลัง.png"
BG_REGISTER_PATH= r"C:\Users\copte\Downloads\back gui\regis back.png"
LOGO_PATH       = r"C:\Users\copte\Downloads\back gui\logo no back.png"

ADMIN_USERNAME = "kanteera"
ADMIN_PASSWORD = "040249"  # ใช้ภายหลังตอนทำระบบหลังบ้าน

APP_TITLE = "Muhaha Gunpla Store"
THEME_COLOR_PRIMARY = "#2E6CF6"  # ฟ้าโทนเดียวกับภาพตัวอย่างปุ่ม

# -------------------- DB UTILS --------------------
def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        email TEXT UNIQUE,
        password_hash TEXT,
        address TEXT,
        phone TEXT,
        postcode TEXT,
        image_path TEXT
    );
    """)
    conn.commit()
    return conn

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()

def create_user(username, email, password, address, phone, postcode, image_path):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO users(username,email,password_hash,address,phone,postcode,image_path) VALUES(?,?,?,?,?,?,?)",
            (username, email, hash_password(password), address, phone, postcode, image_path)
        )
        conn.commit()

def get_user_by_username(username):
    with get_conn() as conn:
        cur = conn.execute("SELECT id, username, email, password_hash, address, phone, postcode, image_path FROM users WHERE username=?", (username,))
        return cur.fetchone()

def get_user_by_username_email(username, email):
    with get_conn() as conn:
        cur = conn.execute("SELECT id, username, email, password_hash FROM users WHERE username=? AND email=?", (username, email))
        return cur.fetchone()

def update_password(username, new_password):
    with get_conn() as conn:
        conn.execute("UPDATE users SET password_hash=? WHERE username=?", (hash_password(new_password), username))
        conn.commit()

# -------------------- VALIDATION --------------------
USERNAME_RE = re.compile(r"^[A-Za-z]{8,}$")                    # อังกฤษล้วน ≥ 8 ตัว
EMAIL_RE    = re.compile(r"^[^@\s]+@gmail\.com$")              # gmail เท่านั้น
PASSWORD_RE = re.compile(r"^(?=.*[^A-Za-z0-9])[A-Za-z0-9^`~!@#$%&*()\-_=+\[\]{};:'\",.<>/?\\|]{8,}$")  # ≥8 มีอักขระพิเศษ ≥1 เป็นอังกฤษ/ตัวเลข
PHONE_RE    = re.compile(r"^\d{10}$")                          # เบอร์ 10 หลัก
POSTCODE_RE = re.compile(r"^\d{5}$")                           # ไปรษณีย์ 5 หลัก

def validate_register_form(username, email, password, address, phone, postcode):
    if not USERNAME_RE.fullmatch(username):
        return False, "Username ต้องเป็นภาษาอังกฤษล้วนและยาวอย่างน้อย 8 ตัวอักษร"
    if not EMAIL_RE.fullmatch(email):
        return False, "Email ต้องเป็น @gmail.com เท่านั้น"
    if not PASSWORD_RE.fullmatch(password):
        return False, "Password ต้องยาวอย่างน้อย 8 ตัว, เป็นอังกฤษ/ตัวเลข และมีอักขระพิเศษอย่างน้อย 1 ตัว"
    if not address or len(address.strip()) < 3:
        return False, "กรุณากรอกที่อยู่ (ไทยหรืออังกฤษก็ได้)"
    if not PHONE_RE.fullmatch(phone):
        return False, "เบอร์โทรต้องมี 10 หลัก (ตัวเลขเท่านั้น)"
    if not POSTCODE_RE.fullmatch(postcode):
        return False, "รหัสไปรษณีย์ต้องมี 5 หลัก (ตัวเลขเท่านั้น)"
    return True, ""

# -------------------- UI CORE --------------------
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class FullscreenWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)

        # ✅ หน่วง 100ms แล้วค่อยขยายเต็มจอ (จะไม่กระพริบ)
        self.after(100, lambda: self.state("zoomed"))

        # ยังคงปรับขนาดได้ตามปกติ
        self.minsize(1100, 680)

        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.pack(fill="both", expand=True)

        self.frames = {}
        for F in (LoginPage, RegisterPage, ForgotPage):
            frame = F(parent=self.container, controller=self)
            self.frames[F.__name__] = frame
            frame.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.show_frame("LoginPage")


    def show_frame(self, name: str):
        frame = self.frames[name]
        frame.tkraise()
        frame.on_show()

# -------------------- PAGE: LOGIN --------------------
class LoginPage(ctk.CTkFrame):
    def __init__(self, parent, controller: FullscreenWindow):
        super().__init__(parent)
        self.controller = controller

        # background (stretch with window)
        self.bg_label = ctk.CTkLabel(self, text="")
        self.bg_label.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.bg_image = None
        self.bind("<Configure>", self._resize_bg)

        # right card panel
        self.card = ctk.CTkFrame(self, corner_radius=24, fg_color="#111318")  # ดำด้าน โปร่งเล็กน้อย
        self.card.place(relx=0.68, rely=0.12, relwidth=0.28, relheight=0.76)

        # logo
        self.logo_img = ctk.CTkImage(light_image=Image.open(LOGO_PATH), dark_image=Image.open(LOGO_PATH), size=(220, 220))
        self.logo_label = ctk.CTkLabel(self.card, text="", image=self.logo_img)
        self.logo_label.pack(pady=(20, 8))

        self.title_label = ctk.CTkLabel(self.card, text=APP_TITLE, font=ctk.CTkFont(size=30, weight="bold"))
        self.title_label.pack(pady=(0, 10))

        self.email_entry = ctk.CTkEntry(self.card, placeholder_text="Email", height=44)
        self.email_entry.pack(fill="x", padx=24, pady=(6, 6))

        self.password_entry = ctk.CTkEntry(self.card, placeholder_text="Password", show="•", height=44)
        self.password_entry.pack(fill="x", padx=24, pady=(6, 0))

        # forgot link
        forgot_frame = ctk.CTkFrame(self.card, fg_color="transparent")
        forgot_frame.pack(fill="x", padx=24, pady=(4, 10))
        ctk.CTkLabel(forgot_frame, text="").pack(side="left", expand=True)
        self.forgot_btn = ctk.CTkButton(forgot_frame, text="Forgot password?", fg_color="transparent",
                                        hover=False, text_color="#B0B6C3", command=lambda: self.controller.show_frame("ForgotPage"))
        self.forgot_btn.pack(side="right")

        self.login_btn = ctk.CTkButton(self.card, text="Log In", height=46, fg_color=THEME_COLOR_PRIMARY,
                                       command=self.login_action)
        self.login_btn.pack(fill="x", padx=24, pady=(6, 10))

        self.register_btn = ctk.CTkButton(self.card, text="Register", height=46, fg_color=THEME_COLOR_PRIMARY,
                                          command=lambda: self.controller.show_frame("RegisterPage"))
        self.register_btn.pack(fill="x", padx=24)

        # info label
        self.info = ctk.CTkLabel(self.card, text="", text_color="#D16464")
        self.info.pack(pady=8)

    def on_show(self):
        self._resize_bg()

    def _resize_bg(self, event=None):
        # โหลดและปรับขนาดภาพพื้นหลัง
        if os.path.exists(BG_LOGIN_PATH):
            img_raw = Image.open(BG_LOGIN_PATH)
            w = self.winfo_width() if self.winfo_width() > 1 else self.controller.winfo_width()
            h = self.winfo_height() if self.winfo_height() > 1 else self.controller.winfo_height()
            self.bg_image = ctk.CTkImage(light_image=img_raw, dark_image=img_raw, size=(w, h))
            self.bg_label.configure(image=self.bg_image)

    def login_action(self):
        username = self.email_entry.get().strip()   # ช่องนี้ควร rename เป็น username_entry ด้วย
        pw = self.password_entry.get().strip()
        self.info.configure(text="")

        # --- แอดมินล็อกอิน ---
        if username == ADMIN_USERNAME and pw == ADMIN_PASSWORD:
            self.info.configure(text="เข้าสู่ระบบแอดมินสำเร็จ!", text_color="#8BE27B")
            self.after(500, self.open_admin_panel)
            return

        # --- ผู้ใช้ทั่วไป ---
        with get_conn() as conn:
            cur = conn.execute("SELECT username, password_hash FROM users WHERE username=?", (username,))
            row = cur.fetchone()

        if not row:
            self.info.configure(text="ไม่พบบัญชีนี้ในระบบ")
            return

        if hash_password(pw) == row[1]:
            self.info.configure(text="เข้าสู่ระบบสำเร็จ!", text_color="#8BE27B")
            self.after(500, lambda: self._open_store(username))
        else:
            self.info.configure(text="รหัสผ่านไม่ถูกต้อง")


    def _open_store(self, username):
        import subprocess, sys, time
        self.controller.withdraw()
        try:
            subprocess.Popen([sys.executable, "customer_store.py", username])
            time.sleep(0.5)
        finally:
            self.controller.destroy()

    def open_admin_panel(self):
        import subprocess, sys, time
        self.controller.withdraw()  # ซ่อนหน้าหลักก่อน (จะไม่เห็นแว้บตอนเปลี่ยน)
        try:
            subprocess.Popen([sys.executable, "admin_panel.py"])
            time.sleep(0.5)  # รอให้ process ใหม่เริ่มขึ้น
        finally:
            self.controller.destroy()  # ปิดหน้า login อย่างเรียบร้อย



# -------------------- PAGE: REGISTER --------------------
class RegisterPage(ctk.CTkFrame):
    def __init__(self, parent, controller: FullscreenWindow):
        super().__init__(parent)
        self.controller = controller
        self.profile_path = None

        # background
        self.bg_label = ctk.CTkLabel(self, text="")
        self.bg_label.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.bg_image = None
        self.bind("<Configure>", self._resize_bg)

        # center card wide
        self.card = ctk.CTkFrame(self, corner_radius=28, fg_color="#111318")
        self.card.place(relx=0.15, rely=0.08, relwidth=0.70, relheight=0.84)

        # Header: avatar preview + titles
        header = ctk.CTkFrame(self.card, fg_color="transparent")
        header.pack(pady=(20, 10))

        self.preview_img = ctk.CTkImage(light_image=Image.new("RGBA", (400, 400), (55, 55, 55, 255)),
                                dark_image=Image.new("RGBA", (400, 400), (55, 55, 55, 255)),
                                size=(200, 200))
        self.preview_label = ctk.CTkLabel(header, image=self.preview_img, text="")
        self.preview_label.pack()

        ctk.CTkLabel(self.card, text=APP_TITLE, font=ctk.CTkFont(size=30, weight="bold")).pack()
        ctk.CTkLabel(self.card, text="Register", font=ctk.CTkFont(size=22)).pack(pady=(0, 8))

        # Form grid
        form = ctk.CTkFrame(self.card, fg_color="transparent")
        form.pack(fill="x", padx=40, pady=(10, 12))

        self.username_e = ctk.CTkEntry(form, placeholder_text="Username", height=42)
        self.email_e    = ctk.CTkEntry(form, placeholder_text="Email", height=42)
        self.password_e = ctk.CTkEntry(form, placeholder_text="Password", show="•", height=42)
        self.address_e  = ctk.CTkEntry(form, placeholder_text="Address", height=42)
        self.phone_e    = ctk.CTkEntry(form, placeholder_text="Phone", height=42)
        self.post_e     = ctk.CTkEntry(form, placeholder_text="Postcode", height=42)

        # วางแนวตั้งเรียงตามภาพตัวอย่าง
        widgets = [self.username_e, self.email_e, self.password_e, self.address_e, self.phone_e, self.post_e]
        for w in widgets:
            w.pack(fill="x", pady=6)

        # ปุ่มเลือกรูป / ถ่ายรูป
        btn_row2 = ctk.CTkFrame(self.card, fg_color="transparent")
        btn_row2.pack(pady=(6, 2))
        ctk.CTkButton(btn_row2, text="เลือกรูปโปรไฟล์", fg_color="#333741",
                    hover_color="#3E434D", command=self.choose_profile).pack(side="left", padx=10)
        ctk.CTkButton(btn_row2, text="📸 ถ่ายรูปโปรไฟล์", fg_color="#3B82F6",
                    hover_color="#2563EB", command=self.capture_profile).pack(side="left", padx=10)


        # Info
        self.info = ctk.CTkLabel(self.card, text="", text_color="#D16464")
        self.info.pack(pady=6)

        # Buttons
        btn_row = ctk.CTkFrame(self.card, fg_color="transparent")
        btn_row.pack(fill="x", padx=40, pady=(8, 6))

        signup_btn = ctk.CTkButton(btn_row, text="Sign Up", height=46, fg_color=THEME_COLOR_PRIMARY,
                                   command=self.signup_action)
        signup_btn.pack(fill="x", pady=(0, 8))

        back_btn = ctk.CTkButton(btn_row, text="Back", height=46, fg_color="#2B2F36",
                                 command=lambda: self.controller.show_frame("LoginPage"))
        back_btn.pack(fill="x")

    def on_show(self):
        self._resize_bg()

    def _resize_bg(self, event=None):
        if os.path.exists(BG_REGISTER_PATH):
            img_raw = Image.open(BG_REGISTER_PATH)
            w = self.winfo_width() if self.winfo_width() > 1 else self.controller.winfo_width()
            h = self.winfo_height() if self.winfo_height() > 1 else self.controller.winfo_height()
            self.bg_image = ctk.CTkImage(light_image=img_raw, dark_image=img_raw, size=(w, h))
            self.bg_label.configure(image=self.bg_image)

    def choose_profile(self):
        filetypes = [("Images", "*.png;*.jpg;*.jpeg;*.webp;*.bmp")]
        path = filedialog.askopenfilename(title="เลือกภาพโปรไฟล์", filetypes=filetypes)
        if path:
            self.profile_path = path
            img = Image.open(path)
            self.preview_img = ctk.CTkImage(light_image=img, dark_image=img, size=(200, 200))
            self.preview_label.configure(image=self.preview_img)
    
    def capture_profile(self):
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            self.info.configure(text="ไม่พบกล้องบนเครื่อง!", text_color="#D16464")
            return

        self.info.configure(text="กด Space เพื่อถ่ายรูป / ESC หรือปิดหน้าต่างเพื่อยกเลิก", text_color="#B0B6C3")
        window_name = "Capture Profile"
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            cv2.imshow(window_name, frame)

            key = cv2.waitKey(1) & 0xFF
            # ปิดด้วย ESC หรือถ้าหน้าต่างถูกปิด
            if key == 27 or cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
                break

            # ถ่ายรูปด้วย Space bar
            elif key == 32:
                filename = f"profile_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
                save_path = os.path.join(os.getcwd(), filename)
                cv2.imwrite(save_path, frame)
                self.profile_path = save_path
                self.info.configure(text="ถ่ายรูปสำเร็จ!", text_color="#8BE27B")
                cap.release()
                cv2.destroyAllWindows()

                # อัปเดตพรีวิวใน GUI
                from PIL import Image
                img = Image.open(save_path)
                self.preview_img = ctk.CTkImage(light_image=img, dark_image=img, size=(200, 200))
                self.preview_label.configure(image=self.preview_img)
                return

        cap.release()
        cv2.destroyAllWindows()
        self.info.configure(text="ยกเลิกการถ่ายรูป", text_color="#B0B6C3")


    def signup_action(self):
        u = self.username_e.get().strip()
        e = self.email_e.get().strip()
        p = self.password_e.get().strip()
        a = self.address_e.get().strip()
        ph = self.phone_e.get().strip()
        pc = self.post_e.get().strip()

        ok, msg = validate_register_form(u, e, p, a, ph, pc)
        if not ok:
            self.info.configure(text=msg, text_color="#D16464")
            return

        # กันชื่อ admin
        if u.lower() == ADMIN_USERNAME.lower():
            self.info.configure(text="ชื่อนี้สงวนไว้สำหรับแอดมิน", text_color="#D16464")
            return

        try:
            create_user(u, e, p, a, ph, pc, self.profile_path or "")
            self.info.configure(text="สมัครสมาชิกสำเร็จ! กำลังกลับไปหน้า Login...", text_color="#8BE27B")
            self.after(2000, lambda: self.controller.show_frame("LoginPage"))

        except sqlite3.IntegrityError as ex:
            if "users.username" in str(ex):
                self.info.configure(text="Username นี้ถูกใช้แล้ว", text_color="#D16464")
            elif "users.email" in str(ex):
                self.info.configure(text="Email นี้ถูกใช้แล้ว", text_color="#D16464")
            else:
                self.info.configure(text="ไม่สามารถสมัครได้ กรุณาลองใหม่", text_color="#D16464")


# -------------------- PAGE: FORGOT PASSWORD --------------------
class ForgotPage(ctk.CTkFrame):
    def __init__(self, parent, controller: FullscreenWindow):
        super().__init__(parent)
        self.controller = controller

        # background
        self.bg_label = ctk.CTkLabel(self, text="")
        self.bg_label.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.bg_image = None
        self.bind("<Configure>", self._resize_bg)

        # right panel (เหมือน login)
        self.card = ctk.CTkFrame(self, corner_radius=24, fg_color="#111318")
        self.card.place(relx=0.68, rely=0.12, relwidth=0.28, relheight=0.76)

        # logo + title
        self.logo_img = ctk.CTkImage(light_image=Image.open(LOGO_PATH), dark_image=Image.open(LOGO_PATH), size=(200, 200))
        ctk.CTkLabel(self.card, image=self.logo_img, text="").pack(pady=(16, 6))
        ctk.CTkLabel(self.card, text=APP_TITLE, font=ctk.CTkFont(size=30, weight="bold")).pack()
        ctk.CTkLabel(self.card, text="Forgot Password", font=ctk.CTkFont(size=20)).pack(pady=(0, 10))

        # form
        self.user_e  = ctk.CTkEntry(self.card, placeholder_text="Username", height=44)
        self.email_e = ctk.CTkEntry(self.card, placeholder_text="Email", height=44)
        self.pass_e  = ctk.CTkEntry(self.card, placeholder_text="Password", show="•", height=44)
        self.conf_e  = ctk.CTkEntry(self.card, placeholder_text="Confirm Password", show="•", height=44)

        for w in (self.user_e, self.email_e, self.pass_e, self.conf_e):
            w.pack(fill="x", padx=24, pady=6)

        self.info = ctk.CTkLabel(self.card, text="", text_color="#D16464")
        self.info.pack(pady=(2, 4))

        self.reset_btn = ctk.CTkButton(self.card, text="Reset Password", height=46, fg_color=THEME_COLOR_PRIMARY,
                                       command=self.reset_action)
        self.reset_btn.pack(fill="x", padx=24, pady=(6, 8))

        self.back_btn = ctk.CTkButton(self.card, text="Back", height=46, fg_color="#2B2F36",
                                      command=lambda: self.controller.show_frame("LoginPage"))
        self.back_btn.pack(fill="x", padx=24)

    def on_show(self):
        self._resize_bg()

    def _resize_bg(self, event=None):
        if os.path.exists(BG_LOGIN_PATH):
            img_raw = Image.open(BG_LOGIN_PATH)
            w = self.winfo_width() if self.winfo_width() > 1 else self.controller.winfo_width()
            h = self.winfo_height() if self.winfo_height() > 1 else self.controller.winfo_height()
            self.bg_image = ctk.CTkImage(light_image=img_raw, dark_image=img_raw, size=(w, h))
            self.bg_label.configure(image=self.bg_image)

    def reset_action(self):
        u  = self.user_e.get().strip()
        em = self.email_e.get().strip()
        pw = self.pass_e.get().strip()
        cf = self.conf_e.get().strip()

        if not u or not em:
            self.info.configure(text="กรุณากรอก Username และ Email")
            return

        # ตรวจสอบรูปแบบรหัสใหม่ให้ตรงกฎเดียวกับ Register
        if not PASSWORD_RE.fullmatch(pw):
            self.info.configure(text="รูปแบบรหัสผ่านใหม่ไม่ถูกต้อง (≥8 ตัว และมีอักขระพิเศษ ≥1)")
            return
        if pw != cf:
            self.info.configure(text="ยืนยันรหัสผ่านไม่ตรงกัน")
            return

        row = get_user_by_username_email(u, em)
        if not row:
            self.info.configure(text="Username/Email ไม่ตรงกับข้อมูลในระบบ")
            return

        update_password(u, pw)
        self.info.configure(text="รีเซ็ตรหัสผ่านสำเร็จ! กำลังกลับไปหน้า Login...", text_color="#8BE27B")
        self.after(2000, lambda: self.controller.show_frame("LoginPage"))



# -------------------- MAIN --------------------
if __name__ == "__main__":
    app = FullscreenWindow()
    app.mainloop()
