import sys
from PyQt5.QtWidgets import QApplication
from login import LoginWindow


app = QApplication(sys.argv)


app.setStyleSheet("""
QPushButton {
    padding: 8px 12px;
    border-radius: 8px;
    font-weight: bold;
}

QPushButton#btn_add {
    background-color: #2ecc71;
    color: white;
}
QPushButton#btn_add:hover {
    background-color: #27ae60;
}

QPushButton#btn_edit {
    background-color: #f39c12;
    color: white;
}
QPushButton#btn_edit:hover {
    background-color: #d68910;
}

QPushButton#btn_delete {
    background-color: #e74c3c;
    color: white;
}
QPushButton#btn_delete:hover {
    background-color: #c0392b;
}
""")

window = LoginWindow()
window.show()

sys.exit(app.exec_())