import json
from flask import Flask, render_template, request, redirect, url_for, flash, session , jsonify
from dotenv import load_dotenv
load_dotenv(override=True)
from config import Config
from extensions import db, migrate
from sqlalchemy import text, extract
from werkzeug.security import generate_password_hash, check_password_hash
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta
import re
import os


def create_app():

    app = Flask(__name__)

    app.config.from_object(Config)

    db.init_app(app)
    migrate.init_app(app, db)

    # Import database models
    from app.models import User, Expense, Income

    # Create database tables
    with app.app_context():
        db.create_all()

    def calculate_budget_metrics(user_id, base_budget):
        today = date.today()
        month_start = today.replace(day=1)
        prev_month_end = month_start - timedelta(days=1)

        current_month_expenses = float(db.session.query(
            db.func.sum(Expense.amount)
        ).filter(
            Expense.user_id == user_id,
            extract("year", Expense.date) == today.year,
            extract("month", Expense.date) == today.month
        ).scalar() or 0)

        prev_month_expenses = float(db.session.query(
            db.func.sum(Expense.amount)
        ).filter(
            Expense.user_id == user_id,
            extract("year", Expense.date) == prev_month_end.year,
            extract("month", Expense.date) == prev_month_end.month
        ).scalar() or 0)

        base = float(base_budget or 0)
        # Roll over only positive unused budget from previous month
        prev_month_remaining = max(0.0, base - prev_month_expenses)
        effective_budget = base + prev_month_remaining
        remaining_budget = effective_budget - current_month_expenses

        return {
            "base_budget": base,
            "current_month_expenses": current_month_expenses,
            "prev_month_expenses": prev_month_expenses,
            "prev_month_remaining": prev_month_remaining,
            "effective_budget": effective_budget,
            "remaining_budget": remaining_budget,
        }

    # Home route
    @app.route("/")
    def home():
        return redirect(url_for("login"))

    # Database check route
    @app.route("/db-check")
    def db_check():
        try:
            with db.engine.connect() as connection:
                connection.execute(text("SELECT 1"))

            return "PostgreSQL connected successfully!"

        except Exception as e:
            return f"Database connection failed: {e}", 500

    # Registration route
    @app.route("/register", methods=["GET", "POST"])
    def register():

        # Show registration page
        if request.method == "GET":
            return render_template("register.html")

        # Get form data
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        budget_input = request.form.get("monthly_budget", "").strip()

        # Validate empty fields
        if not username or not email or not password or not confirm_password or not budget_input:
            flash("All fields are required.", "error")
            return redirect(url_for("register"))

        # Validate monthly budget
        try:
            monthly_budget = Decimal(budget_input)

            if not monthly_budget.is_finite() or monthly_budget < 0:
                raise InvalidOperation

            if monthly_budget > Decimal("9999999999.99"):
                raise InvalidOperation

            if monthly_budget != monthly_budget.quantize(Decimal("0.01")):
                raise InvalidOperation

        except InvalidOperation:
            flash("Enter a valid budget (maximum 2 decimal places).", "error")
            return redirect(url_for("register"))

        # Validate password length
        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("register"))

        # Check password confirmation
        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("register"))

        # Check whether email already exists
        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            flash("This email is already registered.", "error")
            return redirect(url_for("register"))

        # Convert password into a secure hash
        hashed_password = generate_password_hash(password)

        # Create new user
        new_user = User(
            username=username,
            email=email,
            password_hash=hashed_password,
            monthly_budget=monthly_budget
        )

        # Save user in PostgreSQL
        db.session.add(new_user)
        db.session.commit()

        flash("Registration successful! Your account has been created.", "success")

        return redirect(url_for("register"))

    # Login route
    @app.route("/login", methods=["GET", "POST"])
    def login():

        if request.method == "GET":
            return render_template("login.html")

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        # Find user using email
        user = User.query.filter_by(email=email).first()

        # Check email and password
        if user is None or not check_password_hash(user.password_hash, password):
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        # Create user session
        session.clear()
        session["user_id"] = user.id
        session["username"] = user.username

        flash("Login successful!", "success")

        return redirect(url_for("dashboard"))

    # Dashboard route
    @app.route("/dashboard")
    def dashboard():

        # Check whether user is logged in
        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        # Get logged-in user
        current_user = db.session.get(User, session["user_id"])

        if current_user is None:
            session.clear()
            flash("Please login again.", "error")
            return redirect(url_for("login"))

        # Get total income
        total_income = db.session.query(
            db.func.sum(Income.amount)
        ).filter(
            Income.user_id == current_user.id
        ).scalar() or 0

        # Get total expenses
        total_expenses = db.session.query(
            db.func.sum(Expense.amount)
        ).filter(
            Expense.user_id == current_user.id
        ).scalar() or 0

        # Calculate balance
        balance = total_income - total_expenses

        # Calculate current-month expenses, carry-forward & remaining budget
        budget_info = calculate_budget_metrics(current_user.id, current_user.monthly_budget)

        # Get all expenses (searchable and paginated on dashboard)
        recent_expenses = Expense.query.filter_by(
            user_id=current_user.id
        ).order_by(
            Expense.date.desc(),
            Expense.id.desc()
        ).all()

        return render_template(
            "dashboard.html",
            total_income=total_income,
            total_expenses=total_expenses,
            balance=balance,
            monthly_budget=budget_info["base_budget"],
            current_month_expenses=budget_info["current_month_expenses"],
            prev_month_remaining=budget_info["prev_month_remaining"],
            effective_budget=budget_info["effective_budget"],
            remaining_budget=budget_info["remaining_budget"],
            recent_expenses=recent_expenses
        )

    # Add Expense route (from Dashboard bar or Topbar modal)
    @app.route("/add-expense", methods=["POST"])
    def add_expense():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        amount_input = request.form.get("amount", "").strip()
        date_input = request.form.get("date", "").strip()

        if not category or not amount_input:
            flash("Category and amount are required.", "error")
            return redirect(url_for("dashboard"))

        try:
            amount = Decimal(amount_input)
            if not amount.is_finite() or amount <= 0 or amount > Decimal("9999999999.99"):
                raise InvalidOperation
            if amount != amount.quantize(Decimal("0.01")):
                raise InvalidOperation
        except InvalidOperation:
            flash("Enter a valid expense amount (maximum 2 decimal places).", "error")
            return redirect(url_for("dashboard"))

        try:
            expense_date = datetime.strptime(date_input, "%Y-%m-%d").date() if date_input else date.today()
        except ValueError:
            flash("Invalid date format.", "error")
            return redirect(url_for("dashboard"))

        new_expense = Expense(
            user_id=session["user_id"],
            description=description or None,
            category=category,
            amount=amount,
            date=expense_date
        )

        db.session.add(new_expense)
        db.session.commit()

        flash("Expense added successfully!", "success")
        return redirect(url_for("dashboard"))

    # Delete Expense route
    @app.route("/delete-expense/<int:expense_id>", methods=["POST"])
    def delete_expense(expense_id):

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        expense = Expense.query.filter_by(
            id=expense_id,
            user_id=session["user_id"]
        ).first()

        if expense is None:
            flash("Expense not found.", "error")
            return redirect(url_for("dashboard"))

        db.session.delete(expense)
        db.session.commit()

        flash("Expense deleted.", "success")
        return redirect(url_for("dashboard"))

    # Income & Expenses page
    @app.route("/income-expenses")
    def income_expenses():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        user_id = session["user_id"]
        incomes = Income.query.filter_by(user_id=user_id).all()
        expenses = Expense.query.filter_by(user_id=user_id).all()

        combined = []
        for inc in incomes:
            combined.append({
                "id": inc.id,
                "type": "income",
                "description": inc.description,
                "category": inc.category,
                "amount": inc.amount,
                "date": inc.date
            })
        for exp in expenses:
            combined.append({
                "id": exp.id,
                "type": "expense",
                "description": exp.description,
                "category": exp.category,
                "amount": exp.amount,
                "date": exp.date
            })

        combined.sort(key=lambda item: (item["date"], item["id"]), reverse=True)

        return render_template("income_expenses.html", transactions=combined)

    # Add Income or Expense route
    @app.route("/add-transaction", methods=["POST"])
    def add_transaction():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        tx_type = request.form.get("type", "").strip().lower()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        amount_input = request.form.get("amount", "").strip()
        date_input = request.form.get("date", "").strip()

        if tx_type not in ("income", "expense") or not category or not amount_input:
            flash("Type, category, and amount are required.", "error")
            return redirect(url_for("income_expenses"))

        try:
            amount = Decimal(amount_input)
            if not amount.is_finite() or amount <= 0 or amount > Decimal("9999999999.99"):
                raise InvalidOperation
            if amount != amount.quantize(Decimal("0.01")):
                raise InvalidOperation
        except InvalidOperation:
            flash("Enter a valid amount (maximum 2 decimal places).", "error")
            return redirect(url_for("income_expenses"))

        try:
            tx_date = datetime.strptime(date_input, "%Y-%m-%d").date() if date_input else date.today()
        except ValueError:
            flash("Invalid date format.", "error")
            return redirect(url_for("income_expenses"))

        Model = Income if tx_type == "income" else Expense
        entry = Model(
            user_id=session["user_id"],
            description=description or None,
            category=category,
            amount=amount,
            date=tx_date
        )

        db.session.add(entry)
        db.session.commit()

        flash(f"{tx_type.capitalize()} added successfully!", "success")
        return redirect(url_for("income_expenses"))

    # Delete Income or Expense route
    @app.route("/delete-transaction/<tx_type>/<int:tx_id>", methods=["POST"])
    def delete_transaction(tx_type, tx_id):

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        Model = Income if tx_type == "income" else Expense
        entry = Model.query.filter_by(id=tx_id, user_id=session["user_id"]).first()

        if entry is None:
            flash("Record not found.", "error")
            return redirect(url_for("income_expenses"))

        db.session.delete(entry)
        db.session.commit()

        flash(f"{tx_type.capitalize()} deleted.", "success")
        return redirect(url_for("income_expenses"))

    # Analytics page
    @app.route("/analytics")
    def analytics():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        current_user = db.session.get(User, session["user_id"])
        if current_user is None:
            session.clear()
            flash("Please login again.", "error")
            return redirect(url_for("login"))

        total_income = float(db.session.query(
            db.func.sum(Income.amount)
        ).filter(
            Income.user_id == current_user.id
        ).scalar() or 0)

        total_expenses = float(db.session.query(
            db.func.sum(Expense.amount)
        ).filter(
            Expense.user_id == current_user.id
        ).scalar() or 0)

        remaining = total_income - total_expenses
        budget_info = calculate_budget_metrics(current_user.id, current_user.monthly_budget)

        expenses = Expense.query.filter_by(
            user_id=current_user.id
        ).order_by(Expense.date.asc(), Expense.id.asc()).all()

        cat_map = {}
        date_map = {}
        month_map = {}
        for exp in expenses:
            amt = float(exp.amount)
            if exp.category not in cat_map:
                cat_map[exp.category] = {"count": 0, "total": 0.0}
            cat_map[exp.category]["count"] += 1
            cat_map[exp.category]["total"] += amt

            date_key = exp.date.strftime("%d %b %Y")
            date_map[date_key] = date_map.get(date_key, 0.0) + amt

            month_sort_key = exp.date.strftime("%Y-%m")
            month_label = exp.date.strftime("%b %Y")
            if month_sort_key not in month_map:
                month_map[month_sort_key] = {"label": month_label, "total": 0.0}
            month_map[month_sort_key]["total"] += amt

        category_breakdown = []
        for cat, stats in sorted(cat_map.items(), key=lambda x: x[1]["total"], reverse=True):
            pct = (stats["total"] / total_expenses * 100) if total_expenses > 0 else 0.0
            category_breakdown.append({
                "category": cat,
                "count": stats["count"],
                "total": stats["total"],
                "percentage": pct
            })

        sorted_months = [month_map[k] for k in sorted(month_map.keys())]

        analytics_json = json.dumps({
            "category_labels": [item["category"] for item in category_breakdown],
            "category_totals": [round(item["total"], 2) for item in category_breakdown],
            "trend_labels": list(date_map.keys()),
            "trend_totals": [round(v, 2) for v in date_map.values()],
            "month_labels": [m["label"] for m in sorted_months],
            "month_totals": [round(m["total"], 2) for m in sorted_months]
        })

        return render_template(
            "analytics.html",
            total_income=total_income,
            total_expenses=total_expenses,
            remaining=remaining,
            monthly_budget=budget_info["base_budget"],
            current_month_expenses=budget_info["current_month_expenses"],
            prev_month_remaining=budget_info["prev_month_remaining"],
            effective_budget=budget_info["effective_budget"],
            remaining_budget=budget_info["remaining_budget"],
            category_breakdown=category_breakdown,
            analytics_json=analytics_json
        )

    # Generate Report page
    @app.route("/reports")
    def reports():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        current_user = db.session.get(User, session["user_id"])
        if current_user is None:
            session.clear()
            flash("Please login again.", "error")
            return redirect(url_for("login"))

        start_date_str = request.args.get("start_date", "").strip()
        end_date_str = request.args.get("end_date", "").strip()
        category = request.args.get("category", "ALL").strip()

        query = Expense.query.filter_by(user_id=current_user.id)

        if start_date_str:
            try:
                start_dt = datetime.strptime(start_date_str, "%Y-%m-%d").date()
                query = query.filter(Expense.date >= start_dt)
            except ValueError:
                flash("Invalid start date.", "error")

        if end_date_str:
            try:
                end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
                query = query.filter(Expense.date <= end_dt)
            except ValueError:
                flash("Invalid end date.", "error")

        if category and category != "ALL":
            query = query.filter(Expense.category == category)

        report_expenses = query.order_by(Expense.date.desc(), Expense.id.desc()).all()
        report_total = sum(float(exp.amount) for exp in report_expenses)
        monthly_budget = float(current_user.monthly_budget or 0)

        return render_template(
            "reports.html",
            report_expenses=report_expenses,
            report_total=report_total,
            monthly_budget=monthly_budget
        )

    # Manage Profile page
    @app.route("/profile", methods=["GET", "POST"])
    def profile():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        current_user = db.session.get(User, session["user_id"])
        if current_user is None:
            session.clear()
            flash("Please login again.", "error")
            return redirect(url_for("login"))

        if request.method == "POST":
            action = request.form.get("action", "")

            if action == "update_profile":
                username = request.form.get("username", "").strip()
                email = request.form.get("email", "").strip().lower()
                budget_input = request.form.get("monthly_budget", "").strip()

                if not username or not email or not budget_input:
                    flash("Username, email, and monthly budget are required.", "error")
                    return redirect(url_for("profile"))

                try:
                    monthly_budget = Decimal(budget_input)
                    if not monthly_budget.is_finite() or monthly_budget < 0 or monthly_budget > Decimal("9999999999.99"):
                        raise InvalidOperation
                    if monthly_budget != monthly_budget.quantize(Decimal("0.01")):
                        raise InvalidOperation
                except InvalidOperation:
                    flash("Enter a valid budget (maximum 2 decimal places).", "error")
                    return redirect(url_for("profile"))

                existing_user = User.query.filter(
                    User.email == email,
                    User.id != current_user.id
                ).first()
                if existing_user:
                    flash("This email is already in use by another account.", "error")
                    return redirect(url_for("profile"))

                current_user.username = username
                current_user.email = email
                current_user.monthly_budget = monthly_budget
                db.session.commit()

                session["username"] = current_user.username
                flash("Profile updated successfully!", "success")
                return redirect(url_for("profile"))

            elif action == "change_password":
                current_password = request.form.get("current_password", "")
                new_password = request.form.get("new_password", "")
                confirm_password = request.form.get("confirm_password", "")

                if not check_password_hash(current_user.password_hash, current_password):
                    flash("Current password is incorrect.", "error")
                    return redirect(url_for("profile"))

                if len(new_password) < 8:
                    flash("New password must contain at least 8 characters.", "error")
                    return redirect(url_for("profile"))

                if new_password != confirm_password:
                    flash("New passwords do not match.", "error")
                    return redirect(url_for("profile"))

                current_user.password_hash = generate_password_hash(new_password)
                db.session.commit()

                flash("Password updated successfully!", "success")
                return redirect(url_for("profile"))

        return render_template("profile.html", user=current_user)

    # What-If Savings Goal Simulator
    @app.route("/savings-simulator", methods=["GET", "POST"])
    def savings_simulator():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        result = None

        if request.method == "POST":
            goal_name = request.form.get("goal_name", "").strip() or "Savings Goal"
            target_input = request.form.get("target_amount", "").strip()
            months_input = request.form.get("months", "").strip()

            try:
                target_amount = float(Decimal(target_input))
                months = int(months_input)
                if target_amount <= 0 or months <= 0:
                    raise ValueError
            except (InvalidOperation, ValueError):
                flash("Enter a valid target amount and number of months.", "error")
                return redirect(url_for("savings_simulator"))

            expenses = Expense.query.filter_by(user_id=session["user_id"]).all()
            active_months_set = {exp.date.strftime("%Y-%m") for exp in expenses}
            active_months = max(1, len(active_months_set))

            cat_totals = {}
            for exp in expenses:
                cat_totals[exp.category] = cat_totals.get(exp.category, 0.0) + float(exp.amount)

            avg_by_cat = {cat: total / active_months for cat, total in cat_totals.items()}
            avg_monthly_spend = sum(avg_by_cat.values())
            monthly_needed = target_amount / months

            # Prioritize discretionary categories for cuts
            max_cut_ratio = {
                "Entertainment": 0.70,
                "Shopping": 0.60,
                "Food": 0.35,
                "Transport": 0.30,
                "Other": 0.50,
                "Bills": 0.15,
                "Health": 0.10,
                "Education": 0.10,
            }

            plan = []
            remaining_to_cut = monthly_needed

            # Sort categories by highest flexible cut capacity first
            sorted_cats = sorted(
                avg_by_cat.items(),
                key=lambda x: x[1] * max_cut_ratio.get(x[0], 0.30),
                reverse=True
            )

            total_possible_cut = sum(
                avg * max_cut_ratio.get(cat, 0.30) for cat, avg in sorted_cats
            )

            for cat, avg in sorted_cats:
                cap_ratio = max_cut_ratio.get(cat, 0.30)
                max_cat_cut = avg * cap_ratio
                if total_possible_cut > 0 and remaining_to_cut > 0:
                    share = min(1.0, monthly_needed / total_possible_cut)
                    cut_amt = min(max_cat_cut, max_cat_cut * share)
                else:
                    cut_amt = 0.0

                cut_pct = (cut_amt / avg * 100) if avg > 0 else 0.0
                plan.append({
                    "category": cat,
                    "avg_spend": avg,
                    "cut_pct": cut_pct,
                    "cut_amount": cut_amt,
                    "new_cap": max(0.0, avg - cut_amt)
                })

            total_planned_cut = sum(item["cut_amount"] for item in plan)
            shortfall = max(0.0, monthly_needed - total_planned_cut)

            if not expenses:
                feasibility = "Add Expenses First"
            elif shortfall == 0 and (avg_monthly_spend > 0 and monthly_needed <= avg_monthly_spend * 0.35):
                feasibility = "Achievable"
            elif shortfall == 0:
                feasibility = "Stretch Goal"
            else:
                feasibility = "Extend Timeline"

            result = {
                "goal_name": goal_name,
                "target_amount": target_amount,
                "months": months,
                "monthly_needed": monthly_needed,
                "avg_monthly_spend": avg_monthly_spend,
                "active_months": active_months,
                "total_planned_cut": total_planned_cut,
                "shortfall": shortfall,
                "feasibility": feasibility,
                "plan": plan
            }

        return render_template("savings_simulator.html", result=result)

    #It is part of Receipt Scanner usefull 
    def parse_receipt_text(raw_text):
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

        # 1. Description / Merchant (prefer UPI "to <Name>" if present, else first meaningful line)
        description = lines[0][:80] if lines else "Scanned Receipt"
        for ln in lines:
            m_to = re.match(r"^(?:paid\s+to|to)\s+([A-Za-z0-9 .&_\-]{2,60})$", ln, re.IGNORECASE)
            if m_to:
                description = f"Paid to {m_to.group(1).strip()}"[:80]
                break

        # 2. Find amount (Total/Amount/You Paid/₹, then standalone numbers like 2600)
        amount = ""
        keyword_amt = re.compile(
            r"(?:grand\s*total|net\s*total|total|amount|payable|you\s*paid|paid|sent|₹|rs\.?)\s*[:\-]?\s*(?:₹|rs\.?)?\s*([0-9]{1,7}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?)",
            re.IGNORECASE
        )
        m_kw = keyword_amt.search(raw_text)
        if m_kw:
            amount = m_kw.group(1).replace(",", "")

        if not amount:
            # Check standalone number lines (e.g. "2600" or "2,600.00"), skipping years/long IDs
            candidates = []
            for ln in lines:
                m_line = re.match(r"^(?:₹|rs\.?)?\s*([0-9]{1,7}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?)\s*$", ln, re.IGNORECASE)
                if m_line:
                    val_str = m_line.group(1).replace(",", "")
                    val = float(val_str)
                    if not (2020 <= val <= 2035 and "." not in val_str) and 1 <= val <= 10000000:
                        candidates.append(val)
            if candidates:
                amount = f"{max(candidates):.2f}"

        if not amount:
            nums = re.findall(r"\b([0-9]+\.[0-9]{2})\b", raw_text.replace(",", ""))
            if nums:
                amount = f"{max(float(n) for n in nums):.2f}"

        # Normalize integer amounts like "2600" -> "2600.00"
        if amount and "." not in amount:
            amount = f"{float(amount):.2f}"

        # 3. Find date
        parsed_date = date.today().strftime("%Y-%m-%d")
        date_patterns = [
            (r"(\d{4}-\d{2}-\d{2})", "%Y-%m-%d"),
            (r"(\d{2}/\d{2}/\d{4})", "%d/%m/%Y"),
            (r"(\d{2}-\d{2}-\d{4})", "%d-%m-%Y"),
        ]
        for pat, fmt in date_patterns:
            m = re.search(pat, raw_text)
            if m:
                try:
                    parsed_date = datetime.strptime(m.group(1), fmt).strftime("%Y-%m-%d")
                    break
                except ValueError:
                    pass

        # 4. Guess category from keywords
        lower_text = raw_text.lower()
        category = "Other"
        keyword_map = {
            "Food": ["restaurant", "cafe", "coffee", "pizza", "burger", "swiggy", "zomato", "mart", "grocery", "bakery", "hotel", "dosa"],
            "Transport": ["uber", "ola", "metro", "fuel", "petrol", "diesel", "parking", "toll", "cab"],
            "Bills": ["electricity", "water", "internet", "wifi", "recharge", "airtel", "jio", "bill"],
            "Health": ["pharmacy", "medical", "hospital", "clinic", "chemist", "medicine"],
            "Shopping": ["mall", "store", "fashion", "apparel", "amazon", "flipkart", "myntra"],
            "Entertainment": ["cinema", "movie", "pvr", "inox", "netflix", "game"],
            "Education": ["book", "course", "tuition", "college", "stationery"],
        }
        for cat, words in keyword_map.items():
            if any(w in lower_text for w in words):
                category = cat
                break

        return {
            "description": description,
            "amount": amount,
            "date": parsed_date,
            "category": category,
            "raw_text": raw_text
        }

    # Receipt Photo Scanner
    @app.route("/receipt-scanner", methods=["GET", "POST"])
    def receipt_scanner():

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        extracted = None

        if request.method == "POST":
            file = request.files.get("receipt_image")
            if not file or file.filename == "":
                flash("Please select a receipt image to scan.", "error")
                return redirect(url_for("receipt_scanner"))

            try:
                from PIL import Image
                import pytesseract
                pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

                from PIL import ImageOps
                img = Image.open(file.stream).convert("RGB")
                img = ImageOps.grayscale(img)
                img = img.resize((img.width * 2, img.height * 2))
                raw_text = pytesseract.image_to_string(img)

                if not raw_text.strip():
                    flash("Could not read text from that image. Try a clearer photo or enter details manually.", "error")
                else:
                    extracted = parse_receipt_text(raw_text)
                    flash("Receipt scanned! Review the details on the right and click Save.", "success")
            except ImportError:
                flash("Install Pillow and pytesseract first: pip install pillow pytesseract", "error")
            except Exception as e:
                flash(f"OCR scan failed (ensure Tesseract-OCR is installed): {e}", "error")

        return render_template("receipt_scanner.html", extracted=extracted)

    def answer_financial_question(current_user, question):
        q = question.lower().strip()
        user_id = current_user.id
        today = date.today()
        prev_month_end = today.replace(day=1) - timedelta(days=1)

        budget_info = calculate_budget_metrics(user_id, current_user.monthly_budget)
        total_income = float(db.session.query(db.func.sum(Income.amount)).filter(Income.user_id == user_id).scalar() or 0)
        total_expenses = float(db.session.query(db.func.sum(Expense.amount)).filter(Expense.user_id == user_id).scalar() or 0)
        balance = total_income - total_expenses

        all_expenses = Expense.query.filter_by(user_id=user_id).order_by(Expense.date.desc(), Expense.id.desc()).all()
        cat_totals = {}
        for e in all_expenses:
            cat_totals[e.category] = cat_totals.get(e.category, 0.0) + float(e.amount)

        # Try Gemini AI API via app/service.py first if GEMINI_API_KEY is configured
        if os.environ.get("GEMINI_API_KEY", "").strip():
            try:
                from app.service import generate_chat_response
                recent_lines = [
                    f"- {e.date.strftime('%d %b %Y')} | {e.category} | {e.description or 'No description'} | ₹{float(e.amount):,.2f}"
                    for e in all_expenses[:15]
                ]
                cat_lines = [f"- {c}: ₹{amt:,.2f}" for c, amt in sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)]
                financial_context = (
                    f"User: {current_user.username} | Today: {today.strftime('%d %b %Y')}\n"
                    f"- Total Income (All-Time): ₹{total_income:,.2f}\n"
                    f"- Total Expenses (All-Time): ₹{total_expenses:,.2f}\n"
                    f"- Available Balance: ₹{balance:,.2f}\n"
                    f"- Base Monthly Budget: ₹{budget_info['base_budget']:,.2f}\n"
                    f"- Carried Forward (Last Month): ₹{budget_info['prev_month_remaining']:,.2f}\n"
                    f"- Effective Monthly Budget: ₹{budget_info['effective_budget']:,.2f}\n"
                    f"- This Month Expenses: ₹{budget_info['current_month_expenses']:,.2f}\n"
                    f"- Remaining Monthly Budget: ₹{budget_info['remaining_budget']:,.2f}\n"
                    f"Category Totals:\n" + ("\n".join(cat_lines) if cat_lines else "- None") + "\n"
                    f"Latest Expenses:\n" + ("\n".join(recent_lines) if recent_lines else "- None")
                )
                return generate_chat_response(question, financial_context=financial_context)
            except Exception:
                pass  # Fall back to local Python engine if API call fails

        # Fallback: Pure Python PostgreSQL rule engine
        categories = ["food", "transport", "shopping", "bills", "entertainment", "health", "education", "other"]
        matched_cat = next((c for c in categories if c in q), None)
        if matched_cat:
            cat_title = matched_cat.capitalize()
            cat_query = Expense.query.filter(
                Expense.user_id == user_id,
                db.func.lower(Expense.category) == matched_cat
            )
            if "this month" in q:
                cat_query = cat_query.filter(
                    extract("year", Expense.date) == today.year,
                    extract("month", Expense.date) == today.month
                )
                period = "this month"
            elif "last month" in q or "previous month" in q:
                cat_query = cat_query.filter(
                    extract("year", Expense.date) == prev_month_end.year,
                    extract("month", Expense.date) == prev_month_end.month
                )
                period = "last month"
            else:
                period = "in total"

            rows = cat_query.all()
            cat_sum = sum(float(r.amount) for r in rows)
            return f"You spent ₹{cat_sum:,.2f} on {cat_title} ({period}) across {len(rows)} transaction(s)."

        if any(w in q for w in ["top category", "most", "highest category", "biggest category"]):
            if not all_expenses:
                return "You haven't recorded any expenses yet."
            top_cat, top_amt = max(cat_totals.items(), key=lambda x: x[1])
            return f"Your highest spending category is {top_cat} at ₹{top_amt:,.2f} all-time."

        if any(w in q for w in ["biggest expense", "largest expense", "highest expense", "costliest"]):
            top_exp = Expense.query.filter_by(user_id=user_id).order_by(Expense.amount.desc()).first()
            if not top_exp:
                return "No expenses recorded yet."
            desc = top_exp.description or "No description"
            return f"Your biggest expense is {desc} ({top_exp.category}) for ₹{float(top_exp.amount):,.2f} on {top_exp.date.strftime('%d %b %Y')}."

        if any(w in q for w in ["recent", "latest", "last expenses"]):
            recents = all_expenses[:5]
            if not recents:
                return "No expenses recorded yet."
            lines = [f"• {r.description or r.category}: ₹{float(r.amount):,.2f} ({r.date.strftime('%d %b %Y')})" for r in recents]
            return "Here are your latest expenses:\n" + "\n".join(lines)

        if any(w in q for w in ["budget", "over", "carry", "remaining", "left"]):
            rem = budget_info["remaining_budget"]
            status = "You are WITHIN your budget." if rem >= 0 else f"You are OVER budget by ₹{abs(rem):,.2f}."
            return (
                f"{status}\n"
                f"• Base Monthly Budget: ₹{budget_info['base_budget']:,.2f}\n"
                f"• Carried Forward (Last Month): ₹{budget_info['prev_month_remaining']:,.2f}\n"
                f"• Effective Budget: ₹{budget_info['effective_budget']:,.2f}\n"
                f"• This Month Spent: ₹{budget_info['current_month_expenses']:,.2f}\n"
                f"• Remaining Budget: ₹{rem:,.2f}"
            )

        if any(w in q for w in ["income", "balance", "earn", "salary", "money"]):
            return (
                f"• Total Income: ₹{total_income:,.2f}\n"
                f"• All-Time Expenses: ₹{total_expenses:,.2f}\n"
                f"• Available Balance: ₹{balance:,.2f}"
            )

        if "today" in q:
            today_sum = float(db.session.query(db.func.sum(Expense.amount)).filter(Expense.user_id == user_id, Expense.date == today).scalar() or 0)
            return f"You spent ₹{today_sum:,.2f} today ({today.strftime('%d %b %Y')})."

        if "last month" in q or "previous month" in q:
            return f"Last month you spent ₹{budget_info['prev_month_expenses']:,.2f} and carried forward ₹{budget_info['prev_month_remaining']:,.2f}."

        if "this month" in q or "spent" in q or "expense" in q:
            return f"This month you've spent ₹{budget_info['current_month_expenses']:,.2f} (all-time total: ₹{total_expenses:,.2f})."

        return (
            "I can answer questions about your SpendWise data! Try asking:\n"
            "• Am I over budget this month?\n"
            "• Which category did I spend the most on?\n"
            "• How much did I spend on Food?\n"
            "• What is my available balance?\n"
            "• What was my biggest expense?"
        )

    # Python Financial Chatbot
    @app.route("/chatbot")
    def chatbot():
        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))
        return render_template("chatbot.html")

    @app.route("/chatbot/ask", methods=["POST"])
    def chatbot_ask():
        if "user_id" not in session:
            return jsonify({"reply": "Please login first."}), 401

        current_user = db.session.get(User, session["user_id"])
        if current_user is None:
            return jsonify({"reply": "Session expired. Please login again."}), 401

        data = request.get_json(silent=True) or {}
        question = data.get("message", "")
        reply = answer_financial_question(current_user, question)
        return jsonify({"reply": reply})

    # Logout route
    @app.route("/logout")
    def logout():

        session.clear()

        flash("You have been logged out.", "success")

        return redirect(url_for("login"))

    return app

