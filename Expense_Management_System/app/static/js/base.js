document.addEventListener("DOMContentLoaded", () => {
    // 1. Set today's date as default for all date inputs marked .js-default-today
    const today = new Date().toISOString().split("T")[0];
    document.querySelectorAll(".js-default-today").forEach((input) => {
        if (!input.value) input.value = today;
    });

    // 2. Bottom-left Sidebar Profile Popup
    const profileTrigger = document.getElementById("profileTrigger");
    const profilePopup = document.getElementById("profilePopup");
    if (profileTrigger && profilePopup) {
        profileTrigger.addEventListener("click", (e) => {
            e.stopPropagation();
            const isOpen = profilePopup.classList.toggle("open");
            profileTrigger.setAttribute("aria-expanded", String(isOpen));
            profilePopup.setAttribute("aria-hidden", String(!isOpen));
        });

        document.addEventListener("click", (e) => {
            if (!profilePopup.contains(e.target) && !profileTrigger.contains(e.target)) {
                profilePopup.classList.remove("open");
                profileTrigger.setAttribute("aria-expanded", "false");
                profilePopup.setAttribute("aria-hidden", "true");
            }
        });
    }

    // 3. Topbar Quick Add Expense Modal
    const modal = document.getElementById("quickExpenseModal");
    const openModalBtn = document.getElementById("openQuickExpenseBtn");
    const closeModalBtn = document.getElementById("closeQuickExpenseBtn");
    const cancelModalBtn = document.getElementById("cancelQuickExpenseBtn");

    function toggleModal(show) {
        if (!modal) return;
        modal.classList.toggle("open", show);
        modal.setAttribute("aria-hidden", String(!show));
    }

    if (openModalBtn) openModalBtn.addEventListener("click", () => toggleModal(true));
    if (closeModalBtn) closeModalBtn.addEventListener("click", () => toggleModal(false));
    if (cancelModalBtn) cancelModalBtn.addEventListener("click", () => toggleModal(false));
    if (modal) {
        modal.addEventListener("click", (e) => {
            if (e.target === modal) toggleModal(false);
        });
    }

    // 4. Live Search, Category/Type Filtering & Pagination (handles 100s of rows)
    const searchInput = document.getElementById("globalSearchInput");
    const categoryFilter = document.getElementById("categoryFilter");
    const typeFilter = document.getElementById("txTypeFilter");
    const tableBody = document.getElementById("expensesTableBody");
    const paginationInfo = document.getElementById("paginationInfo");
    const paginationButtons = document.getElementById("paginationButtons");
    const countTag = document.getElementById("expenseCountTag") || document.getElementById("txCountTag");

    if (tableBody) {
        const allRows = Array.from(tableBody.querySelectorAll("tr.expense-row"));
        const PAGE_SIZE = 10;
        let currentPage = 1;

        function getFilteredRows() {
            const query = (searchInput ? searchInput.value : "").trim().toLowerCase();
            const cat = categoryFilter ? categoryFilter.value.toLowerCase() : "all";
            const txType = typeFilter ? typeFilter.value.toLowerCase() : "all";

            return allRows.filter((row) => {
                const desc = row.dataset.description || "";
                const rowCat = row.dataset.category || "";
                const rowType = row.dataset.type || "expense";

                const matchesQuery = !query || desc.includes(query) || rowCat.includes(query);
                const matchesCat = cat === "all" || rowCat === cat;
                const matchesType = txType === "all" || rowType === txType;
                return matchesQuery && matchesCat && matchesType;
            });
        }

        function renderTable() {
            const filtered = getFilteredRows();
            const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
            if (currentPage > totalPages) currentPage = totalPages;

            const start = (currentPage - 1) * PAGE_SIZE;
            const end = start + PAGE_SIZE;

            allRows.forEach((row) => (row.style.display = "none"));
            filtered.slice(start, end).forEach((row) => (row.style.display = ""));

            if (countTag) {
                countTag.textContent = `${filtered.length} record(s)`;
            }

            if (paginationInfo && paginationButtons) {
                if (filtered.length === 0) {
                    paginationInfo.textContent = "Showing 0 records";
                    paginationButtons.innerHTML = "";
                    return;
                }

                const showStart = start + 1;
                const showEnd = Math.min(end, filtered.length);
                paginationInfo.textContent = `Showing ${showStart}–${showEnd} of ${filtered.length}`;

                paginationButtons.innerHTML = "";
                const prevBtn = document.createElement("button");
                prevBtn.type = "button";
                prevBtn.className = "page-btn";
                prevBtn.textContent = "Prev";
                prevBtn.disabled = currentPage === 1;
                prevBtn.onclick = () => { currentPage--; renderTable(); };
                paginationButtons.appendChild(prevBtn);

                for (let p = 1; p <= totalPages; p++) {
                    if (totalPages > 7 && Math.abs(p - currentPage) > 2 && p !== 1 && p !== totalPages) {
                        continue;
                    }
                    const btn = document.createElement("button");
                    btn.type = "button";
                    btn.className = `page-btn ${p === currentPage ? "active" : ""}`;
                    btn.textContent = String(p);
                    btn.onclick = () => { currentPage = p; renderTable(); };
                    paginationButtons.appendChild(btn);
                }

                const nextBtn = document.createElement("button");
                nextBtn.type = "button";
                nextBtn.className = "page-btn";
                nextBtn.textContent = "Next";
                nextBtn.disabled = currentPage === totalPages;
                nextBtn.onclick = () => { currentPage++; renderTable(); };
                paginationButtons.appendChild(nextBtn);
            }
        }

        if (searchInput) searchInput.addEventListener("input", () => { currentPage = 1; renderTable(); });
        if (categoryFilter) categoryFilter.addEventListener("change", () => { currentPage = 1; renderTable(); });
        if (typeFilter) typeFilter.addEventListener("change", () => { currentPage = 1; renderTable(); });

        if (allRows.length > 0) renderTable();
    }

    // 5. Transactions Page: Switch category options for Income vs Expense
    const txTypeSelect = document.getElementById("txType");
    const txCategorySelect = document.getElementById("txCategory");
    if (txTypeSelect && txCategorySelect) {
        const EXPENSE_CATS = ["Food", "Transport", "Shopping", "Bills", "Entertainment", "Health", "Education", "Other"];
        const INCOME_CATS = ["Salary", "Freelance", "Business", "Investments", "Gift", "Other"];

        txTypeSelect.addEventListener("change", () => {
            const list = txTypeSelect.value === "income" ? INCOME_CATS : EXPENSE_CATS;
            txCategorySelect.innerHTML = list.map((c) => `<option value="${c}">${c}</option>`).join("");
        });
    }

    // 6. Optional Avatar Preview on Manage Profile page
    const avatarInput = document.getElementById("avatarInput");
    const avatarPreview = document.getElementById("avatarPreview");
    if (avatarInput && avatarPreview) {
        avatarInput.addEventListener("change", () => {
            const file = avatarInput.files && avatarInput.files[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = (e) => {
                avatarPreview.innerHTML = `<img src="${e.target.result}" alt="Preview">`;
            };
            reader.readAsDataURL(file);
        });
    }
});