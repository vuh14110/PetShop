document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll("[data-table-search]").forEach(function (input) {
    const table = document.getElementById(input.dataset.tableSearch);
    if (!table) return;

    const statusFilter = document.querySelector(
      '[data-status-filter="' + input.dataset.tableSearch + '"]',
    );

    function filterRows() {
      const query = input.value.trim().toLocaleLowerCase("vi");
      const status = statusFilter ? statusFilter.value : "";

      table.querySelectorAll("tbody tr[data-search]").forEach(function (row) {
        const matchesText = row.dataset.search
          .toLocaleLowerCase("vi")
          .includes(query);
        const matchesStatus = !status || row.dataset.status === status;
        row.hidden = !(matchesText && matchesStatus);
      });
    }

    input.addEventListener("input", filterRows);
    if (statusFilter) statusFilter.addEventListener("change", filterRows);
  });
});
