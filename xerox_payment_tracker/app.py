from flask import Flask, render_template, request, redirect, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_bcrypt import Bcrypt
from datetime import datetime
from werkzeug.utils import secure_filename
import os

# ===============================
# APP CONFIG
# ===============================

app = Flask(__name__)
app.config['SECRET_KEY'] = "supersecretkey"

basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'database.db')
app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'static/uploads')

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)

# ===============================
# LOGIN MANAGER
# ===============================

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ===============================
# MODELS
# ===============================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    mobile = db.Column(db.String(15))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(200))
    role = db.Column(db.String(20))  # owner / customer
    qr_code = db.Column(db.String(200))


class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer)
    name = db.Column(db.String(100))
    mobile = db.Column(db.String(15), unique=True)


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer)
    amount = db.Column(db.Integer)
    type = db.Column(db.String(20))
    status = db.Column(db.String(20), default="Pending")
    date = db.Column(db.DateTime, default=datetime.utcnow)

# ===============================
# ROUTES
# ===============================

@app.route('/')
def index():
    return render_template("index.html")

# ===============================
# SIGNUP
# ===============================

@app.route('/signup', methods=['GET', 'POST'])
def signup():

    if request.method == "POST":

        if User.query.filter_by(email=request.form['email']).first():
            flash("Email already registered!", "danger")
            return redirect('/signup')

        hashed_pw = bcrypt.generate_password_hash(request.form['password']).decode('utf-8')

        user = User(
            name=request.form['name'],
            mobile=request.form['mobile'],
            email=request.form['email'],
            password=hashed_pw,
            role=request.form['role']
        )

        db.session.add(user)
        db.session.commit()

        flash("Registered Successfully!", "success")
        return redirect('/login')

    return render_template("signup.html")

# ===============================
# LOGIN
# ===============================

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == "POST":

        user = User.query.filter_by(email=request.form['email']).first()

        if not user:
            flash("Email not registered!", "danger")
            return redirect('/login')

        if not bcrypt.check_password_hash(user.password, request.form['password']):
            flash("Wrong Password!", "danger")
            return redirect('/login')

        login_user(user)

        if user.role == "owner":
            return redirect('/owner_dashboard')
        else:
            return redirect('/customer_dashboard')

    return render_template("login.html")

# ===============================
# OWNER DASHBOARD
# ===============================

@app.route('/owner_dashboard')
@login_required
def owner_dashboard():

    if current_user.role != "owner":
        return redirect('/')

    customers = Customer.query.filter_by(owner_id=current_user.id).all()

    transactions = Transaction.query.filter(
        Transaction.customer_id.in_([c.id for c in customers])
    ).all()

    total = sum(t.amount for t in transactions if t.status == "Paid")

    return render_template(
        "owner_dashboard.html",
        customers=customers,
        c_transactions=transactions,
        total=total
    )

# ===============================
# ADD CUSTOMER
# ===============================

@app.route('/add_customer', methods=['POST'])
@login_required
def add_customer():

    if current_user.role != "owner":
        return redirect('/')

    name = request.form['name']
    mobile = request.form['mobile']

    if Customer.query.filter_by(mobile=mobile).first():
        flash("Customer already exists!", "danger")
        return redirect('/owner_dashboard')

    customer = Customer(
        owner_id=current_user.id,
        name=name,
        mobile=mobile
    )

    db.session.add(customer)
    db.session.commit()

    flash("Customer Added!", "success")
    return redirect('/owner_dashboard')

# ===============================
# ADD TRANSACTION
# ===============================

@app.route('/add_transaction/<int:customer_id>', methods=['POST'])
@login_required
def add_transaction(customer_id):

    amount = request.form['amount']
    payment_type = request.form['type']
    status = request.form['status']

    transaction = Transaction(
        customer_id=customer_id,
        amount=amount,
        type=payment_type,
        status=status
    )

    db.session.add(transaction)
    db.session.commit()

    flash("Transaction Added!", "success")
    return redirect('/owner_dashboard')

# ===============================
# TOGGLE STATUS (AJAX)
# ===============================

@app.route('/update_status', methods=['POST'])
@login_required
def update_status():

    data = request.get_json()
    transaction = Transaction.query.get(data['id'])

    if transaction.status == "Pending":
        transaction.status = "Paid"
    else:
        transaction.status = "Pending"

    db.session.commit()

    return jsonify({"status": transaction.status})

# ===============================
# UPLOAD QR
# ===============================

@app.route('/upload_qr', methods=['POST'])
@login_required
def upload_qr():

    file = request.files.get('qr_image')

    if file:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        current_user.qr_code = filename
        db.session.commit()

        flash("QR Uploaded!", "success")

    return redirect('/owner_dashboard')

# ===============================
# CUSTOMER DASHBOARD
# ===============================

@app.route('/customer_dashboard')
@login_required
def customer_dashboard():

    if current_user.role != "customer":
        return redirect('/')

    customer = Customer.query.filter_by(mobile=current_user.mobile).first()

    transactions = []
    owner = None

    if customer:
        transactions = Transaction.query.filter_by(customer_id=customer.id).all()
        owner = User.query.get(customer.owner_id)

    return render_template(
        "customer_dashboard.html",
        transactions=transactions,
        owner=owner
    )

# ===============================
# LOGOUT
# ===============================

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash("Logged Out!", "success")
    return redirect('/')

# ===============================
# RUN
# ===============================

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        print("✅ Database Ready")
    app.run(debug=True)