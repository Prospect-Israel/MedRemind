from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, time
import json
import os

from database import db, User, Medication, DoseLog
from scheduler import init_scheduler, schedule_medication_reminders

# Create Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-key-123')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///medications.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Custom Jinja2 filter for parsing JSON
@app.template_filter('fromjson')
def fromjson_filter(value):
    """Parse JSON string in templates"""
    if not value:
        return []
    try:
        return json.loads(value)
    except:
        return value

# Also add this filter for safe JSON parsing
@app.template_filter('safe_json')
def safe_json_filter(value):
    """Safely parse JSON string"""
    if not value:
        return []
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        # If it's not valid JSON, return as is
        return [value]

# Create tables
with app.app_context():
    db.create_all()
    init_scheduler(app)  # Initialize scheduler

# ============ ROUTES ============

@app.route('/')
@login_required
def index():
    """Dashboard - Show today's medications"""
    today = datetime.now().date()
    
    # Get active medications for current user
    medications = Medication.query.filter_by(
        user_id=current_user.id, 
        is_active=True
    ).all()
    
    # Create list of today's doses
    today_doses = []
    for med in medications:
        try:
            times = json.loads(med.times) if med.times else []
        except:
            times = []
        
        for t in times:
            dose_time = datetime.strptime(t, '%H:%M').time()
            scheduled_datetime = datetime.combine(today, dose_time)
            
            # Check if dose already logged today
            existing_log = DoseLog.query.filter_by(
                medication_id=med.id,
                scheduled_time=scheduled_datetime
            ).first()
            
            today_doses.append({
                'medication': med,
                'time': t,
                'scheduled_time': scheduled_datetime,
                'status': existing_log.status if existing_log else 'pending',
                'log_id': existing_log.id if existing_log else None
            })
    
    # Sort by time
    today_doses.sort(key=lambda x: x['time'])
    
    return render_template('index.html', doses=today_doses, today=today)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        phone = request.form.get('phone', '')
        
        # Check if user exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'error')
            return redirect(url_for('register'))
        
        # Create new user
        hashed_password = generate_password_hash(password)
        user = User(email=email, password=hashed_password, phone=phone)
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        user = User.query.filter_by(email=email).first()
        
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('index'))
        else:
            flash('Invalid email or password', 'error')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/medications')
@login_required
def medications():
    """List all medications"""
    meds = Medication.query.filter_by(user_id=current_user.id).order_by(Medication.created_at.desc()).all()
    return render_template('medications.html', medications=meds)

@app.route('/add_medication', methods=['GET', 'POST'])
@login_required
def add_medication():
    if request.method == 'POST':
        name = request.form['name']
        dosage = request.form['dosage']
        frequency = request.form['frequency']
        
        # Handle times - simple format
        times_list = []
        if frequency == 'daily':
            times_list = request.form.getlist('times[]')
        elif frequency == 'twice_daily':
            times_list = request.form.getlist('times[]')
        elif frequency == 'thrice_daily':
            times_list = request.form.getlist('times[]')
        elif frequency == 'specific_days':
            times_list = request.form.getlist('times[]')
        
        # Convert times list to JSON string
        times_json = json.dumps(times_list)
        
        # Create medication
        medication = Medication(
            user_id=current_user.id,
            name=name,
            dosage=dosage,
            frequency=frequency,
            times=times_json,
            instructions=request.form.get('instructions', '')
        )
        
        db.session.add(medication)
        db.session.commit()
        
        # Schedule reminders
        schedule_medication_reminders(medication)
        
        flash('Medication added successfully!', 'success')
        return redirect(url_for('medications'))
    
    return render_template('add_medication.html')

@app.route('/take_medication/<int:log_id>')
@login_required
def take_medication(log_id):
    """Mark a dose as taken"""
    dose_log = DoseLog.query.get_or_404(log_id)
    
    # Verify it belongs to current user
    if dose_log.medication.user_id != current_user.id:
        flash('Unauthorized', 'error')
        return redirect(url_for('index'))
    
    dose_log.status = 'taken'
    dose_log.taken_time = datetime.utcnow()
    db.session.commit()
    
    flash('Medication marked as taken!', 'success')
    return redirect(url_for('index'))

@app.route('/skip_medication/<int:log_id>')
@login_required
def skip_medication(log_id):
    """Mark a dose as skipped"""
    dose_log = DoseLog.query.get_or_404(log_id)
    
    # Verify it belongs to current user
    if dose_log.medication.user_id != current_user.id:
        flash('Unauthorized', 'error')
        return redirect(url_for('index'))
    
    dose_log.status = 'skipped'
    db.session.commit()
    
    flash('Medication marked as skipped', 'info')
    return redirect(url_for('index'))

@app.route('/history')
@login_required
def history():
    """View medication history"""
    # Get logs for the last 7 days
    seven_days_ago = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    logs = DoseLog.query.join(Medication).filter(
        Medication.user_id == current_user.id,
        DoseLog.scheduled_time >= seven_days_ago
    ).order_by(DoseLog.scheduled_time.desc()).all()
    
    return render_template('history.html', logs=logs)

@app.route('/toggle_medication/<int:med_id>')
@login_required
def toggle_medication(med_id):
    """Activate/Deactivate a medication"""
    medication = Medication.query.get_or_404(med_id)
    
    # Verify it belongs to current user
    if medication.user_id != current_user.id:
        flash('Unauthorized', 'error')
        return redirect(url_for('medications'))
    
    medication.is_active = not medication.is_active
    db.session.commit()
    
    status = "activated" if medication.is_active else "deactivated"
    flash(f'Medication {status} successfully!', 'success')
    return redirect(url_for('medications'))

if __name__ == '__main__':
    app.run(debug=True, port=5000, use_reloader=False)

@app.route('/test_email')
@login_required
def test_email():
    """Test email functionality"""
    from scheduler import send_reminder_notification
    
    # Get user's first medication
    medication = Medication.query.filter_by(user_id=current_user.id).first()
    
    if medication:
        # Send test email
        send_reminder_notification(current_user, medication, "Test Time: " + datetime.now().strftime("%H:%M"))
        flash('Test email sent! Check your inbox and spam folder.', 'success')
    else:
        # Create a test medication if none exists
        test_med = Medication(
            user_id=current_user.id,
            name="Test Medication",
            dosage="500mg",
            frequency="daily",
            times='["08:00"]',
            instructions="This is a test"
        )
        db.session.add(test_med)
        db.session.commit()
        send_reminder_notification(current_user, test_med, "Test Time: " + datetime.now().strftime("%H:%M"))
        flash('Created test medication and sent email! Check your inbox.', 'success')
    
    return redirect(url_for('index'))