from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime, timedelta
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

from database import db, User, Medication, DoseLog

scheduler = BackgroundScheduler()

def init_scheduler(app):
    """Initialize scheduler with app context"""
    scheduler.start()
    
    # Schedule periodic job to check for due medications
    @scheduler.scheduled_job('interval', minutes=1)
    def check_due_medications():
        with app.app_context():
            now = datetime.now()
            
            # Get all active medications
            medications = Medication.query.filter_by(is_active=True).all()
            
            for med in medications:
                try:
                    times = json.loads(med.times) if med.times else []
                except:
                    continue
                
                user = med.user
                if not user:
                    continue
                
                # Check each scheduled time
                for time_str in times:
                    try:
                        hour, minute = map(int, time_str.split(':'))
                        
                        # Create scheduled datetime for today
                        scheduled_time = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                        
                        # Check if it's time (within a 5-minute window)
                        time_diff = abs((now - scheduled_time).total_seconds())
                        if time_diff <= 300:  # 5 minutes
                            # Check if reminder already sent
                            existing_log = DoseLog.query.filter_by(
                                medication_id=med.id,
                                scheduled_time=scheduled_time
                            ).first()
                            
                            if not existing_log:
                                # Create dose log entry
                                log = DoseLog(
                                    medication_id=med.id,
                                    scheduled_time=scheduled_time,
                                    status='pending'
                                )
                                db.session.add(log)
                                db.session.commit()
                                
                                # Send notification
                                send_reminder_notification(user, med, time_str)
                    except Exception as e:
                        print(f"Error processing medication {med.id}: {e}")

def schedule_medication_reminders(medication):
    """Schedule reminders for a specific medication"""
    try:
        times = json.loads(medication.times) if medication.times else []
    except:
        times = []
    
    user = medication.user
    
    for time_str in times:
        try:
            hour, minute = map(int, time_str.split(':'))
            
            # Schedule daily job for this medication at this time
            trigger = CronTrigger(hour=hour, minute=minute)
            
            scheduler.add_job(
                send_daily_reminder,
                trigger,
                args=[medication.id, user.email, medication.name, time_str],
                id=f"med_{medication.id}_{time_str}",
                replace_existing=True
            )
        except:
            continue

def send_daily_reminder(medication_id, user_email, med_name, time_str):
    """Send reminder for a specific medication"""
    print(f"Reminder: {med_name} at {time_str} for {user_email}")

def send_reminder_notification(user, medication, time_str):
    """Send notification via email"""
    try:
        # ===== CONFIGURE THESE SETTINGS =====
        sender_email = "prospectchiamaka38@gmail.com"  # Your Gmail address
        sender_password = "omjqkfxnlcprwvvj"  # Remove spaces from app password!
        # ====================================
        
        receiver_email = user.email
        
        if not receiver_email:
            print(f"No email address for user {user.id}")
            return
        
        # Create message
        message = MIMEMultipart("alternative")
        message["Subject"] = f"⏰ Medication Reminder: {medication.name}"
        message["From"] = f"MedRemind <{sender_email}>"
        message["To"] = receiver_email
        
        # Handle instructions - Python logic, not Jinja2
        instructions_html = ""
        if medication.instructions:
            instructions_html = f'<p><strong style="color: #555;">📝 Instructions:</strong> {medication.instructions}</p>'
        
        # Create HTML email - REMOVED Jinja2 syntax
        html = f"""\
        <html>
          <body style="font-family: Arial, sans-serif; padding: 20px; background-color: #f5f5f5;">
            <div style="max-width: 600px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
              <div style="text-align: center; margin-bottom: 20px;">
                <h1 style="color: #4CAF50; margin: 0;">💊 MedRemind</h1>
                <p style="color: #666; margin-top: 5px;">Your Medication Compliance Assistant</p>
              </div>
              
              <h2 style="color: #333; border-bottom: 2px solid #4CAF50; padding-bottom: 10px;">Medication Reminder</h2>
              
              <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; border-left: 4px solid #4CAF50; margin: 20px 0;">
                <h3 style="color: #2c3e50; margin-top: 0;">{medication.name}</h3>
                <p><strong style="color: #555;">📅 Time:</strong> <span style="color: #4CAF50; font-weight: bold;">{time_str}</span></p>
                <p><strong style="color: #555;">💊 Dosage:</strong> {medication.dosage or 'As prescribed'}</p>
                {instructions_html}
              </div>
              
              <div style="text-align: center; margin: 30px 0;">
                <a href="http://localhost:5000" style="background-color: #4CAF50; color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; font-weight: bold; display: inline-block;">View Dashboard</a>
              </div>
              
              <div style="border-top: 1px solid #eee; padding-top: 20px; color: #666; font-size: 12px;">
                <p>This is an automated reminder from <strong>MedRemind</strong>.</p>
                <p>Always follow your doctor's instructions for medication use.</p>
                <p>If you've already taken this medication, please mark it as taken in your dashboard.</p>
              </div>
            </div>
          </body>
        </html>
        """
        
        # Create plain text version as fallback
        instructions_text = medication.instructions or 'None'
        text = f"""\
Medication Reminder from MedRemind

Time: {time_str}
Medication: {medication.name}
Dosage: {medication.dosage or 'As prescribed'}
Instructions: {instructions_text}

Please take your medication as directed by your doctor.

View your dashboard: http://localhost:5000

This is an automated reminder. Always follow your doctor's instructions.
"""
        
        # Add both HTML and plain text versions
        part1 = MIMEText(text, "plain")
        part2 = MIMEText(html, "html")
        message.attach(part1)
        message.attach(part2)
        
        # Send email using Gmail SMTP
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, receiver_email, message.as_string())
        server.quit()
        
        print(f"✅ Email sent to {receiver_email}: {medication.name} at {time_str}")
        
        # Also log to file
        with open('email_log.txt', 'a') as f:
            f.write(f"{datetime.now()}: Email sent to {receiver_email} - {medication.name} at {time_str}\n")
            
    except Exception as e:
        print(f"❌ Failed to send email to {user.email}: {e}")
        # Log error
        with open('email_errors.txt', 'a') as f:
            f.write(f"{datetime.now()}: Error for {user.email} - {str(e)}\n")