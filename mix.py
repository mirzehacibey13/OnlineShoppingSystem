from datetime import datetime
import hashlib
import sqlite3

DB_NAME = "shop.db"


# --- DATABASE ---
def get_connection():
    return sqlite3.connect(DB_NAME)


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'customer'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            discount_applied REAL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (id),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    """)

    cursor.execute("SELECT id FROM users WHERE username = 'admin'")
    if not cursor.fetchone():
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("admin", hash_password("admin123"), "admin"),
        )

    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] == 0:
        sample_products = [
            ("Lenovo ThinkPad E15", "Elektronika", 1650.0, 5),
            ("Logitech MX Master 3S", "Aksesuar", 195.0, 12),
            ("Samsung 27 Monitor", "Elektronika", 520.0, 8),
            ("Mexaniki Klaviatura", "Aksesuar", 130.0, 15),
            ("Sony WH-1000XM5 Qulaqliq", "Audio", 680.0, 6),
        ]
        cursor.executemany(
            "INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)",
            sample_products,
        )

    conn.commit()
    conn.close()


# --- MODELS ---
class User:
    def __init__(self, user_id: int, username: str, role: str):
        self.id = user_id
        self.username = username
        self.role = role


class Product:
    def __init__(self, product_id: int, name: str, category: str, price: float, stock: int):
        self.id = product_id
        self.name = name
        self.category = category
        self.price = price
        self.stock = stock

    def __str__(self):
        return f"[{self.id}] {self.name} ({self.category}) — {self.price:.2f} AZN | Stok: {self.stock}"


class Cart:
    def __init__(self):
        self.items = {}

    def add_item(self, product: Product, quantity: int):
        if quantity <= 0:
            print("Xəta: Say 0-dan böyük olmalıdır.")
            return
        current_qty = self.items[product.id]["quantity"] if product.id in self.items else 0
        if current_qty + quantity > product.stock:
            print(f"Xəta: Stokda kifayət qədər məhsul yoxdur (Mövcud: {product.stock}).")
            return

        if product.id in self.items:
            self.items[product.id]["quantity"] += quantity
        else:
            self.items[product.id] = {"product": product, "quantity": quantity}
        print(f"'{product.name}' ({quantity} ədəd) səbətə əlavə edildi.")

    def remove_item(self, product_id: int):
        if product_id in self.items:
            removed = self.items.pop(product_id)
            print(f"'{removed['product'].name}' səbətdən silindi.")
        else:
            print("Bu məhsul səbətdə yoxdur.")

    def get_total(self) -> float:
        return sum(item["product"].price * item["quantity"] for item in self.items.values())

    def clear(self):
        self.items.clear()

    def show(self):
        if not self.items:
            print("\nSəbətiniz boşdur.")
            return
        print("\n--- SƏBƏTİNİZ ---")
        for item in self.items.values():
            p = item["product"]
            q = item["quantity"]
            print(f"[{p.id}] {p.name} x {q} = {p.price * q:.2f} AZN")
        print(f"Ümumi məbləğ: {self.get_total():.2f} AZN")


# --- SERVICES ---
PROMO_CODES = {
    "UNI10": 0.10,
    "VIP20": 0.20,
}


def register_user(username: str, password: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, 'customer')",
            (username, hash_password(password)),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def login_user(username: str, password: str) -> User | None:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, username, role FROM users WHERE username = ? AND password = ?",
        (username, hash_password(password)),
    )
    row = cursor.fetchone()
    conn.close()
    return User(row[0], row[1], row[2]) if row else None


def get_all_products(search_term: str = "") -> list[Product]:
    conn = get_connection()
    cursor = conn.cursor()
    if search_term:
        pattern = f"%{search_term.lower()}%"
        cursor.execute(
            "SELECT id, name, category, price, stock FROM products WHERE LOWER(name) LIKE ? OR LOWER(category) LIKE ?",
            (pattern, pattern),
        )
    else:
        cursor.execute("SELECT id, name, category, price, stock FROM products ORDER BY id")
    rows = cursor.fetchall()
    conn.close()
    return [Product(*row) for row in rows]


def get_product_by_id(product_id: int) -> Product | None:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, name, category, price, stock FROM products WHERE id = ?",
        (product_id,),
    )
    row = cursor.fetchone()
    conn.close()
    return Product(*row) if row else None


def checkout(user: User, cart: Cart, promo_code: str = ""):
    if not cart.items:
        print("Səbət boşdur!")
        return

    subtotal = cart.get_total()
    discount_rate = PROMO_CODES.get(promo_code.upper(), 0.0)
    discount_amount = subtotal * discount_rate
    final_total = subtotal - discount_amount

    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute(
        "INSERT INTO orders (user_id, total_amount, discount_applied, created_at) VALUES (?, ?, ?, ?)",
        (user.id, final_total, discount_amount, now),
    )
    order_id = cursor.lastrowid

    for item in cart.items.values():
        p = item["product"]
        q = item["quantity"]
        cursor.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
            (order_id, p.id, q, p.price),
        )
        cursor.execute(
            "UPDATE products SET stock = stock - ? WHERE id = ?",
            (q, p.id),
        )

    conn.commit()
    conn.close()
    cart.clear()

    print(f"\nSifariş #{order_id} uğurla təsdiqləndi!")
    if discount_amount > 0:
        print(f"Endirim: -{discount_amount:.2f} AZN ({int(discount_rate * 100)}%)")
    print(f"Ödənilən məbləğ: {final_total:.2f} AZN")


def get_user_orders(user_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, total_amount, discount_applied, created_at FROM orders WHERE user_id = ? ORDER BY id DESC",
        (user_id,),
    )
    rows = cursor.fetchall()
    conn.close()
    return rows


def add_product(name: str, category: str, price: float, stock: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)",
        (name, category, price, stock),
    )
    conn.commit()
    conn.close()


def update_product_stock(product_id: int, new_stock: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE products SET stock = ? WHERE id = ?", (new_stock, product_id))
    conn.commit()
    conn.close()


def get_all_orders_summary():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT o.id, u.username, o.total_amount, o.created_at
        FROM orders o
        JOIN users u ON o.user_id = u.id
        ORDER BY o.id DESC
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows


# --- APP MENUS ---
def customer_menu(user):
    cart = Cart()
    while True:
        print(f"\n=== MÜŞTƏRİ PANELİ ({user.username}) ===")
        print("1. Bütün məhsullara bax")
        print("2. Məhsul axtar (ad və ya kateqoriya)")
        print("3. Səbətə məhsul əlavə et")
        print("4. Səbətə bax / Məhsul sil")
        print("5. Sifarişi rəsmiləşdir (Checkout)")
        print("6. Sifariş tarixçəm")
        print("0. Çıxış (Logout)")

        choice = input("Seçiminiz: ").strip()

        if choice == "1":
            print("\n--- MƏHSULLAR ---")
            for p in get_all_products():
                print(p)

        elif choice == "2":
            term = input("Axtarış sözü: ").strip()
            results = get_all_products(term)
            if results:
                for p in results:
                    print(p)
            else:
                print("Heç nə tapılmadı.")

        elif choice == "3":
            try:
                pid = int(input("Məhsul ID: "))
                qty = int(input("Say: "))
                product = get_product_by_id(pid)
                if product:
                    cart.add_item(product, qty)
                else:
                    print("Məhsul tapılmadı.")
            except ValueError:
                print("Zəhmət olmasa rəqəm daxil edin.")

        elif choice == "4":
            cart.show()
            if cart.items:
                rem = input("Silmək istədiyiniz məhsul ID (və ya Enter): ").strip()
                if rem.isdigit():
                    cart.remove_item(int(rem))

        elif choice == "5":
            cart.show()
            if cart.items:
                promo = input("Promo kod (məs: UNI10, yoxdursa Enter): ").strip()
                checkout(user, cart, promo)

        elif choice == "6":
            orders = get_user_orders(user.id)
            if not orders:
                print("Hələ sifarişiniz yoxdur.")
            else:
                print("\n--- SİFARİŞ TARİXÇƏSİ ---")
                for o in orders:
                    print(f"Sifariş #{o[0]} | Məbləğ: {o[1]:.2f} AZN | Endirim: {o[2]:.2f} AZN | Tarix: {o[3]}")

        elif choice == "0":
            break
        else:
            print("Yanlış seçim.")


def admin_menu(user):
    while True:
        print(f"\n=== ADMİN PANELİ ({user.username}) ===")
        print("1. Məhsullara bax")
        print("2. Yeni məhsul əlavə et")
        print("3. Məhsul stokunu yenilə")
        print("4. Bütün sifarişlər və ümumi gəlir")
        print("0. Çıxış (Logout)")

        choice = input("Seçiminiz: ").strip()

        if choice == "1":
            for p in get_all_products():
                print(p)

        elif choice == "2":
            try:
                name = input("Məhsulun adı: ").strip()
                category = input("Kateqoriya: ").strip()
                price = float(input("Qiymət (AZN): "))
                stock = int(input("Stok sayı: "))
                add_product(name, category, price, stock)
                print("Məhsul əlavə edildi.")
            except ValueError:
                print("Qiymət və ya stok düzgün formatda deyil.")

        elif choice == "3":
            try:
                pid = int(input("Məhsul ID: "))
                stock = int(input("Yeni stok sayı: "))
                update_product_stock(pid, stock)
                print("Stok yeniləndi.")
            except ValueError:
                print("Rəqəm daxil edin.")

        elif choice == "4":
            orders = get_all_orders_summary()
            if not orders:
                print("Sistemdə sifariş yoxdur.")
            else:
                total_revenue = sum(o[2] for o in orders)
                print("\n--- BÜTÜN SİFARİŞLƏR ---")
                for o in orders:
                    print(f"Sifariş #{o[0]} | Müştəri: {o[1]} | Məbləğ: {o[2]:.2f} AZN | Tarix: {o[3]}")
                print(f"Ümumi Gəlir: {total_revenue:.2f} AZN")

        elif choice == "0":
            break
        else:
            print("Yanlış seçim.")


def main():
    init_db()
    while True:
        print("\n=== ONLAYN MAĞAZA SİSTEMİ ===")
        print("1. Daxil ol (Login)")
        print("2. Qeydiyyat (Register)")
        print("0. Proqramdan çıx")

        choice = input("Seçiminiz: ").strip()

        if choice == "1":
            username = input("İstifadəçi adı: ").strip()
            password = input("Şifrə: ").strip()
            user = login_user(username, password)
            if user:
                if user.role == "admin":
                    admin_menu(user)
                else:
                    customer_menu(user)
            else:
                print("İstifadəçi adı və ya şifrə yanlışdır.")

        elif choice == "2":
            username = input("Yeni istifadəçi adı: ").strip()
            password = input("Yeni şifrə: ").strip()
            if register_user(username, password):
                print("Qeydiyyat uğurludur! İndi daxil ola bilərsiniz.")
            else:
                print("Bu istifadəçi adı artıq mövcuddur.")

        elif choice == "0":
            print("Sağ olun!")
            break
        else:
            print("Yanlış seçim.")


if __name__ == "__main__":
    main()