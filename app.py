import os
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from db import (
    MYSQL_DATABASE,
    SQLSERVER_DATABASE,
    get_connection,
    initialize_database,
)
from payments import make_vietqr_data_uri


load_dotenv()


app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.secret_key = os.environ.get("PETSHOP_SECRET_KEY") or secrets.token_hex(32)
app.config["DATABASE_TYPE"] = os.environ.get("PETSHOP_DB_TYPE", "sqlite").lower()
if app.config["DATABASE_TYPE"] == "mysql":
    app.config["DATABASE"] = MYSQL_DATABASE
elif app.config["DATABASE_TYPE"] == "sqlite":
    app.config["DATABASE"] = os.environ.get(
        "PETSHOP_DATABASE",
        os.path.join(app.instance_path, "petshop.db"),
    )
elif app.config["DATABASE_TYPE"] == "sqlserver":
    app.config["DATABASE"] = SQLSERVER_DATABASE
else:
    raise ValueError("PETSHOP_DB_TYPE must be 'sqlite', 'mysql', or 'sqlserver'")
os.makedirs(app.instance_path, exist_ok=True)
initialize_database(app.config["DATABASE"])

CATEGORIES = {
    "pet": "Thú cưng",
    "food": "Thức ăn",
    "accessory": "Phụ kiện",
}
PET_TYPES = {
    "dog": "Chó",
    "cat": "Mèo",
    "rodent": "Chuột",
    "squirrel": "Sóc",
    "hedgehog": "Nhím",
}
PRODUCT_SUBCATEGORIES = {
    "food": {
        "cat-food": "Thức ăn cho mèo",
        "dog-food": "Thức ăn cho chó",
        "small-pet-food": "Thức ăn cho thú nhỏ",
        "wet-food": "Pate & thức ăn ướt",
    },
    "accessory": {
        "collars-leashes": "Vòng cổ & dây dắt",
        "beds": "Giường & đệm nằm",
        "toys": "Đồ chơi",
        "bowls": "Bát ăn & bình nước",
        "cages-carriers": "Lồng & túi vận chuyển",
    },
}
ORDER_STATUSES = {
    "pending": "Chờ xác nhận",
    "confirmed": "Đã xác nhận",
    "completed": "Hoàn tất",
    "cancelled": "Đã hủy",
}
PAYMENT_METHODS = {
    "cash_on_delivery": "Thanh toán khi nhận hàng",
    "bank_transfer": "Chuyển khoản ngân hàng",
    "cash_at_store": "Tiền mặt tại cửa hàng",
}
BANK_TRANSFER_METHODS = {
    "account": "Chuyển khoản theo số tài khoản",
    "qr": "Quét mã QR ngân hàng",
}


def bank_transfer_details(amount=None, note=None):
    bank_name = os.environ.get("PETSHOP_BANK_NAME", "").strip()
    bank_bin = os.environ.get("PETSHOP_BANK_BIN", "").strip()
    account_number = os.environ.get("PETSHOP_BANK_ACCOUNT", "").strip()
    account_name = os.environ.get("PETSHOP_BANK_ACCOUNT_NAME", "").strip()
    if not all((bank_name, bank_bin, account_number, account_name)):
        return None
    return {
        "bank_name": bank_name,
        "bank_bin": bank_bin,
        "account_number": account_number,
        "account_name": account_name,
        "qr_data_uri": make_vietqr_data_uri(
            bank_bin,
            account_number,
            account_name,
            amount=amount,
            note=note,
        ),
    }


def db_connection():
    return get_connection(app.config["DATABASE"])


def customer_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        if session.get("role") != "customer":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        if session.get("role") not in ("admin", "staff"):
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        if session.get("role") != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def safe_next_url(target):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("home")


def role_landing_endpoint(role):
    if role in ("admin", "staff"):
        return "admin_dashboard"
    if role == "customer":
        return "my_orders"
    return "home"


@app.template_filter("vnd")
def format_vnd(value):
    return f"{float(value or 0):,.0f} ₫".replace(",", ".")


@app.template_filter("product_image")
def get_product_image(product):
    image_url = product["image_url"]
    if image_url:
        return image_url

    category = product["category"]
    if category == "pet":
        pet_type = product["pet_type"]
        image = {
            "cat": "cat.jpg",
            "rodent": "hamster.svg",
            "squirrel": "squirrel.svg",
            "hedgehog": "hedgehog.svg",
        }.get(pet_type, "dog.jpg")
    elif category == "food":
        subcategory = product["subcategory"]
        image = (
            "cat-wet-food.png"
            if subcategory == "wet-food"
            else "cat-kibble.jpg"
            if subcategory == "cat-food"
            else "pet-feeder.jpg"
        )
    else:
        subcategory = product["subcategory"]
        image = {
            "beds": "pet-bed.jpg",
            "toys": "cat-toy.svg",
            "bowls": "pet-bowls.svg",
            "cages-carriers": "cat-carrier.svg",
            "collars-leashes": "pet-collar-dog.jpg",
        }.get(subcategory, "pet-collar-dog.jpg")
    return url_for("static", filename=f"images/{image}")


def validate_product_image(value):
    image_url = value.strip()
    if not image_url:
        return ""

    parsed = urlsplit(image_url)
    if (
        parsed.scheme == ""
        and not parsed.netloc
        and parsed.path.startswith("/static/images/")
        and ".." not in parsed.path.split("/")
        and "\\" not in parsed.path
    ):
        return image_url
    if (
        parsed.scheme == "https"
        and parsed.netloc
        and not parsed.username
        and not parsed.password
    ):
        return image_url
    raise ValueError("Ảnh phải là đường dẫn /static/images/... hoặc URL HTTPS.")


@app.context_processor
def inject_store_context():
    cart = session.get("cart", {})
    completed_appointments = 0
    if session.get("role") == "customer" and session.get("user_id"):
        connection = db_connection()
        completed_appointments = connection.execute(
            """
            SELECT COUNT(*)
            FROM appointments a
            JOIN customers c ON c.id = a.customer_id
            WHERE c.user_id = ? AND a.status = 'completed'
            """,
            (session["user_id"],),
        ).fetchone()[0]
        connection.close()
    brand_name = os.environ.get("PETSHOP_BRAND", "Hana Pet House")
    default_phone = "0397443134"
    phone = os.environ.get("PETSHOP_PHONE", default_phone)
    phone_digits = "".join(character for character in phone if character.isdigit())
    phone_href = (
        "+84" + phone_digits[1:]
        if phone_digits.startswith("0")
        else "+" + phone_digits
        if phone_digits.startswith("84")
        else phone_digits
    )
    phone_display = os.environ.get(
        "PETSHOP_PHONE_DISPLAY",
        " ".join((phone_digits[:4], phone_digits[4:7], phone_digits[7:]))
        if len(phone_digits) == 10
        else phone,
    )
    return {
        "cart_count": sum(int(quantity) for quantity in cart.values()),
        "categories": CATEGORIES,
        "pet_types": PET_TYPES,
        "product_subcategories": PRODUCT_SUBCATEGORIES,
        "order_statuses": ORDER_STATUSES,
        "current_user": session.get("username"),
        "current_role": session.get("role"),
        "completed_appointments": completed_appointments,
        "current_year": datetime.now().year,
        "store_brand": brand_name,
        "store_short_name": os.environ.get("PETSHOP_SHORT_BRAND", "Hana"),
        "store_tagline": os.environ.get(
            "PETSHOP_TAGLINE", "A Little Home Full of Love"
        ),
        "store_address": os.environ.get(
            "PETSHOP_ADDRESS", "80 Xuân Phương - Bắc Từ Liêm - Hà Nội"
        ),
        "store_phone": phone,
        "store_phone_href": phone_href,
        "store_phone_display": phone_display,
        "store_email": os.environ.get("PETSHOP_EMAIL", "vuh14110@gmail.com"),
        "store_hours": os.environ.get(
            "PETSHOP_HOURS", "07:00–22:00 mỗi ngày"
        ),
    }


