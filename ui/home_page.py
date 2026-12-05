from PyQt5.QtWidgets import *

class HomePage(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        title = QLabel("🏠 Trang chủ")
        title.setStyleSheet("font-size:20px; font-weight:bold;")

        info = QLabel("Chào mừng đến hệ thống quản lý Pet Shop")

        layout.addWidget(title)
        layout.addWidget(info)
        layout.addStretch()

        self.setLayout(layout)