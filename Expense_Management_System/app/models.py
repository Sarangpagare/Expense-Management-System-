from extensions import db
from datetime import date

#1.user model
class User(db.Model):

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), nullable=True)
    email = db.Column(db.String(150), unique=True , nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    monthly_budget = db.Column(
    db.Numeric(12, 2),
    nullable=False,
    default=0
)



# 2. EXPENSE MODEL
class Expense(db.Model):

    __tablename__ = "expenses"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer , db.ForeignKey("users.id") , nullable=False)

    amount = db.Column(db.Numeric(12, 2), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    date = db.Column(db.Date , default=date.today , nullable=False)
    description = db.Column(db.String(255))



# 3. INCOME MODEL
class Income(db.Model):

    __tablename__ = "income"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    amount = db.Column(db.Numeric(12, 2), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    date = db.Column(db.Date, default=date.today, nullable=False)
    description = db.Column(db.String(255))



   
    