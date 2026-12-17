
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from config import Config
from models import db, User, Product, Cart, Order, OrderItem
from functools import wraps

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)


# Create database tables
with app.app_context():
    db.create_all()


# Login required decorator
def login_required(route):
    @wraps(route)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.")
            return redirect(url_for("login"))
        return route(*args, **kwargs)
    return wrapper


# Admin required decorator
def admin_required(route):
    @wraps(route)
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Admin access required.")
            return redirect(url_for("index"))
        return route(*args, **kwargs)
    return wrapper


# Home page
@app.route("/")
def index():
    products = Product.query.all()
    return render_template("index.html", products=products)


# User Registration
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("All fields are required.")
            return redirect(url_for("register"))

        if User.query.filter_by(email=email).first():
            flash("Email already registered.")
            return redirect(url_for("register"))

        user = User(
            username=username,
            email=email,
            password=generate_password_hash(password),
            role="user"
        )

        db.session.add(user)
        db.session.commit()

        flash("Registration successful. Please login.")
        return redirect(url_for("login"))

    return render_template("register.html")


# User Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            session.clear()
            session["user_id"] = user.id
            session["username"] = user.username
            session["role"] = user.role

            return redirect(
                url_for("admin") if user.role == "admin"
                else url_for("index")
            )

        flash("Invalid email or password.")

    return render_template("login.html")


# Logout
@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.")
    return redirect(url_for("index"))


# Add to cart
@app.route("/add_to_cart/<int:product_id>")
@login_required
def add_to_cart(product_id):
    product = db.session.get(Product, product_id)

    if not product:
        flash("Product not found.")
        return redirect(url_for("index"))

    if product.stock < 1:
        flash("Product is out of stock.")
        return redirect(url_for("index"))

    item = Cart.query.filter_by(
        user_id=session["user_id"],
        product_id=product_id
    ).first()

    if item:
        if item.quantity >= product.stock:
            flash("Maximum available stock reached.")
            return redirect(url_for("index"))
        item.quantity += 1
    else:
        item = Cart(
            user_id=session["user_id"],
            product_id=product_id,
            quantity=1
        )
        db.session.add(item)

    db.session.commit()
    flash("Product added to cart.")
    return redirect(url_for("cart"))


# Shopping cart
@app.route("/cart")
@login_required
def cart():
    items = Cart.query.filter_by(
        user_id=session["user_id"]
    ).all()

    total = sum(item.product.price * item.quantity for item in items)

    return render_template(
        "cart.html",
        items=items,
        total=total
    )


# Remove cart item
@app.route("/remove_cart/<int:item_id>", methods=["POST"])
@login_required
def remove_cart(item_id):
    item = db.session.get(Cart, item_id)

    if item and item.user_id == session["user_id"]:
        db.session.delete(item)
        db.session.commit()
        flash("Item removed.")

    return redirect(url_for("cart"))


# Checkout
@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items = Cart.query.filter_by(
        user_id=session["user_id"]
    ).all()

    if not items:
        flash("Your cart is empty.")
        return redirect(url_for("index"))

    total = sum(item.product.price * item.quantity for item in items)

    if request.method == "POST":

        for item in items:
            if item.quantity > item.product.stock:
                flash("Insufficient stock for " + item.product.name)
                return redirect(url_for("cart"))

        order = Order(
            user_id=session["user_id"],
            total_amount=total,
            status="Pending"
        )

        db.session.add(order)
        db.session.flush()

        for item in items:
            order_item = OrderItem(
                order_id=order.id,
                product_id=item.product_id,
                quantity=item.quantity,
                price=item.product.price
            )

            item.product.stock -= item.quantity
            db.session.add(order_item)
            db.session.delete(item)

        db.session.commit()

        flash("Order placed successfully!")
        return redirect(url_for("orders"))

    return render_template("checkout.html", items=items, total=total)


# Order tracking
@app.route("/orders")
@login_required
def orders():
    user_orders = Order.query.filter_by(
        user_id=session["user_id"]
    ).order_by(Order.created_at.desc()).all()

    return render_template("orders.html", orders=user_orders)


# Admin dashboard
@app.route("/admin")
@login_required
@admin_required
def admin():
    products = Product.query.all()
    orders = Order.query.order_by(Order.created_at.desc()).all()

    return render_template(
        "admin.html",
        products=products,
        orders=orders
    )


# Add product
@app.route("/admin/add_product", methods=["POST"])
@login_required
@admin_required
def add_product():
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()

    try:
        price = float(request.form.get("price", 0))
        stock = int(request.form.get("stock", 0))
    except ValueError:
        flash("Enter valid price and stock.")
        return redirect(url_for("admin"))

    if not name or price <= 0 or stock < 0:
        flash("Enter valid product details.")
        return redirect(url_for("admin"))

    product = Product(
        name=name,
        description=description,
        price=price,
        stock=stock
    )

    db.session.add(product)
    db.session.commit()

    flash("Product added successfully.")
    return redirect(url_for("admin"))


# Delete product
@app.route("/admin/delete_product/<int:product_id>", methods=["POST"])
@login_required
@admin_required
def delete_product(product_id):
    product = db.session.get(Product, product_id)

    if product:
        if OrderItem.query.filter_by(product_id=product_id).first():
            flash("Product has order history and cannot be deleted.")
        else:
            Cart.query.filter_by(product_id=product_id).delete()
            db.session.delete(product)
            db.session.commit()
            flash("Product deleted.")

    return redirect(url_for("admin"))


# Update order status
@app.route("/admin/update_order/<int:order_id>", methods=["POST"])
@login_required
@admin_required
def update_order(order_id):
    order = db.session.get(Order, order_id)

    if order:
        status = request.form.get("status")
        allowed = ["Pending", "Processing", "Shipped", "Delivered", "Cancelled"]

        if status in allowed:
            order.status = status
            db.session.commit()
            flash("Order status updated.")

    return redirect(url_for("admin"))


# Product API
@app.route("/api/products", methods=["GET"])
def product_api():
    products = Product.query.all()

    return jsonify([
        {
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "price": p.price,
            "stock": p.stock
        }
        for p in products
    ])


# Order API
@app.route("/api/orders", methods=["GET"])
@login_required
@admin_required
def order_api():
    all_orders = Order.query.all()

    return jsonify([
        {
            "id": order.id,
            "user_id": order.user_id,
            "total": order.total_amount,
            "status": order.status
        }
        for order in all_orders
    ])


if __name__ == "__main__":
    app.run(debug=True)
