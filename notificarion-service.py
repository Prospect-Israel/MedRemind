# notification_service.py
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import json
import os

class HybridNotificationService:
    def __init__(self):
        self.email_enabled = True
        self.sms_enabled = True
        
        # Email configuration
        self.sender_email = os.environ.get('EMAIL_USER', 'your-email@gmail.com')
        self.sender_password = os.environ.get('EMAIL_PASS', 'your-app-password')
    
    def send_reminder(self, user, medication, time_str):
        """Send reminder using multiple methods"""
        results = {
            'email': False,
            'sms': False
        }
        
        print(f"🔔 Sending reminder for {medication.name} at {time_str}")
        
        # 1. Always send email (primary)
        if self.email_enabled and user.email:
            results['email'] = self._send_email(user, medication, time_str)
        
        # 2. Try free SMS services
        if self.sms_enabled and user.phone:
            results['sms'] = self._send_free_sms(user.phone, medication, time_str)
        
        # Log results
        self._log_results(user, results)
        
        # Return True if at least one method succeeded
        success = any(results.values())
        if success:
            print(f"✅ Reminder sent via: {[k for k, v in results.items() if v]}")
        else:
            print(f"❌ All reminder methods failed")
        
        return success
    
    def _send_email(self, user, medication, time_str):
        """Send email reminder"""
        try:
            # Create message
            message = MIMEMultipart("alternative")
            message["Subject"] = f"⏰ Medication Reminder: {medication.name}"
            message["From"] = f"MedRemind <{self.sender_email}>"
            message["To"] = user.email
            
            # Create HTML email
            html = f"""\
            <html>
              <body style="font-family: Arial, sans-serif; padding: 20px; background-color: #f5f5f5;">
                <div style="max-width: 600px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
                  <h2 style="color: #4CAF50;">💊 Medication Reminder</h2>
                  <p>Time to take your medication:</p>
                  <div style="background-color: #f9f9f9; padding: 15px; border-radius: 5px; margin: 15px 0;">
                    <h3>{medication.name}</h3>
                    <p><strong>Dosage:</strong> {medication.dosage or 'As prescribed'}</p>
                    <p><strong>Time:</strong> {time_str}</p>
                    <p><strong>Instructions:</strong> {medication.instructions or 'None'}</p>
                  </div>
                  <p>Please take your medication as directed by your doctor.</p>
                  <hr>
                  <p style="color: #666; font-size: 12px;">
                    This is an automated reminder from MedRemind.
                  </p>
                </div>
              </body>
            </html>
            """
            
            # Plain text version
            text = f"""\
Medication Reminder from MedRemind

Time: {time_str}
Medication: {medication.name}
Dosage: {medication.dosage or 'As prescribed'}
Instructions: {medication.instructions or 'None'}

Please take your medication as directed by your doctor.

View your dashboard: http://localhost:5000
"""
            
            # Add both versions
            message.attach(MIMEText(text, "plain"))
            message.attach(MIMEText(html, "html"))
            
            # Send email
            server = smtplib.SMTP("smtp.gmail.com", 587)
            server.starttls()
            server.login(self.sender_email, self.sender_password)
            server.sendmail(self.sender_email, user.email, message.as_string())
            server.quit()
            
            print(f"✅ Email sent to {user.email}")
            return True
            
        except Exception as e:
            print(f"❌ Email failed for {user.email}: {e}")
            return False
    
    def _send_free_sms(self, phone_number, medication, time_str):
        """Send free SMS using Textbelt"""
        try:
            import requests
            
            # Clean phone number
            phone = ''.join(c for c in phone_number if c.isdigit() or c == '+')
            
            # Create SMS message
            message = f"MedRemind: Take {medication.dosage} of {medication.name} at {time_str}"
            
            # Textbelt free API (1 SMS per day free)
            response = requests.post('https://textbelt.com/text', {
                'phone': phone,
                'message': message,
                'key': 'textbelt',
            })
            
            result = response.json()
            
            if result.get('success'):
                print(f"✅ Free SMS sent to {phone}")
                return True
            else:
                print(f"❌ Free SMS failed: {result.get('error', 'Unknown error')}")
                return False
                
        except ImportError:
            print("❌ Install requests: pip install requests")
            return False
        except Exception as e:
            print(f"❌ SMS error: {e}")
            return False
    
    def _log_results(self, user, results):
        """Log notification results"""
        try:
            with open('notification_log.txt', 'a') as f:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                f.write(f"{timestamp}: User {user.email} - ")
                f.write(f"Email: {results['email']}, SMS: {results['sms']}\n")
        except Exception as e:
            print(f"❌ Failed to log results: {e}")

# Create global instance
notification_service = HybridNotificationService()