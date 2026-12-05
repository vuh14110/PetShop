from PyQt5.QtWidgets import *
from db import get_connection
class LoginWindow(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Login - PetShop")
        self.resize(300, 180)

        layout = QVBoxLayout()

        self.username = QLineEdit()
        self.username.setPlaceholderText("Username")

        self.password = QLineEdit()
        self.password.setPlaceholderText("Password")
        self.password.setEchoMode(QLineEdit.Password)

        btn_login = QPushButton("Đăng nhập")
        btn_login.clicked.connect(self.check_login)

        layout.addWidget(QLabel("Đăng nhập hệ thống"))
        layout.addWidget(self.username)
        layout.addWidget(self.password)
        layout.addWidget(btn_login)

        self.setLayout(layout)

    def check_login(self):
        user = self.username.text()
        pwd = self.password.text()

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM Users WHERE Username=? AND Password=?",
            (user, pwd)
        )

        result = cursor.fetchone()

        if result:
            QMessageBox.information(self, "OK", "Đăng nhập thành công!")

            from ui.main_window import MainWindow
            self.main = MainWindow()
            self.main.show()
            self.close()
        else:
            QMessageBox.warning(self, "Lỗi", "Sai tài khoản hoặc mật khẩu!")