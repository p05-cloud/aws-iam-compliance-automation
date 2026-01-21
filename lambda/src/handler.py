"""
AWS IAM Access Compliance Automation

Automated IAM user compliance enforcement and reporting across multiple AWS accounts.
Enforces security policies, monitors access patterns, and generates comprehensive Excel reports.

Features:
- MFA enforcement (disables console access if no MFA)
- Inactivity monitoring (configurable threshold, default 50 days)
- New user compliance (configurable grace period, default 3 days)
- Access key age monitoring (90-day rotation reminders)
- Cross-account management via STS AssumeRole
- Excel report generation with formatted output
- Email notifications via SES/SMTP

Author: Pushpak Patil - Cloud Automation
Contact: pushpakpatil.cloud@gmail.com
"""

import boto3
import json
import os
import io
import pytz
import smtplib
from datetime import datetime, timedelta, date
from botocore.exceptions import ClientError
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from email.mime.text import MIMEText
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Border, Side, Alignment, Font, NamedStyle


# =============================================================================
# Configuration from Environment Variables
# =============================================================================

def get_config():
    """Load configuration from environment variables."""
    return {
        # AWS Configuration
        'region': os.environ.get('AWS_REGION', 'us-east-1'),
        
        # S3 Configuration
        'bucket_name': os.environ.get('REPORT_BUCKET'),
        'report_folder': os.environ.get('REPORT_FOLDER', 'IAM_Reports'),
        
        # SMTP Configuration
        'smtp_secret_name': os.environ.get('SMTP_SECRET_NAME'),
        'smtp_endpoint': os.environ.get('SMTP_ENDPOINT', 'email-smtp.us-east-1.amazonaws.com'),
        'smtp_port': int(os.environ.get('SMTP_PORT', '587')),
        
        # Email Configuration
        'email_sender': os.environ.get('EMAIL_SENDER'),
        'email_recipients': [e.strip() for e in os.environ.get('EMAIL_RECIPIENTS', '').split(',') if e.strip()],
        
        # Organization Configuration
        'organization_name': os.environ.get('ORGANIZATION_NAME', 'Cloud Team'),
        'support_email': os.environ.get('SUPPORT_EMAIL', 'support@example.com'),
        
        # Target Accounts Configuration (JSON)
        # Format: {"AccountName": {"account_id": "123456789012", "role_name": "RoleName"}, "Local": null}
        'target_accounts': json.loads(os.environ.get('TARGET_ACCOUNTS', '{}')),
        
        # Compliance Thresholds
        'inactivity_days': int(os.environ.get('INACTIVITY_THRESHOLD_DAYS', '50')),
        'new_user_grace_days': int(os.environ.get('NEW_USER_GRACE_DAYS', '3')),
        'key_rotation_days': int(os.environ.get('KEY_ROTATION_DAYS', '90')),
        
        # Feature Flags
        'enforce_mfa': os.environ.get('ENFORCE_MFA', 'true').lower() == 'true',
        'enforce_inactivity': os.environ.get('ENFORCE_INACTIVITY', 'true').lower() == 'true',
        'enforce_new_user': os.environ.get('ENFORCE_NEW_USER', 'true').lower() == 'true',
        'send_key_reminders': os.environ.get('SEND_KEY_REMINDERS', 'true').lower() == 'true',
        'dry_run': os.environ.get('DRY_RUN', 'false').lower() == 'true',
    }


# =============================================================================
# AWS Clients
# =============================================================================

# Global clients (initialized in lambda_handler)
iam = None
s3 = None
secrets_manager = None


def init_clients(config):
    """Initialize AWS clients."""
    global iam, s3, secrets_manager
    iam = boto3.client('iam')
    s3 = boto3.client('s3')
    secrets_manager = boto3.client('secretsmanager', region_name=config['region'])


def assume_role(account_id, role_name):
    """
    Assume a cross-account IAM role and return a boto3 IAM client.
    
    Args:
        account_id: Target AWS account ID
        role_name: Name of the IAM role to assume
        
    Returns:
        boto3 IAM client with assumed role credentials, or None on failure
    """
    try:
        sts_client = boto3.client('sts')
        assumed_role = sts_client.assume_role(
            RoleArn=f"arn:aws:iam::{account_id}:role/{role_name}",
            RoleSessionName="IAMAccessComplianceSession"
        )
        credentials = assumed_role['Credentials']
        return boto3.client(
            'iam',
            aws_access_key_id=credentials['AccessKeyId'],
            aws_secret_access_key=credentials['SecretAccessKey'],
            aws_session_token=credentials['SessionToken']
        )
    except ClientError as e:
        print(f"Error assuming role in account {account_id}: {e}")
        return None


