document.addEventListener("DOMContentLoaded", () => {
    const exportBtn = document.getElementById("exportCsvBtn");
    const printBtn = document.getElementById("printReportBtn");
    const reportTable = document.getElementById("reportTable");

    if (printBtn) {
        printBtn.addEventListener("click", () => window.print());
    }

    if (exportBtn && reportTable) {
        exportBtn.addEventListener("click", () => {
            const dataRows = reportTable.querySelectorAll("tbody tr.report-row");
            if (dataRows.length === 0) {
                alert("No expenses to export for the selected filters.");
                return;
            }

            const rows = Array.from(reportTable.querySelectorAll("tr")).filter(
                (row) => !row.querySelector(".empty-table")
            );
            const csvLines = rows.map((row) => {
                const cells = Array.from(row.querySelectorAll("th, td"));
                return cells
                    .map((cell) => `"${cell.innerText.replace(/"/g, '""').trim()}"`)
                    .join(",");
            });

            const blob = new Blob([csvLines.join("\n")], { type: "text/csv;charset=utf-8;" });
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = `spendwise_report_${new Date().toISOString().slice(0, 10)}.csv`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            URL.revokeObjectURL(url);
        });
    }
});