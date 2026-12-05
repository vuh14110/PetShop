from PyQt5.QtWidgets import *
from db import fetch_all, execute_query

class AppointmentTab(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        title = QLabel("📅 Lịch hẹn dịch vụ")
        title.setStyleSheet("font-size:16px; font-weight:bold;")

        # ===== TABLE =====
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["ID", "Khách hàng", "Dịch vụ", "Ngày hẹn"])
        self.table.horizontalHeader().setStretchLastSection(True)

        # ===== BUTTONS =====
        btn_add = QPushButton("➕ Thêm")
        btn_add.setObjectName("btn_add")

        btn_edit = QPushButton("✏️ Sửa")
        btn_edit.setObjectName("btn_edit")

        btn_delete = QPushButton("🗑️ Xoá")
        btn_delete.setObjectName("btn_delete")

        btn_layout = QHBoxLayout()
        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_edit)
        btn_layout.addWidget(btn_delete)

        layout.addWidget(title)
        layout.addLayout(btn_layout)
        layout.addWidget(self.table)

        self.setLayout(layout)

        # ===== CONNECT =====
        btn_add.clicked.connect(self.add_appointment)
        btn_edit.clicked.connect(self.edit_appointment)
        btn_delete.clicked.connect(self.delete_appointment)

        self.load_data()

    # ================= LOAD =================
    def load_data(self):
        query = """
        SELECT a.AppointmentID, c.Name, s.Name, a.AppointmentDate
        FROM Appointments a
        JOIN Customers c ON a.CustomerID = c.CustomerID
        JOIN Services s ON a.ServiceID = s.ServiceID
        """
        rows = fetch_all(query)

        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(str(val)))

    # ================= ADD =================
    def add_appointment(self):
        customers = fetch_all("SELECT CustomerID, Name FROM Customers")
        services = fetch_all("SELECT ServiceID, Name FROM Services")

        if not customers or not services:
            QMessageBox.warning(self, "Lỗi", "Thiếu khách hàng hoặc dịch vụ!")
            return

        # chọn khách
        customer_items = [f"{c[0]} - {c[1]}" for c in customers]
        c_item, ok1 = QInputDialog.getItem(self, "Chọn khách", "Khách:", customer_items, 0, False)
        if not ok1:
            return

        # chọn dịch vụ
        service_items = [f"{s[0]} - {s[1]}" for s in services]
        s_item, ok2 = QInputDialog.getItem(self, "Chọn dịch vụ", "Dịch vụ:", service_items, 0, False)
        if not ok2:
            return

        # nhập ngày
        date, ok3 = QInputDialog.getText(self, "Ngày hẹn", "Nhập (YYYY-MM-DD HH:MM):")
        if not ok3 or not date:
            return

        customer_id = c_item.split(" - ")[0]
        service_id = s_item.split(" - ")[0]

        query = f"""
        INSERT INTO Appointments (CustomerID, ServiceID, AppointmentDate)
        VALUES ({customer_id}, {service_id}, '{date}')
        """
        execute_query(query)
        self.load_data()

    # ================= EDIT =================
    def edit_appointment(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 lịch hẹn!")
            return

        appointment_id = self.table.item(row, 0).text()

        customers = fetch_all("SELECT CustomerID, Name FROM Customers")
        services = fetch_all("SELECT ServiceID, Name FROM Services")

        customer_items = [f"{c[0]} - {c[1]}" for c in customers]
        service_items = [f"{s[0]} - {s[1]}" for s in services]

        c_item, ok1 = QInputDialog.getItem(self, "Sửa", "Khách:", customer_items, 0, False)
        if not ok1:
            return

        s_item, ok2 = QInputDialog.getItem(self, "Sửa", "Dịch vụ:", service_items, 0, False)
        if not ok2:
            return

        date, ok3 = QInputDialog.getText(self, "Sửa", "Ngày (YYYY-MM-DD HH:MM):")
        if not ok3 or not date:
            return

        customer_id = c_item.split(" - ")[0]
        service_id = s_item.split(" - ")[0]

        query = f"""
        UPDATE Appointments
        SET CustomerID = {customer_id},
            ServiceID = {service_id},
            AppointmentDate = '{date}'
        WHERE AppointmentID = {appointment_id}
        """
        execute_query(query)
        self.load_data()

    # ================= DELETE =================
    def delete_appointment(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 lịch hẹn!")
            return

        appointment_id = self.table.item(row, 0).text()

        confirm = QMessageBox.question(self, "Xoá", "Bạn chắc chắn xoá lịch hẹn?")
        if confirm == QMessageBox.Yes:
            query = f"DELETE FROM Appointments WHERE AppointmentID = {appointment_id}"
            execute_query(query)
            self.load_data()