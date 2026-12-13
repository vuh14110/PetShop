document.addEventListener("DOMContentLoaded", function () {
  const paymentMethod = document.querySelector('[name="payment_method"]');
  const transferOptions = document.querySelector("[data-bank-transfer-options]");
  const transferPanels = document.querySelectorAll("[data-bank-transfer-panel]");
  const transferChoices = document.querySelectorAll('[name="bank_transfer_method"]');
  const customerName = document.querySelector('[name="name"]');
  const transferNote = document.querySelector("[data-transfer-note]");

  if (!paymentMethod || !transferOptions) return;

  function updateTransferOptions() {
    const isBankTransfer = paymentMethod.value === "bank_transfer";
    transferOptions.hidden = !isBankTransfer;
    transferChoices.forEach(function (choice) {
      choice.required = isBankTransfer;
    });
  }

  function updateTransferPanel() {
    const selected = document.querySelector('[name="bank_transfer_method"]:checked');
    transferPanels.forEach(function (panel) {
      panel.hidden = !selected || panel.dataset.bankTransferPanel !== selected.value;
    });
  }

  paymentMethod.addEventListener("change", updateTransferOptions);
  transferChoices.forEach(function (choice) {
    choice.addEventListener("change", updateTransferPanel);
  });
  if (customerName && transferNote) {
    customerName.addEventListener("input", function () {
      let note = "";
      let byteLength = 0;
      for (const character of customerName.value.trim()) {
        const characterLength = new TextEncoder().encode(character).length;
        if (byteLength + characterLength > 25) break;
        note += character;
        byteLength += characterLength;
      }
      transferNote.textContent = note || "Tên khách hàng";
    });
  }

  updateTransferOptions();
  updateTransferPanel();
});