def get_iam_clients(config):
    """
    Get IAM clients for all configured accounts.
    
    Returns:
        Dict of account_name -> iam_client
    """
    clients = {}
    
    for account_name, account_config in config['target_accounts'].items():
        if account_config is None:
            # Local account - use default credentials
            clients[account_name] = boto3.client('iam')
            print(f"Using default credentials for {account_name} (local account)")
        else:
            # Cross-account access
            client = assume_role(
                account_config['account_id'],
                account_config['role_name']
            )
            if client:
                clients[account_name] = client
                print(f"Assumed role for {account_name} account")
            else:
                print(f"⚠️ Failed to assume role for {account_name}, skipping")
    
    return clients


# =============================================================================
# Email Functions
# =============================================================================

def get_email_credentials(config):
    """Retrieve SMTP credentials from Secrets Manager."""
    if not config['smtp_secret_name']:
        print("SMTP secret name not configured")
        return None, None
    
    try:
        secret = secrets_manager.get_secret_value(
            SecretId=config['smtp_secret_name']
        )['SecretString']
        secret_dict = json.loads(secret)
        return secret_dict['smtp_username'], secret_dict['smtp_password']
    except Exception as e:
        print(f"Error retrieving SMTP credentials: {e}")
        return None, None


def send_disable_email(config, username, email, reason):
    """
    Send email notification when user account is disabled.
    
    Args:
        config: Configuration dict
        username: Display name of the user
        email: User's email address
        reason: Reason for disablement
    """
    if not email:
        print(f"No email found for {username}, skipping notification.")
        return
    
    smtp_username, smtp_password = get_email_credentials(config)
    if not smtp_username:
        print("SMTP credentials not available, skipping email")
        return
    
    subject = f"AWS IAM Access Revoked - {username}"
    
    body = f"""
    <html>
        <body>
            <p>Dear {username},</p>
            <p>Your AWS console access has been revoked due to the following reason:</p>
            <p><strong>{reason}</strong></p>

            <p>This action is taken as per organizational security policies.</p>
            <p>Kindly contact <a href="mailto:{config['support_email']}">{config['support_email']}</a> for further details.</p>

            <p><strong>Regards,</strong><br>
            <strong>{config['organization_name']}</strong></p>
        </body>
    </html>
    """
    
    try:
        msg = MIMEMultipart()
        msg['From'] = config['email_sender']
        msg['To'] = email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'html'))
        
        server = smtplib.SMTP(config['smtp_endpoint'], config['smtp_port'])
        server.starttls()
        server.login(smtp_username, smtp_password)
        server.sendmail(config['email_sender'], [email], msg.as_string())
        server.quit()
        print(f"✅ Email sent to {email} regarding access revocation.")
    except Exception as e:
        print(f"❌ Error sending email to {email}: {e}")


def send_key_age_reminder(config, username, email, account_name, key_id, key_age):
    """
    Send reminder email for access keys older than threshold.
    
    Args:
        config: Configuration dict
        username: Display name of the user
        email: User's email address
        account_name: AWS account name
        key_id: Access key ID
        key_age: Age of the key in days
    """
    if not email:
        print(f"No email found for {username}, skipping key age notification.")
        return
    
    smtp_username, smtp_password = get_email_credentials(config)
    if not smtp_username:
        print("SMTP credentials not available, skipping key reminder email")
        return
    
    subject = f"AWS Access Key Rotation Required - {username}"
    
    body = f"""
    <html>
        <body>
            <p>Dear {username},</p>
            <p>This is a reminder that your AWS Access Key (ID: {key_id}) in the <strong>{account_name}</strong> account is <strong>{key_age} days</strong> old.</p>
            <p><strong>As per security best practices, access keys should be rotated every {config['key_rotation_days']} days.</strong></p>

            <p>If you need assistance, please contact <a href="mailto:{config['support_email']}">{config['support_email']}</a>.</p>

            <p><strong>Note: If the key is not rotated within 7 days, it may be deactivated automatically.</strong></p>

            <p><strong>Regards,</strong><br>
            <strong>{config['organization_name']}</strong></p>
        </body>
    </html>
    """
    
    try:
        msg = MIMEMultipart()
        msg['From'] = config['email_sender']
        msg['To'] = email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'html'))
        
        server = smtplib.SMTP(config['smtp_endpoint'], config['smtp_port'])
        server.starttls()
        server.login(smtp_username, smtp_password)
        server.sendmail(config['email_sender'], [email], msg.as_string())
        server.quit()
        print(f"✅ Access key age reminder sent to {email} for key {key_id}")
    except Exception as e:
        print(f"❌ Error sending key age reminder to {email}: {e}")