@app.route("/")
def home():
    connection = db_connection()
    products = connection.execute(
        "SELECT * FROM products WHERE active = 1 ORDER BY id DESC LIMIT 6"
    ).fetchall()
    services = connection.execute(
        "SELECT * FROM services WHERE active = 1 ORDER BY id LIMIT 3"
    ).fetchall()
    connection.close()
    return render_template("store/home.html", products=products, services=services)


@app.route("/products")
def product_catalog():
    category = request.args.get("category", "").strip()
    pet_type = request.args.get("pet_type", "").strip()
    subcategory = request.args.get("subcategory", "").strip()
    search = request.args.get("q", "").strip()
    sort = request.args.get("sort", "featured").strip()
    query = "SELECT * FROM products WHERE active = 1"
    params = []
    if category in CATEGORIES:
        query += " AND category = ?"
        params.append(category)
    if category == "pet" and pet_type in PET_TYPES:
        query += " AND pet_type = ?"
        params.append(pet_type)
    elif category in PRODUCT_SUBCATEGORIES and subcategory in PRODUCT_SUBCATEGORIES[category]:
        query += " AND subcategory = ?"
        params.append(subcategory)
    if search:
        query += " AND (name LIKE ? OR description LIKE ?)"
        params.extend((f"%{search}%", f"%{search}%"))
    sort_options = {
        "featured": "category, name",
        "newest": "id DESC",
        "price-low": "price ASC",
        "price-high": "price DESC",
        "name": "name ASC",
    }
    query += " ORDER BY " + sort_options.get(sort, sort_options["featured"])
    connection = db_connection()
    products = connection.execute(query, params).fetchall()
    connection.close()
    return render_template(
        "store/products.html",
        products=products,
        selected_sort=sort if sort in sort_options else "featured",
        selected_category=category,
        selected_pet_type=pet_type if category == "pet" and pet_type in PET_TYPES else "",
        selected_subcategory=(
            subcategory
            if category in PRODUCT_SUBCATEGORIES
            and subcategory in PRODUCT_SUBCATEGORIES[category]
            else ""
        ),
        search=search,
    )


@app.route("/products/<int:product_id>")
def product_detail(product_id):
    connection = db_connection()
    product = connection.execute(
        "SELECT * FROM products WHERE id = ? AND active = 1",
        (product_id,),
    ).fetchone()
    connection.close()
    if not product:
        abort(404)
    return render_template("store/product_detail.html", product=product)


@app.post("/cart/add/<int:product_id>")
def add_to_cart(product_id):
    connection = db_connection()
    product = connection.execute(
        "SELECT id, name, stock FROM products WHERE id = ? AND active = 1",
        (product_id,),
    ).fetchone()
    connection.close()
    if not product:
        abort(404)
    if product["stock"] < 1:
        flash("Sản phẩm hiện đã hết hàng.", "error")
        return redirect(request.referrer or url_for("product_catalog"))

    cart = session.get("cart", {})
    key = str(product_id)
    new_quantity = int(cart.get(key, 0)) + 1
    if new_quantity > product["stock"]:
        flash("Số lượng trong giỏ đã đạt tồn kho hiện có.", "error")
    else:
        cart[key] = new_quantity
        session["cart"] = cart
        flash(f"Đã thêm {product['name']} vào giỏ hàng.", "success")
    return redirect(request.referrer or url_for("product_catalog"))


@app.route("/cart")
def cart():
    cart_items = []
    total = 0
    cart_data = session.get("cart", {})
    if cart_data:
        identifiers = []
        for key in cart_data:
            try:
                identifiers.append(int(key))
            except (TypeError, ValueError):
                continue
        if identifiers:
            placeholders = ",".join("?" for _ in identifiers)
            connection = db_connection()
            products = connection.execute(
                f"SELECT * FROM products WHERE active = 1 AND id IN ({placeholders})",
                identifiers,
            ).fetchall()
            connection.close()
            for product in products:
                quantity = min(
                    int(cart_data.get(str(product["id"]), 1)),
                    product["stock"],
                )
                if quantity:
                    subtotal = quantity * product["price"]
                    total += subtotal
                    cart_items.append(
                        {"product": product, "quantity": quantity, "subtotal": subtotal}
                    )
    return render_template("store/cart.html", items=cart_items, total=total)


@app.post("/cart/update")
def update_cart():
    cart_data = session.get("cart", {})
    for key, value in request.form.items():
        if not key.startswith("quantity_"):
            continue
        product_id = key.removeprefix("quantity_")
        try:
            quantity = int(value)
        except ValueError:
            flash("Số lượng phải là số nguyên.", "error")
            return redirect(url_for("cart"))
        if quantity <= 0:
            cart_data.pop(product_id, None)
            continue
        connection = db_connection()
        product = connection.execute(
            "SELECT stock FROM products WHERE id = ? AND active = 1",
            (product_id,),
        ).fetchone()
        connection.close()
        if not product:
            cart_data.pop(product_id, None)
        elif quantity > product["stock"]:
            flash("Số lượng yêu cầu vượt quá tồn kho.", "error")
            return redirect(url_for("cart"))
        else:
            cart_data[product_id] = quantity
    session["cart"] = cart_data
    flash("Đã cập nhật giỏ hàng.", "success")
    return redirect(url_for("cart"))


