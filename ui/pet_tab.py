from PyQt5.QtWidgets import *
from db import get_connection, execute_query


class PetTab(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        # ================= TITLE =================
        title = QLabel("Quản lý thú cưng")
        title.setStyleSheet("font-size:16px; font-weight:bold;")

        # ================= TABLE =================
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Name", "Type", "Breed", "Age", "Price", "Quantity"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)

        # ================= BUTTONS =================
        btn_layout = QHBoxLayout()

        btn_add = QPushButton("➕ Thêm")
        btn_edit = QPushButton("✏️ Sửa")
        btn_delete = QPushButton("🗑️ Xoá")

        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_edit)
        btn_layout.addWidget(btn_delete)

        btn_add.clicked.connect(self.add_pet)
        btn_edit.clicked.connect(self.edit_pet)
        btn_delete.clicked.connect(self.delete_pet)

        layout.addWidget(title)
        layout.addWidget(self.table)
        layout.addLayout(btn_layout)

        self.setLayout(layout)
        self.load_data()

    # ================= LOAD =================
    def load_data(self):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM Pets")

        rows = cursor.fetchall()

        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(str(val)))

    # ================= ADD =================
    def add_pet(self):
        name, ok = QInputDialog.getText(self, "Thêm", "Tên thú cưng:")
        if not ok or not name:
            return

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Pets(Name, Price, Quantity) VALUES (?, ?, ?)",
            (name, 100000, 1)
        )
        conn.commit()
        self.load_data()

    # ================= EDIT =================
    def edit_pet(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 dòng!")
            return

        pet_id = self.table.item(row, 0).text()
        name = self.table.item(row, 1).text()

        new_name, ok = QInputDialog.getText(
            self, "Sửa", "Tên mới:", text=name
        )

        if not ok or not new_name:
            return

        execute_query(
            f"UPDATE Pets SET Name = N'{new_name}' WHERE PetID = {pet_id}"
        )

        self.load_data()

    # ================= DELETE =================
    def delete_pet(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(self, "Lỗi", "Chọn 1 dòng!")
            return

        pet_id = self.table.item(row, 0).text()

        confirm = QMessageBox.question(
            self,
            "Xoá",
            "Bạn chắc chắn muốn xoá?",
            QMessageBox.Yes | QMessageBox.No
        )

        if confirm == QMessageBox.Yes:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM Pets WHERE PetID=?", pet_id)
            conn.commit()

            self.load_data()