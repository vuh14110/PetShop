from PyQt5.QtWidgets import *
from db import fetch_all, execute_query


class CustomerTab(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        # ================= TITLE =================
        title = QLabel("👤 Quản lý khách hàng")
        title.setStyleSheet("font-size:16px; font-weight:bold;")
        layout.addWidget(title)

        # ================= TABLE =================
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Tên", "SĐT", "Địa chỉ"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)

        layout.addWidget(self.table)

        # ================= BUTTONS =================
        btn_layout = QHBoxLayout()

        btn_add = QPushButton("➕ Thêm")
        btn_edit = QPushButton("✏️ Sửa")
        btn_delete = QPushButton("🗑️ Xoá")

        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_edit)
        btn_layout.addWidget(btn_delete)

        layout.addLayout(btn_layout)

        # ================= EVENTS =================
        btn_add.clicked.connect(self.add_customer)
        btn_edit.clicked.connect(self.edit_customer)
        btn_delete.clicked.connect(self.delete_customer)

        self.setLayout(layout)

        # LOAD DATA
        self.load_data()

    # ================= LOAD DATA =================
    def load_data(self):
        rows = fetch_all("SELECT * FROM Customers")

        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(str(val)))

    # ================= ADD =================
    def add_customer(self):
        name, ok1 = QInputDialog.getText(self, "Thêm khách hàng", "Tên:")
        if not ok1 or not name:
            return

        phone, ok2 = QInputDialog.getText(self, "Thêm khách hàng", "SĐT:")
        if not ok2 or not phone:
            return

        address, ok3 = QInputDialog.getText(self, "Thêm khách hàng", "Địa chỉ:")
        if not ok3 or not address:
            return

        query = f"""
        INSERT INTO Customers (Name, Phone, Address)
        VALUES (N'{name}', '{phone}', N'{address}')
        """
        execute_query(query)
        self.load_data()

    # ================= EDIT =================
    def edit_customer(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 khách hàng!")
            return

        customer_id = self.table.item(row, 0).text()
        name = self.table.item(row, 1).text()
        phone = self.table.item(row, 2).text()
        address = self.table.item(row, 3).text()

        new_name, ok1 = QInputDialog.getText(
            self, "Sửa khách hàng", "Tên:", text=name
        )
        if not ok1 or not new_name:
            return

        new_phone, ok2 = QInputDialog.getText(
            self, "Sửa khách hàng", "SĐT:", text=phone
        )
        if not ok2 or not new_phone:
            return

        new_address, ok3 = QInputDialog.getText(
            self, "Sửa khách hàng", "Địa chỉ:", text=address
        )
        if not ok3 or not new_address:
            return

        query = f"""
        UPDATE Customers
        SET Name = N'{new_name}',
            Phone = '{new_phone}',
            Address = N'{new_address}'
        WHERE CustomerID = {customer_id}
        """
        execute_query(query)
        self.load_data()

    # ================= DELETE =================
    def delete_customer(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 khách hàng!")
            return

        customer_id = self.table.item(row, 0).text()

        confirm = QMessageBox.question(
            self,
            "Xoá khách hàng",
            "Bạn chắc chắn muốn xoá khách hàng này?",
            QMessageBox.Yes | QMessageBox.No
        )

        if confirm == QMessageBox.Yes:
            query = f"DELETE FROM Customers WHERE CustomerID = {customer_id}"
            execute_query(query)
            self.load_data()