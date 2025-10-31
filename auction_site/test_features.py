#!/usr/bin/env python3
"""
Test script to demonstrate the new wallet and profile features
"""

from app import app, db, User, Wallet, WalletTransaction
from datetime import datetime, timedelta

def create_test_data():
    """Create test users with wallets and transactions"""
    with app.app_context():
        # Create test users if they don't exist
        users_data = [
            {
                'username': 'alice_seller',
                'email': 'alice@example.com',
                'first_name': 'Alice',
                'last_name': 'Smith',
                'phone': '555-0101',
                'city': 'New York',
                'state': 'NY'
            },
            {
                'username': 'bob_buyer',
                'email': 'bob@example.com',
                'first_name': 'Bob',
                'last_name': 'Johnson',
                'phone': '555-0102',
                'city': 'Los Angeles',
                'state': 'CA'
            }
        ]
        
        created_users = []
        for user_data in users_data:
            existing = User.query.filter_by(username=user_data['username']).first()
            if not existing:
                # Create user with hashed password
                from werkzeug.security import generate_password_hash
                user = User(
                    username=user_data['username'],
                    email=user_data['email'],
                    password=generate_password_hash('password123'),
                    first_name=user_data['first_name'],
                    last_name=user_data['last_name'],
                    phone=user_data['phone'],
                    city=user_data['city'],
                    state=user_data['state']
                )
                db.session.add(user)
                created_users.append(user)
        
        db.session.commit()
        
        # Create wallets with some sample transactions
        for user_data in users_data:
            user = User.query.filter_by(username=user_data['username']).first()
            wallet = Wallet.query.filter_by(user_id=user.id).first()
            
            if not wallet:
                wallet = Wallet(user_id=user.id, balance=250.00)
                db.session.add(wallet)
                db.session.commit()
                
                # Add some sample transactions
                transactions = [
                    WalletTransaction(
                        wallet_id=wallet.id,
                        amount=100.00,
                        type='topup',
                        description='Initial wallet funding',
                        created_at=datetime.utcnow() - timedelta(days=5)
                    ),
                    WalletTransaction(
                        wallet_id=wallet.id,
                        amount=150.00,
                        type='topup',
                        description='Additional funds',
                        created_at=datetime.utcnow() - timedelta(days=2)
                    )
                ]
                
                for tx in transactions:
                    db.session.add(tx)
        
        db.session.commit()
        
        print("✅ Test data created successfully!")
        print("📝 Test users:")
        for user_data in users_data:
            user = User.query.filter_by(username=user_data['username']).first()
            wallet = Wallet.query.filter_by(user_id=user.id).first()
            print(f"   • {user.username} ({user.email}) - Wallet Balance: ${wallet.balance}")
        
        print("\n🔨 You can now:")
        print("   1. Login with username: alice_seller, password: password123")
        print("   2. Login with username: bob_buyer, password: password123")
        print("   3. Test the profile and wallet features")
        print("   4. Create auctions and test the payment system")

if __name__ == '__main__':
    create_test_data()