@app.post("/cart/remove/<int:product_id>")
def remove_from_cart(product_id):
    cart_data = session.get("cart", {})
    cart_data.pop(str(product_id), None)
    session["cart"] = cart_data
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    if request.method == "GET":
        if not session.get("cart"):
            flash("Giỏ hàng của bạn đang trống.", "error")
            return redirect(url_for("product_catalog"))
        defaults = {"name": session.get("name", ""), "phone": "", "address": ""}
        if session.get("user_id"):
            connection = db_connection()
            customer = connection.execute(
                """
                SELECT u.name, u.phone, c.address
                FROM users u
                LEFT JOIN customers c ON c.user_id = u.id
                WHERE u.id = ?
                LIMIT 1
                """,
                (session["user_id"],),
            ).fetchone()
            connection.close()
            if customer:
                defaults = {
                    "name": customer["name"] or "",
                    "phone": customer["phone"] or "",
                    "address": customer["address"] or "",
                }
        return render_template(
            "store/checkout.html",
            defaults=defaults,
            payment_methods=PAYMENT_METHODS,
            bank_transfer_methods=BANK_TRANSFER_METHODS,
            bank_details=bank_transfer_details(),
        )

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()
    payment_method = request.form.get("payment_method", "cash_on_delivery")
    bank_transfer_method = request.form.get("bank_transfer_method", "account")
    if not name or not phone or not address:
        flash("Vui lòng điền đầy đủ họ tên, số điện thoại và địa chỉ.", "error")
        return redirect(url_for("checkout"))
    if payment_method not in PAYMENT_METHODS:
        flash("Phương thức thanh toán không hợp lệ.", "error")
        return redirect(url_for("checkout"))
    if payment_method == "bank_transfer" and bank_transfer_method not in BANK_TRANSFER_METHODS:
        flash("Vui lòng chọn cách chuyển khoản hợp lệ.", "error")
        return redirect(url_for("checkout"))
    if payment_method == "bank_transfer" and not bank_transfer_details():
        flash("Cửa hàng chưa cấu hình thông tin nhận chuyển khoản.", "error")
        return redirect(url_for("checkout"))
    if payment_method != "bank_transfer":
        bank_transfer_method = "account"

    cart_data = session.get("cart", {})
    if not cart_data:
        flash("Giỏ hàng của bạn đang trống.", "error")
        return redirect(url_for("product_catalog"))

    connection = db_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        items = []
        total = 0
        for product_key, quantity in cart_data.items():
            try:
                product_id = int(product_key)
                quantity = int(quantity)
            except (TypeError, ValueError):
                raise ValueError("Giỏ hàng không hợp lệ.")
            product = connection.execute(
                "SELECT * FROM products WHERE id = ? AND active = 1",
                (product_id,),
            ).fetchone()
            if not product or quantity < 1 or quantity > product["stock"]:
                raise ValueError("Tồn kho vừa thay đổi. Vui lòng kiểm tra lại giỏ hàng.")
            total += quantity * product["price"]
            items.append((product, quantity))

        customer = connection.execute(
            "SELECT id FROM customers WHERE phone = ? LIMIT 1", (phone,)
        ).fetchone()
        if customer:
            customer_id = customer["id"]
            connection.execute(
                "UPDATE customers SET name = ?, address = ? WHERE id = ?",
                (name, address, customer_id),
            )
        else:
            cursor = connection.execute(
                "INSERT INTO customers (user_id, name, phone, address) VALUES (?, ?, ?, ?)",
                (session.get("user_id"), name, phone, address),
            )
            customer_id = cursor.lastrowid

        cursor = connection.execute(
            """
            INSERT INTO orders
                (customer_id, user_id, customer_name, phone, address,
                 payment_method, bank_transfer_method, total)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                session.get("user_id"),
                name,
                phone,
                address,
                payment_method,
                bank_transfer_method,
                total,
            ),
        )
        order_id = cursor.lastrowid
        for product, quantity in items:
            connection.execute(
                """
                INSERT INTO order_items
                    (order_id, product_id, product_name, quantity, unit_price)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, product["id"], product["name"], quantity, product["price"]),
            )
            connection.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ?",
                (quantity, product["id"]),
            )
            connection.execute(
                """
                INSERT INTO stock_movements
                    (product_id, user_id, movement_type, quantity, note)
                VALUES (?, ?, 'out', ?, ?)
                """,
                (product["id"], session.get("user_id"), quantity, f"Đơn hàng #{order_id}"),
            )
        connection.commit()
    except ValueError as error:
        connection.rollback()
        connection.close()
        flash(str(error), "error")
        return redirect(url_for("cart"))
    except Exception:
        connection.rollback()
        connection.close()
        raise
    connection.close()
    session["cart"] = {}
    transfer_note = name.encode("utf-8")[:25].decode("utf-8", errors="ignore")
    return render_template(
        "store/order_success.html",
        order_id=order_id,
        total=total,
        payment_method=payment_method,
        bank_transfer_method=bank_transfer_method,
        bank_transfer_methods=BANK_TRANSFER_METHODS,
        bank_details=(
            bank_transfer_details(amount=total, note=transfer_note)
            if payment_method == "bank_transfer"
            else None
        ),
        transfer_note=transfer_note,
    )


@app.route("/services")
def services():
    connection = db_connection()
    service_list = connection.execute(
        "SELECT * FROM services WHERE active = 1 ORDER BY id"
    ).fetchall()
    connection.close()
    return render_template("store/services.html", services=service_list)


@app.route("/contact", methods=["GET", "POST"])
def contact():
    defaults = {
        "sender_name": session.get("name", ""),
        "phone": "",
        "message": "",
    }
    if session.get("user_id"):
        connection = db_connection()
        user = connection.execute(
            "SELECT name, phone FROM users WHERE id = ?", (session["user_id"],)
        ).fetchone()
        connection.close()
        if user:
            defaults["sender_name"] = user["name"]
            defaults["phone"] = user["phone"]

    if request.method == "GET":
        return render_template("store/contact.html", form_data=defaults)

    form_data = {
        "sender_name": request.form.get("sender_name", "").strip(),
        "phone": request.form.get("phone", "").strip(),
        "message": request.form.get("message", "").strip(),
    }
    if (
        not form_data["sender_name"]
        or len(form_data["sender_name"]) > 100
        or not form_data["phone"]
        or len(form_data["phone"]) > 30
        or not form_data["message"]
        or len(form_data["message"]) > 2000
    ):
        return (
            render_template(
                "store/contact.html",
                form_data=form_data,
                error="Vui lòng nhập họ tên, số điện thoại và tin nhắn (tối đa 2.000 ký tự).",
            ),
            400,
        )

    connection = db_connection()
    connection.execute(
        """
        INSERT INTO customer_messages (user_id, sender_name, phone, message)
        VALUES (?, ?, ?, ?)
        """,
        (
            session.get("user_id"),
            form_data["sender_name"],
            form_data["phone"],
            form_data["message"],
        ),
    )
    connection.commit()
    connection.close()
    return render_template(
        "store/contact.html",
        form_data=form_data,
        auto_reply=(
            f'Tin nhắn của bạn: “{form_data["message"]}”. '
            "Hana Pet House đã nhận được và sẽ liên hệ lại với bạn sớm."
        ),
    )


@app.post("/api/contact/messages")
def send_chat_message():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Dữ liệu tin nhắn không hợp lệ."}, 400

    sender_name = data.get("sender_name", "")
    phone = data.get("phone", "")
    message = data.get("message", "")
    if not all(isinstance(value, str) for value in (sender_name, phone, message)):
        return {"error": "Vui lòng nhập đúng thông tin liên hệ."}, 400

    sender_name = sender_name.strip()
    phone = phone.strip()
    message = message.strip()
    conversation_token = data.get("conversation_token", "")
    if not isinstance(conversation_token, str) or len(conversation_token) > 100:
        return {"error": "Phiên trò chuyện không hợp lệ."}, 400
    conversation_token = conversation_token.strip()
    if (
        not sender_name
        or len(sender_name) > 100
        or not phone
        or len(phone) > 30
        or not message
        or len(message) > 2000
    ):
        return {
            "error": "Vui lòng nhập họ tên, số điện thoại và tin nhắn (tối đa 2.000 ký tự)."
        }, 400

    connection = db_connection()
    if conversation_token:
        existing_conversation = connection.execute(
            """
            SELECT id FROM customer_messages
            WHERE conversation_token = ? AND phone = ?
            LIMIT 1
            """,
            (conversation_token, phone),
        ).fetchone()
        if not existing_conversation:
            connection.close()
            return {"error": "Không tìm thấy cuộc trò chuyện này."}, 403
    else:
        conversation_token = secrets.token_urlsafe(32)
    connection.execute(
        """
        INSERT INTO customer_messages
            (user_id, sender_name, phone, message, conversation_token)
        VALUES (?, ?, ?, ?, ?)
        """,
        (session.get("user_id"), sender_name, phone, message, conversation_token),
    )
    connection.commit()
    connection.close()
    return {
        "conversation_token": conversation_token,
        "reply": (
            f'Tin nhắn của bạn: “{message}”. '
            f"{app.config.get('STORE_BRAND', os.environ.get('PETSHOP_BRAND', 'Hana Pet House'))} "
            "đã nhận được và sẽ liên hệ lại với bạn sớm."
        )
    }


@app.get("/api/contact/replies")
def get_chat_replies():
    conversation_token = request.args.get("token", "").strip()
    if not conversation_token or len(conversation_token) > 100:
        return {"error": "Phiên trò chuyện không hợp lệ."}, 400

    connection = db_connection()
    replies = connection.execute(
        """
        SELECT id, staff_reply FROM customer_messages
        WHERE conversation_token = ? AND staff_reply != ''
        ORDER BY id
        """,
        (conversation_token,),
    ).fetchall()
    connection.close()
    return {
        "replies": [
            {"id": row["id"], "message": row["staff_reply"]} for row in replies
        ]
    }


