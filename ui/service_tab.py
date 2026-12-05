from PyQt5.QtWidgets import *
from db import fetch_all, execute_query


class ServiceTab(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        # ================= TITLE =================
        title = QLabel("🛁 Dịch vụ chăm sóc")
        title.setStyleSheet("font-size:16px; font-weight:bold;")
        layout.addWidget(title)

        # ================= TABLE =================
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Tên dịch vụ", "Giá"])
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
        btn_add.clicked.connect(self.add_service)
        btn_edit.clicked.connect(self.edit_service)
        btn_delete.clicked.connect(self.delete_service)

        self.setLayout(layout)

        self.load_data()

    # ================= LOAD DATA =================
    def load_data(self):
        rows = fetch_all("SELECT * FROM Services")

        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(str(val)))

    # ================= ADD =================
    def add_service(self):
        name, ok1 = QInputDialog.getText(self, "Thêm dịch vụ", "Tên:")
        if not ok1 or not name:
            return

        price, ok2 = QInputDialog.getDouble(self, "Thêm dịch vụ", "Giá:", 0, 0)
        if not ok2:
            return

        execute_query(f"""
        INSERT INTO Services (Name, Price)
        VALUES (N'{name}', {price})
        """)

        self.load_data()

    # ================= EDIT =================
    def edit_service(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 dịch vụ!")
            return

        service_id = self.table.item(row, 0).text()
        name = self.table.item(row, 1).text()
        price = self.table.item(row, 2).text()

        new_name, ok1 = QInputDialog.getText(self, "Sửa dịch vụ", "Tên:", text=name)
        if not ok1 or not new_name:
            return

        new_price, ok2 = QInputDialog.getDouble(
            self, "Sửa dịch vụ", "Giá:", float(price), 0
        )
        if not ok2:
            return

        execute_query(f"""
        UPDATE Services
        SET Name = N'{new_name}',
            Price = {new_price}
        WHERE ServiceID = {service_id}
        """)

        self.load_data()

    # ================= DELETE =================
    def delete_service(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 dịch vụ!")
            return

        service_id = self.table.item(row, 0).text()

        confirm = QMessageBox.question(
            self,
            "Xoá dịch vụ",
            "Bạn chắc chắn muốn xoá dịch vụ này?",
            QMessageBox.Yes | QMessageBox.No
        )

        if confirm == QMessageBox.Yes:
            execute_query(f"DELETE FROM Services WHERE ServiceID = {service_id}")
            self.load_data()