def send_report_email(config, date_str, bucket, key):
    """
    Send the generated IAM report via email.
    
    Args:
        config: Configuration dict
        date_str: Report date string
        bucket: S3 bucket name
        key: S3 object key
    """
    if not config['email_recipients']:
        print("No email recipients configured, skipping report distribution")
        return
    
    smtp_username, smtp_password = get_email_credentials(config)
    if not smtp_username:
        print("SMTP credentials not available, skipping report email")
        return
    
    # Download report from S3
    try:
        response = s3.get_object(Bucket=bucket, Key=key)
        attachment = response['Body'].read()
    except Exception as e:
        print(f"Error downloading report from S3: {e}")
        return
    
    subject = f"IAM User Report - {date_str}"
    
    body = f"""
    <html>
        <body>
            <p><strong>Hi Team,</strong></p>
            <p>Please find attached the <strong>Weekly IAM Inventory Report</strong> for <strong>{date_str}</strong>.</p>
            <p>This report includes:</p>
            <ul>
                <li>IAM user inventory across all monitored accounts</li>
                <li>MFA compliance status</li>
                <li>Access key age and usage information</li>
                <li>Console access and password age details</li>
            </ul>
            <p>If you have any questions or require any enhancements, feel free to reach out to us at  
            <a href="mailto:{config['support_email']}"><strong>{config['support_email']}</strong></a>.</p>

            <p><em>Note: This is an automated email. Please do not reply directly.</em></p>

            <p><strong>Best Regards,</strong><br>
            <strong>{config['organization_name']}</strong></p>
        </body>
    </html>
    """
    
    try:
        msg = MIMEMultipart()
        msg['From'] = config['email_sender']
        msg['To'] = ', '.join(config['email_recipients'])
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'html'))
        
        filename = f"IAM-User-Report-{date_str}.xlsx"
        part = MIMEApplication(attachment, Name=filename)
        part['Content-Disposition'] = f'attachment; filename="{filename}"'
        msg.attach(part)
        
        server = smtplib.SMTP(config['smtp_endpoint'], config['smtp_port'])
        server.starttls()
        server.login(smtp_username, smtp_password)
        server.sendmail(config['email_sender'], config['email_recipients'], msg.as_string())
        server.quit()
        print(f"✅ Report email sent to {len(config['email_recipients'])} recipients")
    except Exception as e:
        print(f"❌ Error sending report email: {e}")


# =============================================================================
# Compliance Enforcement
# =============================================================================