@app.route("/appointments/new", methods=["GET", "POST"])
def book_appointment():
    connection = db_connection()
    service_list = connection.execute(
        "SELECT * FROM services WHERE active = 1 ORDER BY name"
    ).fetchall()
    if request.method == "GET":
        connection.close()
        return render_template(
            "store/booking.html",
            services=service_list,
            now=datetime.now().strftime("%Y-%m-%dT%H:%M"),
        )

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    pet_name = request.form.get("pet_name", "").strip()
    service_id = request.form.get("service_id", "").strip()
    appointment_date = request.form.get("appointment_at", "").strip()
    note = request.form.get("note", "").strip()
    try:
        selected_date = datetime.fromisoformat(appointment_date)
        service_id = int(service_id)
    except (TypeError, ValueError):
        connection.close()
        flash("Vui lòng chọn dịch vụ và thời gian hẹn hợp lệ.", "error")
        return redirect(url_for("book_appointment"))
    if not name or not phone or not pet_name or selected_date < datetime.now():
        connection.close()
        flash("Vui lòng điền đủ thông tin và chọn thời gian trong tương lai.", "error")
        return redirect(url_for("book_appointment"))
    service = connection.execute(
        "SELECT id FROM services WHERE id = ? AND active = 1", (service_id,)
    ).fetchone()
    if not service:
        connection.close()
        flash("Dịch vụ đã chọn hiện không khả dụng.", "error")
        return redirect(url_for("book_appointment"))
    logged_in_user_id = session.get("user_id")
    customer = None
    if logged_in_user_id:
        customer = connection.execute(
            "SELECT id FROM customers WHERE user_id = ? LIMIT 1",
            (logged_in_user_id,),
        ).fetchone()
    if not customer:
        customer = connection.execute(
            """
            SELECT id FROM customers
            WHERE phone = ? AND (user_id IS NULL OR user_id = ?)
            LIMIT 1
            """,
            (phone, logged_in_user_id),
        ).fetchone()
    if customer:
        customer_id = customer["id"]
        connection.execute(
            """
            UPDATE customers
            SET name = ?, phone = ?, user_id = ?
            WHERE id = ?
            """,
            (name, phone, logged_in_user_id, customer_id),
        )
    else:
        customer_cursor = connection.execute(
            "INSERT INTO customers (user_id, name, phone) VALUES (?, ?, ?)",
            (logged_in_user_id, name, phone),
        )
        customer_id = customer_cursor.lastrowid
    connection.execute(
        """
        INSERT INTO appointments
            (customer_id, service_id, customer_name, phone, pet_name, appointment_at, note)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            customer_id,
            service_id,
            name,
            phone,
            pet_name,
            selected_date.strftime("%Y-%m-%d %H:%M"),
            note,
        ),
    )
    connection.commit()
    connection.close()
    flash("Đã gửi yêu cầu đặt lịch. Cửa hàng sẽ liên hệ xác nhận.", "success")
    return redirect(url_for("home"))


@app.route("/my-orders")
@customer_required
def my_orders():
    connection = db_connection()
    orders = connection.execute(
        """
        SELECT * FROM orders
        WHERE user_id = ?
        ORDER BY id DESC
        """,
        (session["user_id"],),
    ).fetchall()
    order_rows = []
    for order in orders:
        order_data = dict(order)
        items = connection.execute(
            "SELECT product_name, quantity FROM order_items WHERE order_id = ? ORDER BY id",
            (order["id"],),
        ).fetchall()
        order_data["items"] = ", ".join(
            f"{item['product_name']} × {item['quantity']}" for item in items
        )
        order_rows.append(order_data)
    appointments = connection.execute(
        """
        SELECT a.*, s.name AS service_name, s.price AS service_price
        FROM appointments a
        JOIN customers c ON c.id = a.customer_id
        LEFT JOIN services s ON s.id = a.service_id
        WHERE c.user_id = ?
           OR a.phone = (
                SELECT phone FROM users WHERE id = ?
           )
        ORDER BY a.appointment_at DESC
        """,
        (session["user_id"], session["user_id"]),
    ).fetchall()
    connection.close()
    return render_template(
        "store/my_orders.html",
        orders=order_rows,
        appointments=appointments,
    )


@app.route("/my-orders/<int:order_id>")
@customer_required
def order_detail(order_id):
    connection = db_connection()
    order = connection.execute(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id, session["user_id"]),
    ).fetchone()
    if not order:
        connection.close()
        abort(404)
    items = connection.execute(
        "SELECT * FROM order_items WHERE order_id = ?",
        (order_id,),
    ).fetchall()
    connection.close()
    return render_template(
        "store/order_detail.html",
        order=order,
        items=items,
        payment_methods=PAYMENT_METHODS,
        bank_transfer_methods=BANK_TRANSFER_METHODS,
        bank_details=(
            bank_transfer_details(
                amount=order["total"],
                note=order["customer_name"].encode("utf-8")[:25].decode(
                    "utf-8", errors="ignore"
                ),
            )
            if order["payment_method"] == "bank_transfer"
            else None
        ),
        transfer_note=order["customer_name"].encode("utf-8")[:25].decode(
            "utf-8", errors="ignore"
        ),
    )


@app.post("/my-orders/<int:order_id>/cancel")
@customer_required
def cancel_my_order(order_id):
    connection = db_connection()
    order = connection.execute(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id, session["user_id"]),
    ).fetchone()
    if not order:
        connection.close()
        abort(404)
    if order["status"] != "pending":
        connection.close()
        flash("Chỉ có thể hủy đơn khi cửa hàng chưa xác nhận.", "error")
        return redirect(url_for("order_detail", order_id=order_id))

    connection.execute(
        """
        UPDATE products
        SET stock = stock + (
            SELECT quantity FROM order_items
            WHERE order_id = ? AND product_id = products.id
        )
        WHERE id IN (SELECT product_id FROM order_items WHERE order_id = ?)
        """,
        (order_id, order_id),
    )
    connection.execute(
        """
        INSERT INTO stock_movements (product_id, user_id, movement_type, quantity, note)
        SELECT product_id, ?, 'in', quantity, ?
        FROM order_items WHERE order_id = ? AND product_id IS NOT NULL
        """,
        (session["user_id"], f"Khách hủy đơn hàng #{order_id}", order_id),
    )
    connection.execute(
        "UPDATE orders SET status = 'cancelled' WHERE id = ?",
        (order_id,),
    )
    connection.commit()
    connection.close()
    flash("Đơn hàng đã được hủy.", "success")
    return redirect(url_for("order_detail", order_id=order_id))


@app.route("/profile", methods=["GET", "POST"])
@customer_required
def customer_profile():
    connection = db_connection()
    user = connection.execute(
        """
        SELECT u.*, c.address
        FROM users u
        LEFT JOIN customers c ON c.user_id = u.id
        WHERE u.id = ?
        LIMIT 1
        """,
        (session["user_id"],),
    ).fetchone()
    if request.method == "GET":
        connection.close()
        return render_template("store/profile.html", profile=user)

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")
    if not name or not phone:
        connection.close()
        flash("Họ tên và số điện thoại không được để trống.", "error")
        return redirect(url_for("customer_profile"))

    password_hash = user["password_hash"]
    if current_password or new_password or confirm_password:
        if not check_password_hash(password_hash, current_password):
            connection.close()
            flash("Mật khẩu hiện tại chưa đúng.", "error")
            return redirect(url_for("customer_profile"))
        if len(new_password) < 8:
            connection.close()
            flash("Mật khẩu mới cần ít nhất 8 ký tự.", "error")
            return redirect(url_for("customer_profile"))
        if new_password != confirm_password:
            connection.close()
            flash("Mật khẩu nhập lại không khớp.", "error")
            return redirect(url_for("customer_profile"))
        password_hash = generate_password_hash(new_password)

    connection.execute(
        "UPDATE users SET name = ?, phone = ?, password_hash = ? WHERE id = ?",
        (name, phone, password_hash, session["user_id"]),
    )
    connection.execute(
        """
        UPDATE customers SET name = ?, phone = ?, address = ?
        WHERE user_id = ?
        """,
        (name, phone, address, session["user_id"]),
    )
    connection.commit()
    connection.close()
    session["name"] = name
    flash("Đã cập nhật hồ sơ tài khoản.", "success")
    return redirect(url_for("customer_profile"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for(role_landing_endpoint(session.get("role"))))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        connection = db_connection()
        user = connection.execute(
            "SELECT * FROM users WHERE username = ? AND active = 1",
            (username,),
        ).fetchone()
        connection.close()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            if request.form.get("remember") == "1":
                session.permanent = True
            else:
                session.permanent = False
            target = request.args.get("next", "").strip()
            if target:
                return redirect(safe_next_url(target))
            return redirect(url_for(role_landing_endpoint(user["role"])))
        flash("Tên đăng nhập hoặc mật khẩu chưa đúng.", "error")
    return render_template("auth/login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for(role_landing_endpoint(session.get("role"))))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if not all((username, name, phone, password, confirm_password)):
            flash("Vui lòng điền đầy đủ thông tin.", "error")
        elif len(password) < 8:
            flash("Mật khẩu cần có ít nhất 8 ký tự.", "error")
        elif password != confirm_password:
            flash("Mật khẩu nhập lại không khớp.", "error")
        else:
            connection = db_connection()
            try:
                cursor = connection.execute(
                    """
                    INSERT INTO users (username, password_hash, role, name, phone)
                    VALUES (?, ?, 'customer', ?, ?)
                    """,
                    (username, generate_password_hash(password), name, phone),
                )
                connection.execute(
                    "INSERT INTO customers (user_id, name, phone) VALUES (?, ?, ?)",
                    (cursor.lastrowid, name, phone),
                )
                connection.commit()
            except Exception as error:
                connection.rollback()
                error_message = str(error).lower()
                if (
                    "unique constraint failed: users.username" in error_message
                    or "duplicate key" in error_message
                ):
                    flash("Tên đăng nhập này đã được sử dụng.", "error")
                    connection.close()
                    return render_template("auth/register.html")
                connection.close()
                raise
            connection.close()
            flash("Tạo tài khoản thành công. Mời bạn đăng nhập.", "success")
            return redirect(url_for("login"))
    return render_template("auth/register.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/admin")
@staff_required
def admin_dashboard():
    connection = db_connection()
    today = date.today()
    tomorrow = today + timedelta(days=1)
    month_start = today.replace(day=1)
    if month_start.month == 12:
        next_month = month_start.replace(year=month_start.year + 1, month=1)
    else:
        next_month = month_start.replace(month=month_start.month + 1)
    metrics = {
        "products": connection.execute(
            "SELECT COUNT(*) FROM products WHERE active = 1"
        ).fetchone()[0],
        "customers": connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
        "orders_today": connection.execute(
            "SELECT COUNT(*) FROM orders WHERE created_at >= ? AND created_at < ?",
            (today.isoformat(), tomorrow.isoformat()),
        ).fetchone()[0],
        "revenue_month": connection.execute(
            """
            SELECT COALESCE(SUM(total), 0) FROM orders
            WHERE status IN ('confirmed', 'completed')
              AND created_at >= ? AND created_at < ?
            """,
            (month_start.isoformat(), next_month.isoformat()),
        ).fetchone()[0],
        "low_stock": connection.execute(
            "SELECT COUNT(*) FROM products WHERE active = 1 AND stock <= 5"
        ).fetchone()[0],
        "pending_orders": connection.execute(
            "SELECT COUNT(*) FROM orders WHERE status = 'pending'"
        ).fetchone()[0],
        "appointments_today": connection.execute(
            "SELECT COUNT(*) FROM appointments WHERE appointment_at >= ? AND appointment_at < ?",
            (today.isoformat(), tomorrow.isoformat()),
        ).fetchone()[0],
    }
    recent_orders = connection.execute(
        "SELECT * FROM orders ORDER BY id DESC LIMIT 6"
    ).fetchall()
    low_stock_products = connection.execute(
        "SELECT * FROM products WHERE active = 1 AND stock <= 5 ORDER BY stock, name LIMIT 5"
    ).fetchall()
    connection.close()
    return render_template(
        "admin/dashboard.html",
        metrics=metrics,
        recent_orders=recent_orders,
        low_stock_products=low_stock_products,
    )


@app.route("/admin/products", methods=["GET", "POST"])
@admin_required
def admin_products():
    connection = db_connection()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "")
        pet_type = request.form.get("pet_type", "").strip()
        subcategory = request.form.get("subcategory", "").strip()
        description = request.form.get("description", "").strip()
        icon = request.form.get("icon", "🐾").strip() or "🐾"
        try:
            price = float(request.form.get("price", ""))
            stock = int(request.form.get("stock", "0"))
            if (
                price < 0
                or stock < 0
                or category not in CATEGORIES
                or (category == "pet" and pet_type not in PET_TYPES)
                or (
                    category in PRODUCT_SUBCATEGORIES
                    and subcategory not in PRODUCT_SUBCATEGORIES[category]
                )
            ):
                raise ValueError
        except ValueError:
            flash("Loại hàng, giá bán hoặc tồn kho không hợp lệ.", "error")
        else:
            try:
                image_url = validate_product_image(
                    request.form.get("image_url", "")
                )
            except ValueError as error:
                flash(str(error), "error")
            else:
                if not name:
                    flash("Vui lòng nhập tên sản phẩm.", "error")
                else:
                    cursor = connection.execute(
                        """
                        INSERT INTO products
                            (name, category, pet_type, subcategory, description, price, stock, image_url, icon)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            name,
                            category,
                            pet_type if category == "pet" else "",
                            subcategory if category in PRODUCT_SUBCATEGORIES else "",
                            description,
                            price,
                            stock,
                            image_url,
                            icon,
                        ),
                    )
                    if stock:
                        connection.execute(
                            """
                            INSERT INTO stock_movements
                                (product_id, user_id, movement_type, quantity, note)
                            VALUES (?, ?, 'in', ?, 'Tồn đầu kỳ')
                            """,
                            (cursor.lastrowid, session["user_id"], stock),
                        )
                    connection.commit()
                    connection.close()
                    flash("Đã thêm sản phẩm vào danh mục.", "success")
                    return redirect(url_for("admin_products"))
    products = connection.execute(
        "SELECT * FROM products ORDER BY active DESC, category, name"
    ).fetchall()
    stock_movements = connection.execute(
        """
        SELECT m.*, p.name AS product_name, u.name AS staff_name
        FROM stock_movements m
        JOIN products p ON p.id = m.product_id
        LEFT JOIN users u ON u.id = m.user_id
        ORDER BY m.id DESC LIMIT 20
        """
    ).fetchall()
    connection.close()
    return render_template(
        "admin/products.html",
        products=products,
        stock_movements=stock_movements,
        total_stock=sum(product["stock"] for product in products),
        inventory_value=sum(
            product["stock"] * product["price"]
            for product in products
        ),
    )


