import base64
from io import BytesIO

import qrcode
from qrcode.constants import ERROR_CORRECT_M


def _tlv(tag, value):
    encoded_value = str(value).encode("utf-8")
    if len(encoded_value) > 99:
        raise ValueError(f"VietQR field {tag} exceeds its 99-byte limit.")
    return f"{tag}{len(encoded_value):02d}{encoded_value.decode('utf-8')}"


def _truncate_utf8(value, max_bytes):
    return value.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")


def build_vietqr_payload(bank_bin, account_number, account_name, amount=None, note=None):
    if not bank_bin.isdigit() or len(bank_bin) != 6:
        raise ValueError("VietQR requires a six-digit bank BIN.")
    if not account_number.isdigit() or not 1 <= len(account_number) <= 19:
        raise ValueError("VietQR requires a valid bank account number.")
    if not account_name or len(account_name.encode("utf-8")) > 25:
        raise ValueError("VietQR account name must be between 1 and 25 UTF-8 bytes.")

    account_info = _tlv("00", bank_bin) + _tlv("01", account_number)
    merchant_account = (
        _tlv("00", "A000000727")
        + _tlv("01", account_info)
        + _tlv("02", "QRIBFTTA")
    )
    payload = (
        _tlv("00", "01")
        + _tlv("01", "12" if amount is not None else "11")
        + _tlv("38", merchant_account)
        + _tlv("53", "704")
        + _tlv("58", "VN")
        + _tlv("59", account_name)
        + _tlv("60", "HANOI")
    )

    if amount is not None:
        if amount <= 0:
            raise ValueError("VietQR amount must be greater than zero.")
        payload += _tlv("54", str(int(round(amount))))
    if note:
        payload += _tlv("62", _tlv("08", _truncate_utf8(note, 25)))

    payload += "6304"
    checksum = 0xFFFF
    for byte in payload.encode("utf-8"):
        checksum ^= byte << 8
        for _ in range(8):
            checksum = (
                ((checksum << 1) ^ 0x1021) & 0xFFFF
                if checksum & 0x8000
                else (checksum << 1) & 0xFFFF
            )
    return payload + f"{checksum:04X}"


def make_vietqr_data_uri(bank_bin, account_number, account_name, amount=None, note=None):
    payload = build_vietqr_payload(
        bank_bin,
        account_number,
        account_name,
        amount=amount,
        note=note,
    )
    code = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=7,
        border=4,
    )
    code.add_data(payload)
    code.make(fit=True)
    image = code.make_image(fill_color="#25291f", back_color="white")
    output = BytesIO()
    image.save(output, format="PNG")
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"
