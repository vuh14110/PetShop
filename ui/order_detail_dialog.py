from PyQt5.QtWidgets import *
from db import fetch_all, execute_query


class OrderDetailDialog(QDialog):

    def __init__(self, order_id):
        super().__init__()

        self.order_id = order_id

        self.setWindowTitle(
            f"Chi tiết đơn hàng #{order_id}"
        )

        self.resize(900, 500)

        layout = QVBoxLayout()

        # ===== TITLE =====
        title = QLabel(
            f"📋 Chi tiết đơn hàng #{order_id}"
        )
        title.setStyleSheet("""
            font-size:18px;
            font-weight:bold;
        """)

        layout.addWidget(title)

        # ===== FORM =====
        form = QFormLayout()

        self.cbo_pet = QComboBox()

        pets = fetch_all("""
            SELECT PetID, Name
            FROM Pets
        """)

        for pet in pets:
            self.cbo_pet.addItem(
                f"{pet[0]} - {pet[1]}",
                pet[0]
            )

        self.txt_quantity = QLineEdit()
        self.txt_price = QLineEdit()

        form.addRow("Thú cưng:", self.cbo_pet)
        form.addRow("Số lượng:", self.txt_quantity)
        form.addRow("Đơn giá:", self.txt_price)

        layout.addLayout(form)

        # ===== TABLE =====
        self.table = QTableWidget()

        self.table.setColumnCount(6)

        self.table.setHorizontalHeaderLabels([
            "DetailID",
            "PetID",
            "Tên thú cưng",
            "Số lượng",
            "Giá",
            "Thành tiền"
        ])

        self.table.horizontalHeader().setStretchLastSection(True)

        layout.addWidget(self.table)

        # ===== BUTTON =====
        btn_layout = QHBoxLayout()

        btn_add = QPushButton("➕ Thêm")
        btn_edit = QPushButton("✏️ Sửa")
        btn_delete = QPushButton("🗑 Xóa")

        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_edit)
        btn_layout.addWidget(btn_delete)

        layout.addLayout(btn_layout)

        self.setLayout(layout)

        btn_add.clicked.connect(self.add_detail)
        btn_edit.clicked.connect(self.edit_detail)
        btn_delete.clicked.connect(self.delete_detail)

        self.table.cellClicked.connect(
            self.select_row
        )

        self.selected_id = None

        self.load_data()

    def load_data(self):

        query = f"""
        SELECT
            od.OrderDetailID,
            od.PetID,
            p.Name,
            od.Quantity,
            od.Price,
            od.Quantity * od.Price
        FROM OrderDetails od
        JOIN Pets p
            ON od.PetID = p.PetID
        WHERE od.OrderID = {self.order_id}
        """

        rows = fetch_all(query)

        self.table.setRowCount(len(rows))

        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                self.table.setItem(
                    i,
                    j,
                    QTableWidgetItem(str(value))
                )

    def select_row(self, row, column):

        self.selected_id = self.table.item(
            row, 0
        ).text()

        pet_id = int(
            self.table.item(row, 1).text()
        )

        index = self.cbo_pet.findData(
            pet_id
        )

        if index >= 0:
            self.cbo_pet.setCurrentIndex(index)

        self.txt_quantity.setText(
            self.table.item(row, 3).text()
        )

        self.txt_price.setText(
            self.table.item(row, 4).text()
        )

    def add_detail(self):

        pet_id = self.cbo_pet.currentData()

        quantity = self.txt_quantity.text()

        price = self.txt_price.text()

        query = """
        INSERT INTO OrderDetails
        (
            OrderID,
            PetID,
            Quantity,
            Price
        )
        VALUES (?, ?, ?, ?)
        """

        execute_query(
            query,
            (
                self.order_id,
                pet_id,
                quantity,
                price
            )
        )

        self.update_total()

        self.load_data()

    def edit_detail(self):

        if not self.selected_id:
            QMessageBox.warning(
                self,
                "Lỗi",
                "Chọn 1 dòng!"
            )
            return

        pet_id = self.cbo_pet.currentData()

        quantity = self.txt_quantity.text()

        price = self.txt_price.text()

        query = """
        UPDATE OrderDetails
        SET
            PetID=?,
            Quantity=?,
            Price=?
        WHERE OrderDetailID=?
        """

        execute_query(
            query,
            (
                pet_id,
                quantity,
                price,
                self.selected_id
            )
        )

        self.update_total()

        self.load_data()

    def delete_detail(self):

        if not self.selected_id:
            QMessageBox.warning(
                self,
                "Lỗi",
                "Chọn 1 dòng!"
            )
            return

        execute_query(
            """
            DELETE FROM OrderDetails
            WHERE OrderDetailID=?
            """,
            (self.selected_id,)
        )

        self.update_total()

        self.load_data()

    def update_total(self):

        execute_query(
            """
            UPDATE Orders
            SET Total =
            (
                SELECT
                ISNULL(
                    SUM(Quantity * Price),
                    0
                )
                FROM OrderDetails
                WHERE OrderID = ?
            )
            WHERE OrderID = ?
            """,
            (
                self.order_id,
                self.order_id
            )
        )