@app.post("/admin/products/<int:product_id>/update")
@admin_required
def update_product(product_id):
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "")
    pet_type = request.form.get("pet_type", "").strip()
    subcategory = request.form.get("subcategory", "").strip()
    description = request.form.get("description", "").strip()
    try:
        price = float(request.form.get("price", ""))
        if (
            not name
            or category not in CATEGORIES
            or price < 0
            or (category == "pet" and pet_type not in PET_TYPES)
            or (
                category in PRODUCT_SUBCATEGORIES
                and subcategory not in PRODUCT_SUBCATEGORIES[category]
            )
        ):
            raise ValueError
    except ValueError:
        flash("Thông tin sản phẩm không hợp lệ.", "error")
        return redirect(url_for("admin_products"))
    try:
        image_url = validate_product_image(request.form.get("image_url", ""))
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("admin_products"))
    connection = db_connection()
    cursor = connection.execute(
        """
        UPDATE products
        SET name = ?, category = ?, pet_type = ?, subcategory = ?,
            description = ?, price = ?, image_url = ?
        WHERE id = ?
        """,
        (
            name,
            category,
            pet_type if category == "pet" else "",
            subcategory if category in PRODUCT_SUBCATEGORIES else "",
            description,
            price,
            image_url,
            product_id,
        ),
    )
    if cursor.rowcount == 0:
        connection.close()
        abort(404)
    connection.commit()
    connection.close()
    flash("Đã cập nhật thông tin sản phẩm.", "success")
    return redirect(url_for("admin_products"))


