import binascii
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from html import escape

from app import app
from db import _SQLServerConnection, get_connection, initialize_database
from payments import build_vietqr_payload, make_vietqr_data_uri


class PetShopWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.database_path = os.path.join(cls.temp_dir.name, "petshop-test.db")
        initialize_database(cls.database_path)
        app.config.update(TESTING=True, DATABASE=cls.database_path)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def setUp(self):
        self.client = app.test_client()
        connection = get_connection(app.config["DATABASE"])
        connection.execute("DELETE FROM stock_movements")
        connection.execute("DELETE FROM order_items")
        connection.execute("DELETE FROM orders")
        connection.execute("DELETE FROM appointments")
        connection.execute("DELETE FROM customer_messages")
        connection.execute("DELETE FROM customers")
        connection.execute("DELETE FROM users WHERE role != 'admin'")
        connection.execute("DELETE FROM products WHERE id > 6")
        connection.execute("UPDATE products SET stock = CASE id WHEN 1 THEN 3 WHEN 2 THEN 2 WHEN 3 THEN 24 WHEN 4 THEN 40 WHEN 5 THEN 15 WHEN 6 THEN 8 END")
        connection.execute("UPDATE products SET active = 1")
        connection.commit()
        connection.close()

    def login(self, username="admin", password="admin123"):
        return self.client.post(
            "/login",
            data={"username": username, "password": password},
            follow_redirects=True,
        )

    def test_sqlserver_query_compatibility(self):
        self.assertEqual(
            _SQLServerConnection._query(
                "SELECT * FROM products ORDER BY id DESC LIMIT 6"
            ),
            "SELECT * FROM products ORDER BY id DESC OFFSET 0 ROWS FETCH NEXT 6 ROWS ONLY",
        )
        self.assertIn(
            "SERIALIZABLE",
            _SQLServerConnection._query("BEGIN IMMEDIATE"),
        )

    def test_store_pages_render(self):
        homepage = self.client.get("/")
        self.assertEqual(homepage.status_code, 200)
        for text in (
            "Hana Pet House",
            "A Little Home Full of Love",
            "80 Xuân Phương - Bắc Từ Liêm - Hà Nội",
            "0397 443 134",
            "vuh14110@gmail.com",
            "07:00–22:00 mỗi ngày",
        ):
            with self.subTest(brand_content=text):
                self.assertIn(text.encode(), homepage.data)
        urls = (
            "/products",
            "/products?category=food",
            "/products/1",
            "/services",
            "/cart",
            "/login",
            "/register",
            "/appointments/new",
            "/contact",
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)

    def test_contact_messages_echo_validate_and_are_managed_by_staff(self):
        contact_page = self.client.get("/contact")
        self.assertEqual(contact_page.status_code, 200)
        self.assertIn(b'href="tel:+84397443134"', contact_page.data)
        home_page = self.client.get("/")
        self.assertIn(b'data-chat-toggle', home_page.data)
        self.assertIn(b'id="store-chat-panel"', home_page.data)
        self.assertIn(b'data-chat-open', home_page.data)
        self.assertIn(b'static/shop.js', home_page.data)
        self.assertNotIn(b"nav-contact", home_page.data)
        message_text = "Tôi muốn hỏi về thức ăn cho mèo."
        response = self.client.post(
            "/contact",
            data={
                "sender_name": "Nguyễn Mai",
                "phone": "0901234567",
                "message": message_text,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(f"Tin nhắn của bạn: “{message_text}”".encode(), response.data)

        connection = get_connection(app.config["DATABASE"])
        saved_message = connection.execute(
            "SELECT * FROM customer_messages"
        ).fetchone()
        connection.close()
        self.assertEqual(saved_message["sender_name"], "Nguyễn Mai")
        self.assertEqual(saved_message["phone"], "0901234567")
        self.assertEqual(saved_message["message"], message_text)
        self.assertEqual(saved_message["status"], "new")

        chat_text = "Shop có pate cho mèo con không?"
        chat_response = self.client.post(
            "/api/contact/messages",
            json={
                "sender_name": "Chat thử",
                "phone": "0901222333",
                "message": chat_text,
            },
        )
        self.assertEqual(chat_response.status_code, 200)
        self.assertIn(chat_text, chat_response.json["reply"])
        conversation_token = chat_response.json["conversation_token"]
        invalid_chat = self.client.post(
            "/api/contact/messages",
            json={"sender_name": "", "phone": "0901222333", "message": chat_text},
        )
        self.assertEqual(invalid_chat.status_code, 400)
        unknown_conversation = self.client.post(
            "/api/contact/messages",
            json={
                "sender_name": "Chat thử",
                "phone": "0901222333",
                "message": chat_text,
                "conversation_token": "unowned-conversation",
            },
        )
        self.assertEqual(unknown_conversation.status_code, 403)

        invalid = self.client.post(
            "/contact",
            data={"sender_name": "", "phone": "0901234567", "message": "Xin chào"},
        )
        self.assertEqual(invalid.status_code, 400)
        too_long = self.client.post(
            "/contact",
            data={
                "sender_name": "Nguyễn Mai",
                "phone": "0901234567",
                "message": "x" * 2001,
            },
        )
        self.assertEqual(too_long.status_code, 400)

        self.assertEqual(self.client.get("/admin/messages").status_code, 302)
        self.login()
        inbox = self.client.get("/admin/messages")
        self.assertEqual(inbox.status_code, 200)
        self.assertIn(message_text.encode(), inbox.data)
        connection = get_connection(app.config["DATABASE"])
        chat_message_id = connection.execute(
            "SELECT id FROM customer_messages WHERE conversation_token = ?",
            (conversation_token,),
        ).fetchone()["id"]
        connection.close()
        staff_reply = "Dạ, shop có pate phù hợp cho mèo con ạ."
        reply_response = self.client.post(
            f"/admin/messages/{chat_message_id}/reply",
            data={"reply": staff_reply},
            follow_redirects=True,
        )
        self.assertEqual(reply_response.status_code, 200)
        self.assertIn(staff_reply.encode(), reply_response.data)
        customer_replies = self.client.get(
            f"/api/contact/replies?token={conversation_token}"
        )
        self.assertEqual(customer_replies.status_code, 200)
        self.assertEqual(customer_replies.json["replies"][0]["message"], staff_reply)
        self.assertEqual(
            self.client.post(
                "/admin/messages",
                data={"message_id": str(saved_message["id"]), "status": "handled"},
            ).status_code,
            302,
        )
        connection = get_connection(app.config["DATABASE"])
        status = connection.execute(
            "SELECT status FROM customer_messages WHERE id = ?",
            (saved_message["id"],),
        ).fetchone()["status"]
        connection.close()
        self.assertEqual(status, "handled")

    def test_pet_catalog_filters_and_pet_types_are_managed(self):
        initialize_database(app.config["DATABASE"])
        connection = get_connection(app.config["DATABASE"])
        seeded_pets = connection.execute(
            "SELECT name, pet_type FROM products WHERE category = 'pet'"
        ).fetchall()
        connection.close()
        self.assertGreaterEqual(len(seeded_pets), 8)
        self.assertEqual(
            {row["pet_type"] for row in seeded_pets},
            {"dog", "cat", "rodent", "squirrel"},
        )

        catalog = self.client.get("/products?category=pet")
        for animal in ("Chó", "Mèo", "Chuột", "Sóc"):
            with self.subTest(animal=animal):
                self.assertIn(animal.encode(), catalog.data)
        dogs = self.client.get("/products?category=pet&pet_type=dog")
        self.assertIn("Chó Golden Retriever".encode(), dogs.data)
        self.assertIn("Chó Corgi".encode(), dogs.data)
        self.assertNotIn("Mèo Ba Tư".encode(), dogs.data)
        hamsters = self.client.get("/products?category=pet&pet_type=rodent")
        self.assertIn("Chuột Hamster Bear".encode(), hamsters.data)
        self.assertIn(b"/static/images/hamster.svg", hamsters.data)
        hedgehog_image = self.client.get("/static/images/hedgehog.svg")
        self.assertEqual(hedgehog_image.status_code, 200)
        self.assertEqual(hedgehog_image.mimetype, "image/svg+xml")
        hedgehog_image.close()

        self.login()
        response = self.client.post(
            "/admin/products",
            data={
                "name": "Chó Golden thử nghiệm",
                "category": "pet",
                "pet_type": "dog",
                "price": "10000000",
                "stock": "1",
            },
        )
        self.assertEqual(response.status_code, 302)
        connection = get_connection(app.config["DATABASE"])
        pet = connection.execute(
            "SELECT pet_type FROM products WHERE name = 'Chó Golden thử nghiệm'"
        ).fetchone()
        connection.close()
        self.assertEqual(pet["pet_type"], "dog")

    def test_food_and_accessories_have_subcategory_filters(self):
        initialize_database(app.config["DATABASE"])
        connection = get_connection(app.config["DATABASE"])
        connection.execute(
            """
            UPDATE products SET subcategory = 'treats'
            WHERE name = 'Bánh thưởng mềm cho mèo'
            """
        )
        connection.commit()
        connection.close()
        initialize_database(app.config["DATABASE"])

        catalog = self.client.get("/products?category=food")
        for label in (
            "Thức ăn cho mèo",
            "Thức ăn cho chó",
            "Thức ăn cho thú nhỏ",
            "Pate & thức ăn ướt",
        ):
            with self.subTest(label=label):
                self.assertIn(escape(label).encode(), catalog.data)
        self.assertNotIn("Bánh thưởng & đồ ăn vặt".encode(), catalog.data)
        self.assertNotIn(b"subcategory=treats", catalog.data)

        dog_food = self.client.get(
            "/products?category=food&subcategory=dog-food"
        )
        self.assertIn("Hạt dinh dưỡng cho chó".encode(), dog_food.data)
        self.assertNotIn("Hạt dinh dưỡng cho mèo".encode(), dog_food.data)
        cat_food = self.client.get(
            "/products?category=food&subcategory=cat-food"
        )
        self.assertIn("Hạt dinh dưỡng cho mèo".encode(), cat_food.data)
        self.assertIn("Bánh thưởng mềm cho mèo".encode(), cat_food.data)
        connection = get_connection(app.config["DATABASE"])
        treat_product = connection.execute(
            "SELECT subcategory FROM products WHERE name = 'Bánh thưởng mềm cho mèo'"
        ).fetchone()
        connection.close()
        self.assertEqual(treat_product["subcategory"], "cat-food")
        wet_food = self.client.get(
            "/products?category=food&subcategory=wet-food"
        )
        self.assertIn("Pate cá hồi".encode(), wet_food.data)

        accessories = self.client.get("/products?category=accessory")
        for label in (
            "Vòng cổ & dây dắt",
            "Giường & đệm nằm",
            "Đồ chơi",
            "Bát ăn & bình nước",
            "Lồng & túi vận chuyển",
        ):
            with self.subTest(label=label):
                self.assertIn(escape(label).encode(), accessories.data)
        beds = self.client.get(
            "/products?category=accessory&subcategory=beds"
        )
        self.assertIn("Giường ngủ êm ái".encode(), beds.data)
        self.assertIn("Đệm nằm tròn cho mèo".encode(), beds.data)
        self.assertNotIn("Bát ăn chống trượt".encode(), beds.data)
        toys = self.client.get(
            "/products?category=accessory&subcategory=toys"
        )
        self.assertIn("Trụ cào móng kèm bóng".encode(), toys.data)
        bowls = self.client.get(
            "/products?category=accessory&subcategory=bowls"
        )
        self.assertIn("Bộ bát ăn inox chân đế".encode(), bowls.data)
        carriers = self.client.get(
            "/products?category=accessory&subcategory=cages-carriers"
        )
        self.assertIn("Túi đeo vận chuyển mèo".encode(), carriers.data)

        expected_images = {
            "Đồ chơi bóng và dây cho mèo": "cat-toy.svg",
            "Trụ cào móng kèm bóng": "cat-scratcher.svg",
            "Bát ăn chống trượt": "pet-bowls.svg",
            "Bộ bát ăn inox chân đế": "pet-bowls.svg",
            "Lồng vận chuyển thú cưng": "cat-carrier.svg",
            "Túi đeo vận chuyển mèo": "cat-carrier.svg",
            "Dây dắt chó đi dạo": "dog-leash.svg",
            "Đệm nằm tròn cho mèo": "cat-cushion.svg",
            "Vòng cổ thú cưng": "pet-collar-dog.jpg",
            "Giường ngủ êm ái": "pet-bed.jpg",
        }
        connection = get_connection(app.config["DATABASE"])
        accessory_images = connection.execute(
            "SELECT name, image_url FROM products WHERE name IN ({})".format(
                ",".join("?" for _ in expected_images)
            ),
            tuple(expected_images),
        ).fetchall()
        connection.close()
        self.assertEqual(len(accessory_images), len(expected_images))
        for product in accessory_images:
            expected_url = f"/static/images/{expected_images[product['name']]}"
            with self.subTest(accessory_image=product["name"]):
                self.assertEqual(product["image_url"], expected_url)
                image_response = self.client.get(expected_url)
                self.assertEqual(image_response.status_code, 200)
                expected_mimetype = (
                    "image/svg+xml" if expected_url.endswith(".svg") else "image/jpeg"
                )
                self.assertEqual(image_response.mimetype, expected_mimetype)
                image_response.close()

        self.login()
        response = self.client.post(
            "/admin/products",
            data={
                "name": "Đồ chơi thử nghiệm",
                "category": "accessory",
                "subcategory": "toys",
                "price": "50000",
                "stock": "2",
            },
        )
        self.assertEqual(response.status_code, 302)
        connection = get_connection(app.config["DATABASE"])
        product = connection.execute(
            "SELECT subcategory FROM products WHERE name = 'Đồ chơi thử nghiệm'"
        ).fetchone()
        connection.close()
        self.assertEqual(product["subcategory"], "toys")
        connection = get_connection(app.config["DATABASE"])
        product_id = connection.execute(
            "SELECT id FROM products WHERE name = 'Đồ chơi thử nghiệm'"
        ).fetchone()["id"]
        connection.close()
        self.client.post(
            f"/admin/products/{product_id}/update",
            data={
                "name": "Đồ chơi thử nghiệm",
                "category": "accessory",
                "subcategory": "bowls",
                "price": "50000",
            },
        )
        connection = get_connection(app.config["DATABASE"])
        product = connection.execute(
            "SELECT subcategory FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        connection.close()
        self.assertEqual(product["subcategory"], "bowls")

        response = self.client.post(
            "/admin/products",
            data={
                "name": "Mục con sai",
                "category": "food",
                "subcategory": "treats",
                "price": "50000",
                "stock": "1",
            },
            follow_redirects=True,
        )
        self.assertIn("không hợp lệ".encode(), response.data)
        connection = get_connection(app.config["DATABASE"])
        invalid_product = connection.execute(
            "SELECT id FROM products WHERE name = 'Mục con sai'"
        ).fetchone()
        connection.close()
        self.assertIsNone(invalid_product)

    def test_customer_and_admin_permissions(self):
        response = self.client.post(
            "/register",
            data={
                "username": "customer1",
                "name": "Khách hàng thử",
                "phone": "0901000099",
                "password": "customer-pass-1",
                "confirm_password": "customer-pass-1",
                "role": "admin",
            },
        )
        self.assertEqual(response.status_code, 302)

        connection = get_connection(app.config["DATABASE"])
        registered_user = connection.execute(
            "SELECT role FROM users WHERE username = 'customer1'"
        ).fetchone()
        connection.close()
        self.assertEqual(registered_user["role"], "customer")

        response = self.client.post(
            "/login",
            data={"username": "customer1", "password": "customer-pass-1"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/my-orders")
        self.assertEqual(self.client.get("/my-orders").status_code, 200)

        for url in (
            "/admin",
            "/admin/products",
            "/admin/orders",
            "/admin/messages",
            "/admin/customers",
            "/admin/employees",
            "/admin/services",
            "/admin/appointments",
            "/admin/reports",
        ):
            with self.subTest(customer_url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/admin/products",
                data={
                    "name": "Không được phép",
                    "category": "food",
                    "price": "1000",
                    "stock": "1",
                },
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/register").headers["Location"], "/my-orders"
        )

        self.client.get("/logout")
        self.login()
        self.assertEqual(self.client.get("/my-orders").status_code, 403)
        self.assertEqual(self.client.get("/admin").status_code, 200)

    def test_customer_sees_completed_appointment_status(self):
        self.client.post(
            "/register",
            data={
                "username": "appointment_customer",
                "name": "Khách đặt lịch",
                "phone": "0901000088",
                "password": "customer-pass-1",
                "confirm_password": "customer-pass-1",
            },
        )

        connection = get_connection(app.config["DATABASE"])
        service = connection.execute(
            "SELECT id FROM services WHERE active = 1 ORDER BY id LIMIT 1"
        ).fetchone()
        connection.close()
        appointment_at = (
            datetime.now() + timedelta(days=2)
        ).strftime("%Y-%m-%dT%H:%M")

        self.client.post(
            "/appointments/new",
            data={
                "name": "Khách đặt lịch",
                "phone": "0901000088",
                "pet_name": "Miu",
                "service_id": str(service["id"]),
                "appointment_at": appointment_at,
                "note": "Bé hiền",
            },
        )

        connection = get_connection(app.config["DATABASE"])
        appointment_id = connection.execute(
            "SELECT id FROM appointments ORDER BY id DESC LIMIT 1"
        ).fetchone()["id"]
        connection.close()

        self.client.get("/logout")
        self.login()
        self.client.post(
            "/admin/appointments",
            data={"appointment_id": str(appointment_id), "status": "completed"},
        )

        self.client.get("/logout")
        self.client.post(
            "/login",
            data={
                "username": "appointment_customer",
                "password": "customer-pass-1",
                "remember": "1",
            },
        )
        with self.client.session_transaction() as customer_session:
            self.assertTrue(customer_session.permanent)
        response = self.client.get("/my-orders")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Hoàn tất".encode("utf-8"), response.data)
        self.assertIn("Miu".encode("utf-8"), response.data)
        self.assertIn("lịch chăm sóc đã hoàn tất".encode("utf-8"), response.data)

    def test_guest_appointment_is_visible_after_customer_registers(self):
        connection = get_connection(app.config["DATABASE"])
        service = connection.execute(
            "SELECT id FROM services WHERE active = 1 ORDER BY id LIMIT 1"
        ).fetchone()
        connection.close()
        appointment_at = (
            datetime.now() + timedelta(days=2)
        ).strftime("%Y-%m-%dT%H:%M")

        self.client.post(
            "/appointments/new",
            data={
                "name": "Khách chưa đăng nhập",
                "phone": "0901000097",
                "pet_name": "Mun",
                "service_id": str(service["id"]),
                "appointment_at": appointment_at,
                "note": "Đặt trước khi tạo tài khoản",
            },
        )

        connection = get_connection(app.config["DATABASE"])
        appointment_id = connection.execute(
            "SELECT id FROM appointments ORDER BY id DESC LIMIT 1"
        ).fetchone()["id"]
        connection.close()

        self.client.post(
            "/register",
            data={
                "username": "guest_appointment",
                "name": "Khách chưa đăng nhập",
                "phone": "0901000097",
                "password": "customer-pass-1",
                "confirm_password": "customer-pass-1",
            },
        )

        self.client.get("/logout")
        self.login("admin", "admin123")
        self.client.post(
            "/admin/appointments",
            data={"appointment_id": str(appointment_id), "status": "confirmed"},
        )

        self.client.get("/logout")
        self.login("guest_appointment", "customer-pass-1")
        response = self.client.get("/my-orders")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Mun".encode("utf-8"), response.data)
        self.assertIn("Đã xác nhận".encode("utf-8"), response.data)

    def test_customer_profile_and_pending_order_cancellation(self):
        self.client.post(
            "/register",
            data={
                "username": "profile_customer",
                "name": "Nguyen Profile",
                "phone": "0901000096",
                "password": "customer-pass-1",
                "confirm_password": "customer-pass-1",
            },
        )
        self.client.post(
            "/login",
            data={
                "username": "profile_customer",
                "password": "customer-pass-1",
            },
        )

        profile = self.client.get("/profile")
        self.assertEqual(profile.status_code, 200)
        self.assertIn(b"Nguyen Profile", profile.data)

        response = self.client.post(
            "/profile",
            data={
                "name": "Nguyen Da Cap Nhat",
                "phone": "0901000095",
                "address": "Quan 7, TP HCM",
                "current_password": "",
                "new_password": "",
                "confirm_password": "",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Đã cập nhật hồ sơ tài khoản".encode("utf-8"), response.data)

        connection = get_connection(app.config["DATABASE"])
        product = connection.execute(
            "SELECT id, stock FROM products WHERE active = 1 AND stock > 0 LIMIT 1"
        ).fetchone()
        connection.close()
        self.client.post(f"/cart/add/{product['id']}")
        self.client.post(
            "/checkout",
            data={
                "name": "Nguyen Da Cap Nhat",
                "phone": "0901000095",
                "address": "Quan 7, TP HCM",
            },
        )
        connection = get_connection(app.config["DATABASE"])
        order = connection.execute(
            "SELECT id, status FROM orders ORDER BY id DESC LIMIT 1"
        ).fetchone()
        connection.close()

        detail = self.client.get(f"/my-orders/{order['id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(f"Đơn hàng #{order['id']}".encode("utf-8"), detail.data)

        cancel = self.client.post(
            f"/my-orders/{order['id']}/cancel",
            follow_redirects=True,
        )
        self.assertEqual(cancel.status_code, 200)
        connection = get_connection(app.config["DATABASE"])
        cancelled = connection.execute(
            "SELECT status FROM orders WHERE id = ?", (order["id"],)
        ).fetchone()["status"]
        connection.close()
        self.assertEqual(cancelled, "cancelled")

    def test_storefront_images_and_product_image_validation(self):
        homepage = self.client.get("/")
        for image in (
            "hero-puppy.jpg",
            "dog.jpg",
            "cat-kibble.jpg",
            "cat-wet-food.png",
            "pet-collar-dog.jpg",
            "pet-bed.jpg",
            "pet-grooming.jpg",
        ):
            with self.subTest(image=image):
                self.assertIn(f"/static/images/{image}".encode(), homepage.data)
                response = self.client.get(f"/static/images/{image}")
                self.assertEqual(response.status_code, 200)
                expected_mimetype = (
                    "image/png" if image.endswith(".png") else "image/jpeg"
                )
                self.assertEqual(response.mimetype, expected_mimetype)
                response.close()

        catalog = self.client.get("/products")
        self.assertIn(b"/static/images/cat.jpg", catalog.data)
        self.assertIn(b"/static/images/dog.jpg", catalog.data)
        detail = self.client.get("/products/1")
        self.assertIn(b"/static/images/cat.jpg", detail.data)
        bed_detail = self.client.get("/products/6")
        self.assertIn(b"/static/images/pet-bed.jpg", bed_detail.data)
        kibble_detail = self.client.get("/products/3")
        self.assertIn(b"/static/images/cat-kibble.jpg", kibble_detail.data)
        pate_detail = self.client.get("/products/4")
        self.assertIn(b"/static/images/cat-wet-food.png", pate_detail.data)

        self.login()
        response = self.client.post(
            "/admin/products",
            data={
                "name": "Vòng cổ thử nghiệm",
                "category": "accessory",
                "subcategory": "collars-leashes",
                "price": "150000",
                "stock": "1",
                "image_url": "/static/images/pet-collar-dog.jpg",
            },
        )
        self.assertEqual(response.status_code, 302)
        connection = get_connection(app.config["DATABASE"])
        image_url = connection.execute(
            "SELECT image_url FROM products WHERE name = 'Vòng cổ thử nghiệm'"
        ).fetchone()["image_url"]
        connection.close()
        self.assertEqual(image_url, "/static/images/pet-collar-dog.jpg")

        response = self.client.post(
            "/admin/products",
            data={
                "name": "Ảnh không hợp lệ",
                "category": "accessory",
                "subcategory": "collars-leashes",
                "price": "150000",
                "stock": "1",
                "image_url": "javascript:alert(1)",
            },
            follow_redirects=True,
        )
        self.assertIn("URL HTTPS".encode(), response.data)
        connection = get_connection(app.config["DATABASE"])
        invalid_product = connection.execute(
            "SELECT id FROM products WHERE name = 'Ảnh không hợp lệ'"
        ).fetchone()
        connection.close()
        self.assertIsNone(invalid_product)

    def test_customer_checkout_decrements_stock_and_records_order(self):
        response = self.client.post(
            "/register",
            data={
                "username": "mai",
                "name": "Mai Nguyen",
                "phone": "0901000001",
                "password": "strong-pass-1",
                "confirm_password": "strong-pass-1",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.login("mai", "strong-pass-1")
        self.client.post("/cart/add/1")
        response = self.client.post(
            "/checkout",
            data={
                "name": "Mai Nguyen",
                "phone": "0901000001",
                "address": "Quan 1, TP HCM",
                "payment_method": "bank_transfer",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Đơn hàng đã được gửi".encode(), response.data)
        connection = get_connection(app.config["DATABASE"])
        product = connection.execute("SELECT stock FROM products WHERE id = 1").fetchone()
        order = connection.execute("SELECT * FROM orders").fetchone()
        order_item = connection.execute("SELECT * FROM order_items").fetchone()
        connection.close()
        self.assertEqual(product["stock"], 2)
        self.assertEqual(order["status"], "pending")
        self.assertEqual(order["payment_method"], "bank_transfer")
        self.assertEqual(order_item["quantity"], 1)

    def test_inventory_adjustment_records_difference_and_product_delete_archives(self):
        self.login()
        response = self.client.post(
            "/admin/products/1/adjust-stock",
            data={"counted_stock": "1", "note": "Kiểm đếm thực tế"},
        )
        self.assertEqual(response.status_code, 302)
        connection = get_connection(app.config["DATABASE"])
        product = connection.execute(
            "SELECT stock, active FROM products WHERE id = 1"
        ).fetchone()
        movement = connection.execute(
            "SELECT movement_type, quantity, note FROM stock_movements WHERE product_id = 1"
        ).fetchone()
        connection.close()
        self.assertEqual(product["stock"], 1)
        self.assertEqual(movement["movement_type"], "adjustment")
        self.assertEqual(movement["quantity"], 2)
        self.assertIn("3 → 1", movement["note"])

        response = self.client.post("/admin/products/1/delete")
        self.assertEqual(response.status_code, 302)
        connection = get_connection(app.config["DATABASE"])
        product = connection.execute(
            "SELECT stock, active FROM products WHERE id = 1"
        ).fetchone()
        connection.close()
        self.assertEqual(product["active"], 0)
        self.assertEqual(product["stock"], 1)

    def test_checkout_rejects_unknown_payment_method(self):
        self.client.post("/cart/add/1")
        response = self.client.post(
            "/checkout",
            data={
                "name": "Khách thử",
                "phone": "0901000002",
                "address": "TP HCM",
                "payment_method": "unknown",
            },
            follow_redirects=True,
        )
        self.assertIn("Phương thức thanh toán không hợp lệ".encode(), response.data)
        connection = get_connection(app.config["DATABASE"])
        order_count = connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        connection.close()
        self.assertEqual(order_count, 0)

    def test_bank_transfer_checkout_offers_account_and_qr(self):
        checkout_page = self.client.get("/checkout")
        self.assertEqual(checkout_page.status_code, 302)
        self.client.post("/cart/add/1")
        checkout_page = self.client.get("/checkout")
        self.assertEqual(checkout_page.status_code, 200)
        self.assertIn("VietinBank".encode(), checkout_page.data)
        self.assertIn("102877211569".encode(), checkout_page.data)
        self.assertIn(b'value="account"', checkout_page.data)
        self.assertIn(b'value="qr"', checkout_page.data)
        self.assertIn(b"data:image/png;base64,", checkout_page.data)

        response = self.client.post(
            "/checkout",
            data={
                "name": "Khách chuyển khoản",
                "phone": "0901000098",
                "address": "TP HCM",
                "payment_method": "bank_transfer",
                "bank_transfer_method": "qr",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Mã QR đã điền sẵn số tiền".encode(), response.data)
        connection = get_connection(app.config["DATABASE"])
        order = connection.execute(
            "SELECT payment_method, bank_transfer_method FROM orders"
        ).fetchone()
        connection.close()
        self.assertEqual(order["payment_method"], "bank_transfer")
        self.assertEqual(order["bank_transfer_method"], "qr")

    def test_vietqr_payload_encodes_transfer_details_and_crc(self):
        payload = build_vietqr_payload(
            "970415",
            "102877211569",
            "HanaChu",
            amount=125000,
            note="Khách chuyển khoản",
        )
        self.assertIn("A000000727", payload)
        self.assertIn("970415", payload)
        self.assertIn("102877211569", payload)
        self.assertIn("QRIBFTTA", payload)
        self.assertIn("125000", payload)
        self.assertIn("Khách chuyển khoản".encode("utf-8")[:25].decode("utf-8", "ignore"), payload)
        self.assertTrue(
            payload.endswith(
                f"{binascii.crc_hqx(payload[:-4].encode('utf-8'), 0xFFFF):04X}"
            )
        )
        self.assertTrue(
            make_vietqr_data_uri("970415", "102877211569", "HanaChu").startswith(
                "data:image/png;base64,"
            )
        )

    def test_existing_database_gets_default_payment_method(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = os.path.join(temp_dir, "legacy.db")
            connection = get_connection(database_path)
            connection.execute(
                """
                CREATE TABLE orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_id INTEGER,
                    user_id INTEGER,
                    customer_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    address TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    total REAL NOT NULL,
                    created_at TEXT
                )
                """
            )
            connection.execute(
                "INSERT INTO orders (customer_name, phone, total) VALUES (?, ?, ?)",
                ("Khách cũ", "0901000003", 10000),
            )
            connection.commit()
            connection.close()

            initialize_database(database_path, seed=False)
            connection = get_connection(database_path)
            order = connection.execute(
                "SELECT payment_method, bank_transfer_method FROM orders WHERE id = 1"
            ).fetchone()
            connection.close()
            self.assertEqual(order["payment_method"], "cash_on_delivery")
            self.assertEqual(order["bank_transfer_method"], "account")

    def test_stock_intake_and_order_cancellation_restore_inventory(self):
        self.login()
        response = self.client.post(
            "/admin/products/1/stock",
            data={"quantity": "5", "unit_cost": "1200000", "note": "Nhập lô mới"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.client.post("/cart/add/1")
        self.client.post(
            "/checkout",
            data={"name": "Khách thử", "phone": "0901000002", "address": "TP HCM"},
        )
        connection = get_connection(app.config["DATABASE"])
        order_id = connection.execute("SELECT id FROM orders ORDER BY id DESC LIMIT 1").fetchone()["id"]
        connection.close()
        response = self.client.post(
            "/admin/orders",
            data={"order_id": str(order_id), "status": "cancelled"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        connection = get_connection(app.config["DATABASE"])
        product = connection.execute("SELECT stock FROM products WHERE id = 1").fetchone()
        movements = connection.execute(
            "SELECT movement_type, quantity FROM stock_movements WHERE product_id = 1 ORDER BY id"
        ).fetchall()
        connection.close()
        self.assertEqual(product["stock"], 8)
        self.assertEqual([(row["movement_type"], row["quantity"]) for row in movements], [("in", 5), ("out", 1), ("in", 1)])

    def test_admin_pages_and_role_permissions(self):
        for url in ("/admin", "/admin/products", "/admin/orders", "/admin/messages", "/admin/customers", "/admin/employees", "/admin/services", "/admin/appointments", "/admin/reports"):
            with self.subTest(anonymous_url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/login", response.headers["Location"])
        self.login()
        self.assertEqual(self.client.get("/my-orders").status_code, 403)
        for url in ("/admin", "/admin/products", "/admin/orders", "/admin/customers", "/admin/employees", "/admin/services", "/admin/appointments", "/admin/reports"):
            with self.subTest(admin_url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                if url == "/admin":
                    self.assertIn("Hana Pet House".encode(), response.data)
                    self.assertIn("HANA PET HOUSE · QUẢN LÝ".encode(), response.data)
                if url == "/admin/products":
                    self.assertIn("Xóa khỏi cửa hàng".encode(), response.data)
                    self.assertIn("Kiểm kê tồn thực tế".encode(), response.data)
                    self.assertNotIn(">Tin nhắn</a>".encode(), response.data)
        self.client.post(
            "/admin/employees",
            data={
                "username": "staff1",
                "name": "Nhan vien",
                "phone": "0901000003",
                "password": "staff-pass-1",
                "role": "staff",
            },
        )
        connection = get_connection(app.config["DATABASE"])
        staff_id = connection.execute(
            "SELECT id FROM users WHERE username = 'staff1'"
        ).fetchone()["id"]
        connection.close()
        self.client.get("/logout")
        self.login("staff1", "staff-pass-1")
        self.assertEqual(self.client.get("/admin/orders").status_code, 200)
        self.assertEqual(self.client.get("/admin/messages").status_code, 200)
        self.assertEqual(self.client.get("/my-orders").status_code, 403)
        self.assertEqual(self.client.get("/admin/products").status_code, 403)
        self.assertEqual(self.client.get("/admin/reports").status_code, 200)
        self.client.get("/logout")
        self.login()
        self.client.post(f"/admin/employees/{staff_id}/toggle")
        self.client.get("/logout")
        self.assertEqual(
            self.client.post(
                "/login",
                data={"username": "staff1", "password": "staff-pass-1"},
            ).status_code,
            200,
        )

    def test_reports_show_inventory_charts_and_complete_revenue_period(self):
        self.login()
        connection = get_connection(app.config["DATABASE"])
        cursor = connection.execute(
            """
            INSERT INTO orders (customer_name, phone, status, total)
            VALUES ('Khách thống kê', '0901000010', 'completed', 45000)
            """
        )
        connection.execute(
            """
            INSERT INTO order_items
                (order_id, product_id, product_name, quantity, unit_price)
            VALUES (?, 1, 'Sản phẩm thử', 1, 45000)
            """,
            (cursor.lastrowid,),
        )
        connection.commit()
        connection.close()

        for period in (7, 30, 90):
            with self.subTest(period=period):
                response = self.client.get(f"/admin/reports?period={period}")
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertEqual(
                    html.count('class="chart-column" title='),
                    period,
                )
                self.assertIn('data-chart="revenue"', html)
                self.assertIn('data-chart="inventory-stock"', html)
                self.assertIn('data-chart="stock-levels"', html)
                self.assertIn('data-chart="category-revenue"', html)
                self.assertIn("45.000 ₫", html)
                self.assertIn("Sắp hết (1–5)", html)

    def test_service_booking_and_customer_updates(self):
        self.login()
        self.client.post(
            "/admin/services",
            data={
                "name": "Chải lông",
                "description": "Chải lông nhẹ nhàng",
                "price": "110000",
            },
        )
        self.client.post(
            "/admin/customers",
            data={
                "name": "An Nguyen",
                "phone": "0901000004",
                "address": "Quan 3",
            },
        )
        connection = get_connection(app.config["DATABASE"])
        service_id = connection.execute(
            "SELECT id FROM services WHERE name = 'Chải lông'"
        ).fetchone()["id"]
        customer_id = connection.execute(
            "SELECT id FROM customers WHERE phone = '0901000004'"
        ).fetchone()["id"]
        connection.close()
        self.client.post(
            f"/admin/customers/{customer_id}/update",
            data={
                "name": "An Nguyen",
                "phone": "0901000004",
                "address": "Quan 5",
            },
        )
        appointment_at = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(
            "/appointments/new",
            data={
                "name": "An Nguyen",
                "phone": "0901000004",
                "pet_name": "Bông",
                "service_id": str(service_id),
                "appointment_at": appointment_at,
                "note": "Bé hơi nhút nhát",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        connection = get_connection(app.config["DATABASE"])
        customer = connection.execute(
            "SELECT address FROM customers WHERE id = ?", (customer_id,)
        ).fetchone()
        appointment = connection.execute("SELECT * FROM appointments").fetchone()
        connection.close()
        self.assertEqual(customer["address"], "Quan 5")
        self.assertEqual(appointment["pet_name"], "Bông")


if __name__ == "__main__":
    unittest.main()
