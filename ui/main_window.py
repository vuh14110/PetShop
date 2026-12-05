from PyQt5.QtWidgets import *

from ui.home_page import HomePage
from ui.pet_tab import PetTab
from ui.customer_tab import CustomerTab
from ui.service_tab import ServiceTab
from ui.order_tab import OrderTab
from ui.appointment_tab import AppointmentTab


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("🐾 Pet Shop Management")
        self.resize(1000, 600)

        # ================= MAIN WIDGET =================
        main_widget = QWidget()
        main_layout = QHBoxLayout()

        # ================= SIDEBAR =================
        sidebar = QVBoxLayout()
        sidebar.setSpacing(10)

        btn_home = QPushButton("🏠 Trang chủ")
        btn_pet = QPushButton("🐶 Thú cưng")
        btn_customer = QPushButton("👤 Khách hàng")
        btn_service = QPushButton("🛁 Dịch vụ")
        btn_order = QPushButton("🧾 Đơn hàng")
        btn_appointment = QPushButton("📅 Lịch hẹn")

        # style nhẹ cho đẹp
        for btn in [btn_home, btn_pet, btn_customer, btn_service, btn_order, btn_appointment]:
            btn.setMinimumHeight(40)

        sidebar.addWidget(btn_home)
        sidebar.addWidget(btn_pet)
        sidebar.addWidget(btn_customer)
        sidebar.addWidget(btn_service)
        sidebar.addWidget(btn_order)
        sidebar.addWidget(btn_appointment)
        sidebar.addStretch()

        # container widget cho sidebar
        sidebar_widget = QWidget()
        sidebar_widget.setLayout(sidebar)
        sidebar_widget.setMaximumWidth(200)

        # ================= STACK =================
        self.stack = QStackedWidget()

        self.home_page = HomePage()
        self.pet_page = PetTab()
        self.customer_page = CustomerTab()
        self.service_page = ServiceTab()
        self.order_page = OrderTab()
        self.appointment_page = AppointmentTab()

        self.stack.addWidget(self.home_page)         # index 0
        self.stack.addWidget(self.pet_page)          # 1
        self.stack.addWidget(self.customer_page)     # 2
        self.stack.addWidget(self.service_page)      # 3
        self.stack.addWidget(self.order_page)        # 4
        self.stack.addWidget(self.appointment_page)  # 5

        # ================= CONNECT =================
        btn_home.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        btn_pet.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        btn_customer.clicked.connect(lambda: self.stack.setCurrentIndex(2))
        btn_service.clicked.connect(lambda: self.stack.setCurrentIndex(3))
        btn_order.clicked.connect(lambda: self.stack.setCurrentIndex(4))
        btn_appointment.clicked.connect(lambda: self.stack.setCurrentIndex(5))

        # ================= MAIN LAYOUT =================
        main_layout.addWidget(sidebar_widget)
        main_layout.addWidget(self.stack)

        main_widget.setLayout(main_layout)
        self.setCentralWidget(main_widget)