@app.post("/admin/products/<int:product_id>/stock")
@admin_required
def receive_stock(product_id):
    try:
        quantity = int(request.form.get("quantity", ""))
        unit_cost = float(request.form.get("unit_cost", "0") or 0)
        if quantity <= 0 or unit_cost < 0:
            raise ValueError
    except ValueError:
        flash("Số lượng nhập phải lớn hơn 0 và giá nhập không âm.", "error")
        return redirect(url_for("admin_products"))
    connection = db_connection()
    product = connection.execute(
        "SELECT id FROM products WHERE id = ? AND active = 1", (product_id,)
    ).fetchone()
    if not product:
        connection.close()
        abort(404)
    connection.execute(
        "UPDATE products SET stock = stock + ? WHERE id = ?",
        (quantity, product_id),
    )
    connection.execute(
        """
        INSERT INTO stock_movements
            (product_id, user_id, movement_type, quantity, unit_cost, note)
        VALUES (?, ?, 'in', ?, ?, ?)
        """,
        (
            product_id,
            session["user_id"],
            quantity,
            unit_cost,
            request.form.get("note", "").strip() or "Nhập hàng",
        ),
    )
    connection.commit()
    connection.close()
    flash("Đã ghi nhận phiếu nhập kho.", "success")
    return redirect(url_for("admin_products"))


@app.post("/admin/products/<int:product_id>/adjust-stock")
@admin_required
def adjust_stock(product_id):
    try:
        counted_stock = int(request.form.get("counted_stock", ""))
        if counted_stock < 0:
            raise ValueError
    except ValueError:
        flash("Số lượng kiểm kê phải là số nguyên không âm.", "error")
        return redirect(url_for("admin_products"))

    note = request.form.get("note", "").strip()
    if len(note) > 900:
        flash("Ghi chú kiểm kê không được vượt quá 900 ký tự.", "error")
        return redirect(url_for("admin_products"))

    connection = db_connection()
    if app.config["DATABASE_TYPE"] in ("sqlite", "sqlserver"):
        connection.execute("BEGIN IMMEDIATE")
    product = connection.execute(
        "SELECT id, stock FROM products WHERE id = ?"
        + (" FOR UPDATE" if app.config["DATABASE_TYPE"] == "mysql" else ""),
        (product_id,),
    ).fetchone()
    if not product:
        connection.rollback()
        connection.close()
        abort(404)

    difference = counted_stock - product["stock"]
    if difference == 0:
        connection.rollback()
        connection.close()
        flash("Số lượng kiểm kê trùng với tồn kho hiện tại; không có chênh lệch.", "success")
        return redirect(url_for("admin_products"))

    connection.execute(
        "UPDATE products SET stock = ? WHERE id = ?",
        (counted_stock, product_id),
    )
    movement_note = (
        f"Kiểm kê: {product['stock']} → {counted_stock}"
        + (f" · {note}" if note else "")
    )
    connection.execute(
        """
        INSERT INTO stock_movements
            (product_id, user_id, movement_type, quantity, note)
        VALUES (?, ?, 'adjustment', ?, ?)
        """,
        (product_id, session["user_id"], abs(difference), movement_note),
    )
    connection.commit()
    connection.close()
    flash(
        f"Đã cập nhật tồn kho theo kiểm kê (chênh lệch {difference:+d} sản phẩm).",
        "success",
    )
    return redirect(url_for("admin_products"))


@app.post("/admin/products/<int:product_id>/delete")
@admin_required
def delete_product(product_id):
    connection = db_connection()
    cursor = connection.execute(
        "UPDATE products SET active = 0 WHERE id = ? AND active = 1",
        (product_id,),
    )
    connection.commit()
    connection.close()
    if cursor.rowcount == 0:
        abort(404)
    flash(
        "Đã xóa sản phẩm khỏi cửa hàng; lịch sử đơn hàng và kho vẫn được giữ.",
        "success",
    )
    return redirect(url_for("admin_products"))


@app.post("/admin/products/<int:product_id>/toggle")
@admin_required
def toggle_product(product_id):
    connection = db_connection()
    cursor = connection.execute(
        "UPDATE products SET active = 1 - active WHERE id = ?", (product_id,)
    )
    connection.commit()
    connection.close()
    if cursor.rowcount == 0:
        abort(404)
    flash("Đã cập nhật trạng thái hiển thị sản phẩm.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/orders", methods=["GET", "POST"])
@staff_required
def admin_orders():
    connection = db_connection()
    if request.method == "POST":
        try:
            order_id = int(request.form.get("order_id", ""))
        except ValueError:
            connection.close()
            abort(400)
        status = request.form.get("status", "")
        if status not in ORDER_STATUSES:
            connection.close()
            abort(400)
        order = connection.execute(
            "SELECT status FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if not order:
            connection.close()
            abort(404)
        if order["status"] == "cancelled" and status != "cancelled":
            connection.close()
            flash("Đơn đã hủy không thể khôi phục trạng thái.", "error")
            return redirect(url_for("admin_orders"))
        if status == "cancelled" and order["status"] != "cancelled":
            connection.execute(
                """
                UPDATE products
                SET stock = stock + (
                    SELECT quantity FROM order_items
                    WHERE order_id = ? AND product_id = products.id
                )
                WHERE id IN (SELECT product_id FROM order_items WHERE order_id = ?)
                """,
                (order_id, order_id),
            )
            connection.execute(
                """
                INSERT INTO stock_movements (product_id, user_id, movement_type, quantity, note)
                SELECT product_id, ?, 'in', quantity, ?
                FROM order_items WHERE order_id = ? AND product_id IS NOT NULL
                """,
                (session["user_id"], f"Hủy đơn hàng #{order_id}", order_id),
            )
        connection.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        connection.commit()
        connection.close()
        flash("Đã cập nhật trạng thái đơn hàng.", "success")
        return redirect(url_for("admin_orders"))

    status_filter = request.args.get("status", "")
    query = "SELECT * FROM orders"
    params = []
    if status_filter in ORDER_STATUSES:
        query += " WHERE status = ?"
        params.append(status_filter)
    query += " ORDER BY id DESC"
    orders = connection.execute(query, params).fetchall()
    order_items = {}
    for order in orders:
        order_items[order["id"]] = connection.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id",
            (order["id"],),
        ).fetchall()
    connection.close()
    return render_template(
        "admin/orders.html",
        orders=orders,
        order_items=order_items,
        status_filter=status_filter,
        payment_methods=PAYMENT_METHODS,
        bank_transfer_methods=BANK_TRANSFER_METHODS,
    )


@app.route("/admin/messages", methods=["GET", "POST"])
@staff_required
def admin_messages():
    connection = db_connection()
    if request.method == "POST":
        try:
            message_id = int(request.form.get("message_id", ""))
        except ValueError:
            connection.close()
            abort(400)
        status = request.form.get("status", "")
        if status not in ("new", "handled"):
            connection.close()
            abort(400)
        cursor = connection.execute(
            "UPDATE customer_messages SET status = ? WHERE id = ?",
            (status, message_id),
        )
        connection.commit()
        connection.close()
        if cursor.rowcount == 0:
            abort(404)
        flash("Đã cập nhật trạng thái tin nhắn.", "success")
        return redirect(url_for("admin_messages"))

    messages = connection.execute(
        """
        SELECT * FROM customer_messages
        ORDER BY CASE WHEN status = 'new' THEN 1 ELSE 0 END DESC, id DESC
        """
    ).fetchall()
    connection.close()
    return render_template("admin/messages.html", messages=messages)


