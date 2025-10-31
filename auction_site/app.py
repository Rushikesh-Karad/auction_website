import os
import uuid
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, UserMixin, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename


# Initialize app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'supersecretkey'
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'instance', 'auction.sqlite').replace('\\', '/')

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'tiff', 'svg', 'webp'}

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    city = db.Column(db.String(50))
    state = db.Column(db.String(20))
    zip_code = db.Column(db.String(10))
    profile_picture = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_verified = db.Column(db.Boolean, default=False)


class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    base_price = db.Column(db.Float, nullable=False)
    reserve_price = db.Column(db.Float)
    category = db.Column(db.String(50), nullable=False)
    condition = db.Column(db.String(20), nullable=False)
    image = db.Column(db.String(120))
    additional_images = db.Column(db.Text)  # JSON string of image filenames
    auction_end = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='active')  # active, ended, cancelled
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    bids = db.relationship('Bid', backref='item', lazy=True)
    
    @property
    def is_active(self):
        return self.status == 'active' and self.auction_end > datetime.utcnow()
    
    @property
    def time_remaining(self):
        if self.auction_end > datetime.utcnow():
            return self.auction_end - datetime.utcnow()
        return None


class Bid(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(db.Float, nullable=False)
    bidder_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)


class Wallet(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    balance = db.Column(db.Float, default=0.0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class WalletTransaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    wallet_id = db.Column(db.Integer, db.ForeignKey('wallet.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)  # positive for credit, negative for debit
    type = db.Column(db.String(20), nullable=False)  # topup, withdraw, payment_in, payment_out, refund
    description = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    payer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='completed')  # completed, pending, failed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))  # optional
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='open')  # open, closed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# Helpers
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_or_create_wallet(user_id: int) -> Wallet:
    wallet = Wallet.query.filter_by(user_id=user_id).first()
    if not wallet:
        wallet = Wallet(user_id=user_id, balance=0.0)
        db.session.add(wallet)
        db.session.commit()
    return wallet


def get_highest_bid(item: Item):
    bids = Bid.query.filter_by(item_id=item.id).order_by(Bid.amount.desc()).all()
    if not bids:
        return None, item.base_price
    top_bid = bids[0]
    return top_bid, top_bid.amount


# Routes
@app.route('/')
def index():
    items = Item.query.all()
    return render_template('index.html', items=items)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        email = request.form['email']
        first_name = request.form['first_name']
        last_name = request.form['last_name']
        phone = request.form.get('phone', '')
        address = request.form.get('address', '')
        city = request.form.get('city', '')
        state = request.form.get('state', '')
        zip_code = request.form.get('zip_code', '')
        
        # Check if username or email already exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists.')
            return redirect(url_for('register'))
        if User.query.filter_by(email=email).first():
            flash('Email already exists.')
            return redirect(url_for('register'))
            
        hashed_password = generate_password_hash(password)
        new_user = User(username=username, password=hashed_password, email=email,
                       first_name=first_name, last_name=last_name, phone=phone,
                       address=address, city=city, state=state, zip_code=zip_code)
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful! Please log in.')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password.')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


@app.route('/add_item', methods=['GET', 'POST'])
@login_required
def add_item():
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        # Parse numeric values safely
        try:
            base_price = float(request.form['base_price'])
        except ValueError:
            flash('Please enter a valid starting bid amount.')
            return redirect(url_for('add_item'))

        reserve_price_raw = (request.form.get('reserve_price') or '').strip()
        reserve_price = None
        if reserve_price_raw:
            try:
                reserve_price = float(reserve_price_raw)
            except ValueError:
                flash('Please enter a valid reserve price or leave it blank.')
                return redirect(url_for('add_item'))
        
        category = request.form['category']
        condition = request.form['condition']
        try:
            auction_end = datetime.strptime(request.form['auction_end'], '%Y-%m-%dT%H:%M')
        except ValueError:
            flash('Please provide a valid auction end date and time.')
            return redirect(url_for('add_item'))
        
        # Basic validations
        if reserve_price is not None and reserve_price < base_price:
            flash('Reserve price cannot be lower than the starting bid.')
            return redirect(url_for('add_item'))
        if auction_end <= datetime.utcnow():
            flash('Auction end time must be in the future.')
            return redirect(url_for('add_item'))
        
        file = request.files['image']
        if file and allowed_file(file.filename):
            original_filename = secure_filename(file.filename)
            unique_filename = f"{uuid.uuid4().hex}_{original_filename}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            file.save(filepath)
            
            new_item = Item(name=name, description=description, base_price=base_price,
                          reserve_price=reserve_price, category=category, condition=condition,
                          auction_end=auction_end, image=unique_filename, owner_id=current_user.id)
            db.session.add(new_item)
            db.session.commit()
            flash('Auction item created successfully!')
            return redirect(url_for('index'))
        else:
            flash('Invalid image file. Allowed formats: png, jpg, jpeg, gif, bmp, tiff, svg, webp')
    return render_template('add_item.html')


@app.route('/item/<int:item_id>', methods=['GET', 'POST'])
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    bids = Bid.query.filter_by(item_id=item.id).order_by(Bid.amount.desc()).all()
    highest_bid = bids[0].amount if bids else item.base_price

    # Check if auction has ended and update status
    if item.auction_end and datetime.utcnow() > item.auction_end and item.status == 'active':
        item.status = 'ended'
        db.session.commit()

    # Determine top bid and winner
    top_bid, top_amount = get_highest_bid(item)
    winner_user = User.query.get(top_bid.bidder_id) if top_bid else None

    if request.method == 'POST':
        if not current_user.is_authenticated:
            flash('Please login to place bids.')
            return redirect(url_for('login'))

        if not item.is_active:
            flash('This auction has ended.')
            return redirect(url_for('item_detail', item_id=item.id))

        if current_user.id == item.owner_id:
            flash('You cannot bid on your own item.')
            return redirect(url_for('item_detail', item_id=item.id))

        try:
            bid_amount = float(request.form['bid_amount'])
            if bid_amount <= highest_bid:
                flash(f'Your bid must be higher than the current highest bid of ${highest_bid:.2f}.')
            elif item.reserve_price and bid_amount < item.reserve_price:
                flash(f'Your bid must meet the reserve price of ${item.reserve_price:.2f}.')
            else:
                new_bid = Bid(amount=bid_amount, bidder_id=current_user.id, item_id=item.id)
                db.session.add(new_bid)
                db.session.commit()
                flash(f'Bid of ${bid_amount:.2f} placed successfully!')
                return redirect(url_for('item_detail', item_id=item.id))
        except ValueError:
            flash('Please enter a valid bid amount.')

    # Calculate leaderboard
    top_bidders = {}
    for bid in bids:
        if bid.bidder_id not in top_bidders or bid.amount > top_bidders[bid.bidder_id]:
            top_bidders[bid.bidder_id] = bid.amount
    top_bidders = sorted(top_bidders.items(), key=lambda x: x[1], reverse=True)[:5]
    leaderboard = [(User.query.get(bidder_id).username, amount) for bidder_id, amount in top_bidders]

    # Payment status
    payment = Payment.query.filter_by(item_id=item.id).first()

    return render_template(
        'item_detail.html',
        item=item,
        bids=bids,
        highest_bid=highest_bid,
        leaderboard=leaderboard,
        winner_user=winner_user,
        payment=payment
    )


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/profile')
@login_required
def profile():
    user_items = Item.query.filter_by(owner_id=current_user.id).order_by(Item.created_at.desc()).all()
    # Map each item to highest bid and payment status
    items_info = []
    for it in user_items:
        top_bid, top_amount = get_highest_bid(it)
        winner = User.query.get(top_bid.bidder_id) if top_bid else None
        payment = Payment.query.filter_by(item_id=it.id).first()
        items_info.append({
            'item': it,
            'highest_bid': top_amount,
            'winner': winner,
            'payment': payment
        })
    return render_template('profile.html', items_info=items_info)


@app.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    if request.method == 'POST':
        # Basic fields
        current_user.first_name = request.form.get('first_name', current_user.first_name)
        current_user.last_name = request.form.get('last_name', current_user.last_name)
        new_email = request.form.get('email', current_user.email)
        current_user.phone = request.form.get('phone', current_user.phone)
        current_user.address = request.form.get('address', current_user.address)
        current_user.city = request.form.get('city', current_user.city)
        current_user.state = request.form.get('state', current_user.state)
        current_user.zip_code = request.form.get('zip_code', current_user.zip_code)

        # Email uniqueness check if changed
        if new_email != current_user.email:
            if User.query.filter_by(email=new_email).first():
                flash('This email is already in use by another account.')
                return redirect(url_for('edit_profile'))
            current_user.email = new_email

        # Optional profile picture
        file = request.files.get('profile_picture')
        if file and allowed_file(file.filename):
            original_filename = secure_filename(file.filename)
            unique_filename = f"{uuid.uuid4().hex}_{original_filename}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            file.save(filepath)
            current_user.profile_picture = unique_filename

        db.session.commit()
        flash('Your profile has been updated.')
        return redirect(url_for('profile'))

    return render_template('edit_profile.html')


@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form.get('name') or (current_user.first_name + ' ' + current_user.last_name if current_user.is_authenticated else '')
        email = request.form.get('email') or (current_user.email if current_user.is_authenticated else '')
        subject = request.form.get('subject', '').strip()
        message = request.form.get('message', '').strip()

        if not name or not email or not subject or not message:
            flash('Please fill in all required fields.')
            return redirect(url_for('contact'))

        cm = ContactMessage(
            user_id=current_user.id if current_user.is_authenticated else None,
            name=name.strip(),
            email=email.strip(),
            subject=subject,
            message=message
        )
        db.session.add(cm)
        db.session.commit()
        flash('Thanks! Your message has been sent to our support team.')
        return redirect(url_for('contact'))

    # Prefill values for logged-in users
    prefill = {}
    if current_user.is_authenticated:
        prefill = {
            'name': f"{current_user.first_name} {current_user.last_name}",
            'email': current_user.email
        }
    return render_template('contact.html', prefill=prefill)


@app.route('/wallet', methods=['GET', 'POST'])
@login_required
def wallet():
    wallet = get_or_create_wallet(current_user.id)
    if request.method == 'POST':
        action = request.form.get('action')
        try:
            amount = float(request.form.get('amount', '0'))
        except ValueError:
            amount = 0
        
        if amount <= 0:
            flash('Please enter a positive amount.')
            return redirect(url_for('wallet'))
        
        if action == 'topup':
            wallet.balance += amount
            tx = WalletTransaction(wallet_id=wallet.id, amount=amount, type='topup', description='Wallet top-up')
            db.session.add(tx)
            db.session.commit()
            flash(f'Successfully added ${amount:.2f} to your wallet.')
        elif action == 'withdraw':
            if amount > wallet.balance:
                flash('Insufficient balance for withdrawal.')
                return redirect(url_for('wallet'))
            wallet.balance -= amount
            tx = WalletTransaction(wallet_id=wallet.id, amount=-amount, type='withdraw', description='Wallet withdrawal')
            db.session.add(tx)
            db.session.commit()
            flash(f'Successfully withdrew ${amount:.2f} from your wallet.')
        else:
            flash('Invalid action.')
        return redirect(url_for('wallet'))

    transactions = WalletTransaction.query.filter_by(wallet_id=wallet.id).order_by(WalletTransaction.created_at.desc()).all()
    return render_template('wallet.html', wallet=wallet, transactions=transactions)


@app.route('/pay/<int:item_id>', methods=['POST'])
@login_required
def pay(item_id):
    item = Item.query.get_or_404(item_id)

    # Ensure auction ended
    if item.is_active:
        flash('You can only pay after the auction ends.')
        return redirect(url_for('item_detail', item_id=item.id))

    # Determine winner
    top_bid, top_amount = get_highest_bid(item)
    if not top_bid:
        flash('No bids to pay for.')
        return redirect(url_for('item_detail', item_id=item.id))

    if current_user.id != top_bid.bidder_id:
        abort(403)

    # Check if already paid
    existing_payment = Payment.query.filter_by(item_id=item.id).first()
    if existing_payment and existing_payment.status == 'completed':
        flash('This auction has already been paid.')
        return redirect(url_for('item_detail', item_id=item.id))

    payer_wallet = get_or_create_wallet(current_user.id)
    receiver_wallet = get_or_create_wallet(item.owner_id)

    amount = top_amount
    if payer_wallet.balance < amount:
        flash(f'Insufficient wallet balance. You need ${amount:.2f}. Please top up your wallet.')
        return redirect(url_for('wallet'))

    # Perform simulated transfer
    payer_wallet.balance -= amount
    receiver_wallet.balance += amount
    db.session.add(WalletTransaction(wallet_id=payer_wallet.id, amount=-amount, type='payment_out', description=f'Payment for item #{item.id}'))
    db.session.add(WalletTransaction(wallet_id=receiver_wallet.id, amount=amount, type='payment_in', description=f'Sale proceeds for item #{item.id}'))

    payment = existing_payment or Payment(item_id=item.id, payer_id=current_user.id, receiver_id=item.owner_id, amount=amount)
    payment.status = 'completed'
    db.session.add(payment)

    db.session.commit()

    flash('Payment completed successfully!')
    return redirect(url_for('item_detail', item_id=item.id))


@app.cli.command("init-db")
def init_db():
    db.create_all()
    print("Database initialized!")


if __name__ == '__main__':
    if not os.path.exists('uploads'):
        os.makedirs('uploads')
    if not os.path.exists('instance'):
        os.makedirs('instance')
    app.run(debug=True)
