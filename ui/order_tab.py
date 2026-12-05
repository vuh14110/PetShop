from PyQt5.QtWidgets import *
from db import fetch_all, execute_query
from ui.order_detail_dialog import OrderDetailDialog

class OrderTab(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        # ================= TITLE =================
        title = QLabel("🧾 Quản lý đơn hàng")
        title.setStyleSheet("font-size:16px; font-weight:bold;")
        layout.addWidget(title)

        # ================= TABLE =================
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(
            ["OrderID", "CustomerID", "Ngày", "Tổng tiền"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)

        layout.addWidget(self.table)

        # ================= BUTTONS =================
        btn_layout = QHBoxLayout()

        btn_add = QPushButton("➕ Thêm")
        btn_edit = QPushButton("✏️ Sửa")
        btn_delete = QPushButton("🗑️ Xoá")
        btn_detail = QPushButton("📋 Chi tiết")

        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_edit)
        btn_layout.addWidget(btn_delete)
        btn_layout.addWidget(btn_detail)

        layout.addLayout(btn_layout)

        # ================= EVENTS =================
        btn_add.clicked.connect(self.add_order)
        btn_edit.clicked.connect(self.edit_order)
        btn_delete.clicked.connect(self.delete_order)
        btn_detail.clicked.connect(self.show_details)

        self.setLayout(layout)

        # LOAD DATA
        self.load_data()

    # ================= LOAD DATA =================
    def load_data(self):
        rows = fetch_all("SELECT * FROM Orders")

        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(str(val)))

    # ================= ADD ORDER =================
    def add_order(self):
        customers = fetch_all("SELECT CustomerID, Name FROM Customers")

        if not customers:
            QMessageBox.warning(self, "Lỗi", "Chưa có khách hàng!")
            return

        items = [f"{c[0]} - {c[1]}" for c in customers]

        item, ok = QInputDialog.getItem(
            self, "Thêm đơn hàng", "Chọn khách hàng:", items, 0, False
        )

        if ok and item:
            customer_id = item.split(" - ")[0]

            query = f"""
            INSERT INTO Orders (CustomerID)
            VALUES ({customer_id})
            """
            execute_query(query)
            self.load_data()

    # ================= EDIT ORDER =================
    def edit_order(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 đơn hàng!")
            return

        order_id = self.table.item(row, 0).text()

        customers = fetch_all("SELECT CustomerID, Name FROM Customers")
        items = [f"{c[0]} - {c[1]}" for c in customers]

        item, ok = QInputDialog.getItem(
            self, "Sửa đơn hàng", "Chọn khách hàng:", items, 0, False
        )

        if ok and item:
            customer_id = item.split(" - ")[0]

            query = f"""
            UPDATE Orders
            SET CustomerID = {customer_id}
            WHERE OrderID = {order_id}
            """
            execute_query(query)
            self.load_data()

    # ================= DELETE ORDER =================
    def delete_order(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 đơn hàng!")
            return

        order_id = self.table.item(row, 0).text()

        confirm = QMessageBox.question(
            self,
            "Xoá đơn hàng",
            "Bạn chắc chắn muốn xoá đơn hàng này?",
            QMessageBox.Yes | QMessageBox.No
        )

        if confirm == QMessageBox.Yes:
            query = f"DELETE FROM Orders WHERE OrderID = {order_id}"
            execute_query(query)
            self.load_data()

    def show_details(self):

        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(
            self,
            "Lỗi",
            "Chọn một đơn hàng!"
        )
        return

        order_id = self.table.item(row, 0).text()

        dialog = OrderDetailDialog(order_id)

        dialog.exec_()

        self.load_data()