@app.post("/admin/messages/<int:message_id>/reply")
@staff_required
def reply_to_customer_message(message_id):
    reply = request.form.get("reply", "").strip()
    if not reply or len(reply) > 2000:
        flash("Nội dung phản hồi không được để trống và tối đa 2.000 ký tự.", "error")
        return redirect(url_for("admin_messages"))

    connection = db_connection()
    cursor = connection.execute(
        """
        UPDATE customer_messages
        SET staff_reply = ?, status = 'handled'
        WHERE id = ?
        """,
        (reply, message_id),
    )
    connection.commit()
    connection.close()
    if cursor.rowcount == 0:
        abort(404)
    flash("Đã gửi phản hồi trong cuộc trò chuyện.", "success")
    return redirect(url_for("admin_messages"))


@app.route("/admin/customers", methods=["GET", "POST"])
@admin_required
def admin_customers():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        if not name or not phone:
            flash("Vui lòng nhập tên và số điện thoại khách hàng.", "error")
            return redirect(url_for("admin_customers"))
        connection = db_connection()
        existing = connection.execute(
            "SELECT id FROM customers WHERE phone = ? LIMIT 1", (phone,)
        ).fetchone()
        if existing:
            connection.close()
            flash("Số điện thoại này đã có trong hồ sơ khách hàng.", "error")
            return redirect(url_for("admin_customers"))
        connection.execute(
            "INSERT INTO customers (name, phone, address) VALUES (?, ?, ?)",
            (name, phone, address),
        )
        connection.commit()
        connection.close()
        flash("Đã thêm hồ sơ khách hàng.", "success")
        return redirect(url_for("admin_customers"))

    search = request.args.get("q", "").strip()
    connection = db_connection()
    query = """
        SELECT c.*,
            (SELECT COUNT(*) FROM orders o WHERE o.customer_id = c.id) AS order_count,
            (SELECT COALESCE(SUM(o.total), 0) FROM orders o
             WHERE o.customer_id = c.id AND o.status IN ('confirmed', 'completed')) AS total_spent
        FROM customers c
    """
    params = []
    if search:
        query += " WHERE c.name LIKE ? OR c.phone LIKE ?"
        params.extend((f"%{search}%", f"%{search}%"))
    customers = connection.execute(query + " ORDER BY c.id DESC", params).fetchall()
    connection.close()
    return render_template("admin/customers.html", customers=customers, search=search)