def disable_users(config):
    """
    Main compliance enforcement function.
    
    Checks all users across configured accounts and enforces:
    - MFA requirement
    - Inactivity threshold
    - New user login requirement
    
    Args:
        config: Configuration dict
        
    Returns:
        Dict with enforcement results
    """
    print("=" * 60)
    print("Starting IAM Compliance Enforcement")
    print("=" * 60)
    
    if config['dry_run']:
        print("⚠️ DRY RUN MODE - No changes will be made")
    
    now = datetime.utcnow().replace(tzinfo=pytz.utc)
    login_threshold = timedelta(days=config['inactivity_days'])
    creation_threshold = timedelta(days=config['new_user_grace_days'])
    
    iam_clients = get_iam_clients(config)
    
    results = {
        'accounts_processed': 0,
        'users_checked': 0,
        'users_disabled': 0,
        'notifications_sent': 0,
        'errors': []
    }
    
    for account_name, iam_client in iam_clients.items():
        print(f"\n🔹 Checking IAM users in {account_name} account...")
        results['accounts_processed'] += 1
        
        try:
            users = iam_client.list_users()['Users']
        except ClientError as e:
            print(f"⚠️ Error fetching users from {account_name}: {e}")
            results['errors'].append(f"{account_name}: {str(e)}")
            continue
        
        for user in users:
            username = user['UserName']
            created_date = user['CreateDate'].replace(tzinfo=pytz.utc)
            results['users_checked'] += 1
            
            print(f"➡️ Checking user: {username} (Created: {created_date.strftime('%Y-%m-%d')})")
            
            # Get user tags for email notifications
            try:
                tags = iam_client.list_user_tags(UserName=username).get('Tags', [])
                tags_dict = {tag['Key']: tag['Value'] for tag in tags}
                display_name = tags_dict.get('Name', username)
                email = tags_dict.get('OwnerEmail')
                
                if not email:
                    print(f"  ⚠️ No OwnerEmail tag found, skipping enforcement")
                    continue
                    
            except ClientError as e:
                print(f"  ⚠️ Error fetching tags: {e}")
                continue
            
            # Check if user has console access
            try:
                iam_client.get_login_profile(UserName=username)
                console_access = True
                print(f"  ✅ Has console access")
            except ClientError as e:
                if e.response['Error']['Code'] == 'NoSuchEntity':
                    print(f"  ❌ No console access, skipping")
                    continue
                else:
                    print(f"  ⚠️ Error checking login profile: {e}")
                    continue
            
            # Check MFA status
            mfa_devices = iam_client.list_mfa_devices(UserName=username)['MFADevices']
            mfa_enabled = len(mfa_devices) > 0
            
            # Get last login time
            last_login = user.get('PasswordLastUsed')
            last_login_time = last_login.replace(tzinfo=pytz.utc) if last_login else None
            
            disable_reason = None
            
            # Condition 1: Disable if NO MFA
            if config['enforce_mfa'] and console_access and not mfa_enabled:
                disable_reason = f"Console access disabled due to missing MFA in {account_name} account."
            
            # Condition 2: Disable if last login was threshold+ days ago
            elif config['enforce_inactivity'] and last_login_time and (now - last_login_time > login_threshold):
                disable_reason = f"Console access disabled due to {config['inactivity_days']}+ days of inactivity in {account_name} account."
            
            # Condition 3: Disable if never logged in & older than grace period
            elif config['enforce_new_user'] and not last_login_time and (now - created_date > creation_threshold):
                disable_reason = f"Console access disabled due to no login activity within {config['new_user_grace_days']} days of creation in {account_name} account."
            
            # Take action if needed
            if disable_reason:
                if config['dry_run']:
                    print(f"  [DRY RUN] Would disable: {disable_reason}")
                else:
                    try:
                        iam_client.delete_login_profile(UserName=username)
                        print(f"  🚨 Disabled console access: {disable_reason}")
                        results['users_disabled'] += 1
                        
                        send_disable_email(config, display_name, email, disable_reason)
                        results['notifications_sent'] += 1
                    except ClientError as e:
                        print(f"  ⚠️ Error disabling user: {e}")
                        results['errors'].append(f"{username}: {str(e)}")
    
    print("\n" + "=" * 60)
    print("Compliance Enforcement Complete")
    print(f"  Accounts processed: {results['accounts_processed']}")
    print(f"  Users checked: {results['users_checked']}")
    print(f"  Users disabled: {results['users_disabled']}")
    print(f"  Notifications sent: {results['notifications_sent']}")
    print("=" * 60)
    
    return results


# =============================================================================
# Report Generation
# =============================================================================

def format_datetime(date_value):
    """Format datetime objects to readable string format."""
    if not date_value or date_value == 'Never' or date_value == 'N/A':
        return 'Never'
    
    if isinstance(date_value, (datetime, date)):
        return date_value.strftime("%Y-%m-%d %H:%M:%S")
    
    return str(date_value)


