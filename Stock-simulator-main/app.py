import os
import yfinance as yf
from datetime import datetime
from flask import Flask, render_template, request, jsonify, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_required, current_user
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your-secret-key-here')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'postgresql://localhost/stock_simulator')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    balance = db.Column(db.Float, default=100000.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    portfolios = db.relationship('Portfolio', backref='user', lazy=True)

class Portfolio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    symbol = db.Column(db.String(20), nullable=False)
    shares = db.Column(db.Integer, nullable=False)
    avg_price = db.Column(db.Float, nullable=False)
    purchased_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Create database tables
with app.app_context():
    db.create_all()

## BUY/SELL ROUTES AND HELPERS ONLY

@app.route('/buy', methods=['GET', 'POST'])
@login_required
def buy():
    if request.method == 'POST':
        symbol = request.form['symbol'].upper()
        shares = int(request.form['shares'])
        print(f"[BUY] Attempting to buy {shares} shares of {symbol}")
        
        # Get current stock price
        try:
            stock = yf.Ticker(symbol + ".NS")
            price = stock.history(period="1d")["Close"].iloc[-1]
            # Convert NumPy types to Python types
            price = float(price)
            total_cost = price * shares
            
            if total_cost > current_user.balance:
                flash("Insufficient balance to buy!", 'error')
                return render_template('buy.html', message="Insufficient balance", symbol=symbol, shares=shares)
            
            # Update user balance
            current_user.balance = float(current_user.balance - total_cost)
            
            # Add to portfolio
            new_portfolio_item = Portfolio(
                user_id=current_user.id,
                symbol=symbol,
                shares=shares,
                avg_price=price
            )
            db.session.add(new_portfolio_item)
            db.session.commit()
            
            message = f"Bought {shares} shares of {symbol} at ₹{price:.2f} each.\nRemaining balance: ₹{current_user.balance:.2f}"
            flash(message, 'success')
            return render_template('buy.html', message=message, symbol=symbol, shares=shares)
            
        except Exception as e:
            flash(f"Error: {str(e)}", 'error')
            return render_template('buy.html')
    
    return render_template('buy.html')

@app.route('/confirm_buy', methods=['POST'])
@login_required
def confirm_buy():
    symbol = request.form['symbol'].upper()
    shares = int(request.form['shares'])
    print(f"[CONFIRM BUY] Attempting to buy {shares} shares of {symbol}")
    
    try:
        stock = yf.Ticker(symbol + ".NS")
        price = stock.history(period="1d")["Close"].iloc[-1]
        # Convert NumPy types to Python types
        price = float(price)
        total_cost = price * shares
        
        if total_cost > current_user.balance:
            flash("Insufficient balance to buy!", 'error')
            return render_template('message.html', message="Insufficient balance")
        
        # Update user balance
        current_user.balance = float(current_user.balance - total_cost)
        
        # Add to portfolio
        new_portfolio_item = Portfolio(
            user_id=current_user.id,
            symbol=symbol,
            shares=shares,
            avg_price=price
        )
        db.session.add(new_portfolio_item)
        db.session.commit()
        
        message = f"Bought {shares} shares of {symbol} at ₹{price:.2f} each.\nRemaining balance: ₹{current_user.balance:.2f}"
        flash(message, 'success')
        return render_template('message.html', message=message)
        
    except Exception as e:
        flash(f"Error: {str(e)}", 'error')
        return render_template('message.html', message=f"Error: {str(e)}")

