
from getpass import getpass
from werkzeug.security import generate_password_hash

from app import app
from models import db, User

print("Create Admin Account")

username = input("Enter admin username: ")
email = input("Enter admin email: ")
password = getpass("Enter admin password: ")

if len(password) < 8:
    print("Password must contain at least 8 characters.")

else:
    with app.app_context():
        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            print("This email is already registered.")

        else:
            admin = User(
                username=username,
                email=email,
                password=generate_password_hash(password),
                role="admin"
            )

            db.session.add(admin)
            db.session.commit()

            print("Admin account created successfully!")
