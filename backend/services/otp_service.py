import os
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

logger = logging.getLogger(__name__)

# SMTP Configuration from Environment with sensible defaults
SMTP_HOST = os.getenv('SMTP_HOST', 'smtp.gmail.com')
SMTP_PORT = int(os.getenv('SMTP_PORT', 587))
SMTP_USER = os.getenv('SMTP_USER', '')
SMTP_PASSWORD = os.getenv('SMTP_PASSWORD', '')
SMTP_FROM_EMAIL = os.getenv('SMTP_FROM_EMAIL', SMTP_USER or 'noreply@queueless.gov.in')
SMTP_FROM_NAME = os.getenv('SMTP_FROM_NAME', 'QueueLess Government Office')

# OTP services have been removed per user specification.
# Retaining only Token Email and SMS notification functions for citizen token creation confirmation.

def send_token_email(to_email: str, token_number: str, service_name: str, office_name: str, user_name: str = 'Citizen', queue_position: int = 1, estimated_wait_minutes: int = 15) -> dict:
    """
    Sends an Email notification when a citizen generates a token.
    """
    subject = f"QueueLess - Your Token #{token_number} is Confirmed ({service_name})"
    
    html_content = f"""
    <div style="font-family: Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 22px; border: 1px solid #e2e8f0; border-radius: 10px; background-color: #ffffff;">
        <div style="border-bottom: 2px solid #0d6efd; padding-bottom: 12px; margin-bottom: 16px;">
            <h2 style="color: #0d6efd; margin: 0; font-size: 22px;">QueueLess Government Office</h2>
            <p style="color: #64748b; font-size: 13px; margin: 4px 0 0 0;">Official Digital Token Confirmation</p>
        </div>
        
        <p>Dear <strong>{user_name}</strong>,</p>
        <p>Your token has been successfully generated. Below are your appointment and queue details:</p>
        
        <div style="background-color: #eff6ff; border: 1.5px solid #bfdbfe; padding: 18px; border-radius: 8px; margin: 20px 0; text-align: center;">
            <span style="font-size: 13px; text-transform: uppercase; color: #1e40af; font-weight: 600; letter-spacing: 1px;">Your Token Number</span>
            <div style="font-size: 32px; font-weight: 800; color: #1d4ed8; letter-spacing: 2px; margin: 6px 0;">{token_number}</div>
            <span style="display: inline-block; background-color: #dbeafe; color: #1e40af; font-size: 12px; padding: 4px 10px; border-radius: 999px; font-weight: 600;">Status: WAITING</span>
        </div>
        
        <table style="width: 100%; border-collapse: collapse; font-size: 14px; margin-bottom: 20px;">
            <tr style="border-bottom: 1px solid #f1f5f9;">
                <td style="padding: 8px 0; color: #64748b;">Office / Department:</td>
                <td style="padding: 8px 0; font-weight: 600; color: #1e293b; text-align: right;">{office_name}</td>
            </tr>
            <tr style="border-bottom: 1px solid #f1f5f9;">
                <td style="padding: 8px 0; color: #64748b;">Service Requested:</td>
                <td style="padding: 8px 0; font-weight: 600; color: #1e293b; text-align: right;">{service_name}</td>
            </tr>
            <tr style="border-bottom: 1px solid #f1f5f9;">
                <td style="padding: 8px 0; color: #64748b;">Queue Position:</td>
                <td style="padding: 8px 0; font-weight: 600; color: #1e293b; text-align: right;">#{queue_position}</td>
            </tr>
            <tr>
                <td style="padding: 8px 0; color: #64748b;">Est. Wait Time:</td>
                <td style="padding: 8px 0; font-weight: 600; color: #1e293b; text-align: right;">~{estimated_wait_minutes} mins</td>
            </tr>
        </table>
        
        <p style="color: #475569; font-size: 13px; line-height: 1.5;">Please monitor your live queue status on your citizen dashboard or the TV displays at the office. You will be notified when your token is called.</p>
        <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 20px 0;">
        <p style="color: #94a3b8; font-size: 11px; text-align: center; margin: 0;">QueueLess Digital Government Portal • All Rights Reserved</p>
    </div>
    """

    sent_via_smtp = False
    error_msg = None

    if SMTP_USER and SMTP_PASSWORD:
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = f"{SMTP_FROM_NAME} <{SMTP_FROM_EMAIL}>"
            msg['To'] = to_email
            
            part = MIMEText(html_content, 'html')
            msg.attach(part)

            server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=5)
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_FROM_EMAIL, [to_email], msg.as_string())
            server.quit()
            sent_via_smtp = True
            logger.info(f"[TOKEN_EMAIL] Successfully sent confirmation email to {to_email}")
        except Exception as e:
            error_msg = str(e)
            logger.warning(f"[TOKEN_EMAIL] SMTP failed ({e}), using fallback simulation.")

    logger.info(f"[TOKEN_EMAIL_DISPATCH] To: {to_email} | Token: {token_number} | SMTP: {sent_via_smtp}")
    return {'success': True, 'sent_via_smtp': sent_via_smtp, 'error': error_msg}

def send_token_sms(to_mobile: str, token_number: str, service_name: str, office_name: str, queue_position: int = 1) -> dict:
    """
    Sends an SMS notification when a citizen generates a token.
    """
    message = f"QueueLess: Your token #{token_number} for {service_name} at {office_name} has been generated. Queue position: #{queue_position}. Please arrive on time."
    sent_via_gateway = False
    error_msg = None

    sms_api_key = os.getenv('SMS_API_KEY', '')
    if sms_api_key:
        try:
            import urllib.request
            import urllib.parse
            encoded_msg = urllib.parse.quote(message)
            url = f"https://www.fast2sms.com/dev/bulkV2?authorization={sms_api_key}&message={encoded_msg}&language=english&route=q&numbers={to_mobile}"
            req = urllib.request.Request(url, headers={'cache-control': 'no-cache'})
            with urllib.request.urlopen(req, timeout=4) as response:
                if response.status == 200:
                    sent_via_gateway = True
        except Exception as e:
            error_msg = str(e)
            logger.warning(f"[TOKEN_SMS] Gateway dispatch failed ({e}), using fallback simulation.")

    logger.info(f"[TOKEN_SMS_DISPATCH] Mobile: {to_mobile} | Token: {token_number} | Gateway: {sent_via_gateway}")
    return {'success': True, 'sent_via_gateway': sent_via_gateway, 'error': error_msg, 'message': message}

# End of notification services