@app.post("/admin/customers/<int:customer_id>/update")
@admin_required
def update_customer(customer_id):
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()
    if not name or not phone:
        flash("Vui lòng nhập tên và số điện thoại khách hàng.", "error")
        return redirect(url_for("admin_customers"))
    connection = db_connection()
    conflict = connection.execute(
        "SELECT id FROM customers WHERE phone = ? AND id != ? LIMIT 1",
        (phone, customer_id),
    ).fetchone()
    if conflict:
        connection.close()
        flash("Số điện thoại này đã được gắn với hồ sơ khác.", "error")
        return redirect(url_for("admin_customers"))
    customer = connection.execute(
        "SELECT user_id FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if not customer:
        connection.close()
        abort(404)
    connection.execute(
        "UPDATE customers SET name = ?, phone = ?, address = ? WHERE id = ?",
        (name, phone, address, customer_id),
    )
    if customer["user_id"]:
        connection.execute(
            "UPDATE users SET name = ?, phone = ?, address = ? WHERE id = ?",
            (name, phone, address, customer["user_id"]),
        )
    connection.commit()
    connection.close()
    flash("Đã cập nhật hồ sơ khách hàng.", "success")
    return redirect(url_for("admin_customers"))


@app.post("/admin/customers/<int:customer_id>/delete")
@admin_required
def delete_customer(customer_id):
    connection = db_connection()
    cursor = connection.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
    connection.commit()
    connection.close()
    if cursor.rowcount == 0:
        abort(404)
    flash("Đã xóa hồ sơ khách hàng.", "success")
    return redirect(url_for("admin_customers"))


@app.route("/admin/employees", methods=["GET", "POST"])
@admin_required
def admin_employees():
    connection = db_connection()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "staff")
        if not username or not name or len(password) < 8 or role not in ("staff", "admin"):
            flash("Vui lòng nhập tên, tài khoản, mật khẩu từ 8 ký tự và vai trò hợp lệ.", "error")
        else:
            try:
                connection.execute(
                    """
                    INSERT INTO users (username, password_hash, role, name, phone)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (username, generate_password_hash(password), role, name, phone),
                )
                connection.commit()
                connection.close()
                flash("Đã tạo tài khoản nhân viên.", "success")
                return redirect(url_for("admin_employees"))
            except Exception as error:
                connection.rollback()
                error_message = str(error).lower()
                if (
                    "unique constraint failed: users.username" in error_message
                    or "duplicate key" in error_message
                ):
                    flash("Tên đăng nhập đã tồn tại.", "error")
                else:
                    connection.close()
                    raise
    employees = connection.execute(
        "SELECT id, username, name, phone, role, active, created_at FROM users WHERE role IN ('admin', 'staff') ORDER BY role, name"
    ).fetchall()
    connection.close()
    return render_template("admin/employees.html", employees=employees)


@app.post("/admin/employees/<int:user_id>/toggle")
@admin_required
def toggle_employee(user_id):
    if user_id == session["user_id"]:
        flash("Bạn không thể khóa tài khoản đang sử dụng.", "error")
        return redirect(url_for("admin_employees"))
    connection = db_connection()
    employee = connection.execute(
        "SELECT role, active FROM users WHERE id = ? AND role IN ('admin', 'staff')",
        (user_id,),
    ).fetchone()
    if not employee:
        connection.close()
        abort(404)
    if employee["role"] == "admin" and employee["active"]:
        active_admins = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1"
        ).fetchone()[0]
        if active_admins <= 1:
            connection.close()
            flash("Cửa hàng cần ít nhất một tài khoản quản trị đang hoạt động.", "error")
            return redirect(url_for("admin_employees"))
    connection.execute(
        "UPDATE users SET active = 1 - active WHERE id = ?",
        (user_id,),
    )
    connection.commit()
    connection.close()
    flash("Đã cập nhật quyền truy cập nhân viên.", "success")
    return redirect(url_for("admin_employees"))


@app.route("/admin/services", methods=["GET", "POST"])
@admin_required
def admin_services():
    connection = db_connection()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        try:
            price = float(request.form.get("price", ""))
            if not name or price < 0:
                raise ValueError
        except ValueError:
            flash("Tên dịch vụ và mức giá hợp lệ là bắt buộc.", "error")
        else:
            connection.execute(
                "INSERT INTO services (name, description, price) VALUES (?, ?, ?)",
                (name, description, price),
            )
            connection.commit()
            connection.close()
            flash("Đã thêm dịch vụ chăm sóc.", "success")
            return redirect(url_for("admin_services"))
    service_list = connection.execute("SELECT * FROM services ORDER BY id DESC").fetchall()
    connection.close()
    return render_template("admin/services.html", services=service_list)


@app.post("/admin/services/<int:service_id>/update")
@admin_required
def update_service(service_id):
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    try:
        price = float(request.form.get("price", ""))
        if not name or price < 0:
            raise ValueError
    except ValueError:
        flash("Tên dịch vụ và mức giá hợp lệ là bắt buộc.", "error")
        return redirect(url_for("admin_services"))
    connection = db_connection()
    cursor = connection.execute(
        "UPDATE services SET name = ?, description = ?, price = ? WHERE id = ?",
        (name, description, price, service_id),
    )
    connection.commit()
    connection.close()
    if cursor.rowcount == 0:
        abort(404)
    flash("Đã cập nhật dịch vụ.", "success")
    return redirect(url_for("admin_services"))


@app.post("/admin/services/<int:service_id>/toggle")
@admin_required
def toggle_service(service_id):
    connection = db_connection()
    cursor = connection.execute(
        "UPDATE services SET active = 1 - active WHERE id = ?", (service_id,)
    )
    connection.commit()
    connection.close()
    if cursor.rowcount == 0:
        abort(404)
    return redirect(url_for("admin_services"))


@app.route("/admin/appointments", methods=["GET", "POST"])
@staff_required
def admin_appointments():
    connection = db_connection()
    if request.method == "POST":
        status = request.form.get("status", "")
        try:
            appointment_id = int(request.form.get("appointment_id", ""))
        except ValueError:
            connection.close()
            abort(400)
        if status not in ORDER_STATUSES:
            connection.close()
            abort(400)
        cursor = connection.execute(
            "UPDATE appointments SET status = ? WHERE id = ?",
            (status, appointment_id),
        )
        connection.commit()
        connection.close()
        if cursor.rowcount == 0:
            abort(404)
        flash("Đã cập nhật trạng thái lịch hẹn.", "success")
        return redirect(url_for("admin_appointments"))
    appointments = connection.execute(
        """
        SELECT a.*, s.name AS service_name, s.price AS service_price
        FROM appointments a
        LEFT JOIN services s ON s.id = a.service_id
        ORDER BY a.appointment_at DESC
        """
    ).fetchall()
    connection.close()
    return render_template("admin/appointments.html", appointments=appointments)


@app.route("/admin/reports")
@staff_required
def admin_reports():
    period = request.args.get("period", "30")
    if period not in ("7", "30", "90"):
        period = "30"
    connection = db_connection()
    today = date.today()
    start_day = today - timedelta(days=int(period) - 1)
    end_day = today + timedelta(days=1)
    date_range = (start_day.isoformat(), end_day.isoformat())
    revenue = connection.execute(
        """
        SELECT COALESCE(SUM(total), 0)
        FROM orders
        WHERE status IN ('confirmed', 'completed')
          AND created_at >= ? AND created_at < ?
        """,
        date_range,
    ).fetchone()[0]
    order_count = connection.execute(
        """
        SELECT COUNT(*) FROM orders
        WHERE status IN ('confirmed', 'completed')
          AND created_at >= ? AND created_at < ?
        """,
        date_range,
    ).fetchone()[0]
    daily_orders = connection.execute(
        """
        SELECT created_at, total FROM orders
        WHERE status IN ('confirmed', 'completed')
          AND created_at >= ? AND created_at < ?
        """,
        date_range,
    ).fetchall()
    daily_totals = {}
    for order in daily_orders:
        created_at = order["created_at"]
        day = (
            created_at.date().isoformat()
            if isinstance(created_at, datetime)
            else str(created_at)[:10]
        )
        daily_totals[day] = daily_totals.get(day, 0) + order["total"]
    top_products = connection.execute(
        """
        SELECT oi.product_name, SUM(oi.quantity) AS sold,
               SUM(oi.quantity * oi.unit_price) AS revenue
        FROM order_items oi JOIN orders o ON o.id = oi.order_id
        WHERE o.status IN ('confirmed', 'completed')
          AND o.created_at >= ? AND o.created_at < ?
        GROUP BY oi.product_id, oi.product_name
        ORDER BY sold DESC LIMIT 5
        """,
        date_range,
    ).fetchall()
    category_summary = connection.execute(
        """
        SELECT p.category, SUM(oi.quantity) AS sold,
               SUM(oi.quantity * oi.unit_price) AS revenue
        FROM order_items oi
        JOIN products p ON p.id = oi.product_id
        JOIN orders o ON o.id = oi.order_id
        WHERE o.status IN ('confirmed', 'completed')
          AND o.created_at >= ? AND o.created_at < ?
        GROUP BY p.category ORDER BY revenue DESC
        """,
        date_range,
    ).fetchall()
    inventory_by_category = connection.execute(
        """
        SELECT category, COUNT(*) AS product_count,
               COALESCE(SUM(stock), 0) AS stock_quantity,
               COALESCE(SUM(stock * price), 0) AS stock_value
        FROM products
        GROUP BY category
        """
    ).fetchall()
    stock_distribution = connection.execute(
        """
        SELECT COUNT(*) AS product_count,
               COALESCE(SUM(CASE WHEN stock = 0 THEN 1 ELSE 0 END), 0) AS out_of_stock,
               COALESCE(SUM(CASE WHEN stock BETWEEN 1 AND 5 THEN 1 ELSE 0 END), 0) AS low_stock,
               COALESCE(SUM(CASE WHEN stock > 5 THEN 1 ELSE 0 END), 0) AS healthy_stock
        FROM products
        """
    ).fetchone()
    connection.close()
    daily_chart = [
        {
            "day": (start_day + timedelta(days=offset)).isoformat(),
            "total": daily_totals.get(
                (start_day + timedelta(days=offset)).isoformat(), 0
            ),
        }
        for offset in range(int(period))
    ]
    inventory_totals = {
        row["category"]: dict(row) for row in inventory_by_category
    }
    inventory_chart = [
        {
            "category": category,
            "product_count": inventory_totals.get(category, {}).get(
                "product_count", 0
            ),
            "stock_quantity": inventory_totals.get(category, {}).get(
                "stock_quantity", 0
            ),
            "stock_value": inventory_totals.get(category, {}).get("stock_value", 0),
        }
        for category in CATEGORIES
    ]
    max_revenue = max((row["total"] for row in daily_chart), default=0)
    max_stock_quantity = max(
        (row["stock_quantity"] for row in inventory_chart), default=0
    )
    max_category_revenue = max(
        (row["revenue"] for row in category_summary), default=0
    )
    return render_template(
        "admin/reports.html",
        period=period,
        revenue=revenue,
        order_count=order_count,
        daily_revenue=daily_chart,
        max_revenue=max_revenue,
        top_products=top_products,
        category_summary=category_summary,
        inventory_chart=inventory_chart,
        stock_distribution=stock_distribution,
        max_stock_quantity=max_stock_quantity,
        max_category_revenue=max_category_revenue,
    )


# Keep the original entry points working for existing bookmarks and links.
@app.route("/user")
def user_home():
    return redirect(url_for("home"))


@app.route("/pets")
def pets():
    if session.get("role") == "admin":
        return redirect(url_for("admin_products"))
    return redirect(url_for("product_catalog", category="pet"))


@app.route("/customers")
def customers():
    return redirect(url_for("admin_customers"))


@app.route("/orders")
def orders():
    return redirect(url_for("admin_orders"))


@app.route("/appointments")
def appointments():
    return redirect(url_for("admin_appointments"))


@app.route("/services/edit/<int:service_id>", methods=["GET", "POST"])
@admin_required
def edit_service(service_id):
    return redirect(url_for("admin_services"))


@app.route("/services/delete/<int:service_id>", methods=["POST"])
@admin_required
def delete_service(service_id):
    return toggle_service(service_id)


@app.route("/orders/new")
@staff_required
def place_order():
    return redirect(url_for("admin_orders"))


@app.route("/orders/new/pet")
@staff_required
def place_pet_order():
    return redirect(url_for("product_catalog", category="pet"))


@app.errorhandler(403)
def forbidden(_error):
    return render_template("errors/error.html", code=403, message="Bạn không có quyền truy cập trang này."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("errors/error.html", code=404, message="Trang bạn tìm không tồn tại."), 404


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