@app.route('/sell', methods=['GET', 'POST'])
@login_required
def sell():
    if request.method == 'POST':
        symbol = request.form['symbol'].upper()
        shares = int(request.form['shares'])
        print(f"[SELL] Attempting to sell {shares} shares of {symbol}")
        
        # Check if user has enough shares
        user_shares = Portfolio.query.filter_by(user_id=current_user.id, symbol=symbol).all()
        total_shares = sum(item.shares for item in user_shares)
        
        if total_shares < shares:
            flash("You don't have enough shares to sell!", 'error')
            return render_template('sell.html', message="Insufficient shares", symbol=symbol, shares=shares)
        
        try:
            stock = yf.Ticker(symbol + ".NS")
            price = stock.history(period="1d")["Close"].iloc[-1]
            # Convert NumPy types to Python types
            price = float(price)
            total_value = price * shares
            
            # Update user balance
            current_user.balance = float(current_user.balance + total_value)
            
            # Remove shares from portfolio (FIFO method)
            remaining_shares = shares
            for item in user_shares:
                if remaining_shares <= 0:
                    break
                if item.shares <= remaining_shares:
                    remaining_shares -= item.shares
                    db.session.delete(item)
                else:
                    item.shares -= remaining_shares
                    remaining_shares = 0
            
            db.session.commit()
            
            message = f"Sold {shares} shares of {symbol} at ₹{price:.2f} each.\nNew balance: ₹{current_user.balance:.2f}"
            flash(message, 'success')
            return render_template('sell.html', message=message, symbol=symbol, shares=shares)
            
        except Exception as e:
            flash(f"Error: {str(e)}", 'error')
            return render_template('sell.html')
    
    return render_template('sell.html')

@app.route('/confirm_sell', methods=['POST'])
@login_required
def confirm_sell():
    symbol = request.form['symbol'].upper()
    shares = int(request.form['shares'])
    print(f"[CONFIRM SELL] Attempting to sell {shares} shares of {symbol}")
    
    # Check if user has enough shares
    user_shares = Portfolio.query.filter_by(user_id=current_user.id, symbol=symbol).all()
    total_shares = sum(item.shares for item in user_shares)
    
    if total_shares < shares:
        flash("You don't have enough shares to sell!", 'error')
        return render_template('message.html', message="Insufficient shares")
    
    try:
        stock = yf.Ticker(symbol + ".NS")
        price = stock.history(period="1d")["Close"].iloc[-1]
        # Convert NumPy types to Python types
        price = float(price)
        total_value = price * shares
        
        # Update user balance
        current_user.balance = float(current_user.balance + total_value)
        
        # Remove shares from portfolio (FIFO method)
        remaining_shares = shares
        for item in user_shares:
            if remaining_shares <= 0:
                break
            if item.shares <= remaining_shares:
                remaining_shares -= item.shares
                db.session.delete(item)
            else:
                item.shares -= remaining_shares
                remaining_shares = 0
        
        db.session.commit()
        
        message = f"Sold {shares} shares of {symbol} at ₹{price:.2f} each.\nNew balance: ₹{current_user.balance:.2f}"
        flash(message, 'success')
        return render_template('message.html', message=message)
        
    except Exception as e:
        flash(f"Error: {str(e)}", 'error')
        return render_template('message.html', message=f"Error: {str(e)}")

@app.route('/get_stock_price/<symbol>')
def get_stock_price(symbol):
    """Get current stock price for a given symbol"""
    try:
        # Add .NS suffix for Indian stocks if not present
        if not symbol.endswith('.NS'):
            symbol_with_suffix = f"{symbol}.NS"
        else:
            symbol_with_suffix = symbol
        
        stock = yf.Ticker(symbol_with_suffix)
        hist = stock.history(period="1d")
        
        if not hist.empty and 'Close' in hist.columns:
            price = hist['Close'].iloc[-1]
            return jsonify({
                'success': True,
                'price': float(price),
                'symbol': symbol
            })
        else:
            return jsonify({
                'success': False,
                'error': f'No price data available for {symbol}'
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Error fetching price for {symbol}: {str(e)}'
        })

@app.route('/check_user_shares/<symbol>')
@login_required
def check_user_shares(symbol):
    """Check how many shares a user has for a given symbol"""
    try:
        user_shares = Portfolio.query.filter_by(user_id=current_user.id, symbol=symbol.upper()).all()
        total_shares = sum(item.shares for item in user_shares)
        
        return jsonify({
            'success': True,
            'shares': total_shares,
            'symbol': symbol.upper()
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Error checking shares for {symbol}: {str(e)}'
        })

@app.route('/invalid_symbol')
def invalid_symbol():
    symbol = request.args.get('symbol', '')
    message = f"No data found for symbol '{symbol}'. Please check the stock symbol you entered. Do not enter the company name. Enter the correct NSE symbol (e.g., BHARTIARTL, NVDA). You can find the correct symbol by searching 'COMPANY NAME NSE SYMBOL' on Google."
    return render_template('message.html', message=message, success=False)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5003))
    app.run(host='0.0.0.0', port=port, debug=False)






