def generate_report(config):
    """
    Generate IAM compliance report as Excel workbook.
    
    Creates a multi-sheet Excel workbook with IAM user information
    for each configured AWS account.
    
    Args:
        config: Configuration dict
        
    Returns:
        Tuple of (date_str, bucket, s3_key)
    """
    print("\n" + "=" * 60)
    print("Generating IAM Compliance Report")
    print("=" * 60)
    
    ist_timezone = pytz.timezone('Asia/Kolkata')
    today = datetime.utcnow().replace(tzinfo=pytz.utc).astimezone(ist_timezone)
    date_str = today.strftime("%Y-%m-%d")
    
    wb = Workbook()
    wb.remove(wb.active)  # Remove default sheet
    
    # Define styles
    header_style = NamedStyle(name='header_style')
    header_style.font = Font(bold=True, color='FFFFFF')
    header_style.fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    header_style.alignment = Alignment(horizontal='center', vertical='center')
    header_style.border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    data_style = NamedStyle(name='data_style')
    data_style.alignment = Alignment(horizontal='left', vertical='center')
    data_style.border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    alt_row_style = NamedStyle(name='alt_row_style')
    alt_row_style.fill = PatternFill(start_color='E6E6E6', end_color='E6E6E6', fill_type='solid')
    alt_row_style.alignment = Alignment(horizontal='left', vertical='center')
    alt_row_style.border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    headers = [
        "Username", "Name", "OwnerEmail", "Last Activity", "MFA Status",
        "Access Key Enabled", "Access Key Age", "Access Key Last Used",
        "Console Access", "Password Age"
    ]
    
    column_widths = {
        'A': 20, 'B': 25, 'C': 35, 'D': 20, 'E': 15,
        'F': 20, 'G': 15, 'H': 25, 'I': 15, 'J': 15
    }
    
    iam_clients = get_iam_clients(config)
    
    for account_name, iam_client in iam_clients.items():
        print(f"📌 Processing {account_name} account...")
        
        # Create worksheet
        ws = wb.create_sheet(title=account_name)
        
        # Set column widths
        for col, width in column_widths.items():
            ws.column_dimensions[col].width = width
        
        # Add title
        ws.merge_cells('A1:J1')
        title_cell = ws['A1']
        title_cell.value = f"IAM User Report - {account_name} Account"
        title_cell.font = Font(bold=True, size=14)
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[1].height = 30
        
        # Add headers
        header_row = 2
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=header_row, column=col, value=header)
            cell.style = header_style
        
        # Fetch users
        try:
            users = iam_client.list_users()['Users']
        except ClientError as e:
            print(f"  ❌ Error fetching users: {e}")
            continue
        
        row = header_row + 1
        for user in users:
            username = user['UserName']
            last_activity = user.get('PasswordLastUsed', 'Never')
            
            # Console access and password age
            try:
                login_profile = iam_client.get_login_profile(UserName=username)
                console_access = "Enabled"
                password_last_changed = login_profile['LoginProfile'].get('CreateDate')
                if password_last_changed:
                    password_age = (datetime.utcnow().replace(tzinfo=pytz.utc) -
                                   password_last_changed.replace(tzinfo=pytz.utc)).days
                    password_age_str = f"{password_age} days"
                else:
                    password_age_str = "N/A"
            except ClientError as e:
                if e.response['Error']['Code'] == 'NoSuchEntity':
                    console_access = "Disabled"
                    password_age_str = "N/A"
                else:
                    console_access = "Error"
                    password_age_str = "Error"
            
            # MFA status
            mfa_devices = iam_client.list_mfa_devices(UserName=username)['MFADevices']
            mfa_status = "Enabled" if mfa_devices else "Disabled"
            
            # Access keys
            access_keys = iam_client.list_access_keys(UserName=username)['AccessKeyMetadata']
            key_enabled = "No Keys"
            key_age = "N/A"
            key_last_used = "Never"
            
            if access_keys:
                for key in access_keys:
                    if key['Status'] == 'Active':
                        key_enabled = "Yes"
                        key_age_days = (datetime.utcnow().replace(tzinfo=pytz.utc) -
                                       key['CreateDate'].replace(tzinfo=pytz.utc)).days
                        key_age = f"{key_age_days} days"
                        
                        # Get last used info
                        try:
                            key_last_used_response = iam_client.get_access_key_last_used(
                                AccessKeyId=key['AccessKeyId']
                            )
                            last_used_date = key_last_used_response.get('AccessKeyLastUsed', {}).get('LastUsedDate')
                            if last_used_date:
                                key_last_used = last_used_date.strftime("%Y-%m-%d %H:%M:%S")
                        except Exception:
                            pass
                        
                        # Send reminder if key is older than threshold
                        if config['send_key_reminders'] and key_age_days >= config['key_rotation_days']:
                            try:
                                tags = iam_client.list_user_tags(UserName=username).get('Tags', [])
                                tags_dict = {tag['Key']: tag['Value'] for tag in tags}
                                display_name = tags_dict.get('Name', username)
                                email = tags_dict.get('OwnerEmail')
                                
                                if email:
                                    send_key_age_reminder(
                                        config,
                                        display_name,
                                        email,
                                        account_name,
                                        key['AccessKeyId'],
                                        key_age_days
                                    )
                                else:
                                    print(f"  ⚠️ No email tag for {username} with old access key")
                            except Exception as e:
                                print(f"  ⚠️ Error sending key reminder for {username}: {e}")
                        break
                else:
                    key_enabled = "No (Inactive)"
            
            # User tags
            try:
                tags = iam_client.list_user_tags(UserName=username).get('Tags', [])
                tags_dict = {tag['Key']: tag['Value'] for tag in tags}
            except ClientError:
                tags_dict = {}
            
            name_tag = tags_dict.get('Name', 'N/A')
            owner_email = tags_dict.get('OwnerEmail', 'N/A')
            
            # Build row data
            row_data = [
                username,
                name_tag,
                owner_email,
                format_datetime(last_activity),
                mfa_status,
                key_enabled,
                key_age,
                key_last_used,
                console_access,
                password_age_str
            ]
            
            # Apply alternating row styles
            style = data_style if row % 2 == 0 else alt_row_style
            for col, value in enumerate(row_data, 1):
                cell = ws.cell(row=row, column=col, value=value)
                cell.style = style
            
            row += 1
        
        # Add auto-filter
        ws.auto_filter.ref = f"A{header_row}:J{row-1}"
        
        print(f"  ✅ Processed {row - header_row - 1} users")
    
    # Save to S3
    excel_buffer = io.BytesIO()
    wb.save(excel_buffer)
    excel_buffer.seek(0)
    
    bucket = config['bucket_name']
    s3_key = f"{config['report_folder']}/{date_str}/IAM-User-Report-{date_str}.xlsx"
    
    s3.put_object(
        Body=excel_buffer.getvalue(),
        Bucket=bucket,
        Key=s3_key,
        ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    
    print(f"\n✅ Report saved to s3://{bucket}/{s3_key}")
    
    return date_str, bucket, s3_key


# =============================================================================
# Lambda Handler
# =============================================================================

def lambda_handler(event, context):
    """
    Lambda entry point.
    
    Executes compliance enforcement, generates report, and sends notifications.
    
    Event can optionally include:
    {
        "skip_enforcement": true,  // Skip compliance enforcement
        "skip_report": true,       // Skip report generation
        "skip_email": true         // Skip email distribution
    }
    
    Returns:
        Dict with execution status and results
    """
    print("=" * 60)
    print("IAM Access Compliance Automation - Starting")
    print(f"Timestamp: {datetime.utcnow().isoformat()}")
    print("=" * 60)
    
    config = get_config()
    init_clients(config)
    
    results = {
        'status': 'success',
        'enforcement': None,
        'report': None,
        'email_sent': False
    }
    
    # Step 1: Compliance Enforcement
    if not event.get('skip_enforcement', False):
        results['enforcement'] = disable_users(config)
    else:
        print("⚠️ Skipping compliance enforcement (skip_enforcement=true)")
    
    # Step 2: Generate Report
    if not event.get('skip_report', False):
        date_str, bucket, s3_key = generate_report(config)
        results['report'] = {
            'date': date_str,
            'location': f"s3://{bucket}/{s3_key}"
        }
        
        # Step 3: Send Email
        if not event.get('skip_email', False):
            send_report_email(config, date_str, bucket, s3_key)
            results['email_sent'] = True
        else:
            print("⚠️ Skipping email (skip_email=true)")
    else:
        print("⚠️ Skipping report generation (skip_report=true)")
    
    print("\n" + "=" * 60)
    print("IAM Access Compliance Automation - Complete")
    print("=" * 60)
    
    return results
