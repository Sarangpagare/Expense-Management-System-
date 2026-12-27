document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".budget-progress-fill[data-width]").forEach((bar) => {
        bar.style.width = `${bar.dataset.width}%`;
    });

    const dataEl = document.getElementById("analyticsData");
    if (!dataEl || typeof Chart === "undefined") return;

    let payload = {
        category_labels: [],
        category_totals: [],
        trend_labels: [],
        trend_totals: [],
        month_labels: [],
        month_totals: []
    };

    try {
        payload = JSON.parse(dataEl.textContent.trim() || "{}");
    } catch (err) {
        console.error("Failed to parse analytics JSON:", err);
    }

    const barCtx = document.getElementById("categoryBarChart");
    if (barCtx) {
        new Chart(barCtx, {
            type: "bar",
            data: {
                labels: payload.category_labels || [],
                datasets: [{
                    label: "Expenses (₹)",
                    data: payload.category_totals || [],
                    backgroundColor: "#10b981",
                    hoverBackgroundColor: "#059669",
                    borderRadius: 7
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true } }
            }
        });
    }

    const lineCtx = document.getElementById("spendingLineChart");
    if (lineCtx) {
        new Chart(lineCtx, {
            type: "line",
            data: {
                labels: payload.trend_labels || [],
                datasets: [{
                    label: "Spending Trend (₹)",
                    data: payload.trend_totals || [],
                    borderColor: "#059669",
                    backgroundColor: "rgba(16, 185, 129, 0.14)",
                    fill: true,
                    tension: 0.32,
                    pointBackgroundColor: "#0f172a",
                    pointBorderColor: "#10b981",
                    pointRadius: 4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true } }
            }
        });
    }

    const monthlyCtx = document.getElementById("monthlyBarChart");
    if (monthlyCtx) {
        new Chart(monthlyCtx, {
            type: "bar",
            data: {
                labels: payload.month_labels || [],
                datasets: [{
                    label: "Monthly Expenses (₹)",
                    data: payload.month_totals || [],
                    backgroundColor: "#0f172a",
                    hoverBackgroundColor: "#10b981",
                    borderRadius: 8
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true } }
            }
        });
    }
});